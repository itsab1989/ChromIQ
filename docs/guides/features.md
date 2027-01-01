# Everything ChromIQ can do

This page describes ChromIQ's features in more detail than the
[README](../../README.md). You don't need any of it for your first profile: the
guide [Your first printer profile](printer-profile.md) takes you through that step
by step. Come back when you want more. Every setting in the app also has an **ⓘ**
that explains it.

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

<sub>The pictures show the real app. The printers and the readings in them are
simulated.</sub>

---

## Guided and Manual

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../readme/9-guided-and-manual-dark.png">
    <img src="../readme/9-guided-and-manual-light.png" alt="The left side of the Create Chart tab twice: with GUIDED chosen there are a few fields and the number of patches, with MANUAL chosen there are presets and many settings" width="860">
  </picture>
</p>

**Guided** (left) is for your first profile and for everyday use. It asks for your
instrument, the paper and the number of pages, and chooses the rest. How many
patches fit is known from trying: ChromIQ has a table of measured page capacities.
A box in the panel lists the settings it applies for you.

**Manual** (right) is for everybody who wants to decide more: presets, page layout,
and the options of the ArgyllCMS programs, with the command that will run. You can
save your settings as defaults for each tab, or as a named preset.

**You can switch at any time**, with the two buttons at the top of the tab. In Create
Chart, the instrument and the paper you chose come along, as long as you have not made a
chart yet. After you generate one in Guided, Manual shows the settings that chart was
made with. That is a good way to learn what they do.

