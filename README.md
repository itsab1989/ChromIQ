<h1 align="center">ChromIQ</h1>

<p align="center">
  <strong>Make a colour profile for your own printer, ink and paper, one step at a time.</strong>
</p>

<p align="center">
  <img alt="Version" src="https://img.shields.io/badge/version-4.3.145-7c5cff">
  <img alt="Downloads" src="https://img.shields.io/endpoint?url=https://itsab1989.github.io/github-traffic-downloads-dashboard/assets/badges/itsab1989_ChromIQ-downloads.json">
  <img alt="Platforms: macOS, Windows, Linux" src="https://img.shields.io/badge/platforms-macOS%20%C2%B7%20Windows%20%C2%B7%20Linux-2a9d8f">
  <img alt="License: AGPLv3" src="https://img.shields.io/badge/license-AGPLv3-blue">
</p>

<p align="center">
  <a href="#download--install"><img src="https://img.shields.io/badge/Install-e0305c?style=for-the-badge" alt="Install" height="34"></a>
  <a href="#your-first-profile"><img src="https://img.shields.io/badge/Your%20first%20profile-6b4de6?style=for-the-badge" alt="Your first profile" height="34"></a>
</p>

<p align="center">
  <strong><a href="docs/guides/printer-profile.md">Step by step guide</a></strong>
  &nbsp;·&nbsp;
  <strong><a href="docs/guides/README.md">All guides</a></strong>
  &nbsp;·&nbsp;
  <strong><a href="https://itsab1989.github.io/ChromIQ/">Website</a></strong>
</p>

<p align="center">
  <a href="https://ko-fi.com/itsab1989"><img src="https://ko-fi.com/img/githubbutton_sm.svg" alt="Support ChromIQ on Ko-fi" height="28"></a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/1-create-chart-dark.png">
    <source media="(prefers-color-scheme: light)" srcset="docs/readme/1-create-chart-light.png">
    <img src="docs/readme/1-create-chart-dark.png" alt="ChromIQ's main window on the first of its five tabs, Create Chart: a few choices on the left, and the finished A4 test chart in the preview on the right" width="900">
  </picture>
</p>

Every printer, ink and paper mixes colours in its own way. An **ICC profile**
describes that mix, so that Photoshop, Lightroom and other colour-managed
programs can send your printer the right values. ChromIQ helps you make such a
profile yourself: it creates a test chart, you print it and measure it with a
small instrument, and ChromIQ builds the profile and shows you how accurate it
is.

ChromIQ is free, open source, and made for people who have never done this
before. It is for you if you have a printer and a **spectrophotometer** (the
instrument that measures the printed colours), or can borrow one.

### Built on ArgyllCMS

