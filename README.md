<h1 align="center">ChromIQ</h1>

<p align="center">
  <strong>Make your inkjet printer print accurate colour — without touching the command line.</strong>
</p>

<p align="center">
  <img alt="Version" src="https://img.shields.io/badge/version-4.3.124-7c5cff">
  <img alt="Downloads" src="https://img.shields.io/endpoint?url=https://itsab1989.github.io/github-traffic-downloads-dashboard/assets/badges/itsab1989_ChromIQ-downloads.json">
  <img alt="Platforms" src="https://img.shields.io/badge/platforms-macOS%20%C2%B7%20Windows%20%C2%B7%20Linux-2a9d8f">
  <img alt="License" src="https://img.shields.io/badge/license-AGPLv3-blue">
</p>

<p align="center">
  <strong><a href="https://itsab1989.github.io/ChromIQ/">🌐 Website</a></strong>
  &nbsp;·&nbsp;
  <strong><a href="https://github.com/itsab1989/ChromIQ/releases/latest">⬇️ Download</a></strong>
</p>

<p align="center">
  <img src="docs/title.png" alt="ChromIQ — Create Chart tab with a full A4 test chart in the preview" width="900">
</p>

ChromIQ is a free, open-source desktop app that builds custom **ICC printer
profiles** — the colour "fingerprint" that tells your computer exactly how your
printer, ink, and paper reproduce colour. With an accurate profile, what you see
on screen is what comes out of the printer.

