# Everything ChromIQ can do

This page describes ChromIQ's features in more detail than the
[README](../../README.md). You don't need any of it for your
[first profile](../../README.md#your-first-profile). Come back when you want
more. Every setting in the app also has an **ⓘ** that explains it.

- [Guided and Manual](#guided-and-manual)
- [Presets](#presets)
- [Printing](#printing)
- [Measuring](#measuring)
- [Building the profile](#building-the-profile)
- [Checking the profile and the 3D view](#checking-the-profile-and-the-3d-view)
- [Measurement Report](#measurement-report)
- [Design your own chart](#design-your-own-chart)
- [CMYK and more inks](#cmyk-and-more-inks)
- [Runs, verifications and calibration](#runs-verifications-and-calibration)
- [Tools](#tools)
- [The app itself](#the-app-itself)

ChromIQ is built on [ArgyllCMS](https://www.argyllcms.com/) by Graeme Gill. Where
this page names a program, such as `targen` or `colprof`, it is one of
ArgyllCMS's.

---

## Guided and Manual

**Guided** asks for your instrument, the paper and the number of pages, and
chooses the rest. How many patches fit is known from trying: ChromIQ has a table
of measured page capacities.

**Manual** shows the options of the ArgyllCMS programs, with the command that
will run. You can save your settings as defaults for each tab, or as a named
preset.

| Tab | What does the work |
|---|---|
| Create Chart | `targen` chooses the colours. ChromIQ's own layout engine places them on the page; it is modelled on `printtarg` and was checked against it. You can use `printtarg` itself instead |
| Print Chart | Your system's print dialog, or ChromIQ's own way to the printer |
| Measure | ChromIQ's modified version of `chartread`, or the original. The CR30 and some beta instruments are driven by ChromIQ itself |
| Build Profile | `colprof` |
| Check & Refine | `profcheck`, and `iccgamut` for the 3D view |

## Presets

Create Chart (Manual) comes with **191 ready-made charts**, grouped by
instrument: ColorMunki / i1Studio / ColorChecker Studio, i1Pro / i1Pro 2 /
i1Pro 3, i1Pro 3 Plus, CR30, scanner, and Red River Paper.

A few of them are listed directly for each instrument and paper size. The others
wait under an arrow at the end of their group. The **gear button** beside the
presets folder opens **Settings for built-in presets**, where you tick the ones
you want in the list.

On a verification run, **Which presets can be used for verification?** shows
which charts can answer what the report you plan asks for, and why others
cannot.

## Printing

A profiling chart must reach the printer without any colour correction.

- **macOS.** ChromIQ opens the normal print dialog and tells macOS that it
  manages the chart's colours itself. If you switch **Use default macOS printer
  dialog** off in Preferences, ChromIQ sends the chart straight to the printer
  queue.
- **Windows.** ChromIQ opens the normal print dialog and shows where your
  printer's brand hides its colour adjustment, which you then switch off. The
  chart is printed at exactly 100 % size. If you switch **Use default Windows
  printer dialog** off, a PostScript printer gets the chart directly, without its
  driver. Most home and photo inkjets do not understand PostScript. They still
  get an RGB chart through the Windows dialog, and ChromIQ refuses CMYK and
  multi-ink charts there, because the driver would change their colours.
- **Linux.** There is no print dialog. ChromIQ sends the chart to CUPS, past the
  driver's colour correction.

You can also print in another program: choose **In another application** on the
Print Chart tab. Before a job, ChromIQ shows a summary with the paper size and
orientation. **Clear Print Queue** helps when a job is stuck.

## Measuring

The chart of the current run is loaded by itself. The preview shows which strip
or patch comes next, and can show the expected and the measured colour side by
side.

- **When you read by hand, every strip is saved as soon as it is read.** You can
  stop and continue later. This is so with ChromIQ's own reading engine, which is
  the default for reading by hand.
- **After a misread**, press the button on an i1Pro, i1Pro 2, i1Pro 3, i1Pro 3
  Plus, ColorMunki, i1Studio or ColorChecker Studio once to get the strip ready
  again, then read it as usual. In the window you can also choose **Retry** or
  **Save Partial & Quit**.
- **Sounds** can tell you that a strip was accepted or misread, so that you can
  keep your eyes on the chart. Choose them in **Preferences → Sounds**.

**ChnSpec CR30.** ChromIQ drives this hand-held instrument itself, over USB or
Bluetooth, and reads the chart patch by patch. It calibrates with you step by
step, and draws the instrument's 33 mm body to scale on the patch it asks for.
You can take a reading with **Space** or **Enter**, so that you don't move the
instrument by pressing its button. Keep magnets away, for example a laptop lid
under the paper: near one, a CR30 can return its white-tile value instead of
your patch. ChromIQ recognises that value and refuses it. There are 26 ready-made
CR30 charts among the presets.

**Windows drivers** for the instruments are in **Preferences → Instrument
drivers…**.

## Building the profile

Build Profile has the options of `colprof`, among them:

- the light under which the print will be seen (D50, D65, A, C, F5, F8, F10)
  and the observer (1931 2°, 1964 10° and the 2015 ones);
- compensation for papers with optical brighteners;
- viewing conditions and gamut mapping;
- **black generation**: how much black ink the profile uses in dark colours, with
  each rule explained in plain words.

**Install Profile** copies the profile to the folder where your system looks for
it. **Use as Pre-conditioning** starts a second, better aimed chart from the
profile you just made.

A second profile builder is in beta, see
[the ChromIQ profile engine](../../README.md#experimental-the-chromiq-profile-engine-beta).

## Checking the profile and the 3D view

**Analyse Profile Quality** compares the profile with your measurement and shows
the colour difference (ΔE) for every patch. Strips above the limit you set can
be read again, and the profile rebuilt.

The 3D view shows the range of colours the profile can reach, with its volume.
Load a second profile to compare the two: ChromIQ shows both shapes and how much
of each lies inside the other.

This check says how well the profile fits the chart it was made from. How well a
new print comes out is what a verification and the Measurement Report are for.

## Measurement Report

Open it from the Measure tab, or from **Tools → Measurement report (accuracy &
trends)**. You choose what kind of report you need and the limits it uses.
ChromIQ then marks every value PASS or FAIL. It writes INFO where the limits say
nothing about a value, and N-A, with the reason, where your chart cannot answer.

**Six report types:** Colour summary (one page), Full colour check, Grey and tone
check, Printing record (not graded), Validation print check (ISO 12647-8) and
Contract proof check (ISO 12647-7). The run type decides which are offered. The
sheet a profile was built from gets a printing record. A verification gets the
judged types, the two ISO types among them. A calibration gets the judged types
without the two ISO types, and can still be judged against an ISO limit set.

**Limit sets**, in the **Report limits** window:

- ChromIQ's own: **ChromIQ default** (2.0 for averages, 3.0 for maxima),
  **ChromIQ tight** (half of that) and **Quick check** (twice that);
- **ISO 12647-7:2016 values** for contract proofs and **ISO 12647-8:2021 values**
  for validation prints: the published tolerances, which you cannot change;
- **Custom ISO 12647-7** and **Custom ISO 12647-8**, which are yours to change.
  They start from limits common in the industry and ChromIQ's own numbers, not
  from the standard's.

**Grey, tone and evenness.** The report looks for a colour cast in the greys. It
also compares nine areas of the sheet, so that a band or uneven drying shows up
as a number.

**Over time.** Graphs show each value across your dated verifications. A saved
report stays as it was saved, with the figures and limits of that day. **Save
report as PDF** gives you the whole report or a one-page summary.

> [!IMPORTANT]
> **ChromIQ measures against published values; it does not certify.** It applies
> the ISO 12647 values to the chart you printed, not to that standard's own
> control strip. A report can therefore never say that a print conforms to a
> standard. It says which values it checked and which it could not. What ChromIQ
> cannot measure at all stays in the list, marked ✕.

## Design your own chart

You never have to do this: Guided makes a good chart. But if you want to decide
which colours you measure and where they sit, open **Tools → Edit / create chart
patch set**.

- **Start** from the chart you just made, from a file, from colours you paste, or
  from scratch.
- **Arrange** patches and whole strips, with a live preview of the pages.
- **Change** the colours of patches and of the bars between them.
- **Combine** charts, also with patch sets from i1Profiler.
- **3D distribution…** shows all your colours as a cube, so that you can see gaps.
- **Apply / Save…** hands the chart back to Create Chart.

**Colour sets** can be stacked in any mix, and colours that occur twice are
removed:

| Set | What it adds |
|---|---|
| 3D RGB cube | even coverage of the whole range |
| Fill remaining gaps | extra colours where there are fewest |
| Skin tones (Fitzpatrick) | light to dark, for all six skin types |
| Oceans (blues), Foliage (greens), Sunrises (warm), Flamingos (pinks) | more detail in one family of colours |
| Neutral grey ramp, Near-neutral greys | greys without and with a slight tint |
| Saturated edges, Gamut-corner emphasis, Colour extremes | the strongest colours your printer can reach |
| Highlights & shadows, Pastels | very light, very dark and soft colours |
| From image | the main colours of a photo you choose |
| Pure white & black | the paper itself, and the darkest black |

## CMYK and more inks

Charts can be made for CMYK printers, and for CMYK with extra inks such as orange,
green or light cyan. You can set an ink limit, add ramps for each ink and for
overprints, and use an existing profile to place the colours well. ChromIQ saves
such a chart as a TIFF with one channel per ink, and as a vector PDF if you want.
The preview can show each ink by itself.

`colprof` builds profiles for up to four inks. Building one for more inks needs
the [beta engine](../../README.md#experimental-the-chromiq-profile-engine-beta).

## Runs, verifications and calibration

A project belongs to one printer and paper. Each attempt is a **run**, with its
own chart, measurement, settings, description and profile. Going back to an
older run brings back the settings it was made with. What you replace is moved to
an `old` folder with the date.

- **Verification.** Print a chart through the finished profile and measure it.
  ChromIQ keeps each verification by date, so you can see over months whether your
  printer drifts.
- **Calibration.** Switch on **Enable calibration options** in Preferences to
  linearise the inks before you profile. This uses `printcal` and `applycal`. The
  calibration is shared by all runs of the project, and every profile records
  which one it was made with.

## Tools

The **Tools** button at the top of the window opens these on their own, without a
project:

| Group | Tools |
|---|---|
| Measurements | Read single patches · Average measurements · Merge measurements · Inspect a measurement · Measurement report |
| Charts & patch sets | Edit / create chart patch set · Show patch distribution (3D) |
| Scanner & camera | Create scanner or camera target · Build profile with scanner or camera |
| i1Profiler interchange | Convert charts to i1Profiler, and charts and measurements back |
| Profiles | Inspect a profile · Verify a profile · Verify against reference · Create device-link profile · Apply a device-link to an image · Soft-proof / check an image |
| Instruments | CR30 Bluetooth report, for when it will not connect |
| Language | Translate / edit language |

## The app itself

- **Appearance:** Light, Dark, **Neutral**, or System (Auto). Neutral is made of
  greys, for people who prefer an interface without colours while they judge
  colour.
- **Fourteen languages**, with every message and help text.
- **Session:** ChromIQ can reopen your last tab and project, if you switch that on
  in Preferences.
- **Stamp settings down the right edge** (Create Chart, off by default) prints the
  commands that made the chart and the ChromIQ version on the sheet.
- **Log:** ChromIQ writes down every ArgyllCMS command it runs. The
  [README](../../README.md#where-things-are) says where.