ChromIQ exists because of [**ArgyllCMS**](https://www.argyllcms.com/), the open
source colour management system that **Graeme Gill** has written and given to
everyone. It is a wonderful piece of work, and it is the whole reason this
project was started. ArgyllCMS programs choose the colours of your chart and
calculate your profile, and most instruments are read with ArgyllCMS's
`chartread` or our modified version of it. ChromIQ puts windows, pictures and
explanations around them, and what we added ourselves builds on ArgyllCMS too,
to one degree or another. Thank you, Graeme.

---

## Find your way

| I want to ... | Go to |
|---|---|
| see what it looks like | [Screenshots](#screenshots) |
| know whether my instrument works | [What you need](#what-you-need) |
| install ChromIQ | [Download & install](#download--install) |
| make my first profile | [Your first profile](#your-first-profile), or [every step in detail](docs/guides/printer-profile.md) |
| pick a ready-made chart | [Ready-made charts](#ready-made-charts) |
| choose the colours of my chart myself | [Design your own patch set](#design-your-own-patch-set) |
| see what else it can do | [Features](#features) |
| try something new | [Betas](#betas) |
| profile a camera or a scanner | [Guides](#guides-and-faq) |
| solve a problem | [Help](#troubleshooting) |
| run or change the code, or add an instrument | [For developers](#for-developers) |
| help the project | [Support ChromIQ](#support-chromiq) |

---

## Screenshots

The pictures follow your device: dark in dark mode, light in light mode.

<details>
<summary><strong>Show the pictures</strong></summary>

<br>

<table>
  <tr>
    <td width="50%" valign="top">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/readme/2-print-chart-dark.png">
        <img src="docs/readme/2-print-chart-light.png" alt="The Print Chart tab">
      </picture>
      <br><sub><strong>Print Chart</strong></sub>
    </td>
    <td width="50%" valign="top">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/readme/3-measure-dark.png">
        <img src="docs/readme/3-measure-light.png" alt="The Measure tab while a chart is being read">
      </picture>
      <br><sub><strong>Measure</strong>, in the middle of a measurement</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/readme/3-expected-and-measured-dark.png">
        <img src="docs/readme/3-expected-and-measured-light.png" alt="Enlarged part of the preview, with the values of one patch">
      </picture>
      <br><sub><strong>Expected and measured</strong>, a part of the preview enlarged</sub>
    </td>
    <td width="50%" valign="top">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/readme/5-check-result-dark.png">
        <img src="docs/readme/5-check-result-light.png" alt="The window Profile Quality Assessment">
      </picture>
      <br><sub><strong>The result of the check</strong></sub>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/readme/4-check-and-refine-dark.png">
        <img src="docs/readme/4-check-and-refine-light.png" alt="The Check and Refine tab with the 3D view">
      </picture>
      <br><sub><strong>Check &amp; Refine</strong>, with the 3D view</sub>
    </td>
    <td width="50%" valign="top">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/readme/5-presets-dark.png">
        <img src="docs/readme/5-presets-light.png" alt="Create Chart in Manual with a ready-made chart">
      </picture>
      <br><sub><strong>Create Chart</strong> in Manual, with a ready-made chart</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/readme/6-patch-set-editor-dark.png">
        <img src="docs/readme/6-patch-set-editor-light.png" alt="The patch set editor">
      </picture>
      <br><sub><strong>Patch set editor</strong></sub>
    </td>
    <td width="50%" valign="top">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/readme/7-measurement-report-dark.png">
        <img src="docs/readme/7-measurement-report-light.png" alt="The Measurement Report window">
      </picture>
      <br><sub><strong>Measurement Report</strong></sub>
    </td>
  </tr>
</table>

There is also a [neutral grey look](#features), and
[a picture of the i1iO 2 table at work](#measuring-with-an-x-rite-i1io-2-table-beta).

</details>

---

## What you need

1. **A printer**, normally an inkjet, and the paper you want to use.
2. **A measuring instrument.** ChromIQ works with these:

   | Instrument | How it reads |
   |---|---|
   | X-Rite i1Pro, i1Pro 2, i1Pro 3 | by hand, strip by strip |
   | X-Rite i1Pro 3 Plus | by hand, strip by strip |
   | X-Rite ColorMunki, i1Studio, Calibrite ColorChecker Studio | by hand, strip by strip |
   | SpectroScan | a table that reads the sheet by itself |
   | ChnSpec CR30 | by hand, one patch at a time, over USB or Bluetooth |

   Support for the **X-Rite i1iO 2** and **i1iSis**, the **Konica Minolta
   FD-9** and the **Barbieri Spectro 100xy** is in [beta](#betas).
   Yours is not listed? You can [help us add it](#want-to-add-an-instrument),
   even if you do not program.
3. **A computer** with macOS 13 or newer, Windows (Intel/AMD or ARM) or Linux
   (beta).
4. **ArgyllCMS**, also free. It is a separate download, and ChromIQ helps you
   [install it](#installing-argyllcms).

---

## Download & install

| Your system | The easiest way |
|---|---|
| **Mac** | [Homebrew](#install-with-homebrew): one command installs ChromIQ and ArgyllCMS |
| **Windows** | [Download the ZIP](#windows), then [add ArgyllCMS](#installing-argyllcms) |
| **Linux** (beta) | [Download the archive](#linux-beta), then [add ArgyllCMS](#installing-argyllcms) |

All downloads are on the
**[latest release](https://github.com/itsab1989/ChromIQ/releases/latest)** page.

### macOS

#### Install with Homebrew

[Homebrew](https://brew.sh) is a free, widely used installer for Mac software.
If you don't have it yet, copy the one-line command from
[brew.sh](https://brew.sh) into Terminal and follow what it says. Then run:

```bash
brew install --cask itsab1989/chromiq/chromiq
```

That's it. Homebrew installs ArgyllCMS (`argyll-cms`) along with ChromIQ and
picks the right build for your Mac.

ChromIQ is not notarised by Apple, so macOS would normally block it the first
time. The Homebrew package removes that download block (the "quarantine") from
the installed app, so ChromIQ opens straight away.

<details>
<summary><strong>Updating, the beta version, uninstalling</strong></summary>

<br>

| To | Run in Terminal |
|----|-----------------|
| Update ChromIQ | `brew upgrade --cask chromiq` |
| Try the newest beta | `brew uninstall --cask chromiq` and then `brew install --cask itsab1989/chromiq/chromiq@beta` |
| Go back from beta to stable | `brew uninstall --cask chromiq@beta` and then `brew install --cask itsab1989/chromiq/chromiq` |
| Uninstall ChromIQ | `brew uninstall --cask chromiq` |
| Uninstall and also remove its settings, logs and caches | `brew uninstall --zap --cask chromiq` |

- **Your projects are always kept.** Homebrew never touches your projects in
  `~/ChromIQ`, not even with `--zap`.
- **`chromiq@beta` follows the newest release**, beta or stable. Only one of the
  two can be installed at a time. If you have the beta, write `chromiq@beta`
  instead of `chromiq` in the commands above.
- **When ChromIQ tells you about a new version**, update with `brew upgrade`
  rather than downloading it, so that Homebrew stays in charge of the app. A
  release reaches Homebrew shortly after it is published.
- **ArgyllCMS stays installed** when you uninstall ChromIQ. Remove it with
  `brew uninstall argyll-cms` if you no longer need it.
- **"It seems there is already an App at '/Applications/ChromIQ.app'"** means
  that you installed ChromIQ by hand before. Move the old app to the Trash and
  run the install command again, or add `--force` to it. Your projects and
  settings are not inside the app, so nothing is lost.
- The packages live in
  [itsab1989/homebrew-chromiq](https://github.com/itsab1989/homebrew-chromiq).

</details>

#### Install by hand

1. Download **`ChromIQ-macOS-universal_<version>.dmg`**. It works on every Mac,
   Apple Silicon or Intel.
2. Open it and drag **ChromIQ** into your **Applications** folder.
3. Open ChromIQ. macOS will say that it cannot check the app, because ChromIQ
   is not notarised by Apple. Allow it once:
   - **macOS 15 or newer:** close the message, open **System Settings → Privacy
     & Security**, scroll down and choose **Open Anyway**.
   - **macOS 13 and 14:** right-click ChromIQ in Applications, choose **Open**,
     then **Open** again.
4. [Install ArgyllCMS](#installing-argyllcms).

<details>
<summary><strong>Still blocked?</strong></summary>

<br>

Run this once in Terminal. It removes the download block from ChromIQ, and
from nothing else:

```bash
xattr -dr com.apple.quarantine /Applications/ChromIQ.app
```

</details>

### Windows

1. Download the ZIP for your PC:
   - **`ChromIQ-Windows-x64_<version>.zip`** for Intel and AMD, which is most PCs
   - **`ChromIQ-Windows-arm64_<version>.zip`** for ARM, such as Snapdragon laptops
2. Right-click it, choose **Extract All…**, and open the `ChromIQ` folder.
3. Double-click **`ChromIQ.exe`**. If Windows warns you about an unknown app,
   see [Help](#troubleshooting).
4. [Install ArgyllCMS](#installing-argyllcms).
5. Your instrument may need a driver that ArgyllCMS can use. ChromIQ installs
   it from **Preferences → Instrument drivers…**. On Windows 11 on ARM
   ChromIQ installs one signed by Microsoft: [more about it](docs/FAQ.md#windows-on-arm-the-usb-driver-is-not-installed).

### Linux (beta)

1. Download **`ChromIQ-Linux-x86_64_<version>.tar.gz`** (Intel/AMD) or
   **`ChromIQ-Linux-aarch64_<version>.tar.gz`** (ARM).
2. Unpack and start it:
   ```bash
   tar xzf ChromIQ-Linux-x86_64_*.tar.gz
   ./ChromIQ/ChromIQ
   ```
3. [Install ArgyllCMS](#installing-argyllcms).

ChromIQ runs on Linux, but we have not tried the whole way from chart to
profile there with a real printer and instrument. If you do, please
[tell us](https://github.com/itsab1989/ChromIQ/discussions) how it went.

### Installing ArgyllCMS

You install ArgyllCMS once, and ChromIQ finds it by itself. ChromIQ is made for
version **3.5.0**. With Homebrew on a Mac you already have it.

| System | How |
|----|----------------|
| **macOS** | `brew install argyll-cms`, or download it from [argyllcms.com](https://www.argyllcms.com/downloadmac.html), unpack it and move the folder into `/Applications`. |
| **Windows** | Download it from [argyllcms.com](https://www.argyllcms.com/downloadwin.html) and unpack it to `C:\Program Files\ArgyllCMS\`. |
| **Linux** | `sudo apt install argyll`, `sudo dnf install argyllcms` or `sudo pacman -S argyllcms`. Some distributions have an older version; then take it from [argyllcms.com](https://www.argyllcms.com/downloadlinux.html). |

ChromIQ cannot find it? Open **Preferences** (`⌘,` on a Mac, `Ctrl+,`
elsewhere), press **Auto-detect**, or choose the ArgyllCMS `bin` folder
yourself and press **Test binaries**.

---

## Your first profile

ChromIQ has five tabs, one for each step. Go through them from left to right.
The small **ⓘ** beside each setting explains it in plain words. This is the short
version; the [step by step guide](docs/guides/printer-profile.md) explains
everything, with pictures of the windows you will meet.

**Guided or Manual?** You choose at the top of the tab, and can switch at any time.

- **Guided** is for your first profile and for everyday use: a few choices, and
  ChromIQ decides the rest.
- **Manual** is for when you want to decide more: ready-made charts, page layout, and
  every setting.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/9-guided-and-manual-dark.png">
    <img src="docs/readme/9-guided-and-manual-light.png" alt="The left side of the Create Chart tab twice: with GUIDED chosen there are a few fields and the number of patches, with MANUAL chosen there are presets and many settings" width="760">
  </picture>
  <br><sub>Create Chart in Guided (left) and in Manual (right).</sub>
</p>

<sub>No Guided to be seen? Then **Enable calibration options** is ticked in
**Preferences → General**. Most inkjet users don't need it: untick it, then click
**GUIDED** at the top of the tab.</sub>

**Run type**, above the tabs, stays on **Profiling** for now.
[Later](#more-than-one-profile-and-checking-it-again) it also checks a finished profile.

### 1. Create Chart

Give your project a name, for example the printer and the paper. Choose your
instrument, the paper size and the number of pages, and press **Generate
Chart**. More pages mean more colours to measure and usually a more accurate
profile; one page is fine to start with.

The chart is made of small coloured squares, called **patches**. Each column under a
letter is one **strip**, which you read in one movement. The chart in the picture at the top
of this page is sorted, greys first and then the colours, simply because that
looks nice. Normally ChromIQ mixes the patches, as in the next pictures.
That gives better measurements: if the instrument drifts a little while you
read, the error does not collect in one group of colours.

You can also take a [ready-made chart](#ready-made-charts).
[More about this step](docs/guides/printer-profile.md#1-create-the-chart)

### 2. Print Chart

Print the chart on the paper you want to profile, with the paper type and
quality you will use for your photos. The printer's own colour correction must
be off, because the chart has to show what the printer does by itself. ChromIQ
takes care of that where it can, and the tab tells you what to check on your
system.

Let the print dry for at least 1 hour before you measure it. With pigment inks, 24 hours give the most accurate result.
[More about this step](docs/guides/printer-profile.md#2-print-it)

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/2-print-chart-dark.png">
    <img src="docs/readme/2-print-chart-light.png" alt="The Print Chart tab: instructions for the print dialog on the left, the page that will be printed on the right" width="760">
  </picture>
</p>

### 3. Measure

Connect your instrument, press **Start Measurement** and follow the
instructions. A box names the strip to read next and tells you how the last one went, and
the preview colours in what you have read. [More about this step](docs/guides/printer-profile.md#3-measure-it)

You do not have to get it right in one go:

- **When you read by hand, every strip is saved as soon as it is read**, with
  ChromIQ's default settings. You can stop at any time and continue later.
- **A strip was misread?** With an i1Pro, i1Pro 2, i1Pro 3, i1Pro 3 Plus,
  ColorMunki, i1Studio or ColorChecker Studio, press the button on the
  instrument once to get the strip ready again, then read it as usual. You don't
  have to put the instrument down.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/3-measure-dark.png">
    <img src="docs/readme/3-measure-light.png" alt="The Measure tab during a measurement: a box at the top left names the strip to read next and says how the last one went; the chart on the right shows the strips read so far, with the reading times below them" width="760">
  </picture>
</p>

In the preview, each patch you have read shows two colours: the one ChromIQ expected
and the one you measured. Point at a patch to see the numbers. The two may well
differ: until there is a profile, the expected colour is only an estimate.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/3-expected-and-measured-dark.png">
    <img src="docs/readme/3-expected-and-measured-light.png" alt="Enlarged part of the preview: patches divided by a diagonal, a strong colour above and a softer one below. Beside them a card for one patch with the expected and the measured values, and the difference between the two" width="600">
  </picture>
  <br><sub>A part of the preview, enlarged. Above the diagonal: expected. Below: measured.</sub>
</p>

### 4. Build Profile

Press **Build Profile** and wait a few minutes. Then press **Install on this Mac**
(on other systems **Install Profile**), so that your other programs can find it.
[More about this step](docs/guides/printer-profile.md#4-build-the-profile)

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/4-profile-built-dark.png">
    <img src="docs/readme/4-profile-built-light.png" alt="The window Profile Built, with buttons to install the profile, to use it as pre-conditioning and to check its quality" width="560">
  </picture>
</p>

### 5. Check & Refine

Press **Analyse Profile Quality**. ChromIQ compares the profile with your
measurement and tells you in plain words how good it is. If some strips fit badly, it
names them, and you can read just those again and rebuild.
[What the numbers mean](docs/guides/printer-profile.md#5-check-the-result)

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/5-check-result-dark.png">
    <img src="docs/readme/5-check-result-light.png" alt="The window Profile Quality Assessment: the grade Excellent, the average and the largest colour difference, and what to do next" width="560">
  </picture>
  <br><sub>The printer in this picture is simulated. Expect higher numbers from a real one.</sub>
</p>

The 3D view shows the range of colours your printer can reach.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/4-check-and-refine-dark.png">
    <img src="docs/readme/4-check-and-refine-light.png" alt="The Check and Refine tab with a rotatable 3D view of the colours a printer can reach" width="760">
  </picture>
</p>

### Using it

When you print a photo, choose your new profile in Photoshop, Lightroom or
whatever you print from, and use the same paper type and quality as for the
chart. Switch the printer's own colour correction off, so that the colours are
not corrected twice. A profile belongs to one combination of printer, ink,
paper and settings: for another paper, make a new project.
[How to do it in Photoshop and Lightroom](docs/guides/printer-profile.md#6-print-a-photo-with-your-profile)

### More than one profile, and checking it again

Two lists above the tabs say what you are working on. **Profile run** is *which
attempt*: choose **New run** to try again and keep what you have. **Run type** is
*what you do with it*:

| I want to ... | Run type |
|---|---|
| make a profile, or a better one | **Profiling** |
| see how accurate my prints are, now or in a few months | **Verification** |
| even out the inks before profiling (rarely needed) | **Calibration**, shown only if you switch it on in Preferences |

A **verification** prints new colours through your finished profile and measures how
close they come. Choose it, press **Generate Chart**, print, measure, and open the
[Measurement Report](#measurement-report).
[More about runs and run types](docs/guides/features.md#runs-verifications-and-calibration)

<sub>The pictures in this README show the real app. The printer and its
measurements in them are simulated.</sub>

---

## Features

**For your first profile and your hundredth**

- **Guided and Manual.** Guided needs a handful of choices. Manual shows the
  options of the ArgyllCMS programs, with the exact command, and lets you save
  your setups as presets.
- **[191 ready-made charts](#ready-made-charts)**, sorted by instrument.
- **Everything stays in order.** Each project has its own folder, and each run
  keeps its chart, measurement, settings and profile together. A chart or
  measurement you replace is moved to an `old` folder, not deleted.
- **Refining.** Read single strips again, or use a finished profile to spread the
  colours of a second chart evenly by how they look on your paper.
- **M0, M1 and M2 with an i1Pro 3 or i1Pro 2.** Three kinds of measurement instead
  of one: M0 (the lamp as it is), M1 (as in daylight, with its UV) and M2 (without
  UV). An i1Pro 3 gives them in one pass. An i1Pro 2 reads each strip a second time
  with its UV light, the dual scan. [Guide](docs/i1pro2_dual_scan.md)

**For checking prints**

- **[Measurement Report](docs/guides/features.md#measurement-report).** Print a
  chart through your profile, measure it, and see how close it came, with
  graphs over time and a PDF to keep.
- **3D gamut view**, also for comparing two profiles.
- **Tools** for single colours, soft proofs, device links, averaging, and
  exchanging files with X-Rite i1Profiler.

**For people who want more**

- **[Your own patch set](#design-your-own-patch-set)**: choose the colours of
  your chart yourself.
- **[Your own layout](#how-a-chart-is-laid-out)**: patch size, margins, notes on
  the sheet and more.
- **CMYK and extra inks**, for charts and measurements. ArgyllCMS builds
  profiles with up to four inks; for more, see [Betas](#betas).
- **Scanners and cameras** can be profiled too, see the
  [guides](#guides-and-faq).
- **Black and white prints (beta)**: get more accurate greys from your printer's own
  black and white mode. [More below](#black-and-white-prints-beta)
- **Fourteen languages, complete**: English plus German, Spanish, French,
  Italian, Dutch, Portuguese, Swedish, Norwegian, Polish, Russian, Ukrainian,
  Japanese and Chinese.
- **Light, dark or neutral.** Choose how ChromIQ looks in **Preferences →
  General → Appearance & Language**, or let it follow your system.

<p align="center">
  <img src="docs/readme/3-measure-neutral.png" alt="The Measure tab in the Neutral appearance: the whole window in light greys, with the chart as the only colour in it" width="760">
  <br>
  <sub><strong>Neutral</strong>, for a calm and sober workplace. The only colours are your own. We counted the greys for you: there are ten.</sub>
</p>

All of this in detail: **[Everything ChromIQ can do](docs/guides/features.md)**.

### Ready-made charts

You don't want to decide how many patches, how large, and how much margin?
Somebody has already done it for you. ChromIQ comes with **191 finished charts** (called
presets), and many of them were worked out by
[Knut](https://github.com/soul-traveller), who has tried a great many.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/5-presets-dark.png">
    <img src="docs/readme/5-presets-light.png" alt="The Create Chart tab in Manual with a built-in preset chosen, and its finished chart in the preview: a full A4 page of patches in random order" width="760">
  </picture>
</p>

**How to pick one:** switch Create Chart to **Manual**, open **Select preset**
and choose one for your instrument and paper. ChromIQ makes the chart straight
away, with everything already set. The name tells you what you get:
*A4-484p-1page* is an A4 sheet with 484 patches on one page.

There are charts for the i1Pro family, the ColorMunki family and the CR30, on
A4 and Letter, and for some of them on A3, A3+ or small photo cards. A few are
for profiling a printer with a scanner.

### Design your own patch set

Every chart is a set of colours, and you can choose them yourself. Open
**Tools → Edit / create chart patch set**: each colour is a little tile you can
move, change, add or remove.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/6-patch-set-editor-dark.png">
    <img src="docs/readme/6-patch-set-editor-light.png" alt="The window Edit / create chart patch set: every colour of the chart as a small tile, with buttons to change, add, remove and reorder them" width="760">
  </picture>
</p>

**New patch set…** makes a whole set for you. Tick what matters in your
pictures, and ChromIQ adds colours for it: skin tones, blue oceans, green
foliage, warm sunrises, neutral greys, or the colours of a photo you load. You
can look at the result as a 3D cube, then send it to Create Chart and print it.
The chart in the picture at the top of this page was made this way: an even cube
of colours, a grey ramp, greys with a slight tint, and the remaining gaps filled.
To keep your own order, as in that picture, untick **Randomise patch order** in
Manual. For a chart you want to measure, leave it ticked.
[More about it](docs/guides/features.md#design-your-own-chart).

### How a chart is laid out

ArgyllCMS has a program for placing the patches on the page, `printtarg`, and
it has done this job reliably for many years. ChromIQ's own **layout engine is
modelled on it** and is the default. Because ChromIQ has windows and a preview,
it can offer more to adjust, and show you the page before you print it. In
Manual you can choose, for example:

- **Create layout**: give priority to the size of the patches or to filling the
  page
- **Margins (mm)**, separately for each side
- **Patch shape**: rectangular, or hexagonal for more patches, where the
  instrument allows it
- **Spacers** between the patches, and their colours
- **Clip border**, with your own text or picture on it
- **Also export a PDF**

Would you rather use `printtarg` itself? Untick **Use the ChromIQ layout engine
instead of printtarg** in Manual.

### Measurement Report

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/7-measurement-report-dark.png">
    <img src="docs/readme/7-measurement-report-light.png" alt="The Measurement Report window: a list of dated measurements, the report type and the limits, and a graph of the colour difference over time" width="760">
  </picture>
</p>

The report judges a measured print against limits you choose, among them the
published values of ISO 12647-7 and ISO 12647-8. There are six report types. A
verification gets the judged types, the two ISO types among them; a calibration
gets the judged types without the two ISO types.

ChromIQ measures against published values, but it does not certify: a report
never says that a print conforms to a standard.
[More about the report](docs/guides/features.md#measurement-report).

---

## Betas

A beta is something we would like you to try, and are not sure of yet. **Every
beta is off until you switch it on** in **Preferences → Beta**, and with it
off, ChromIQ works as if it were not there. Some need a restart.

| Beta | What it does | Tried on real hardware? |
|---|---|---|
| **X-Rite i1iO 2** | The table moves your i1Pro 2, or first-generation i1Pro, over the chart by itself. [More below](#measuring-with-an-x-rite-i1io-2-table-beta) | **Yes, on two tables**, one on macOS and one on Windows 11. Large sheets cut into pieces: not yet |
| **Konica Minolta FD-9** | Reads whole sheets over the network. Contributed by [lessbones](https://github.com/lessbones) | **Yes**, on the contributor's FD-9 |
| **X-Rite i1iSis** | Charts for the i1iSis, measured in i1Profiler and imported. ChromIQ can also try to drive the i1iSis itself. [Guide](docs/guides/i1io_and_i1isis_beta.md) | **Partly.** Charts: yes, on an i1iSis XL. Driving it: not yet |
| **Barbieri Spectro 100xy** | Charts with the numbers for Barbieri's software, and import of the result. [Guide](docs/barbieri_spectro100xy.md) | **Not yet** |
| **Film recorder pages** | Charts with an exact number of pixels. [Guide](docs/film_recorder_pages.md) | **Not yet** |
| **Camera profiles** | Frames and light checks for photographed charts, ICC and DCP profiles. [Guide](docs/guides/camera-profiles.md) | **Partly.** Our own examples are simulated |
| **Black and white mode** | Corrects your pictures for the printer's own black and white mode. [More below](#black-and-white-prints-beta) | **Partly.** The method: yes, on one printer (Epson ET-8550) with one paper |
| **ChromIQ profile engine** | Another way to build the profile, above all for more than four inks. [More below](#experimental-the-chromiq-profile-engine-beta) | **Experimental.** Please treat it as a trial |

There are a few smaller ones too, for example for the i1Pro 2's lights and for
hexagonal charts with a scanner. The **ⓘ** beside each explains it.

If you try one, please tell us how it went, also when everything worked.

### Measuring with an X-Rite i1iO 2 table (beta)

The i1iO 2 is a motorised table: you put the i1Pro into its arm, lay your chart
on the table and aim at three small marks. Then the arm reads the whole page,
in rows or patch by patch. You do not need i1Profiler for it.

**[Watch a video](https://youtu.be/hNyISFHX8sY)** of ChromIQ measuring on a real
table, recorded by [printdata001](https://github.com/printdata001).

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/8-i1io-table-dark.png">
    <img src="docs/readme/8-i1io-table-light.png" alt="ChromIQ while a simulated i1iO 2 table reads a chart: the finished rows are coloured in and the progress is shown above the preview" width="760">
  </picture>
  <br>
  <sub>A simulated table, partway through a page.</sub>
</p>

**What has been read on real tables:** on a Mac, complete pages of 528 square
patches, in rows and patch by patch, hexagonal pages of up to 2,000 patches,
patch by patch, and dual scans. On Windows 11 (Intel/AMD), complete pages of 528
square patches, both ways. A first-generation i1Pro has worked on one table, on
a Mac, for M0 only.

**What has not:** large sheets cut into pieces, Linux, and Windows on ARM. The
first i1iO and the i1iO 3 are not supported.

ChromIQ learned to move the table from recordings, not from X-Rite, who have
no part in this. Stay beside the table while it works. Its power switch stops
it at once.

Start here: **[quick start](docs/i1io_table_quick_start.md)**, or
[the longer guide with pictures](docs/guides/i1io_and_i1isis_beta.md). Questions
and reports are welcome in
[issue 129](https://github.com/itsab1989/ChromIQ/issues/129). Our warm thanks to
[crismi2](https://github.com/crismi2), whose recordings and patient tests made
this possible, and to [printdata001](https://github.com/printdata001).

### Black and white prints (beta)

Many photo printers have their own black and white mode. Epson calls it
"Advanced B&W Photo", Canon "Black and White Photo Print". It prints greys with
hardly any colour tint, but some tones can come out too dark or too light. ChromIQ
measures by how much, and saves copies of your pictures that make up for it. You
need one of the [measuring instruments](#what-you-need) for this.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/10-black-and-white-dark.png">
    <img src="docs/readme/10-black-and-white-light.png" alt="The window Prepare black and white pictures: a colour picture, the same picture in black and white, and the corrected copy side by side; on the left the print settings to use" width="760">
  </picture>
  <br>
  <sub>Your picture, the same in black and white, and the corrected copy.</sub>
</p>

1. Switch on the black and white mode in **Preferences → Beta** and restart
   ChromIQ.
2. In **Create Chart**, click **MANUAL**. The preset list has a group "Black and
   white mode". Choose the chart for your instrument and paper size, and
   ChromIQ creates it: one page of small grey patches.
3. **Print Chart** opens the folder with the finished page. Print it from your
   picture program at 100 % size, in the printer's black and white mode, and let
   the printer manage the colours. Write the settings you used on the sheet.
4. Let the print dry, at least an hour, then measure it in the **Measure** tab.
5. In **Build Profile**, copy your settings from the sheet and start the build.
   ChromIQ works out the correction and tells you how far the greys were off.
6. **Tools → Prepare black and white pictures** saves a corrected copy of each
   picture. Colour pictures are turned into black and white first. Your own files
   are never changed.
7. Print the copies on the same paper, with the same printer settings as the
   chart. Choose no profile in the print window: the correction is already in the
   copies.

You need one chart for each paper and each set of printer settings. After that you
can come back for new pictures at any time.

**What has been tried:** the method, with real prints on one printer and one paper,
an Epson ET-8550. The finished tool itself is new. Other Epson printers and all
Canon printers are untested, so your results are very welcome, good or bad.

### Experimental: the ChromIQ profile engine (beta)

ChromIQ normally builds every profile with ArgyllCMS `colprof`. That is the
default and the reference, and we recommend it.

The beta adds a second profile builder, **derived from ArgyllCMS** (see
[`NOTICE`](NOTICE)). It can be useful for printers with **more than four inks**,
such as CMYK with orange and green, which `colprof` does not build profiles for.
It also works for other printers, but there we see no advantage. In our own tests
with RGB printers it was on average about as accurate as `colprof`, but its
gradients can show visible jumps more often. With CMYK printers it was less
accurate than `colprof`.

It is experimental: we cannot promise that its profiles suit your printer, and
building takes longer. Unless you switch it off, ChromIQ builds the `colprof`
profile as well, up to four inks, so that you can compare the two. Always print
a test image before you rely on such a profile.

---

## Guides and FAQ

| Guide | What it is about |
|---|---|
| **[Your first printer profile](docs/guides/printer-profile.md)** | Every step from the empty sheet to the printed photo, with pictures |
| [Everything ChromIQ can do](docs/guides/features.md) | All features in detail, and where to find them |
| [Camera profiles](docs/guides/camera-profiles.md) | Photographing a chart, checking the light, ICC and DCP profiles |
| [Capture One](docs/guides/capture-one.md) | A camera profile that fits Capture One |
| [Lightroom and Camera Raw](docs/guides/lightroom-camera-raw.md) | Installing and finding a DCP profile |
| [Scanner profiles](docs/guides/scanner-profiles.md) | Profiling a scanner, and measuring a chart with one |
| [A printer profile with a camera](docs/guides/printer-profile-with-camera.md) (beta) | Your camera in place of the instrument |
| [i1iO 2 quick start](docs/i1io_table_quick_start.md) (beta) | From switching it on to the finished measurement |
| [i1iO 2 and i1iSis](docs/guides/i1io_and_i1isis_beta.md) (beta) | Step by step, with example charts |
| [i1Pro 2 dual scan](docs/i1pro2_dual_scan.md) | M0, M1 and M2, step by step |
| [Barbieri Spectro 100xy](docs/barbieri_spectro100xy.md) (beta) | Making the chart and importing the measurement |
| [Film recorder](docs/film_recorder_pages.md) (beta) | Pages as exact pixels |

Short answers are in the **[FAQ](docs/FAQ.md)**. What changed in each version is
in the [changelog](CHANGELOG.md).

---

## Troubleshooting

<details>
<summary><strong>Windows says "Windows protected your PC", or ChromIQ.exe disappeared</strong></summary>

<br>

ChromIQ is not code-signed, so Windows does not know it and is careful.

- **The blue warning:** choose **More info**, then **Run anyway**.
- **The file disappeared after unpacking:** open **Windows Security → Virus &
  threat protection → Protection history**, find ChromIQ and choose
  **Restore** or **Allow on device**.

Only do this with a download from this repository. The source code of every
release is here, and GitHub builds each download from it.

</details>

<details>
<summary><strong>ChromIQ can't find ArgyllCMS</strong></summary>

<br>

Open **Preferences** and press **Auto-detect**. If that does not help, choose the
ArgyllCMS `bin` folder yourself and press **Test binaries**. See
[Installing ArgyllCMS](#installing-argyllcms).

</details>

<details>
<summary><strong>Windows: ChromIQ can't find my instrument</strong></summary>

<br>

It probably has its maker's driver, which ArgyllCMS cannot use. Open
**Preferences → Instrument drivers…**. The
[FAQ](docs/FAQ.md#measuring-instruments) explains it, and what it means for the
maker's own program.

</details>

<details>
<summary><strong>The colours of the printed chart look wrong</strong></summary>

<br>

A profiling chart may look strange: it is printed without any correction. But if
a correction was still on, the profile cannot be right.

- **macOS:** follow the instructions in the Print Chart tab. You don't have to
  change a colour setting in the print dialog.
- **Windows:** switch the colour adjustment off in the printer driver. The tab
  shows where, for your brand.
- **Linux:** ChromIQ sends the chart past the driver's colour correction. If it
  still looks wrong, check the paper and quality settings.

How ChromIQ prints on each system is in
[Everything ChromIQ can do](docs/guides/features.md#printing).

</details>

<details>
<summary><strong>Linux: an error with <code>xcb-cursor0</code> at the start</strong></summary>

<br>

Install the missing library:

```bash
sudo apt install libxcb-cursor0     # Debian, Ubuntu
sudo dnf install xcb-util-cursor    # Fedora
sudo pacman -S xcb-util-cursor      # Arch
```

</details>

### Where things are

| | |
|---|---|
| **Your projects** | the `ChromIQ` folder in your home folder, or the one you choose in **Preferences → Paths** |
| **Log on macOS** | `~/Library/Logs/ChromIQ/chromiq.log` |
| **Log on Windows** | `%LOCALAPPDATA%\ChromIQ\Logs\chromiq.log` |
| **Log on Linux** | `~/.local/state/ChromIQ/logs/chromiq.log` |

### Reporting issues & feedback

- **Something does not work?**
  [Report a bug](https://github.com/itsab1989/ChromIQ/issues/new?template=bug_report.yml)
  and attach the log. It usually shows what happened. You can also start from
  **Preferences → Report a Bug…**.
- **An idea?**
  [Suggest it](https://github.com/itsab1989/ChromIQ/issues/new?template=feature_request.yml).
- **A question, or you just want to talk?** Join the
  [discussions](https://github.com/itsab1989/ChromIQ/discussions).

---

## Support ChromIQ

ChromIQ is free and stays free, and nothing in it is locked. It is a hobby
project. If it saved you some time or paper, a coffee helps to keep it going.

Other help is just as welcome: tell us how ChromIQ works with your instrument,
[report a bug](#reporting-issues--feedback), or show it to somebody who prints.

<p align="center">
  <a href="https://ko-fi.com/itsab1989"><img src="https://ko-fi.com/img/githubbutton_sm.svg" alt="Support ChromIQ on Ko-fi" height="36"></a>
</p>

---

## For developers

You only need this part to run or change the source code.

### Run from source

You need Python 3.12 or newer, and ArgyllCMS. On a Mac with macOS 12 or older,
ChromIQ may still run from source with an older Qt (`PyQt6==6.8.*` and
`PyQt6-WebEngine==6.8.*` in place of the versions in `requirements.txt`); we have
not tested that with this version.

```bash
git clone https://github.com/itsab1989/ChromIQ.git
cd ChromIQ
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

<details>
<summary><strong>Run the tests, build the app, take the pictures again</strong></summary>

<br>

**Tests** (macOS and Linux):

```bash
pip install -r requirements-dev.txt
QT_QPA_PLATFORM=offscreen pytest -n auto
```

**A standalone app.** ArgyllCMS is not part of it.

```bash
pip install pyinstaller
pyinstaller ChromIQ.spec            # macOS: dist/ChromIQ.app
#           ChromIQWin.spec for Windows, ChromIQLinux.spec for Linux
```

**The pictures in this README** show the real app with a simulated project (on a
Mac, with ArgyllCMS):

```bash
python scripts/capture_readme_shots.py /path/to/a/new/folder
```

The website has its own set, taken with `scripts/capture_screens.py` and put into
the page by `scripts/splice_landing_shots.py`. Set `CHROMIQ_SHOTS_OUT` to a
folder first, otherwise `capture_screens.py` writes its pictures into `docs/`:

```bash
CHROMIQ_SHOTS_OUT=/path/to/a/new/folder python scripts/capture_screens.py
```

</details>

### Find your way in the code

| Folder | What is in it |
|-----------|---------|
| `core/` | Settings, finding and running ArgyllCMS, projects and files, logging |
| `data/` | `parameters.yaml` (the options and their explanations), presets, translations |
| `ui/` | The windows, tabs and dialogs |
| `workflow/` | The work itself: charts, printing, measuring, profiles, reports, instruments |
| `native/` | ArgyllCMS source code, and helper programs built from it |

- [`CONTRIBUTING.md`](CONTRIBUTING.md) explains how to take part.
- [`docs/dev_tools_index.md`](docs/dev_tools_index.md) lists every script and
  simulated device by purpose. Read [`scripts/README.md`](scripts/README.md)
  before you run one.
- [`docs/dev_folder_layout.md`](docs/dev_folder_layout.md) shows how a project
  folder is built.

### Want to add an instrument?

If you own a measuring instrument that ChromIQ does not support yet, we would
love your help, with or without code. Start with
[`docs/adding_an_instrument.md`](docs/adding_an_instrument.md). Its section 2 is
for owners who do not program: a recording made with our read-only probe tool
can already help a lot. The rest explains, step by step, how an instrument is
added.

<details>
<summary><strong>The other documents about instruments</strong></summary>

<br>

- [`docs/adding_an_instrument_checklist.md`](docs/adding_an_instrument_checklist.md)
  lists every step with the test that checks it.
- [`docs/adding_an_instrument_agent_prompt.md`](docs/adding_an_instrument_agent_prompt.md)
  is for you if you work with a coding agent.
- [`docs/driven_instrument_checklist.md`](docs/driven_instrument_checklist.md)
  is for instruments that ChromIQ moves itself, such as a measuring table.
- [`docs/recording_plan_i1io3.md`](docs/recording_plan_i1io3.md) is for owners of
  an X-Rite i1iO 3 table.

</details>

We cannot test hardware we do not own, so your tests on the real device are an
important part of the work.

---

## License

ChromIQ is free software, licensed under the **GNU Affero General Public
License v3.0** (AGPLv3, see [`LICENSE`](LICENSE)). You're free to use, study,
share, and modify it; if you distribute a modified version, it must stay free
under the same license. ChromIQ moved from the GPLv3 to the AGPLv3 in 4.3.85
([issue #218](https://github.com/itsab1989/ChromIQ/issues/218)).

**ChromIQ is built on [ArgyllCMS](https://www.argyllcms.com/) by Graeme W.
Gill**, which is licensed under the AGPLv3 too. ChromIQ uses ArgyllCMS in three
ways:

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

Everything ChromIQ *ships* that somebody else wrote (colour profiles, fonts, the
plotly bundle, sounds, the test image) is listed with its terms in
[`THIRD-PARTY-NOTICES.md`](THIRD-PARTY-NOTICES.md).

---

## Acknowledgements

**Graeme Gill and [ArgyllCMS](https://www.argyllcms.com/).** Everything in
ChromIQ starts here. Graeme Gill has worked on ArgyllCMS for many years and
shares it as free software, with its source code and thorough documentation. It
speaks to the instruments, designs the test charts and turns measurements into
profiles. ChromIQ runs its programs and ships parts of its source. ChromIQ's
own chart layout was modelled on `printtarg` and checked against it, its chart
reader is a modified `chartread`, and its beta profile engine is derived from
ArgyllCMS as well ([`NOTICE`](NOTICE) has the full list). Without ArgyllCMS
there would be no ChromIQ, and we are deeply grateful for it. If you enjoy
working with colour, do visit [argyllcms.com](https://www.argyllcms.com/): its
documentation is one of the best places to learn about it.

**Knut (soul-traveller)** has tested ChromIQ on his own printers and instruments
since the early betas, and much of how it behaves was agreed with him in
[issue 182](https://github.com/itsab1989/ChromIQ/issues/182). He also wrote
[Argyll_Printer_Profiler](https://github.com/soul-traveller/Argyll_Printer_Profiler),
a mature printer profiling tool, more comprehensive than ChromIQ in several
areas, with an excellent collection of proven, ready-made test charts. Do have a
look at it.

**LackiUA** contributed the complete Ukrainian translation, with great care, in
[issue 198](https://github.com/itsab1989/ChromIQ/issues/198).

**[LVTguru](https://github.com/LVTguru)** wrote the converter that ChromIQ's
import of Barbieri Spectro32 files is based on, and shared it in
[issue 215](https://github.com/itsab1989/ChromIQ/issues/215).

**[lessbones](https://github.com/lessbones)** contributed the driver for the
Konica Minolta FD-9 and tested it on their own instrument.

**[crismi2](https://github.com/crismi2)** recorded how an i1iO 2 table works and
has tested ChromIQ on it, version after version.
**[printdata001](https://github.com/printdata001)** measured full pages on a
second table and on an i1iSis XL, and recorded the video.

And thank you to everyone who has sent a log, a measurement, an idea or a kind
word. ChromIQ is better for every one of them.