> [!NOTE]
> **GUIDED is missing?** Then **Enable calibration options** is ticked in
> **Preferences → General → Behaviour**. With it on, Guided is put away and the tabs
> open on Manual. Most inkjet users don't need that option
> ([why](#calibration)). Untick it, then click **GUIDED** at the top of the tab. Your
> projects don't change.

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

**To use one:** open Create Chart, choose **Manual**, and pick it under **Select
preset**. The name says what you get: *A4-484p-1page* is one A4 page with 484
patches. ChromIQ makes the chart straight away.

**To save your own:** set everything as you like it and press **+** beside the list.
Your presets stay at the top.

**A shorter or longer list.** A few built-in presets are listed directly for each
instrument and paper size. The others wait under an arrow at the end of their group.
The **gear button** beside the list opens **Settings for built-in presets**, where
you tick the ones you want to see:

<p align="center">
  <img src="images/features/presets-shown.png" alt="The window Settings for built-in presets: a list of charts with a tick box each, and the buttons Export list, Import list, Apply and save, and Close" width="700">
</p>

**For a verification**, not every chart can answer every question. Set **Run type**
to **Verification** and press **Which presets can be used for verification?** in the
presets box. The window lists every preset with the number of values its chart can
answer. A dot marks the charts made for this job. Click one to see what it can and
cannot answer, and double-click to load it:

<p align="center">
  <img src="images/features/presets-for-verification.png" alt="The window Which presets can be used for verification: a table of presets with patches, pages and the number of metrics each can answer. A dot marks charts made for verification" width="860">
</p>

## Printing

A profiling chart must reach the printer without any colour correction.

- **macOS.** ChromIQ opens the normal print dialog and tells macOS that it
  manages the chart's colours itself. If you switch **Use default macOS printer
  dialog** off in Preferences, ChromIQ sends the chart straight to the printer
  queue.
- **Windows.** The tab shows where your printer's brand hides its colour adjustment,
  and ChromIQ reminds you of it once more before the normal print dialog opens. There
  you switch it off. The
  chart is printed at exactly 100 % size. If you switch **Use default Windows
  printer dialog** off, a PostScript printer gets the chart directly, without its
  driver. Most home and photo inkjets do not understand PostScript. They still
  get an RGB chart through the Windows dialog, and ChromIQ refuses CMYK and
  multi-ink charts there, because the driver would change their colours.
- **Linux.** There is no print dialog. ChromIQ sends the chart to CUPS, past the
  driver's colour correction.

You can also print in another program: choose **In another application** on the
Print Chart tab. When ChromIQ prints without the system's dialog, as it always does on
Linux, it first shows a summary with the paper size and orientation. **Clear Print
Queue** helps when a job is stuck.

## Measuring

The chart of the current run is loaded by itself. Press **Start Measurement**; the
box at the top left names the strip or patch to read next, and the preview marks it. How
to hold and move the instrument is explained in
[the step by step guide](printer-profile.md#3-measure-it).

**The box** also tells you how the last reading went. A coloured edge on its left means
that it is your turn. The icon at its top right makes it large, so that you can read it from
a distance. The line below it opens the settings of this measurement; they are locked
until it has ended. If you tick **Pause after each page so I can check it** in
**Preferences → Measurement**, the box says after each page which strips are worth a second
look, before you go on.

**What a patch shows** once it is read is set under **Live preview → Each patch
shows**. Usually it is split: one half the expected colour, the other the measured
one. With **Show patch values on hover** ticked, the numbers appear when you point
at a patch:

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../readme/3-expected-and-measured-dark.png">
    <img src="../readme/3-expected-and-measured-light.png" alt="Enlarged part of the preview: patches divided by a diagonal, a strong colour above and a softer one below. Beside them a card for one patch with the expected and the measured values, and the difference between the two" width="700">
  </picture>
  <br><sub>An enlarged part of the preview.</sub>
</p>

The expected colour is an estimate until there is a profile, and so is the difference
between the two. A difference alone does not mean that a reading is wrong.

- **When you read by hand, every strip is saved as soon as it is read.** You can
  stop and continue later. This is so with ChromIQ's own reading engine, which is
  the default for reading by hand.
- **With the original `chartread`** (untick **ChromIQ chart-reading engine** in
  **Preferences → Measurement**), the readings are written when you end the
  measurement. As soon as you have read something, **Esc**, **q** and **Stop** all ask
  whether to keep it, and **Save and stop** writes the file. If `chartread` needs a
  calibration before it can save, the window **Calibration Required** says so: put the
  instrument in place, then press **Start Calibration**.
- **After a misread**, press the button on an i1Pro, i1Pro 2, i1Pro 3, i1Pro 3
  Plus, ColorMunki, i1Studio or ColorChecker Studio once to get the strip ready
  again, then read it as usual. In the window you can also choose **Retry** or
  **Save and stop**.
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

Open **4. Build Profile**. The measurement of the current run is already chosen. In
**Guided** you can press **Build Profile** at once; the few fields there are
explained in [the step by step guide](printer-profile.md#4-build-the-profile).

**Manual** has the options of `colprof`. The ones people ask about most:

| Setting | When you would touch it |
|---|---|
| **Gamut Source** | Your photos are in a colour space other than Adobe RGB or sRGB. It tunes how colours are treated that the printer cannot reach |
| **Illuminant** and **CIE Observer** | The prints will hang under a particular light, not under normalised daylight (D50, the usual choice). D65, A, C, F5, F8 and F10 are there too |
| **FWA Compensation** | The paper has optical brighteners and looks bluish-white |
| **Viewing conditions** and gamut mapping | You know in what surroundings the print is looked at, or want a certain character for perceptual or saturation |
| **Black generation** | Only for CMYK: how much black ink is used in dark colours. Each rule is explained in plain words |

If you are not sure, leave a setting as it is.

**When it is done**, the window **Profile Built** offers the next steps:

- **Install on this Mac** (elsewhere **Install Profile**) copies the profile to the
  folder where your system looks for it.
- **← Use as Pre-conditioning** starts a second chart. ChromIQ uses the profile to
  spread the new colours evenly by how they look on your printer. This often gives a
  better second profile. It gets a run of its own, so the first one stays.
- **Check Profile Quality →** goes on to the check.

For normal work, we recommend this profile, built by ArgyllCMS `colprof`. A second
profile builder is in beta, useful above all for printers with more than four inks, see
[the ChromIQ profile engine](../../README.md#experimental-the-chromiq-profile-engine-beta).

## Checking the profile and the 3D view

Open **5. Check & Refine** and press **Analyse Profile Quality**. ChromIQ compares the
profile with your measurement and shows the colour difference (ΔE) for every patch.
If patches lie above the limit you set, it names their strips, and **← Guide Me
Through Refinement** takes you to the Measure tab to read just those again. What the
numbers mean is in [the step by step guide](printer-profile.md#5-check-the-result).

**The 3D view** on the right shows the range of colours the profile can reach (its
*gamut*), with its volume. Turn it with the mouse.

**To compare two profiles**, for example two papers, choose the second one with the
folder button beside **Compare with** and press **Run Gamut Analysis**. **Combined**
shows both shapes in one, and the sliders make one of them see-through. Below you
read how much of each lies inside the other:

<p align="center">
  <img src="images/features/two-gamuts.png" alt="The gamut view with a glossy and a matte paper: the smaller shape sits inside the larger, see-through one. Below are the two volumes and how much of each is covered by the other" width="700">
</p>

This check says how well the profile fits the chart it was made from. How well a
new print comes out is what a verification and the Measurement Report are for.

## Measurement Report

The report answers the question "how close did this print come?" It is made for
[verifications](#verification).

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../readme/7-measurement-report-dark.png">
    <img src="../readme/7-measurement-report-light.png" alt="The Measurement Report window: a list of dated measurements, the report type and the limits, and a graph of the colour difference over time" width="860">
  </picture>
</p>

Open it from the Measure tab, or from **Tools → Measurement report (accuracy &
trends)**. Tick the measurements you want in it, choose what kind of report you need
(**Report type**) and the limits it uses (**Judged against**), and press **Generate
report**. **ChromIQ default (recommended)** is a good set of limits to start with.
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
- **Arrange** the patches: drag them, or use the buttons **First**, **Earlier**,
  **Later** and **Last**.
- **Change** the colour of one patch or of many at once.
- **Combine** charts, also with patch sets from i1Profiler.
- **3D distribution…** shows all your colours as a cube, so that you can see gaps.
- **Apply / Save…** hands the chart back to Create Chart.

**New patch set…** in that window makes a whole set for you. Choose **Generate colour
sets** and tick what you need. Behind each line you see how many patches it adds:

<p align="center">
  <img src="images/features/new-patch-set.png" alt="The window New patch set: the choices Seed from targen, Paste colour values and Generate colour sets, and below the colour sets with a tick box, their numbers and how many patches each one adds" width="700">
</p>

**Show 3D Preview** in the same window, or **Tools → Show patch distribution (3D)** for
the chart you have, shows where the colours sit. Turn the cube with the mouse and look
for holes: in a hole the profile has to guess.

<p align="center">
  <img src="images/features/patch-distribution.png" alt="The window Patch distribution: a cube with one coloured dot for each of the 484 patches, spread evenly through it" width="700">
</p>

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

**Do you need this?** Probably not. Many photo printers have six or more inks but
still take RGB values, and the driver mixes the inks. Then the normal way is the right
one. A CMYK profile only makes sense if you can send ink amounts to the printer
yourself, for example through a RIP.

If you can: open Create Chart in **Manual** and choose your inks under **Device Type**,
CMYK or CMYK with extra inks such as orange, green or light cyan. Then

- set a **Total Ink Limit**, the most ink your paper can hold. The maker of the paper
  or of the RIP often names one;
- add ramps for each ink and for overprints if you want;
- use an existing profile to place the colours well.

ChromIQ saves such a chart as a TIFF with one channel per ink, and as a vector PDF if
you want. The preview can show each ink by itself. Print the chart without any colour
correction, measure it as usual, and choose the **black generation** when you build.

`colprof` builds profiles for up to four inks. Building one for more inks needs
the [beta engine](../../README.md#experimental-the-chromiq-profile-engine-beta).

## Runs, verifications and calibration

A project belongs to one printer and paper. The bar above the tabs says which part of
it you are working on: **Profile run** says *which attempt*, and **Run type** says
*what you are doing with it*.

<p align="center">
  <img src="images/features/run-type.png" alt="The bar above the tabs with Profile run set to Run 1 (overwrite). The list Run type is open and offers Profiling and Verification" width="700">
</p>

| I want to ... | Profile run | Run type |
|---|---|---|
| make my first profile | leave it | **Profiling** |
| try again and keep the first profile | **New run** | **Profiling** |
| do a run over, because something went wrong | that run, *(overwrite)* | **Profiling** |
| check how accurate my prints are | the run with the profile | **Verification** |
| see whether my printer has changed since then | the run with the profile | **Verification** |
| even out the inks before I profile | greyed out, because it is for the whole project | **Calibration** |

### Runs

Each attempt at a profile is a **run**, with its own chart, measurement, settings,
description and profile, in a folder of its own. Going back to an older run brings
back the settings it was made with.

- **Run 1 (overwrite)** means that you work *in* run 1. If you generate a new chart or
  measure again, that takes the place of what was there. If the run already holds a
  measurement or a profile, **Generate Chart** first tells you what would move and asks,
  with **Cancel** preselected. The old measurement and profile go to an `old`
  folder with the date.
- **New run** starts another attempt with the settings of the current one. Use it to
  try the same paper again with other settings. For another paper, make a new project.
  The run is made when you press **Generate Chart**, not before.
- **Duplicate** copies a run with its chart, measurement and profile, so that you can
  try something without touching the original.
- **Restore Used Chart** brings back the chart a run was measured with, if you have
  changed it since.
- **The trash can** moves a run to the Trash.

**A better second profile** can be made in two ways. If the check names strips that
were misread, read just those again *in the same run*. If you want a finer profile,
use **← Use as Pre-conditioning**, which starts a *new run*.
[Both ways, step by step](printer-profile.md#make-it-better-refining).

### Verification

A verification checks a finished profile with a new print. The check in Check & Refine
only looks at the sheet the profile was made from; this one shows what comes out of
your printer now.

1. Choose the run with the profile, and set **Run type** to **Verification**.
2. Choose **FROM PROFILE GAMUT** at the top of Create Chart, if it isn't chosen
   already. ChromIQ takes colours from its own
   fixed list that your profile says it can print, adds the eight corners of the RGB
   cube, and works out through the profile what to send for each. So the chart asks
   only for what the profile promises, and measures whether it keeps its word. This is
   the check we recommend for everyday use. Press **Generate Chart**.
3. Print it on the same paper with the same settings. The profile is already worked
   in, so ChromIQ sets **Colour** to **Raw** by itself.
4. Let it dry, measure it, and open the [Measurement Report](#measurement-report).

<p align="center">
  <img src="images/features/verification-chart.png" alt="The Create Chart tab with Run type Verification and FROM PROFILE GAMUT chosen: the number of colours to test on the left, the finished chart on the right" width="860">
</p>

You can also check with an ordinary chart: choose **Manual**, take a chart or a preset,
and print it with **Colour** set to **Through the profile**. Or print a chart from your
own photo program with your profile, to test the whole way your photos take. The
Dictionary under **?** compares the three.

Each verification is kept with its date, and it never changes the profile. Repeat it
every few weeks or months with the same chart, and the report shows as a graph whether
your printer drifts.

### Calibration

A **profile** describes what your printer does. A **calibration** changes it: it evens
out each ink, so that the printer answers the same way next month as it does today.
You make it *before* the profile.

**Do you need it?** Nearly everyone who prints photos through the normal printer driver
does not. It is for printers that you drive through a RIP (special print software) with
their real inks, or whose output changes over time and has to be brought back to the same
state.

**One question first: who applies the calibration when you print?**

- **The profile does it.** Choose this if you print through a normal printer driver, and
  also if you do not know.
- **The printer or RIP does it.** Choose this only if its manual says that you can load a
  calibration (or *linearisation*, another word for it), and you will really load it there.

Then:

1. Tick **Enable calibration options** in **Preferences → General**. The list **Run
   type** now also offers **Calibration**, and tab 4 is called **Calibration &
   Profiling**. Guided is put away while the option is on.
2. Set **Run type** to **Calibration**. Generate the chart, print it and measure it,
   like any other.
3. On tab 4, press **Create Calibration File**.
4. Set **Run type** back to **Profiling** and go to Create Chart. Under **Expert Options**
   you find **Printer calibration**. ChromIQ has filled in the file, but has switched
   nothing on. If the profile applies the calibration, choose **Apply & embed (-K)**. If the
   printer or RIP does it, choose **Embed only (-I)**, and load the file there before you
   print.
5. Print and measure this chart, and build the profile.
6. Only if you chose **-K**: press **Apply Calibration** and install the new profile it
   makes, `calibrated.icc`. Without this step the colours of your prints are off. With
   **-I**, leave this step out, or the colours are corrected twice.

A project has one calibration, and all its runs share it. Every profile records which
one it was made with.

**When the printer has changed a little,** you can keep your profile: print and measure the
calibration chart again, and choose the mode **Re-calibrate** on tab 4. Then apply the new
file to your profile, or load it into the printer or RIP. Inks of another kind, or a new
**Initial calibration**, need a new profile as well. For another paper, make a new project,
with a calibration of its own.

The help behind the (i) button on tab 4 explains every step. The work is done by
ArgyllCMS's `printcal` and `applycal`.

## Tools

The **Tools** button, the little case at the top right of the window, opens a list of
windows for single jobs:

<p align="center">
  <img src="images/features/tools.png" alt="The open Tools menu, with the groups Measurements, Charts and patch sets, Scanner and camera, i1Profiler interchange and Profiles" width="330">
</p>

**Measurements**

| Tool | What it is for |
|---|---|
| Read single patches | Measure one colour at a time: a paper, a wall, a print, a screen, or the light in your room |
| Average measurements | You read the *same* chart several times. The average is steadier than one reading |
| Merge measurements | You measured *different* charts for one printer and paper. Together they give the profile more to work with |
| Inspect a measurement | Look into a measurement file: what is in it, and how it was made |
| Measurement report (accuracy & trends) | [How close did the print come?](#measurement-report) |

**Charts & patch sets**

| Tool | What it is for |
|---|---|
| Edit / create chart patch set | [Choose the colours of a chart yourself](#design-your-own-chart) |
| Show patch distribution (3D) | See where the colours of your chart sit, and where there are gaps |

**Scanner & camera**

| Tool | What it is for |
|---|---|
| Create scanner or camera target | The files a scanner or camera profile needs beside a chart you printed and measured |
| Build profile with scanner or camera | Make a profile from a scan or photo of a chart. See [scanner profiles](scanner-profiles.md) and [camera profiles](camera-profiles.md) |

**i1Profiler interchange**

| Tool | What it is for |
|---|---|
| Convert TI1 → i1Profiler | Take a ChromIQ chart to X-Rite's i1Profiler and measure it there, for example with an i1iSis |
| Convert i1Profiler → TI3 | Bring the measurement back and build the profile in ChromIQ |
| Convert i1Profiler → TI1 | Use a set of colours from i1Profiler for a chart in ChromIQ |

**Profiles**

| Tool | What it is for |
|---|---|
| Inspect a profile | See in plain words what kind of profile a file is, and who made it |
| Verify a profile (independent check) | Test a profile with a measured chart it was not made from |
| Verify against reference | Compare a measurement with the values it should have. No profile needed |
| Create device-link profile | One fixed conversion from, say, Adobe RGB to your printer, for people who print a lot with the same setup |
| Apply a device-link to an image | Use such a conversion and save a file that is ready to print |
| Soft-proof / check an image | See on the screen roughly how a photo will look on your paper, and which of its colours the printer cannot reach |

**Instruments** has the CR30 Bluetooth report, for a CR30 that will not connect.
**Language** opens the translations, if you want to correct or add one.

## The app itself

Open **Preferences** with the button with the three sliders at the top right (`⌘,` on a
Mac, `Ctrl+,` elsewhere):

<p align="center">
  <img src="images/features/preferences.png" alt="The Preferences window on its General tab, with the groups ArgyllCMS Binaries, Neutral Patches, Behaviour, and Appearance and Language" width="760">
</p>

- **Theme** (under Appearance & Language): Light, Dark, **Neutral**, or System (Auto).
  Neutral is made of greys, for people who prefer an interface without colours while
  they judge colour. [What it looks like](../../README.md#features).
- **Language:** fourteen of them, with every message and help text. ChromIQ starts in
  the new language the next time you open it.
- **Restore last session on launch** and **Restore last active tab on launch** open
  ChromIQ where you left it.
- **The ? button** opens the help: step-by-step cards for each kind of job, a
  dictionary, and the keyboard shortcuts.
- **Stamp settings down the right edge** (Create Chart, off by default) prints the
  commands that made the chart and the ChromIQ version on the sheet.
- **Log:** ChromIQ writes down every ArgyllCMS command it runs. The
  [README](../../README.md#where-things-are) says where.