Under the hood it drives [**ArgyllCMS**](https://www.argyllcms.com/), the
gold-standard open-source colour engine, through a friendly five-step wizard.
ArgyllCMS does all the colour science; ChromIQ gives it a calm, guided interface
so you never have to memorise a single flag.

> [!TIP]
> **At a glance**: 191 ready-made chart presets, with a gear button to choose
> which are listed; the [Measurement Report](#measurement-report) with six
> report types, limit sets that include the published values of ISO 12647-7
> and ISO 12647-8, evenness across the sheet, trend graphs and PDF reports;
> and ChromIQ complete in 14 languages. What changed in each version is in the
> [changelog](CHANGELOG.md) and the
> [release notes](https://github.com/itsab1989/ChromIQ/releases).

> [!NOTE]
> **New to printer profiling?** That's exactly who ChromIQ is for. Every screen
> has a clickable **ⓘ** icon that explains, in plain language, what the step
> does, what you need ready (device plugged in, paper loaded…), and what comes
> next. The in-app tooltips are the real manual — this README is the map.

<p align="center">
  <a href="https://ko-fi.com/itsab1989"><img src="https://ko-fi.com/img/githubbutton_sm.svg" alt="Support ChromIQ on Ko-fi" height="36"></a>
  <br>
  <sub>ChromIQ is free and always will be. If it's useful to you, a coffee is a kind way to say thanks — completely optional, and the app stays fully featured either way.</sub>
</p>

---

## Table of contents

- [What you'll need](#what-youll-need)
- [Download & install](#download--install)
  - [macOS](#macos)
  - [Windows](#windows)
  - [Linux (beta)](#linux-beta)
  - [Installing ArgyllCMS](#installing-argyllcms)
- [The five-step workflow](#the-five-step-workflow)
- [Screenshots](#screenshots)
- [Feature highlights](#feature-highlights)
- [Guides and FAQ](#guides-and-faq)
- [Troubleshooting](#troubleshooting)
- [Configuration & logs](#configuration--logs)
- [For developers](#for-developers)
  - [Want to add an instrument?](#want-to-add-an-instrument)
- [Reporting issues & feedback](#reporting-issues--feedback)
- [License](#license)
- [Acknowledgements](#acknowledgements)

---

## What you'll need

To build a profile you need three things:

1. **A printer** — any inkjet (RGB, CMYK, or extended-gamut with extra inks).
2. **A spectrophotometer** — the device that "reads" the printed colours.
   ChromIQ supports:

   | Code | Instrument |
   |------|-----------|
   | `i1` | i1Pro / i1Pro 2 / i1Pro 3 |
   | `p3` | i1Pro 3 Plus |
   | `CM` | ColorMunki / i1Studio / ColorChecker Studio |
   | `SS` | SpectroScan (flatbed XY table) |
   | `CR30` | ChnSpec CR30, a low-cost hand-held spectrophotometer with no ArgyllCMS support: ChromIQ drives it itself, over USB and Bluetooth |

   **In beta** (off until you turn it on in Preferences → Beta; with it off,
   ChromIQ works exactly as before):

   | Code | Instrument | Contributed by |
   |------|-----------|----------------|
   | `FD9` | Konica Minolta FD-9, an automatic chart reader that measures the whole sheet by itself, over your network (Ethernet), with ChromIQ's own driver and no Konica Minolta software. Tested on one FD-9 on macOS so far: your report helps | [lessbones](https://github.com/lessbones), thank you! |
   | `IO2` | X-Rite i1iO 2, a measuring table that moves an i1Pro 2 over the chart by itself ("i1iO 2 + i1Pro 2" in Create Chart). Measure the chart in X-Rite i1Profiler and bring it back with IMPORT, or, new in 4.3.45, let ChromIQ drive the table itself. A first beta: the app's own drive has read one complete page on a real table, patch by patch, and the rest of it has run only against a simulated table, see [Measuring with an X-Rite i1iO 2 table](#measuring-with-an-x-rite-i1io-2-table-beta) | Built by the project, on recordings and test runs by [crismi2](https://github.com/crismi2) on his own table, thank you! |
   | `B100XY` | Barbieri Spectro 100xy, a measuring table for reflective prints and film. ChromIQ makes the chart and shows the numbers for Barbieri's Spectro32 or Gateway; you measure there and IMPORT Spectro32's files. Not yet tried on a real Spectro 100xy: see [Charts for the Barbieri Spectro 100xy](docs/barbieri_spectro100xy.md) | Built by the project, asked for in [issue 215](https://github.com/itsab1989/ChromIQ/issues/215) |

   Your instrument is not listed? See
   [Adding an instrument](docs/adding_an_instrument.md).

3. **ArgyllCMS** installed on your computer — ChromIQ looks for it automatically
   and walks you through installing it if it's missing. See
   [Installing ArgyllCMS](#installing-argyllcms).

ChromIQ itself runs on **macOS**, **Windows** (Intel/AMD and ARM64), and
**Linux** (x86_64 and aarch64, currently beta).

---

## Download & install

Grab the build for your system from the
**[latest release](https://github.com/itsab1989/ChromIQ/releases/latest)**.
The pre-built downloads are all most people need — you only need the
[from-source](#for-developers) route if you want to modify the code.

### macOS

**Requires macOS 13 Ventura or newer** (the Qt framework inside ChromIQ sets
this floor — on macOS 12 and older the app cannot start). On an older Mac,
ChromIQ can still run from source with an older Qt: install Python 3.12+,
then `pip install "PyQt6==6.8.*" "PyQt6-WebEngine==6.8.*"` with the other
requirements and start `python main.py`.

There are two ways to install ChromIQ on a Mac. Homebrew is the easiest:
one command installs ChromIQ and ArgyllCMS together and keeps both up to
date. Prefer a plain download? See [Install by hand](#install-by-hand) below.

#### Install with Homebrew

[Homebrew](https://brew.sh) is a free, widely used package manager for
macOS. If you don't have it yet, install it first: copy the one-line command
from [brew.sh](https://brew.sh) into Terminal and follow what it says.

Then install ChromIQ:

```bash
brew install --cask itsab1989/chromiq/chromiq
```

That's it. What this does for you:

- **ArgyllCMS comes with it.** Homebrew installs it as `argyll-cms`, and
  ChromIQ finds it on first launch, so there is nothing to set up.
- **ChromIQ opens straight away.** ChromIQ is not notarised by Apple, so
  macOS would normally block it the first time you open it. The Homebrew
  cask removes that download block (the "quarantine") from the installed
  app, so there is no warning and no right-click → Open step.
- **Your Mac's architecture is picked for you**: the Apple Silicon build on
  an M-series Mac, the Intel build on an Intel Mac.

Want to try the newest beta? Install `chromiq@beta` instead:

```bash
brew install --cask itsab1989/chromiq/chromiq@beta
```

`chromiq` only ever installs stable releases. `chromiq@beta` always follows
the newest release, beta or stable, so when a stable version comes out after
its betas, beta users get it too. Only one of the two can be installed at a
time.

Everyday commands (use `chromiq@beta` in place of `chromiq` if that is the
one you installed):

| To | Run in Terminal |
|----|-----------------|
| Update ChromIQ | `brew upgrade --cask chromiq` |
| Switch from stable to beta | `brew uninstall --cask chromiq` and then `brew install --cask itsab1989/chromiq/chromiq@beta` |
| Switch from beta back to stable | `brew uninstall --cask chromiq@beta` and then `brew install --cask itsab1989/chromiq/chromiq` |
| Uninstall ChromIQ | `brew uninstall --cask chromiq` |
| Uninstall and also remove ChromIQ's settings, logs and caches | `brew uninstall --zap --cask chromiq` |

Good to know:

- **Your projects are always kept.** Nothing Homebrew does touches your
  projects in `~/ChromIQ`: not an update, not switching between stable and
  beta, not uninstalling, and not `--zap`. Switching and plain uninstalling
  keep your settings too.
- **ArgyllCMS stays installed** when you uninstall ChromIQ. If you no longer
  need it, remove it with `brew uninstall argyll-cms`.
- **When ChromIQ tells you a new version is out**, update with
  `brew upgrade --cask chromiq` rather than downloading the DMG, so Homebrew
  stays in charge of the app. Homebrew gets each release shortly after it
  is published.
- **ChromIQ already in your Applications folder?** If you installed it by
  hand before, Homebrew stops with *"It seems there is already an App at
  '/Applications/ChromIQ.app'"*. Move the old ChromIQ to the Trash and run
  the install command again. Your projects and settings are not stored inside
  the app, so nothing is lost. (Adding `--force` to the install command
  replaces the old app in one step instead.)
- The Homebrew casks live in
  [itsab1989/homebrew-chromiq](https://github.com/itsab1989/homebrew-chromiq)
  and are updated automatically with every release.

#### Install by hand

1. Download the universal DMG — **`ChromIQ-macOS-universal_<version>.dmg`**
   (works on both Apple Silicon and Intel).
2. Open the DMG, then drag **ChromIQ** into your **Applications** folder.
3. Eject the DMG (⌘E).
4. The first time only: open **Applications**, **right-click ChromIQ → Open**,
   then click **Open** in the dialog. This tells macOS you trust the app.

> [!TIP]
> **Right-click → Open shows only a "Done" button (macOS Sonoma 14+)?**
> Run this once in Terminal, then double-click ChromIQ normally:
> ```bash
> xattr -dr com.apple.quarantine /Applications/ChromIQ.app
> ```

### Windows

1. Download the build for your PC:
   - **`ChromIQ-Windows-x64_<version>.zip`** — Intel/AMD (most PCs)
   - **`ChromIQ-Windows-arm64_<version>.zip`** — ARM64 (e.g. Snapdragon X laptops)
2. Right-click the ZIP → **Extract All…**, open the extracted `ChromIQ` folder.
3. Double-click **`ChromIQ.exe`**.

> [!TIP]
> **"Windows protected your PC" / Defender flags the EXE?** This is the usual
> false positive for open-source apps that aren't code-signed yet — see
> [Troubleshooting](#troubleshooting) for how to allow it. The full source is in
> this repo and every release is built by GitHub Actions from its matching tag.

### Linux (beta)

1. Download the build for your machine:
   - **`ChromIQ-Linux-x86_64_<version>.tar.gz`** — Intel/AMD
   - **`ChromIQ-Linux-aarch64_<version>.tar.gz`** — ARM (Raspberry Pi 4/5, ARM workstations)
2. Extract and run:
   ```bash
   tar xzf ChromIQ-Linux-x86_64_*.tar.gz
   ./ChromIQ/ChromIQ
   ```

> [!TIP]
> **`qt.qpa.plugin: … xcb-cursor0 …` on launch?** Install the missing library —
> see [Troubleshooting](#troubleshooting).

Linux support is **beta**: ChromIQ runs, but the full workflow hasn't been
exercised against real hardware yet. Please report what works (and what doesn't)
via [Discussions](https://github.com/itsab1989/ChromIQ/discussions) or the
[issue tracker](https://github.com/itsab1989/ChromIQ/issues).

### Installing ArgyllCMS

ChromIQ needs ArgyllCMS 3.5.0 to do the colour work. **It is not inside the
ChromIQ download**: you install it once, separately, and ChromIQ finds it
automatically. If you installed ChromIQ on a Mac
[with Homebrew](#install-with-homebrew), this is already done for you.

| OS | How to install |
|----|----------------|
| **macOS** | Installed ChromIQ with Homebrew? Then ArgyllCMS is already there. Otherwise run `brew install argyll-cms`, or download from [argyllcms.com](https://www.argyllcms.com/downloadmac.html), unzip, and move the folder into `/Applications` (e.g. `/Applications/Argyll_V3.5.0/`). |
| **Windows** | Download the `win64` build from [argyllcms.com](https://www.argyllcms.com/downloadwin.html) and extract to `C:\Program Files\ArgyllCMS\`. |
| **Linux** | `sudo apt install argyll` · `sudo dnf install argyllcms` · `sudo pacman -S argyllcms`, or download from [argyllcms.com](https://www.argyllcms.com/downloadlinux.html). |

**On first launch ChromIQ searches automatically** — the system `PATH`, Homebrew,
MacPorts and any `Argyll*` folder in `/Applications` on macOS; the standard
install folders on Windows; `/usr/bin` and common paths on Linux. If it can't
find ArgyllCMS, a setup guide opens. You can also point it manually any time:

> **Preferences** (`⌘,` on macOS, `Ctrl+,` elsewhere) → **Auto-detect** to search
> again, or **Browse** to the ArgyllCMS `bin` folder, then **Test binaries** to
> confirm it works.

---

## The five-step workflow

ChromIQ is organised as five numbered tabs. Walk left to right and you have a
finished, installed profile.

| | Step | What happens | ArgyllCMS tool |
|---|------|--------------|----------------|
| **1** | **Create Chart** | Generate a test chart with the ideal number of colour patches for your instrument, paper, and page count. | `targen` + ChromIQ's layout engine (the default; modelled on and checked against `printtarg`, see NOTICE), or `printtarg` |
| **2** | **Print Chart** | Send the chart to your printer with colour management switched **off** (so you measure the printer's raw behaviour). | CUPS / native dialog |
| **3** | **Measure** | Scan the printed patches with your spectrophotometer. | `chartread` |
| **4** | **Build Profile** | Turn the measurements into a finished `.icc` profile and install it. | `colprof` |
| **5** | **Check & Refine** | Score the profile's accuracy, view its 3D gamut, and re-measure only the worst patches to improve it. | `profcheck` + `iccgamut` |

Every step offers two modes:

- **Guided** — pick instrument, paper, and page count; ChromIQ chooses sensible,
  empirically-tuned defaults for everything else.
- **Manual** — every ArgyllCMS flag is exposed, with a live preview of the exact
  command that will run. Save your favourite setups as named **presets**.

### Step 1 — Create Chart
Choose Guided or Manual, name your target, and click **Generate Chart**. The
patch grid appears in the preview on the right. Optionally tick **Refinement
profile** to base a second, improved pass on an existing `.icc`/`.icm`.

Or start from one of **191 ready-made chart presets**, grouped by
instrument: ColorMunki / i1Studio / ColorChecker Studio, i1Pro / i1Pro 2 /
i1Pro 3, i1Pro 3 Plus, CR30, scanner, and Red River Paper.

The **gear button** beside the presets folder opens
**Settings for built-in presets**, which lists every built-in preset with a tick box. The ticked ones are listed directly; the rest
wait under an arrow at the end of their group, so nothing is removed. ChromIQ
starts you on a few per instrument and paper size, and only the changes you
make are kept, so an update can still improve that starting list. On a
verification run, **Which presets can be used for verification?** lists every
preset against the metrics the report you plan asks of a chart, and says which
of them each chart can answer, and why not.

### Step 2 — Print Chart
Pick your printer and print the chart. **On macOS the native print dialog is
the default**: ChromIQ opens the OS print sheet and *locks the driver's colour
controls off for you* (via PyObjC), so colour management can't sneak back in.
The per-brand steps for confirming colour is disabled are shown right in the tab.
On Windows the Windows print dialog opens the same way by default, with
per-brand instructions for switching the driver's colour adjustment off; the
chart is placed at exactly 100 % size, centred on the paper. On Linux there is
no print dialog: ChromIQ always sends the chart to CUPS itself, as PostScript in
raw mode, so the driver's colour corrections do not touch it.

> [!TIP]
> Rather print without a dialog on macOS? Turn **Use default macOS printer
> dialog** *off* in Preferences and ChromIQ uses its direct **PostScript
> pipeline**, which bypasses colour management automatically with no dialog at
> all, handy for batch printing.
>
> **The same on Windows:** turn **Use default Windows printer
> dialog** *off* and ChromIQ sends a PostScript printer the chart directly,
> bypassing its driver, with its own RGB, CMYK or ink values and at 100 %. You
> pick the paper, media type and quality on the Print Chart tab. A printer that
> does not understand PostScript (most home and photo inkjets) still gets an
> RGB chart through the Windows dialog; CMYK and multi-ink charts are refused
> there, because the driver would change their colours.

### Step 3 — Measure
The chart from Step 1 loads automatically. Follow the on-screen prompts:
**Enter/Space** confirms a strip, and **F** / **B** step **forward** and **back**
between strips (the on-screen strip highlight follows along). Misread a strip?
The dialog offers **Retry**, **Skip Strip**, or **Save Partial & Quit** (which
lets you resume later with one click).

With a **ChnSpec CR30** the chart is read patch by patch: ChromIQ finds the
instrument over USB or Bluetooth, calibrates it with you step by step, draws
the instrument's 33 mm body to scale on the patch it is asking for, and takes a
reading on **Space** or **Enter** so the instrument is never nudged by its own
button. A magnet near the measuring opening (a laptop lid under the paper is
enough) makes a CR30 return its white-tile value instead of your patch;
ChromIQ learns that value and refuses such a reading rather than writing it
into your profile. Twenty-six ready-made CR30 charts are in the Presets
dropdown.
On Windows, **Preferences ▸ Instrument drivers…** installs the drivers for
ArgyllCMS's instruments and for the CR30 from one place, and **Tools ▸
Instruments** writes a Bluetooth report for when the instrument will not
connect.

With the **X-Rite i1iO support (beta)** option on, **START MEASUREMENT** can
also drive an X-Rite i1iO 2 table with an i1Pro 2 in its arm, and **IMPORT**
brings back a measurement of the same chart made in i1Profiler. It is a first
beta with honest limits; see
[Measuring with an X-Rite i1iO 2 table](#measuring-with-an-x-rite-i1io-2-table-beta).

### Step 4 — Build Profile
Review the `colprof` settings and click **Build Profile**. Then **Install
Profile** copies it to the right place for your OS so every app can use it. To
iterate, click **← Use as Pre-conditioning** to seed an improved second pass.
In Manual mode you can also control **black generation** (`-k`/`-K`) — how much
black ink the profile uses for dark colours — with every rule explained in
plain language. An optional, **experimental** ChromIQ-built profile engine
(off by default) can build here too — see
[the experimental engine](#experimental-the-chromiq-profile-engine-beta) below.

### Step 5 — Check & Refine
Click **Analyse Profile Quality** to get per-patch ΔE accuracy scores. The 3D
**Gamut Volume** viewer on the right shows the range of colours your profile can
reproduce — and you can load a second profile to **compare** them
(volume difference, overlap, and coverage in both directions). Patches that
scored poorly can be re-measured in one click, then rebuilt.

> [!NOTE]
> **Optional calibration mode.** Turn on **Enable calibration options** in
> Preferences to expand Step 4 into a three-part panel — **Create Calibration
> File** (`printcal`), **Build Profile** (`colprof`), and **Apply Calibration**
> (`applycal`) — for per-channel ink linearisation before profiling.

---

## Screenshots

Every screen is shown in both **Dark** and **Light** appearance (ChromIQ also has
a System/Auto mode that follows your OS live). Click any step to expand it.

<details open>
<summary><strong>Step 1 — Create Chart</strong></summary>

| | Dark | Light |
|---|---|---|
| **Guided** | ![Create Chart, guided, dark](docs/01-create-chart-guided-dark.png) | ![Create Chart, guided, light](docs/01-create-chart-guided-light.png) |
| **Manual** | ![Create Chart, manual, dark](docs/02-create-chart-manual-dark.png) | ![Create Chart, manual, light](docs/02-create-chart-manual-light.png) |
</details>

<details>
<summary><strong>Step 2 — Print Chart</strong></summary>

| | Dark | Light |
|---|---|---|
| **Native print dialog** (macOS default) | ![Print Chart, native dialog, dark](docs/03-print-chart-native-dialog-dark.png) | ![Print Chart, native dialog, light](docs/03-print-chart-native-dialog-light.png) |
| **PostScript pipeline** (no-dialog fallback) | ![Print Chart, PostScript, dark](docs/04-print-chart-postscript-dark.png) | ![Print Chart, PostScript, light](docs/04-print-chart-postscript-light.png) |
</details>

<details>
<summary><strong>Step 3 — Measure</strong></summary>

| | Dark | Light |
|---|---|---|
| **Guided** | ![Measure, guided, dark](docs/05-measure-guided-dark.png) | ![Measure, guided, light](docs/05-measure-guided-light.png) |
| **Manual** | ![Measure, manual, dark](docs/06-measure-manual-dark.png) | ![Measure, manual, light](docs/06-measure-manual-light.png) |
| **Expected vs. measured overlay** | ![Measure overlay, dark](docs/06b-measure-overlay-dark.png) | ![Measure overlay, light](docs/06b-measure-overlay-light.png) |
| **"All stripes read" prompt** | ![Measure dialog, dark](docs/17-dialog-measure-stripes-dark.png) | ![Measure dialog, light](docs/17-dialog-measure-stripes-light.png) |
</details>

<details>
<summary><strong>Step 4 — Build Profile</strong></summary>

| | Dark | Light |
|---|---|---|
| **Guided** | ![Build Profile, guided, dark](docs/07-build-profile-guided-dark.png) | ![Build Profile, guided, light](docs/07-build-profile-guided-light.png) |
| **Manual** | ![Build Profile, manual, dark](docs/08-build-profile-manual-dark.png) | ![Build Profile, manual, light](docs/08-build-profile-manual-light.png) |
| **"Profile built" — what next?** | ![Profile Built dialog, dark](docs/15-dialog-profile-built-dark.png) | ![Profile Built dialog, light](docs/15-dialog-profile-built-light.png) |
| **Calibration mode** — Create Calibration File (`printcal`) | ![Create Calibration File, dark](docs/09-calibration-create-file-dark.png) | ![Create Calibration File, light](docs/09-calibration-create-file-light.png) |
| **Calibration mode** — Apply Calibration (`applycal`) | ![Apply Calibration, dark](docs/10-calibration-apply-dark.png) | ![Apply Calibration, light](docs/10-calibration-apply-light.png) |
</details>

<details>
<summary><strong>Step 5 — Check &amp; Refine</strong></summary>

| | Dark | Light |
|---|---|---|
| **Analysis run** | ![Check & Refine, dark](docs/11-check-results-dark.png) | ![Check & Refine, light](docs/11-check-results-light.png) |
| **Quality assessment** (per-patch ΔE) | ![Quality Assessment dialog, dark](docs/16-dialog-quality-assessment-dark.png) | ![Quality Assessment dialog, light](docs/16-dialog-quality-assessment-light.png) |
| **Manual options** | ![Check & Refine, manual, dark](docs/12-check-manual-dark.png) | ![Check & Refine, manual, light](docs/12-check-manual-light.png) |
| **3D gamut comparison** (two profiles) | ![Gamut comparison, dark](docs/13-gamut-compare-dark.png) | ![Gamut comparison, light](docs/13-gamut-compare-light.png) |
</details>

<details>
<summary><strong>Preferences</strong></summary>

| Dark | Light |
|---|---|
| ![Preferences, dark](docs/14-preferences-dark.png) | ![Preferences, light](docs/14-preferences-light.png) |
</details>

---

## Feature highlights

### Guided & Manual, side by side
- **Guided** uses an empirical patch-capacity database to pick the right patch
  count for your instrument/paper/page combo — no guesswork.
- **Manual** exposes every `targen` / `printtarg` / `colprof` flag with a live
  command preview, plus per-tab **Save as Defaults** and named **presets**.

### Printing that just works
- **PostScript Level 2/3 pipeline** (macOS, and always on Linux) that disables
  colour management automatically: no driver fiddling, no ColorSync in the way.
  On Windows, ChromIQ's own route sends a PostScript printer the chart directly.
- **Automatic TIFF fallback** for AirPrint / driverless printers that reject
  PostScript, plus **16-bit TIFF** output for true 16-bit printers and RIPs.
- **The native print dialog is the default on macOS and Windows.** On macOS
  ChromIQ locks the driver's colour controls via PyObjC so they can't be
  re-enabled by accident; on Windows it shows per-brand instructions for
  switching the driver's colour adjustment off.
- **Preflight confirmation** with paper-size and orientation checks, **offline
  printer detection**, and a **Clear Print Queue** button for stuck jobs.

### Serious colour science
- Full `colprof` option set — illuminants (D50/D65/A/C/F5/F8/F10), observers
  (1931 2°, 1964 10°, 2015 variants), FWA compensation, gamut-mapping intents.
- **RGB, CMYK, and multi-channel (DeviceN) targets** — from 4-channel CMYK to
  extended-gamut ink sets (CMYK plus Orange, Green, Light Cyan, …). The UI lets
  you stack up to **11 colorant overrides** (`-D`); ArgyllCMS supports up to 16
  device channels.
- **Pre-conditioning (second-pass) refinement** — drive a `targen -c` pass from
  an existing profile to iteratively improve it, with automatic archiving.
- **CIECAM02 viewing-condition presets** for correct perceptual/saturation tables.
- **ICC media attributes** (`colprof -Z`) embedded in the profile header.
- **Black generation control** (`colprof -k`/`-K`) in Build Profile → Manual —
  choose how much black ink your profiles use for dark colours, from pure CMY
  to maximum black, with plain-language explanations of every rule.

### Experimental: the ChromIQ profile engine (beta)

> [!WARNING]
> Everything in this section is **experimental** and **off by default**. The
> engine is validated against a synthetic test bench, ~2 000 automated tests,
> and ArgyllCMS's own tools — but **not yet on real multi-ink printing
> hardware**. Argyll `colprof` remains the default and the reference. If you
> try the engine, always print a test image before trusting a profile for
> real work.

ChromIQ contains a second **profile builder** next to Argyll `colprof`, derived
from ArgyllCMS (see [`NOTICE`](NOTICE)).
Enable it under **Preferences → Beta → ChromIQ profile engine (beta)** and the Build
Profile tab lets you build with either — same measurements, same options, so
you can build both and compare. Why it exists: `colprof` cannot build profiles
for printers with more than four inks; the engine can — CMYK plus orange,
green, violet, light inks — closing the whole multi-ink loop inside ChromIQ
(design the chart, print, measure, build, refine).

- **Three accuracy modes** (Preferences → Beta): **Fast** (colprof's method,
  derived from ArgyllCMS and validated against it), **Bit-exact**
  (real colprof for standard printers; a bundled helper runs Argyll's genuine
  gamut-mapping code for multi-ink ones), and **Maximum accuracy** (averages
  your repeated white/black patches, picks smoothing for your specific chart
  by cross-validation, survives a smudged patch and names it so you can
  remeasure, and honours the total-ink limit in the least-damaging way).
- **ICC v4 output** — build **v2** (classic, most compatible), **v4** (modern,
  with a built-in integrity checksum), or **Both**. Engine-only for now.
- **Spectral physics model** — a physical model of ink-on-paper for multi-ink
  printers with spectral measurements. It must beat the standard model on your
  own chart before it is used, so it can only win or change nothing.
- **Measurement noise handling** — diagnoses how noisy your measurement really
  was and only engages when the chart is measurably noisy; on a clean chart
  your profile is bit-for-bit unchanged.
- **Out-of-gamut rendering** — keep the Argyll-matched rendering (default) or
  try ChromIQ's mathematically-exact alternative and judge the look on your
  own prints.
- **Check & Refine for multi-ink profiles** — the accuracy check works on
  6-ink and larger profiles, which stock `profcheck` won't read.

### Quality check & 3D gamut viewer
- **`profcheck` integration** with per-patch ΔE statistics and quality grading.
- **Targeted re-measurement** — only the patches above your ΔE threshold.
- **Interactive 3D gamut viewer** (`iccgamut` + `viewgam` + X3DOM) with volume
  in ΔE³, Lab / CIECAM02 Jab, cusp markers, and edge plots.
- **Profile-vs-profile comparison** — volume delta, intersection volume, and
  bidirectional coverage.

### Design your own chart — layout editor & colour-set generator
Most people never need this — Guided mode already picks a great chart. But when
you want full control over *which colours* you measure and *how the sheet is laid
out*, the **chart layout editor** (Tools → **Edit / create chart patch set**) is a
complete design surface:

- **Start from anything** — load an existing `.ti2`, pull in the chart you just
  made on the Create Chart tab, or build a fresh patch set from a targen seed,
  pasted colours or the colour-set generators.
- **Rearrange freely** — move patches and whole strips with Front / Up / Down /
  Back, and see the printed sheet redraw in a live, multi-page preview.
- **Recolour patches and spacers** — set or nudge patch colours, edit the spacer
  palette, or paint individual separator strips, all while ChromIQ keeps the
  measurement data and the printed pixels perfectly in sync.
- **Combine charts** — append or prepend the colours from another `.ti2`/`.ti1`/
  `.ti3`/i1Profiler file to merge two targets into one.
- **See it in 3D** — the **3D distribution** viewer plots your whole patch set as
  an interactive RGB cube so you can spot gaps and clumps at a glance.
- **Save & apply** pushes your custom layout straight back into the Create Chart
  tab, ready to print.

**Build a target around the colours you actually print.** The **colour-set
generator** (in *New chart* and *Add patches*) lets you stack any mix of these,
with live patch counts and automatic de-duplication so combined sets never
double up:

- **3D RGB cube** — even coverage across the whole colour range.
- **Skin tones** — light→dark ramps through all six Fitzpatrick phototypes.
- **Blues / turquoise** and **Greens (foliage)** — denser sampling of skies,
  water, forests, and foliage.
- **Near-neutral greys** — a neutral ramp plus subtle hue rings for clean,
  cast-free greys.
- **Saturated edges** and **gamut faces** — the most vivid colours your printer
  can reach, for accurate gamut boundaries.
- **Highlights & shadows** — extra detail at the bright and dark ends where
  printers struggle most.
- **Pastels** — soft, low-chroma colours across every hue.
- **From image** — load a photo and ChromIQ extracts its most representative
  colours, so you can profile around a specific image or palette.
- **White & black anchors** and **Fill remaining gaps** — guarantee pure
  paper-white/black, then scatter extra patches into the sparsest parts of the
  set up to a target count.

**Ink devices, not just RGB.** The *New chart* and *Add patches* windows can
design charts in **CMYK or CMYK + extra inks** (added as removable chips), with
a first-class ink limit and an optional preconditioning profile. Ink-native
colour sets — per-ink ramps, ink-pair and ink-triple overprints, a rich-black
ramp, grey-balance rings re-centred on your printer's measured neutral — join
the look-based sets above, which translate into real ink values through the
preconditioning profile. Charts save as **true separated TIFFs** (each ink a
named channel, opens correctly in Photoshop and RIPs) with an optional
press-ready **vector-PDF** export, and the preview gains a **per-ink
inspector**. The chart tools themselves are fully supported; note that
*building a profile* from charts with more than four inks requires the
[experimental profile engine](#experimental-the-chromiq-profile-engine-beta).

### Charts for a film recorder (beta)
With **Preferences → Beta → Custom page size in inches or pixels, and high
resolution (beta)** switched on, Create Chart (Manual) takes a custom page in
millimetres, inches or exact pixels, a resolution up to 6000, and can write the
resolution into the chart image in pixels per inch. Step-by-step instructions
with pictures, for 35 mm and 9.25 x 7.75 inch film recorder frames:
[Charts for a film recorder](docs/film_recorder_pages.md).

### Frames for camera photos (beta)
With **Preferences → Beta → Camera profiles (beta)** switched on
(restart ChromIQ after), Create Chart (Manual, with the ChromIQ layout engine)
has a group **Camera and scanner targets** with two choices. **Frame for
camera photos**: Off, or a frame of measured edge patches in fixed
places round every page, white and black in turn, or white, black and a middle
grey in turn, as commercial camera targets have.
**Centre cross of white and black patches**: a cross of measured patches
through the middle of every page, with or without a frame. Both work with
every instrument ChromIQ lays charts out for. When the scanner and camera tool
reads a photo of such a chart, its log says how evenly the sheet was lit,
whether the middle got the same light as the edge, and how well the photo was
exposed. The (i) beside each choice explains it (#223).
Step by step, with pictures: [Camera profiles](docs/guides/camera-profiles.md).

### Charts for the Barbieri Spectro 100xy (beta)
With **Preferences → Beta → Barbieri Spectro 100xy (beta)** switched on,
"Barbieri Spectro 100xy" is an instrument in Create Chart: a plain grid with
corner marks and aim ticks, ready-made sizes, and the numbers to type into
Spectro32 or Gateway. Measuring happens in Barbieri's own program, and the
Measure tab can IMPORT Spectro32's files. Step-by-step instructions with
pictures: [Charts for the Barbieri Spectro 100xy](docs/barbieri_spectro100xy.md).

### Charts for the X-Rite i1iSis (beta)
With **Preferences → Beta → X-Rite i1iSis charts (beta)** switched on (restart
ChromIQ after), "i1iSis family" is an instrument in Create Chart: charts laid out
as i1Profiler lays them out, for the i1iSis, i1iSis 2 and the XL models, with the
i1Profiler test chart file beside them. Step-by-step instructions with pictures:
[The i1iO 2 table and the i1iSis in ChromIQ](docs/guides/i1io_and_i1isis_beta.md).

### Measuring with an X-Rite i1iO 2 table (beta)
> **See it in action:** [a video of ChromIQ measuring a chart on a real i1iO 2
> table with an i1Pro 2](https://youtu.be/hNyISFHX8sY), recorded by
> [printdata001](https://github.com/printdata001) on their own table. Thank you!

Step-by-step instructions with pictures, from switching it on to example charts:
[The i1iO 2 table and the i1iSis in ChromIQ](docs/guides/i1io_and_i1isis_beta.md).

The X-Rite i1iO 2 is a motorised measuring table: an i1Pro 2 clicks into a
holder on its arm, the printed chart lies on the table, and the arm moves the
instrument over the chart by itself. Switch on **Preferences → Beta → X-Rite
i1iO support (beta)** and restart ChromIQ, and Create Chart offers **i1iO 2 +
i1Pro 2** in its Instrument list: a landscape chart laid out for the table, as
the sheet lies on it. **Aiming marks** decides how you show the table where the
chart is: **Corner brackets** (the default) prints a thin bracket, two short
lines at a right angle, just outside three corners of the patches; **No aiming
marks** leaves them off, and you aim at three corner patches instead; a page
whose corner patches cannot be aimed at safely still gets its brackets. A
hexagonal chart always has its brackets. Charts printed with the aiming crosses
of ChromIQ before 4.3.80 cannot be used on the table any more: make them again.
You can then measure the chart in two ways:

- **In X-Rite i1Profiler**, as before: measure the chart there and bring the
  measurement back with **IMPORT** in the Measure tab.
- **New in 4.3.45: ChromIQ drives the table itself**, without i1Profiler.
  Press **START MEASUREMENT** in the Measure tab. Before the first drive, a
  window explains what ChromIQ will do and asks for your consent. You push the
  arm by hand until the cross hairs of its sight sit on each of the three
  points, top left, then bottom left, then bottom right: the corner of each
  bracket, where its two lines meet, or on a chart without aiming marks the
  corner patches (their centres, or their outer corners, as the Measure tab's
  **Aim at** says). Confirm each one with **Aimed** on screen or with the
  button on the i1Pro 2. Before the arm moves after any question, ChromIQ asks
  you to take your hands away from the table and waits until you confirm it.
  Then it reads the chart patch by patch (the default, and the careful way),
  or each row as a strip, which is much faster and a first try; a row that
  cannot be read as a strip is, by default, read again patch by patch by
  itself. Profile, refinement, calibration and verification runs can all be
  measured this way.
  After a Stop, a problem report or a fault, ChromIQ asks you before every
  further step for the rest of that sitting. **Stop** and **Report a
  problem** are on screen the whole time. To stop the arm at once, switch the
  table off at its power switch.

**Charts for the table.** Guided offers the standard layout (528 patches of
10 × 8 mm on A4) and **Compact** (638 patches of 8 × 8 mm); Manual takes any
patch from 5.5 mm. A sheet larger than the table, for example A3, A2, Tabloid or
13 × 19 inches, is printed whole and cut into pieces: Print Chart shows the whole
sheet with its grey cut lines, every piece carries its own number (2/4), and the
table measures one piece after the other. Please cut the sheet before you press
START, not more than 1 mm off the lines, and lay only one piece on the bed.
Rows with enough different colours are checked against the chart: a row read
beside its place is refused, and ChromIQ asks when the colours look like another
sheet or another piece. Short rows, calibration charts and rows of few colours
are not judged.

> [!WARNING]
> **Honest limits.** This is a first beta.
> - Sheets in pieces, the Compact layout and patches under 10 mm have run only
>   against a simulated table.
> - On one real i1iO 2 with an i1Pro 2, on a Mac, ChromIQ's separate tester
>   program has run the movements, the start-up of a table that had just been
>   switched on, the white calibration and one reading of the table's white
>   tile. **The drive inside the app has read one complete page on a real
>   table, patch by patch, with 4.3.49 (528 patches). Reading in rows, the
>   dual scan on the table, a second page and the end of the arm's travel have
>   still run only against a simulated table.**
> - 4.3.45 stopped at the white calibration on a real table, because of a
>   fault of ours, which 4.3.46 fixes. The first real run of 4.3.46 then got
>   past the calibration and stopped when the table let the arm go for the
>   aiming, because a rule of ours was too strict for a real arm that settles
>   a little; 4.3.47 corrects that. With 4.3.49 a real table then read a whole
>   page patch by patch. "Bring the arm home" after a stopped measurement has
>   also worked once on a real table.
> - Windows and Linux are untested. If it does not work there, ChromIQ stops
>   with a message, and you can still measure in i1Profiler and use IMPORT.
>   Since 4.3.46, ChromIQ on Windows offers to install the driver the table
>   needs (Preferences → General → Instrument drivers…), and the ARM64
>   version can drive the table on Windows for ARM computers; neither has
>   been tried with a real table yet.
> - ChromIQ sends the table only commands recorded from i1Profiler, never
>   anything that writes into the memory of the table or of the instrument.
>   X-Rite neither made nor approved this, and using it is at your own risk.
> - Only the i1iO 2 with an i1Pro 2 is supported. Other i1iO tables (the first
>   i1iO and the i1iO 3) and other instruments on the arm are not supported
>   yet.
> - New in 4.3.48: with the i1Pro 2 dual scan (beta, see below) on as well,
>   the table reads M1 and M2 besides M0, patch by patch or in rows. Like the
>   rest of the drive, this has not yet run on a real table.
> - New in 4.3.49: the table goes as far forward as the points you aimed at.
>   The cross hairs sit about 3 cm in front of the measuring opening, so on a
>   sheet laid far towards you the arm may meet the end of its travel: ChromIQ
>   asks first, then feels its way there in steps of 5 mm, stops at the first
>   step that does not arrive, and offers to bring the arm home along the way
>   it came. Nobody has yet seen what a real table does at that moment; if the
>   motor keeps working, switch the table off. Lay the sheet a few centimetres
>   further away from you than in i1Profiler to avoid it. These changes come
>   from one owner's first real run and have run only on a simulated table.
> - New in 4.3.50, from that first real page: after Save and stop or Discard
>   and stop, ChromIQ brings the arm home as part of the ending, after it asks
>   you to take your hands away. "Not now" moves nothing; please do not move
>   the arm then, because ChromIQ brings it home only from the place where it
>   left it. If the arm is left out, the table stays in its aiming mode
>   (since 4.3.56 the next START puts that right by itself). The
>   check at the third mark is gone, one plain question comes before the arm
>   goes forward, and with the dual scan the table keeps M1 and M2 for every
>   row that has them. Bringing the arm home from the front of the table, and
>   the way back before it, have still run only on a simulated table.
> - New in 4.3.51: when a measurement starts and the arm is not at its
>   resting place, where the table reports the arm decides what ChromIQ
>   offers. From places where a homing of the table was recorded (the line
>   straight in front of the resting place, and about 12 to 25 cm in front of
>   it), it offers that homing; over the rest of the measuring area and the
>   front of the table, it offers to try one and says that it is a try.
>   Elsewhere it moves nothing. None of this has run on
>   a real table yet, so please keep the power switch in reach.
> - New in 4.3.52: when a measurement starts and the arm is not at its
>   resting place, ChromIQ offers to bring it home from wherever it is, with
>   the table's own homing, after you take your hands away. Two new choices
>   under the option, "Guided, step by step measurement" and "Keep the
>   table's detailed log", are both on at first. With the guidance off, a
>   short countdown with a large Stop button comes before the first movement
>   instead of a question. Neither the homing from far out nor a measurement
>   without the guidance has run on a real table yet.
> - New in 4.3.53: rows are read as rows wherever the chart lies, faster, at
>   speeds i1Profiler uses (88 mm/s for 10 mm patches: each patch keeps a clean
>   border that grows with the speed), and ChromIQ remembers each table, so
>   after the first careful time it asks fewer questions and moves without
>   extra steps. A reading that fails with the arm on its patch is read once
>   more by itself, and a free arm is brought home from wherever it is. None
>   of this has run on a real table yet.
> - New in 4.3.54: every row read in one move is checked against its own
>   readings, and a row whose readings do not show each patch read on that
>   patch is not used and is offered again. A new "Row speed" factor in
>   Preferences > Beta can make rows faster, with a risk its (i) explains.
>   None of this has run on a real table yet.
> - New in 4.3.56: a measurement that replaced an earlier one now also ends
>   with the arm brought home, and a table left in its aiming mode (after a
>   stop, a closed window, an error or a lost connection) is put right at the
>   next START: ChromIQ asks you to take your hands away, brings the arm home
>   the way X-Rite's software does and ends that mode. You should not need
>   i1Profiler to free the table. This has run only on a simulated table.
> - New in 4.3.57: the dual scan with rows as strips, which stopped with an
>   error on a real table, now starts and uses the white tile the calibration
>   was made on. This is the first time that dual scan reaches a real table,
>   so it is still a beta. An arm that creeps by itself while it is held is
>   no longer refused for a small move, a large move is asked about again, a
>   START no longer changes the Measure settings, and the button of the
>   instrument is offered only once ChromIQ is listening for it.
> - New in 4.3.124: on the i1iO table (Beta) an unusual answer from the table no longer stops a row, and a patch read again counts as confirmed only after new aims.
> - New in 4.3.123: cut-off texts in the Measurement Report and in small windows are fixed, and messages that were always in English are translated.
> - New in 4.3.122: the i1iO table (Beta) also works with an i1Pro of the first generation (Rev A to D) in its arm, not yet tried on a real table, and many small faults in windows are fixed.
> - New in 4.3.121: the i1iO table (Beta) notices when a sheet with hexagonal patches slips during the reading, and the Profile Quality Assessment window no longer keeps the processor busy.
> - New in 4.3.120: every window opens centred on the ChromIQ window, and the i1iO table (Beta) reads your whole list of strips to refine even on an unfinished chart and says beforehand which readings would not be kept.
> - New in 4.3.119: the i1iO table (Beta) has a smaller window for aiming, offers "Sheet not moved" on hexagonal charts too (checked by eight patches first, two rows on square charts), honours Stop before every movement, and reads a verification chart patch by patch with the dual scan again.
> - New in 4.3.118: Windows installs the same USB driver as ArgyllCMS on 64-bit and 32-bit systems (fewer strip timeouts); the i1iO table (Beta) can reuse its aiming points for a sheet that has not moved, checked by one row first; the i1Pro 2 hand dual scan (Beta) restarts the instrument by itself after a missing UV pass and judges a shifted pass by its effect on M1 and M2.
> - New in 4.3.117: the i1Pro 2 dual scan (Beta) now accepts an instrument whose UV factory table ends one band early, so M1 and M2 work on such instruments; a calibration that fails at the start has its own clear window, and a later good measurement no longer ends with "Measurement failed".
> - New in 4.3.116: with the Beta "Also write an i1Profiler chart" on, an A4 chart for the X-Rite i1iO table is laid out on i1Profiler's own i1iO 2 grid with a matching i1Profiler chart, so one print can be measured in both programs; a USB timeout while reading a strip is no longer reported as a lost connection or a swipe-speed problem.
> - New in 4.3.115: the i1Pro 2 dual scan asks for a new calibration only when one can help, and an instrument whose factory data for M1 and M2 cannot be used keeps measuring M0; the window for a fully measured chart no longer speaks of a profile when none was built from that measurement.
> - New in 4.3.114: on Windows, the no-instrument windows explain that the i1Pro family, the ColorMunki Photo / Design and the i1Studio need ArgyllCMS's own USB driver, and Read single patches explains an instrument that is not found at all.
> - New in 4.3.113: Read single patches measures the colour of the light through a homemade diffuser on an i1Pro or i1Pro 2 sold without the ambient head.
> - New in 4.3.112: the scanner / camera window lays out every usage scenario evenly, and with the camera Beta on the scanner and the camera each get their own everyday entry.
> - New in 4.3.111: the ColorMunki / i1Studio dial picture is redrawn closer to the instrument (all four symbols, the ambient sun inside the body), and Read single patches says what it measures in Ambient (light).
> - New in 4.3.110: Read single patches with Mode "Ambient (light)" shows the light you measure in a list of its own: brightness in lux, colour temperature and Ra, with a note comparing it with the ISO 3664 light for judging prints.
> - New in 4.3.109: Tools > Build profile with scanner or camera asks where the target comes from first, explains its greyed entries in their tooltips, and puts the camera rows into one group, "For camera photos".
> - New in 4.3.108: the three camera Betas are one switch, "Camera profiles (beta)", and charts with the frame for camera photos measure their blacks correctly in a printer profile measured with a camera and in cLUT scanner and camera profiles.
> - New in 4.3.107: a printer profile measured with a camera (Beta, see docs/guides/printer-profile-with-camera.md), the Usage scenario of the scanner and camera window as one dropdown, scanner and camera profiles that build in seconds (the optional reverse table is now an Expert Option), a busy counter in minutes, and a fix for a crash when that window closed.
> - New in 4.3.106: step-by-step guides with pictures and an FAQ (docs/guides, docs/FAQ.md), a new project starts on your saved defaults, Capture One help checked in Capture One itself with a ready-made style and export recipe, in the "Frame for camera photos" Beta the frame and centre cross only with the layout engine and kept by the patch set editor, a colour fringe hint, and shorter camera help.
> - New in 4.3.105: in the "Frame for camera photos" Beta of Tools > Build profile with scanner or camera, light fall-off correction (from the frame and centre cross, a white sheet photo, or the lens database) and lens distortion correction (from the chart or the lens database, with a straightened preview), a lens database you can update in Preferences > Beta (Lensfun), Install DCP (Lightroom / Camera Raw) beside Install ICC profile, help for each raw program, and Check alignment corner advice that never names a wrong corner. Also a workaround for a rare colprof stop on Apple Silicon.
> - New in 4.3.104: fixes from the #223 camera and scanner window guide: the raw photo preview is white balanced and brightened, the grid shows on any picture, Auto align fits photos taken at a slight angle, Check alignment keeps one result window and, when the grid is only a little off, says which corners to drag and which way, the light check counts every frame patch and accepts linear photos, raw photo results are saved beside the photo and named "camera", and the camera photo advice is corrected (chart centred, about half the picture). Also #221 scanner window layout fixes and French texts.
> - New in 4.3.103: fixes seen in the #223 guide: in Tools > Build profile with scanner or camera the build button no longer runs into Close in French, Polish, Russian and Ukrainian, and the light check reads as whole sentences in every language. Test runs no longer make macOS report a crash.
> - New in 4.3.102: two Betas for camera targets, both off by default: a frame of measured white, black and grey patches (and a centre cross) for camera photos, with a light check in Tools > Build profile with scanner or camera, and DCP camera profiles made from the raw photo itself. Also fixes from the #221 scanner window audit, and a new run opens on your saved defaults.
> - New in 4.3.101: in Tools > Build profile with scanner or camera, a printer measurement of a run's own chart now goes to that run, so its profile can be built in the Build Profile tab (asked first if the run already has one), and Verify a profile shows its whole verdict.
> - New in 4.3.100: the help of Tools > Verify a profile now says to print the check chart like a profiling chart, with no profile applied, and its field names and tips are translated.
> - New in 4.3.99: refinement with a pre-conditioning profile starts from the run you checked,
>   stops cleanly when the new run cannot be prepared, and the ChromIQ-style refinement
>   process keeps its choice with the run.
> - New in 4.3.98: with the CR30, a guided refinement now highlights each patch
>   to read again in turn, and the CR30's button takes its reading.
> - New in 4.3.97: the i1iO table starts again when another program, such as
>   4D, is only listed as connected to it, the table's in-use window names
>   that program, and patch sets that are not RGB are refused with the reason.
> - New in 4.3.96: new Guided CR30 charts no longer print the tail of the Q
>   over the first row of patches; on some pages this costs one row of patches.
> - New in 4.3.95: the i1iO table no longer stops when its white runs out
>   during a sitting, End this step keeps the good rows of a honeycomb chart,
>   new i1iO honeycomb charts print their column numbers apart, and new CR30
>   and SpectroScan charts keep the strip letters off the first row.
> - New in 4.3.94: charts whose patch names contain a space can now be
>   measured, the Measure tab draws i1iO honeycomb patches as printed, Create Chart
>   has a "Target information" group for printer, inks, paper and media,
>   Saturated edges go up to 10, and measuring large charts no longer lags.
> - New in 4.3.93: on Windows the Instrument drivers window can give the i1iSis
>   its USB driver (Beta), i1iO charts are much faster to edit and follow Knut's
>   test with three of his charts as built-in presets, and the preview's paper
>   edge is now off by default.
> - New in 4.3.92: ChromIQ can drive the i1iSis itself from START MEASUREMENT
>   (Beta, first try, off by default, not yet run on a real device), i1iSis charts
>   follow i1Profiler's page and column names, and the preview can show the paper edge
>   (Preferences, General; off by default since 4.3.93).
> - New in 4.3.91: on the i1iO table (Beta) the clip border can run along the bottom
>   and down to 10 mm with aligned text, honeycombs follow the chart area settings,
>   margins go down to 4 mm, and the Tab key follows the screen everywhere.
> - New in 4.3.90: "Use instrument margins" works the same for every
>   instrument (the boxes are what is built, saved charts keep their
>   margins), and fixes for the i1iSis and Barbieri chart Betas.
> - New in 4.3.89: the i1iO table chart layout corrected from Knut's check:
>   strip letters keep the line distance, margins are the numbers in their
>   boxes, greyed choices look greyed, the clip border runs full width, and
>   older i1iO charts can take the current layout with one button.
> - New in 4.3.88: the help cards were checked against the current app and
>   now include each instrument's own steps (i1Pro 2 dual scan, i1iO table,
>   i1iSis, Barbieri, FD-9) in the existing cards; i1iO table logs say how rows
>   are read, and strip readings carry the calibration-standard line.
> - New in 4.3.87: fixes for i1iO table (Beta) charts, found by testing 4.3.86
>   on screen. Margins stay as you typed them, a small Top or Bottom margin is
>   laid out as typed with a warning, the patch numbers keep clear of the clip
>   border's text, the chart offset moves the chart by the amount typed, and the
>   Notes box says "landscape" on landscape charts.
> - New in 4.3.86: charts for the i1iO table (Beta) are now ordinary landscape
>   charts on ChromIQ's standard layout (Knut). A new "Strip label position"
>   option puts the strip letters on the left, and margins, text distances,
>   offsets, the clip border, the pointer and the warnings now work as the
>   preview shows the chart. "Clip" is now called "Sides". A default chart looks
>   as before, and charts made before build exactly as they were.
> - New in 4.3.85: ChromIQ is now licensed under the AGPLv3, the licence of
>   ArgyllCMS. A new NOTICE file names every part of ChromIQ that is derived
>   from ArgyllCMS, with Graeme Gill's copyright, and the claims that the
>   profile engine was clean-room or not based on ArgyllCMS are removed. This
>   is in response to issue 218.
> - New in 4.3.84: the i1iO table (Beta) is no longer stopped when it describes
>   itself differently from the recorded table (that answer is only logged, with
>   the firmware, in plain words), and the "Calibration Complete" window gives the right steps for
>   the i1Pro 2 dual scan (ruler, the two passes per strip, what to do when
>   pass 1 did not read, the keys between the passes, two reads per patch),
>   the SpectroScan steps no longer contradict each other, and the ColorMunki
>   beep note says it first takes a short reading in the dark.
> - New in 4.3.83: "Change Order" now opens from a line at the end of the open
>   "Profile run" list instead of a button on the bar, the Run Description help
>   suggests one way to name runs, the red short-patch warning for the i1Pro
>   family appears only below 7.0 mm (X-Rite's own minimum), and three option
>   lists on the Measure tab now always follow their checkbox.
> - New in 4.3.82: a "Change Order" button between Duplicate and Delete lets
>   you move runs up and down in the "Profile run" list; run numbers and
>   folders stay as they are, and every run list follows the same order. The
>   i1iO table (Beta) now accepts every firmware of the i1iO 2, writes the
>   firmware version into the log at START, and its step question says why it
>   is asked.
> - New in 4.3.81: square charts for the i1iO table (Beta) get corner
>   brackets of the same shape as the hexagonal charts, with both lines
>   pointing back towards the patches; you still aim at the corner where the
>   two lines meet. Charts printed with 4.3.80 can still be used, and the
>   patches are unchanged.
> - New in 4.3.80: square charts for the i1iO table (Beta) get thin corner
>   brackets to aim at, or no aiming marks if you choose; the patches stay
>   where they were. Charts printed with aiming crosses must be made again for
>   the table. The "Guided, step by step measurement" option is gone: a
>   measurement runs without step questions, and after a Stop or a problem
>   the rest of that sitting asks again.
> - New in 4.3.79: on the i1iO table (Beta), "Guided, step by step
>   measurement" is now off by default, and the first measurement on a table
>   that ChromIQ has no record of a completed measurement for is still guided.
>   If you switched it on, it stays on.
> - New in 4.3.78: on Create Chart, the project name, Run Description and Run
>   Chart Notes fields show their text from the beginning, with the full text
>   in the tooltip, and the Profile run list shows each run's description under
>   its name. Delete run is no longer possible while ChromIQ is building a
>   chart or profile or running a tool.
> - New in 4.3.77: on the i1iO table (Beta), a row that cannot be read as a
>   strip is read patch by patch automatically, now on by default, and ChromIQ
>   no longer asks whether to read the rest of a page patch by patch while it is
>   on (Preferences > Beta).
> - New in 4.3.76: a verification run starts in the measurement mode the
>   profile's readings were taken in (M0, M1 or M2; for the i1Pro 2, dual
>   scan), with a warning when you choose another mode; every profile now
>   records its measurement mode.
> - New in 4.3.75: on hexagonal i1iO charts (Beta) the row letters go down in
>   one straight line, and the Measure tab's frame around the row being read
>   follows the hexagons' outline.
> - New in 4.3.74: on the i1iO table (Beta), a new option, off by default, reads
>   a row patch by patch by itself when its strip readings could not be used;
>   charts for the table can have hexagonal patches (about 10 to 14 % more on a
>   sheet), read patch by patch only.
> - New in 4.3.73: on the i1iO table (Beta), a row that would be read on the
>   instrument's factory wavelength scale is refused before anything moves; the
>   Print tab's buttons no longer touch in German and other long languages.
> - New in 4.3.72: stopping an i1Pro 2 dual scan (Beta) while ChromIQ waits
>   for the button press no longer leaves the instrument stuck; on the i1iO
>   table (Beta), START and the end of Only these strips name the same strips.
> - New in 4.3.71: on the i1iO table (Beta), "Aim at (charts without crosses)"
>   lets you aim at the outer corners of the corner patches instead of their
>   centres; every patch is read where it was read before.
> - New in 4.3.70: on the i1iO table (Beta), "Only these strips" reads only the
>   strips you name (for example A-G, K, Z) and builds on the run's measurement;
>   an i1iSis chart (Beta) larger than the model can feed is printed as pieces on
>   one sheet, cut along grey lines and fed one by one.
> - New in 4.3.69: the i1iO table (Beta) checks after every row whether the
>   sheet lies a few millimetres off across the rows, and has you aim again; a
>   dual scan row whose two passes do not fit keeps nothing.
> - New in 4.3.68: in the i1iO table's pop-ups (Beta), Return and Enter press
>   the green answer as in every other window, and a held key counts once.
>   i1iSis measurements of several pages are imported, each page checked; pages
>   swapped, missing or measured twice are refused.
> - New in 4.3.67: the i1iO table (Beta) offers to send the arm to its resting
>   place at every ending, keeps the computer awake during a session, and
>   with the dual scan patch by patch writes M1 and M2. Good strip and dual
>   scan rows that were refused before are read. i1iSis imports are checked
>   whether the chart was randomised or not. After a chart made in Guided,
>   Manual shows the layout that chart was really made with.
> - New in 4.3.66: a new chart layout (Beta, simulated table only). A3, A2,
>   Tabloid and 13 x 19 inches, and in Manual other large sizes, are printed
>   whole and cut into pieces that the table measures one after the other.
>   "Compact" holds 638 patches on A4, and Manual takes patches from 5.5 mm.
>   Rows with enough different colours are checked against the chart, so a
>   wrong sheet or a row read beside its place is noticed. Chart notes and
>   {logo} are printed on i1iO charts.
> - New in 4.3.65: in Tools > Read single patches every reading can keep M0,
>   M1 and M2, and "Show the readings in" switches the list between them
>   without measuring again (Beta options, off by default: the i1Pro 3 with
>   "keep M0, M1 and M2 from every scan", the i1Pro 2 with the dual scan as
>   well). Tested with simulated instruments only. Also: long names in the
>   Barbieri Beta's ready-made sizes are fully readable, and the Russian and
>   Ukrainian "Build Profile" button says what the tab says.
> - New in 4.3.64: with the i1Pro 2 dual scan (Beta) on, every row was refused
>   with "calibration not kept", because the reading program for a row could
>   not find the UV calibration it had just made. ChromIQ now finds it, still
>   only for the same white, mode and integration. A refused calibration now
>   names its reason in the app log, and the misleading "calibration is about
>   to run out" sentence is replaced. Tested on a simulated instrument and
>   table, not yet on a real table.
> - The option is off by default, and with it off nothing changes.

> **New in 4.3.61: charts for the Barbieri Spectro 100xy (Beta, off by default).**
> Switch it on in Preferences > Beta and "Barbieri Spectro 100xy" appears as an
> instrument in Guided and Manual. ChromIQ lays out the chart and shows the
> numbers to type into Barbieri's Spectro32 or Gateway; measuring is done in
> Barbieri's own software, and bringing the measurement back into ChromIQ comes
> in a later version. Nothing has been tested on a real Spectro 100xy yet.

> **New in 4.3.63: bring Spectro32's measurement back into ChromIQ (Beta).**
> With the Barbieri Beta on, the Measure tab can IMPORT the measurement files
> that Spectro32 writes, for a Barbieri chart run (profile and verification
> runs). ChromIQ matches the readings to the patches by reading order, keeps
> the spectra and works out the colour the way ArgyllCMS does, then checks it
> against Spectro32's own values. It also checks how the sheet lay: mirrored,
> upside down, turned or aimed one patch off is refused with the reason. When
> it cannot be told, ChromIQ asks you (Cancel is the default). Tested with
> synthetic files and the geometry of one real reflective run; not yet with a
> real transmission file or a multi-page run.

Why it may be worth it all the same: X-Rite has ended support for these
tables. i1Profiler 3.8.7 removed the i1Pro 2 and the i1iO 2, and 3.8.6 is the
last version that works with them. Whether it worked for you or not, your
report is very welcome on
[GitHub issue 129](https://github.com/itsab1989/ChromIQ/issues/129); every
table measurement writes a diagnostics file you can attach. The table drive is
built on USB recordings of i1Profiler and test runs that
[crismi2](https://github.com/crismi2) made on his own table: thank you!

### M0, M1 and M2 from an X-Rite i1Pro 2: the dual scan (beta)
An i1Pro 2 has a small UV light beside its lamp. With **Preferences → Beta →
X-Rite i1Pro 3 and i1Pro 2: keep M0, M1 and M2 from every scan (beta)** and,
under it, **X-Rite i1Pro 2: also M1 and M2, by a dual scan (beta, first try)**
switched on, ChromIQ reads every strip twice, first with the lamp and then once
more with the UV light, and works out M1 and M2 besides M0 from the two
readings and the data X-Rite stored in the instrument. No licence for X-Rite's
software is needed. By hand, both passes are read on the ruler; on the X-Rite
i1iO 2 table (beta) the dual scan works patch by patch and in rows. The
filter row of the Measure tab chooses which condition your profile is made
from, and Build Profile starts at it.
Step by step, with pictures, what to look for and what to send us after a
first try: [The dual scan, step by step](docs/i1pro2_dual_scan.md).

> [!WARNING]
> **Honest limits.** New in 4.3.48 and a first try. **A tester has made two
> real dual scans by hand with an i1Pro 2: the pass with the lamp is sound,
> and M1 and M2 have not yet been checked against a reference. Nothing of it
> has run on a real table yet.** It was built from USB recordings of
> X-Rite's i1Profiler and checked against them. On those recordings, ChromIQ's
> M1 and M2 agree with i1Profiler's to a few hundredths of a ΔE00 on average
> when the instrument's own factor is known; with the standard factor ChromIQ
> uses for every i1Pro 2, M2 was off by about 0.2 ΔE00 on average on strongly
> brightened paper. By hand the dual scan needs the ruler, a failed pass means
> both passes of the strip are read again, and a strip read with M0 only keeps
> M0 only until it is read again with both passes; since 4.3.49, when measuring by hand,
> every other strip keeps its M1 and M2, and Continue Measurement completes such strips;
> since 4.3.50 the i1iO 2 table, too, keeps M1 and M2 for every row that has them.
> "High resolution spectral mode (-H)" is refused with the dual scan. New in
> 4.3.52: with the instrument lights option (beta) on as well, the i1Pro 2's
> left light pulses blue when the second pass of a strip is due, as in
> i1Profiler, and you can set how long ChromIQ waits after a light change
> before a reading. The blue light, ChromIQ's 0.37 s wait after it and any
> wait shorter than 2.1 s have not been tried on a real instrument yet. New in
> 4.3.53: the blue light blinks on the side the second pass moves towards, and
> four waits (after a light change, after the blue light, when the blue light
> comes, and ArgyllCMS's lamp wait) can be set in Preferences > Beta. The defaults are
> unchanged; any shorter wait and the right blue light have not been tried on a
> real instrument yet. New in 4.3.54: a dual scan starts also in a run that
> already holds a measurement read with one pass per strip, and a list beside
> the option chooses when the dual scan runs ("always" or "only for M1 or
> M2"). This fix has not run on a real instrument yet. New in 4.3.55: the
> second pass is lined up with the first before its readings are counted, so
> it is refused as too fast far less often, and after each strip ChromIQ shows
> the pace of both passes. The i1Pro 2 now waits 1.10 s after its lamp goes
> out (the i1Pro keeps 1.5 s), with its own field in Preferences > Beta. The
> dual scan changes were tested by replaying recorded passes, not yet on a
> real instrument. New in 4.3.58: the dual scan now makes the instrument's
> wavelength calibration at the start, as a normal session always has. From
> 4.3.48 to 4.3.57 it left that calibration out, so its readings (M0, M1 and
> M2) were shifted by about 1 nm, typically 0.3 to 0.5 ΔE00. If you built
> profiles from such readings, measuring again with 4.3.58 is worth it. After
> a first pass that did not read, ChromIQ no longer asks for a second pass:
> you press the button once and read pass 1 again. With the option off,
> nothing changes. New in 4.3.59: the app log and the table's session log
> say which wavelength offset the instrument uses and where it came from (a
> fresh calibration, the saved calibration or the factory values). This is
> reporting only; nothing sent to the instrument changes.

### Tools menu — standalone utilities
The masthead **Tools** button opens a menu of conversions and checks you can run
on their own, outside the five-step flow:
- **Measurements**: **Read single patches** (spot readings off any material;
  New in 4.3.60: ChromIQ checks every reflective reading and, if one is
  lighter than a print can be or the instrument's sensor is saturated, warns
  you once per calibration and offers **Calibrate again** or **Carry on measuring**. Your
  readings are never changed or dropped. A new **Calibrate** button calibrates
  again without ending the session. New in 4.3.62: with an X-Rite i1Pro 3
  in Reflective mode, a **Measurement condition** row (M0, M1 or M2) lets
  you choose the condition for the session before you press Start. Each
  reading records its condition, and saving a list with mixed conditions
  writes one .ti3 per condition. Tested with a simulated instrument, not yet
  on a real i1Pro 3),
  **Average measurements** (combine repeat reads of the same chart for lower
  noise), **Merge measurements** (fold extra measurements into an existing set),
  **Inspect a measurement**, and **Measurement report (accuracy & trends)**.
- **Charts & patch sets**: **Edit / create chart patch set**, the full layout
  editor and colour-set generator described above (reorder strips, recolour
  patches and spacers, combine charts, generate custom colour sets), and
  **Show patch distribution (3D)**.
- **Scanner & camera**: **Create scanner or camera target (.cht + .cie)** and
  **Build profile with scanner or camera (from a scan or photo)**.
- **i1Profiler interchange**: **Convert TI1 → i1Profiler**, **Convert
  i1Profiler → TI3** and **Convert i1Profiler → TI1**, to move charts and
  measurements between ChromIQ/ArgyllCMS and X-Rite i1Profiler.
- **Profiles**: **Inspect a profile**, **Verify a profile (independent check)**,
  **Verify against reference**, **Create device-link profile**, **Apply a
  device-link to an image**, and **Soft-proof / check an image**.
- **Instruments**: **CR30 Bluetooth report (for when it will not connect)**.
  The Windows driver installer is under **Preferences ▸ Instrument drivers…**.
- **Language**: **Translate / edit language**.

### Your work, kept in order
- **Every run keeps its own chart, measurement, settings and description.**
  Going back to an older run shows the settings that run was actually made
  with — not the last ones you happened to type.
- **Nothing is deleted, only archived.** A measurement you replace, a chart you
  regenerate and a calibration you redo all move to an `old/` folder with the
  date, and the window says so before you commit.
- **Calibration is a run type** of its own: its chart, measurement and `.cal`
  file live in the project's `cal/` folder, shared by every run, and each
  profile records which calibration it was built with.
- **Verification runs, kept as history.** Measure a chart printed *through* a
  finished profile and the result is filed by date with its own report. Earlier
  checks are never overwritten, so you can watch how a profile changes over
  months.

### Measurement Report
Any measurement becomes a **Measurement Report**, from the Measure tab or from
**Tools ▸ Measurement report (accuracy & trends)**. Choose what kind of document
you need and which set of limits it is judged against. ChromIQ measures every
metric your chart can answer and marks each one PASS or FAIL against its
limit (INFO where a set gives it no limit), and marks N-A, with the reason,
the ones this chart cannot answer.

- **Six report types**: Colour summary (one page), Full colour check, Grey and
  tone check, Printing record (not graded), Validation print check
  (ISO 12647-8) and Contract proof check (ISO 12647-7). The run type decides
  what is offered: the sheet a profile was built from gets a printing record;
  a verification gets the judged types, the two ISO types among them; a
  calibration gets the judged types without the two ISO types, and can still
  be judged against an ISO limit set.
- **Limit sets**, in the **Report limits** window:
  - ChromIQ's own: **ChromIQ default** (2.0 on the averages, 3.0 on the
    maxima), **ChromIQ tight** (half of those accuracy limits) and **Quick
    check** (twice them), each with grey-balance and evenness limits of its
    own;
  - **ISO 12647-7:2016 values** (contract proofs) and **ISO 12647-8:2021
    values** (validation prints), the standards' published tolerance values,
    read-only;
  - **Custom ISO 12647-7** and **Custom ISO 12647-8**, alternatives to each
    standard that start from limits researched from industry practice and
    ChromIQ's own numbers, not the standard's, and are yours to change.

  One report uses one limit set for every measurement in it.
- **Grey balance, tone ramps and evenness**: the grey ramp is judged for
  colour cast (the mid-tone ramps with it under every limit set except the
  read-only ISO 12647-7 one), and the sheet is split into nine areas and compared, so a band or
  an uneven dry-down shows up as a number. The measurement's own noise is
  taken out first, so the number is the unevenness itself, and the ISO sets
  judge it with the standards' figures converted to ChromIQ's method.
- **A saved report stays as it was saved.** Reopening it shows exactly the
  figures, verdicts and limits it was made with; a new or updated report is
  worked out by the version you are running.
- **Trend graphs**: every judged metric over time, across your dated
  verifications, each with its own limit line.
- **Save report as PDF**: the whole report, or the one-page summary to hand
  over with a job.

> [!IMPORTANT]
> **ChromIQ measures against published values; it does not certify.** The
> ISO 12647 values are applied to the chart you printed, not to that
> standard's own control strip and chart, so a report can never say that a
> print conforms to a standard. What ChromIQ does is measure as many of the
> standard's values as your chart allows, say which it checked and which it
> did not, and let you follow them over time. Requirements ChromIQ cannot
> measure at all stay in the limits table, marked ✕, so you can see what the
> standard asks.

### A calm, modern app
- **Light, Dark and Neutral** appearance, or **System (Auto)**, which follows
  your OS theme live. Neutral is a designed greyscale for anyone who would
  rather the app did not use colour to say things.
- **Sounds during measurement** — a strip accepted, a patch misread, a session
  finished. Choose a pack or your own files under **Preferences → Sounds**, so
  you can keep your eyes on the chart instead of the screen.
- **Fourteen languages, complete**: English plus German, Spanish, French,
  Italian, Dutch, Portuguese, Swedish, Norwegian, Polish, Russian, Ukrainian,
  Japanese and Chinese. Every button, message, tooltip and help text, not just
  the menus.
- **Per-tab onboarding tooltips**, **live command preview**, and a **zoomable
  multi-channel TIFF preview** (RGB, CMYK, extended-gamut).
- **Session restore**, **rotating log file**, and a built-in **update checker**.
- **Self-documenting charts, if you want them**: switch on **Stamp settings
  down the right edge** in Create Chart, and the commands that made the chart
  (`targen`, and `printtarg` or ChromIQ's layout engine) and the ChromIQ
  version are printed down the right edge of the sheet. It is off by default.

---

## Guides and FAQ

Step-by-step guides with pictures of the real app are in
[docs/guides](docs/guides/README.md):

- [Camera profiles](docs/guides/camera-profiles.md): the frame and centre
  cross, photographing the chart, the light check, light fall-off and lens
  corrections, ICC and DCP profiles.
- [Capture One](docs/guides/capture-one.md): an ICC profile that fits Capture
  One, with a ready-made style and export recipe.
- [Lightroom and Camera Raw](docs/guides/lightroom-camera-raw.md): installing
  the DCP and finding it in the Profile browser.
- [Scanner profiles](docs/guides/scanner-profiles.md): scanner profiles, and a
  printer profile measured with the scanner.
- [The i1iO 2 table and the i1iSis](docs/guides/i1io_and_i1isis_beta.md).

Short answers to common questions: the [FAQ](docs/FAQ.md).

## Troubleshooting

<details>
<summary><strong>Windows: "Windows protected your PC" or Defender removed the EXE</strong></summary>

ChromIQ is packaged with PyInstaller and isn't code-signed yet, so unsigned-app
heuristics sometimes flag it. This is common and not specific to ChromIQ.

- **SmartScreen warning:** click **More info → Run anyway**.
- **EXE disappeared after extracting:** open **Windows Security → Virus & threat
  protection → Protection history**, find ChromIQ, and choose **Restore** /
  **Allow on device**.
- **Keeps recurring:** add the ChromIQ folder under **Virus & threat protection →
  Manage settings → Exclusions → Add an exclusion → Folder**.
</details>

<details>
<summary><strong>Linux: <code>xcb-cursor0</code> error on launch</strong></summary>

Install the missing system library:
```bash
sudo apt install libxcb-cursor0     # Debian / Ubuntu
sudo dnf install xcb-util-cursor    # Fedora / RHEL
sudo pacman -S xcb-util-cursor      # Arch
```
</details>

<details>
<summary><strong>ChromIQ can't find ArgyllCMS</strong></summary>

Open **Preferences** → **Auto-detect**. If that fails, click **Browse**, select
the ArgyllCMS `bin` folder, and click **Test binaries**. See
[Installing ArgyllCMS](#installing-argyllcms) for the expected locations.
</details>

<details>
<summary><strong>Windows/Linux: colour looks wrong in the printed chart</strong></summary>

- **Windows, with the Windows print dialog** (the default): switch the colour
  adjustment (ICM) off **in the printer driver** before printing a profiling
  chart. The Print Chart tab shows the steps for your printer's brand.
- **Windows, with "Use default Windows printer dialog" off**: a PostScript
  printer gets the chart directly, without its driver's colour correction. A
  printer that does not understand PostScript (most home and photo inkjets)
  still gets an RGB chart through the Windows dialog, so switch its colour
  adjustment off there; CMYK and multi-ink charts are refused on such a
  printer, because its driver would change their colours.
- **Linux**: ChromIQ always sends the chart to CUPS as PostScript in raw mode,
  past the driver's colour corrections. If the colours still look wrong,
  check the paper and quality on the Print Chart tab, and please tell us:
  Linux support is beta.
</details>

---

## Configuration & logs

Settings are stored with `QSettings` (on macOS,
`~/Library/Preferences/com.chromiq.ChromIQ.plist`). The **Preferences** dialog (`⌘,`)
exposes:

| Setting | Default | What it does |
|---------|---------|--------------|
| ArgyllCMS bin path | auto-detected | Folder containing the ArgyllCMS executables |
| Output folder | `~/ChromIQ/` | Where chart/profile projects are saved |
| Restore last active tab on launch | Off | Reopen on the last-used tab |
| Restore last session on launch | Off | Reload the last project's files at startup |
| Enable calibration options | Off | Unlock the `printcal → applycal` workflow |
| Use default macOS printer dialog | On | Use the native print sheet instead of the PostScript pipeline (macOS) |
| Use default Windows printer dialog | On | Use the Windows print dialog instead of sending a PostScript printer the chart directly (Windows) |
| Confirm print settings before printing | On | Show a preflight summary before each job |
| Use app theme colors for 3D gamut viewer | On | Tint the gamut mesh with ChromIQ's palette |

Each project lives in its own folder under `~/ChromIQ/<project-name>/`, holding
every generated file for that run (chart, measurements, profile, quality
reports). See [`docs/dev_folder_layout.md`](docs/dev_folder_layout.md) for the
exact layout.

**Logs** (rotating, max 5 MB × 5 backups) record every ArgyllCMS command run —
the fastest way to diagnose a problem:

- **macOS:** `~/Library/Logs/ChromIQ/chromiq.log`
- **Windows:** `%LOCALAPPDATA%\ChromIQ\Logs\chromiq.log`
- **Linux:** `~/.local/state/ChromIQ/logs/chromiq.log`

---

## For developers

> Most users don't need this section — the pre-built downloads above are all you
> need. Continue here only to run or modify the source.

**Looking for a tool?** Every developer script, on-screen driver, simulated device and checker
in the repository is listed by purpose in
[`docs/dev_tools_index.md`](docs/dev_tools_index.md); read
[`scripts/README.md`](scripts/README.md) before you run one (sandbox the settings first).

### Run from source

```bash
git clone https://github.com/itsab1989/ChromIQ.git
cd ChromIQ
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Requires **Python 3.12+**. Key dependencies: PyQt6 / PyQt6-WebEngine (≥ 6.11),
Pillow, PyYAML, NumPy, tifffile, imagecodecs, certifi, and (macOS only) pycups
and pyobjc. See [`requirements.txt`](requirements.txt).

### Run the tests

```bash
source .venv/bin/activate
QT_QPA_PLATFORM=offscreen pytest -n auto    # about 30,700 tests, a few minutes on a multi-core machine
```

### Build a standalone app

```bash
pip install pyinstaller
pyinstaller ChromIQ.spec            # macOS → dist/ChromIQ.app
#           ChromIQWin.spec  (Windows)   ChromIQLinux.spec  (Linux)
```

ArgyllCMS binaries are **not** bundled — install them separately and set the path
in Preferences.

### Refresh the documentation screenshots

The screenshots in `docs/` are generated by a script that drives the real app:

```bash
scripts/make_sample_projects.sh     # build sample data (needs ArgyllCMS)
python scripts/capture_screens.py   # opens the app and captures docs/*.png

# The landing page (docs/index.html) has its own set, framed without the
# frames under the Create Chart preview, and inlined into the page:
CHROMIQ_SHOTS_OUT=/tmp/landing CHROMIQ_SHOTS_CLEAN_PREVIEW=1 \
    python scripts/capture_screens.py
python scripts/splice_landing_shots.py /tmp/landing
```

The chart is built from a fixed seed, so both sets always show the same sheet
and re-running either one reproduces it exactly.

### How the architecture fits together

ChromIQ is a thin GUI over ArgyllCMS; the heavy colour science is all Argyll.

| Directory | Purpose |
|-----------|---------|
| `core/` | Settings, ArgyllCMS detection, the `QProcess` runner, file/project management, logging |
| `data/` | `parameters.yaml` (every CLI flag + tooltip) and the patch-capacity database |
| `ui/` | All Qt widgets — main window, the five tabs, shared TIFF preview, gamut panel, dialogs |
| `workflow/` | Business logic — chart creation, PostScript generation, printing, measuring, profiling |

A few patterns worth knowing:

- **`data/parameters.yaml` drives the UI.** Add a parameter there — with `tool`,
  `flag`, `type`, `default`, `tooltip_title`, `tooltip_body` — and it appears in
  Manual mode automatically, no code changes needed. (`no_space: true` appends
  the value directly to the flag; `expert_only: true` hides it under "Expert".)
- **All file paths go through `Project` / `Run` / `Calibration`** in
  `core/file_manager.py` — never hard-code a filename pattern.
- **`ArgyllRunner` is a singleton** — only one ArgyllCMS process runs at a time.

More developer docs live in [`docs/`](docs/) (folder layout, built-in presets,
the i1Profiler export format, and more), and project-specific guidance is in
[`CLAUDE.md`](CLAUDE.md). How to contribute is in
[`CONTRIBUTING.md`](CONTRIBUTING.md).

### Want to add an instrument?

If you own a measuring instrument ChromIQ does not support yet, we would love
your help, with or without code. Start with
[`docs/adding_an_instrument.md`](docs/adding_an_instrument.md): its section 2
explains how owners who do not program can help (for example with a recording
made by our read-only probe tool), and the rest explains how an instrument is
added, step by step: finding the facts, designing the chart for what the
instrument needs, keeping ChromIQ's options open for it, every run type, and
the Preferences > Beta option that keeps everyone else's ChromIQ unchanged.
Its companion, [`docs/adding_an_instrument_checklist.md`](docs/adding_an_instrument_checklist.md),
lists every step with the test that checks it. If you work with a coding
agent, hand it
[`docs/adding_an_instrument_agent_prompt.md`](docs/adding_an_instrument_agent_prompt.md).
For an instrument ChromIQ will drive itself, such as a measuring table, section
12b of that guide walks through the whole process learned from the i1iO 2
table, with the one-page
[`docs/driven_instrument_checklist.md`](docs/driven_instrument_checklist.md)
and the catalogue of every developer tool,
[`docs/dev_tools_index.md`](docs/dev_tools_index.md).
If you own an X-Rite i1iO 3 table,
[`docs/recording_plan_i1io3.md`](docs/recording_plan_i1io3.md) is a complete
plan for recording what X-Rite's i1Profiler does with it, in one session.
The maintainers cannot test hardware they do not own, so your tests on the
real device are an important part of the pull request.

---

## Reporting issues & feedback

You can reach all of these from inside the app — **Preferences** (`⌘,`) →
**Report a Bug…** in the bottom row.

- **Found a bug?** [Open a bug report](https://github.com/itsab1989/ChromIQ/issues/new?template=bug_report.yml).
  Please attach the log file (see [Configuration & logs](#configuration--logs)) —
  it captures every ArgyllCMS command and is usually the fastest path to a fix.
- **Have an idea?** [Open a feature request](https://github.com/itsab1989/ChromIQ/issues/new?template=feature_request.yml).
- **Question or open-ended chat?** Use [Discussions](https://github.com/itsab1989/ChromIQ/discussions).

---

## License

ChromIQ is free software, licensed under the **GNU Affero General Public
License v3.0** (AGPLv3, see [`LICENSE`](LICENSE)). You're free to use, study,
share, and modify it; if you distribute a modified version, it must stay free
under the same license. ChromIQ moved from the GPLv3 to the AGPLv3 in 4.3.85
([issue #218](https://github.com/itsab1989/ChromIQ/issues/218)).

**ChromIQ is built on [ArgyllCMS](https://www.argyllcms.com/) by Graeme W.
Gill**, which is AGPLv3, and the AGPLv3 is ArgyllCMS's licence. ChromIQ uses
ArgyllCMS in three ways:

- it **runs the ArgyllCMS programs** (`targen`, `printtarg`, `chartread`,
  `colprof` and others) that you install;
- it **ships ArgyllCMS source code**, unchanged or patched, and helper programs
  built from it (`native/argyll`, `native/instlib`, `native/chartread_helper`,
  `native/gammap_helper`);
- it **contains code derived from ArgyllCMS**: the experimental profile engine
  (`workflow/profile_engine`), parts of the chart layout engine and the
  colorimetry tables. That code was written with AI tools trained on, and
  compared against, ArgyllCMS, and it is likely to contain material copied from
  ArgyllCMS. It is not a clean-room implementation. Copyright in that material
  is Graeme W. Gill's, and it is licensed under the AGPLv3.

[`NOTICE`](NOTICE) lists every part of ChromIQ that contains or is derived from
ArgyllCMS. Code contributed by others keeps its own licence (for example the
FD-9 driver in `vendor/fd9-independent`, GPL-3.0-or-later) and is combined with
the rest as section 13 of the GPLv3 and of the AGPLv3 allows.

**Where the source is.** ChromIQ is a desktop application and does not interact
with users over a network. Its complete corresponding source code, for every
release, is this repository: <https://github.com/itsab1989/ChromIQ> (each
release has its own tag).

Everything ChromIQ *ships* that somebody else wrote — colour profiles, fonts, the
plotly bundle, sounds, the test image — is listed with its terms in
[`THIRD-PARTY-NOTICES.md`](THIRD-PARTY-NOTICES.md).

---

## Acknowledgements

ChromIQ stands on the shoulders of [**ArgyllCMS**](https://www.argyllcms.com/) by
Graeme Gill — an outstanding open-source colour management system that does all
the real colour science here. ChromIQ runs its programs, ships parts of its
source, and its profile engine is derived from it (see [`NOTICE`](NOTICE)).

A heartfelt thanks to **LackiUA** for the complete Ukrainian translation,
contributed on [issue #198](https://github.com/itsab1989/ChromIQ/issues/198):
5,425 rows, every placeholder intact, and the keys their export did not cover
left in English rather than guessed at.

A heartfelt thanks to **soul-traveller** for
[Argyll_Printer_Profiler](https://github.com/soul-traveller/Argyll_Printer_Profiler)
— a mature, in several areas more comprehensive printer-profiling tool. If you
prefer working from proven, pre-made test charts rather than randomly generated
targets, his project ships an excellent curated collection for exactly that.
Knut has also tested ChromIQ on his own printers and instruments from the early
betas on, and most of the behaviour written down in `docs/design/` was agreed
with him on [issue #182](https://github.com/itsab1989/ChromIQ/issues/182).
