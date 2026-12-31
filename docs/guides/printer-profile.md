# Your first printer profile, step by step

This guide takes you from an empty sheet of paper to a finished profile that you
print your photos with. You don't need to have done this before.

- [What you need](#what-you-need)
- [Before you start: Guided, Manual and the run bar](#before-you-start-guided-manual-and-the-run-bar)
- [1. Create the chart](#1-create-the-chart)
- [2. Print it](#2-print-it)
- [3. Measure it](#3-measure-it)
- [4. Build the profile](#4-build-the-profile)
- [5. Check the result](#5-check-the-result)
- [6. Print a photo with your profile](#6-print-a-photo-with-your-profile)
- [Make it better: refining](#make-it-better-refining)
- [Is it still right? Verification](#is-it-still-right-verification)
- [When to make a new profile](#when-to-make-a-new-profile)
- [Common mistakes](#common-mistakes)
- [Where to go next](#where-to-go-next)

<sub>The pictures show the real app on a Mac. The printer, the instrument and the
readings in them are simulated. ChromIQ's windows look nearly the same on Windows
and Linux; where something differs, the text says so. A few panels, such as the log
with its messages, are hidden in the pictures.</sub>

---

## What you need

- **ChromIQ and ArgyllCMS**, installed as the
  [README](../../README.md#download--install) describes.
- **Your printer**, with the inks you normally use. Print a nozzle check first:
  a missing line there would be a wrong colour in your profile.
- **The paper you want to profile.** A few sheets of the same kind, so that you
  have one to spare.
- **A measuring instrument.** This guide shows an i1Pro, i1Pro 2 or i1Pro 3, and
  the ColorMunki, i1Studio or ColorChecker Studio. For others, start with the
  [list in the README](../../README.md#what-you-need).
- **A few sheets of plain white paper**, or of the paper you profile, to lay under the
  chart while you measure.
- **Time.** Making the chart takes a moment, and so does pressing Print. Then the
  print has to dry, at least 1 hour, and with pigment inks better 24. So it is easiest to print on
  one day and measure on the next.

**Windows:** your instrument may need a driver first. Open **Preferences →
Instrument drivers…**.

## Before you start: Guided, Manual and the run bar

Most tabs have two buttons at the top, **GUIDED** and **MANUAL**. Take **Guided**.
It asks a few questions and decides the rest. **Manual** shows every setting. You can
switch over at any time. In Create Chart, the instrument and the paper come with you.
Once you have made a chart in Guided, Manual shows the settings of that chart.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../readme/9-guided-and-manual-dark.png">
    <img src="../readme/9-guided-and-manual-light.png" alt="The left side of the Create Chart tab twice: with GUIDED chosen there are a few fields and the number of patches, with MANUAL chosen there are presets and many settings" width="900">
  </picture>
  <br><sub>The same tab in Guided (left) and Manual (right).</sub>
</p>

> [!NOTE]
> **You can't see GUIDED?** Then **Enable calibration options** is switched on in
> **Preferences → General**. That option is for a special step most inkjet
> printers don't need, and with it on, the tabs open on Manual. Untick it, then click
> **GUIDED** at the top of the tab. Your projects stay as they are.

Above the tabs you see **Profile run** and **Run type**. For your first profile
leave them alone: **Run type** should say **Profiling**. What else they can do is
explained [further down](#make-it-better-refining).

---

## 1. Create the chart

The chart is a page full of small coloured squares, called **patches**. ChromIQ
knows which values it sends to the printer for each one. Once you have measured
what the printer made of them, it knows how your printer mixes colours.

On the tab **1. Create Chart**:

1. **Printer profile project name.** Use a name you will still understand in a
   year, for example the printer and the paper: *P900-Baryta*. The finished
   profile gets this name too.
2. **Instrument.** Choose the one you will measure with. It decides how large the
   patches have to be, so a chart made for one kind of instrument often doesn't
   suit another.
3. **Paper size.** The sheet you will print on.
4. **Number of pages.** Under **Calculated Patches** you see at once how many
   colours that gives you.
5. Press **Generate Chart**.

**How many pages?** With an i1Pro, one A4 page holds about 500 patches. ArgyllCMS
gives
[400 to 1000 as the minimum for a printer that takes RGB values](https://www.argyllcms.com/doc/Scenarios.html),
which is what normal photo printers do. ChromIQ's own advice:

| Pages (i1Pro, A4) | Good for |
|---|---|
| 1 | trying it out, casual profiles |
| 2 to 3 | everyday photo printing |
| 4 or more | demanding work, difficult papers |

The ColorMunki family needs much larger patches, so far fewer fit on a page: a
chart we made for the ColorMunki on A4 has 105. Plan more pages with these instruments,
and look at the number under **Calculated Patches**.

The finished page appears in the preview on the right. That it looks like
confetti is right: ChromIQ mixes the colours on purpose, because that gives better
measurements. The thin bars between the patches help the instrument to tell one
patch from the next. Each column under a letter is one
**strip**: the patches you will read in one movement, from top to bottom.

## 2. Print it

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../readme/2-print-chart-dark.png">
    <img src="../readme/2-print-chart-light.png" alt="The Print Chart tab: instructions on the left, the page that will be printed on the right" width="760">
  </picture>
</p>

This is the most important step. The chart must reach the printer **without any
colour correction**. If the driver "improves" the colours, you measure the driver
instead of the printer, and nobody can see that later from the profile.

On the tab **2. Print Chart** press **Print All Pages**.

**On a Mac** the normal print dialog opens. Choose

- your printer and the paper size of the chart,
- the **media type** that fits your paper. If you are not sure, the paper maker's
  website usually says which one to take,
- the **quality** you will later use for your photos.

You don't have to change any colour setting there: ChromIQ tells macOS that it looks
after the colours itself. After printing, the tab says what the printing system has
noted for the job.

**On Windows** ChromIQ first reminds you of the driver's colour management. Then the
normal print dialog opens. Choose printer, paper, media type and quality in the same way. **Here you also switch the printer's own colour
correction off.** The wording depends on the brand and the model, and ChromIQ shows
it on the tab. For example:

| Brand | Where to look (from ChromIQ's own notes) |
|---|---|
| Canon | **Main → Color/Intensity: Manual → Set… → Matching → Color Correction: None** |
| Epson SureColor P700, P900 | **Main → Mode: Off (No Color Adjustment)** |
| HP | **Color → Application-Managed Colors** |
| Others | look for "No Color Management", "Off" or "Application Controlled" |

ChromIQ prints the chart at exactly 100 %, so choose a paper size it fits on.

**On Linux** there is no print dialog. You choose the settings on the tab, ChromIQ shows
a summary to confirm, and then sends the chart to the printer directly.

**In another program:** choose **In another application** on the tab. Print at 100 %
there, without "fit to page", and with every colour correction off.

> [!TIP]
> **Write down the media type and the quality.** The profile is valid only for this
> combination, and you will need it for every photo. The run description in Create
> Chart is a good place.

**Let it dry**, flat and not in a stack, for at least 1 hour before you measure it.
With pigment inks, 24 hours give the most accurate result.
The colours still change while the ink dries.

**Did it work?** Look at the sheet before you measure it:

- The page is complete, and nothing is cut off or shrunk.
- There are no light stripes across the patches. If there are, clean the print head
  and print again.
- There are no scratches, fingerprints or drops.
- The colours look different from the screen, perhaps duller. That is normal: there
  is no profile yet.

You cannot see from the sheet whether a colour correction was still on. If you are
unsure, check the settings again now. It is cheaper than measuring twice.

## 3. Measure it

Lay the dry chart on a few sheets of plain white paper, or of the same paper. One
sheet is often not enough: a coloured or dark table can shine through and change every
reading. On the tab **3. Measure** press **Start
Measurement**.

### Calibrate the instrument

First ChromIQ asks you to calibrate. The instrument measures its own white
reference, so that it knows what white is.

**i1Pro, i1Pro 2, i1Pro 3:** put it on its base, over the white tile. On an i1Pro or
i1Pro 2, the slider of the base must be in the position for the white tile.

<img src="images/printer-profile/calibration-i1pro.png" alt="The window Calibration Required for an i1Pro: place it on its calibration base, over the white tile" width="460">

**ColorMunki, i1Studio, ColorChecker Studio:** turn the dial to the small gear. The white
reference is built in.

<img src="images/printer-profile/calibration-colormunki.png" alt="The window Calibration Required for a ColorMunki, with a drawing of the dial turned to the small gear" width="520">

Press **Start Calibration** and wait a few seconds. Then ChromIQ tells you how to go
on:

**i1Pro family:**

<img src="images/printer-profile/ready-i1pro.png" alt="The window Calibration Complete, How to Measure, for an i1Pro: place it before the first patch, hold the button, slide when you hear the beep" width="480">

**ColorMunki family:**

<img src="images/printer-profile/ready-colormunki.png" alt="The window Calibration Complete, How to Measure, for a ColorMunki: turn the dial to the measurement position, hold the side button, slide along the strip" width="560">

### Read a strip

1. **See which strip comes next.** The box at the top left of the tab names it, and a
   small triangle in the preview points to it. The box also tells you how the last strip
   went. Click the icon at its top right to make it large, so that you can read it from a
   distance.
2. **Put the instrument on the white paper just before the first patch**, not on the
   first patch and not on the letter.
3. **Press the button and keep it pressed.** Wait for the beep: the instrument needs
   a moment before it can read.
4. **When you hear the beep, slide along the strip** in one smooth movement, at an
   even speed.
5. **Go on until you are on white paper again**, then let go.

A ruler as a guide helps you to stay on the strip. ArgyllCMS suggests
[a plastic one](https://www.argyllcms.com/doc/instruments.html) for the ColorMunki.

**How fast?** Slowly enough that every patch is seen several times. An even speed
matters more than the exact speed. If a strip was fine but read very quickly,
ChromIQ can tell you so and offers to read it again.

<p align="center">
  <img src="images/printer-profile/measuring.png" alt="The Measure tab during a measurement: a box at the top left names the strip to read next and says how the last one went. In the chart, the strips on the left are done, a triangle marks the next one, and the line above the chart shows the progress in per cent" width="860">
  <br><sub>In the middle of a measurement. The box and the triangle show the next strip, and the line above the chart how far you are.</sub>
</p>

> [!TIP]
> **Would you rather see the chart as it lies in front of you?** Click the small round button
> with the two sheets, in the corner of the preview. The strips then lie across, as on the
> ruler board. Only the picture turns, and ChromIQ remembers your choice.

### When a strip fails

This happens to everybody, and nothing is lost.

<p align="center">
  <img src="images/printer-profile/strip-read-failed.png" alt="The window Strip Read Failed with the reason and the buttons Retry, Skip Strip and Save and stop" width="620">
</p>

The window says what probably went wrong. Press the **button on the instrument once**
(or click **Retry**), and read the same strip again as usual.

### What the preview tells you

When a strip has been read, each of its patches is split in two: one half shows the
colour ChromIQ **expected**, the other the colour you **measured**. Point at a patch
with the mouse to see the numbers.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../readme/3-expected-and-measured-dark.png">
    <img src="../readme/3-expected-and-measured-light.png" alt="Enlarged part of the preview: patches divided by a diagonal, a strong colour above and a softer one below. Beside them a card for one patch with the expected and the measured values, and the difference between the two" width="760">
  </picture>
  <br><sub>An enlarged part of the preview. Above the diagonal: expected. Below: measured.</sub>
</p>

**The two halves are allowed to differ.** For a new printer and paper, ChromIQ can
only estimate what will come out, so the difference in the box is an estimate too.
Matte paper in particular prints strong colours more softly than a screen shows them.
How your printer really prints them is what the profile will describe.

What should make you look twice is a patch that is *completely* different while its
neighbours are fine. ChromIQ outlines suspicious patches:

| Outline | Meaning |
|---|---|
| **red** | may be a misread. Read the strip again |
| **yellow** | the difference is real, for example because reading it again gave the same colour. Keep it |
| **green** | it was a misread, and reading it again put it right |

<p align="center">
  <img src="images/printer-profile/red-outline.png" alt="Enlarged part of the preview: among many patches whose two halves are similar, one is outlined in red because its halves differ clearly" width="520">
  <br><sub>An enlarged part of the preview, with one patch that was misread.</sub>
</p>

Measure the whole chart first. ChromIQ looks again after every strip, so a red outline
can disappear by itself. Then read the strips again that still have red patches: click
the strip in the preview, or go back with the key **b**.

### Take a break

You don't have to finish in one go. With ChromIQ's normal settings, every strip is
saved as soon as it is read.

1. Press **Stop**. ChromIQ asks *Keep what you have measured so far?*
2. Choose **Save and stop**. (**Discard and stop** keeps nothing of this session: its
   file moves to a folder named `old`. **Keep measuring** closes the window, and you
   carry on.)
3. Later, open the project again. ChromIQ tells you that the chart already has a
   measurement. Make sure that **Refine / resume this measurement** is ticked, and press
   **OK**. Without the tick, a new measurement replaces the old one.
4. The button now says **Continue Measurement**. Press it. ChromIQ shows which strips
   are still missing.

If you have chosen ArgyllCMS's original `chartread` in the Preferences, your readings
are written only when you choose **Save and stop**. **Esc** and **q** ask the same
question as **Stop**.

### The last strip

<p align="center">
  <img src="images/printer-profile/all-strips-read.png" alt="The window All Strips Read with the buttons Go to Build Profile Tab, Re-read Individual Strips and Close" width="560">
</p>

Are there patches with a red outline? Then choose **Re-read Individual Strips**
first. Otherwise go on with **Go to Build Profile Tab**.

## 4. Build the profile

<p align="center">
  <img src="images/printer-profile/build-profile.png" alt="The Build Profile tab in Guided: the measurement is already chosen, with fields for the description, the media surface and the gamut source" width="860">
</p>

Your measurement is already there. For a first profile you can press **Build
Profile** straight away. If you want to look at the fields:

- **Profile Description** is the name that Photoshop and other programs show in
  their lists. Printer, paper and date work well.
- **Media Surface** says whether the paper is glossy or matte. It is a note inside
  the profile.
- **Gamut Source** is the colour space your photos are in. It decides how colours
  are treated that your printer cannot print. The setting already there is meant for
  Adobe RGB and also suits sRGB photos.

Building takes from under a minute to several minutes, depending on the number of
patches, the settings and your computer.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../readme/4-profile-built-dark.png">
    <img src="../readme/4-profile-built-light.png" alt="The window Profile Built, with buttons to install the profile, to use it as pre-conditioning and to check its quality" width="680">
  </picture>
</p>

**Install on this Mac** (elsewhere: **Install Profile**) copies the profile to the
folder where your system and your programs look for it. Programs that are already
open often have to be started again before they list it.

## 5. Check the result

Press **Check Profile Quality →** in that window, or open **5. Check & Refine** and
press **Analyse Profile Quality**.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../readme/5-check-result-dark.png">
    <img src="../readme/5-check-result-light.png" alt="The window Profile Quality Assessment: the grade Excellent, the average and the largest colour difference, and what to do next" width="680">
  </picture>
  <br><sub>A simulated printer is very well behaved. With a real one, expect higher numbers.</sub>
</p>

**What is ΔE?** Say "delta E". It is the difference between two colours as one
number. 0 means the same. As ChromIQ's own help puts it: below about 1 you cannot
see a difference, and between 2 and 4 you can when the two are side by side. ΔE00 is
the newer formula for it, which fits the eye better.

**What ChromIQ's grades mean.** It looks at the average and at the largest
difference, and the worse of the two decides:

| Grade | Average ΔE below | Largest ΔE below |
|---|---|---|
| Excellent | 1 | 3 |
| Good | 2 | 5 |
| Acceptable | 4 | 8 |
| Needs Work | anything above | anything above |

These are ChromIQ's own steps, not a standard. For comparison, ArgyllCMS
[writes](https://www.argyllcms.com/doc/Scenarios.html) that an average of 5 or less
and a maximum of 15 or less is normally to be expected, and that something is
seriously wrong if the errors are much larger.

**What the check can and cannot say.** It compares the profile with the readings it
was made from. So it finds misread strips very well. It cannot find a colour
correction that was on while you printed, because then the readings and the profile
are wrong in the same way. The best test for that is a print:

## 6. Print a photo with your profile

Take a photo you know well, with skin, a grey and a few strong colours. Now the rule
from step 2 is turned round: **your program does the correcting, with your profile,
and the printer's own correction stays off.** If both do it, the colours are
corrected twice.

Use the **same paper, media type and quality** as for the chart. The names below can
differ a little between versions. On a Mac, the printer's own colour setting may be
greyed out as soon as your program manages the colours. That is fine: then there is
nothing to switch off.

**Photoshop:** in **File → Print**, under **Color Management**, set **Color
Handling** to **Photoshop Manages Colors** and choose your profile as the **Printer
Profile**. Switch colour management off in the printer's own settings.
[Adobe's page about it](https://helpx.adobe.com/photoshop/desktop/print/print-with-color-management.html)

**Lightroom Classic:** in the **Print** module, in the **Print Job** panel under
**Color Management**, open **Profile**. If your profile isn't in the list, choose
**Other…** and tick it. Switch colour management off in the printer's own settings
here too.
[Adobe's page about it](https://helpx.adobe.com/lightroom-classic/desktop/print-photos/print-job-options-settings.html)

**Another program:** look in its print window for a *printer profile* or *output
profile*. A program without such a choice cannot use your profile directly.

**Rendering intent** decides what happens to colours the printer cannot reach.
**Perceptual** squeezes all colours a little so that the transitions stay smooth.
**Relative** keeps the colours that fit as they are and moves only the others. Both
are fine for photos: try both with a very colourful picture. If your program offers
**Black Point Compensation**, it fits the darkest black of the photo to the darkest one
your paper can show. You can leave it as your program sets it.

Compare the print with the picture in good light, and remember that your screen is
only as right as its own profile.

---

## Make it better: refining

There are two ways, and they do different things.

### Read a few strips again

If some patches are above the limit, the check names their strips:

<p align="center">
  <img src="images/printer-profile/check-result-refine.png" alt="The window Profile Quality Assessment naming strip H, with patch H5 standing out from the rest, and the button Guide Me Through Refinement" width="680">
</p>

In this example a single misread patch out of 484 turned *Excellent* into *Acceptable*. Press
**← Guide Me Through Refinement**. ChromIQ takes you to the Measure tab and
leads you through just those strips. The new readings replace the old ones, and then
you build the profile again. This is the right way when a strip was misread.

If a patch comes out the same the second time, the reading was right. The printer
simply does something there that is hard to describe.

### A second chart, made with the first profile

**← Use as Pre-conditioning** starts a new chart. ChromIQ uses your first profile to
spread the new patches evenly *by how the colours look* on your printer, not by
their numbers. This often gives a better second profile. You print, measure and build
once more.

It gets a **new run**. A run is one attempt at a profile, in a folder of its own, so
your first profile stays as it is.

### What "Profile run" does

| In the list **Profile run** | What happens |
|---|---|
| **Run 1 (overwrite)** | You work in run 1. A new chart or measurement takes the place of the old one. If the run already holds a measurement or a profile, **Generate Chart** first tells you what would move and asks. **Cancel** is preselected, and nothing happens until you agree. The old measurement and profile go into a folder named `old`, with the date |
| **New run** | You start another attempt with the same settings. The folder is made when you press **Generate Chart** |

**An example.** You have a good profile and want to know whether three pages are
better than one. Choose **New run**, set three pages, generate, print, measure and
build. Now you have two profiles for the same paper. To compare them, print and measure one
more chart, without a profile and different from both, and check both profiles against
it with **Tools ▸ Verify a profile (independent check)**. Nothing of run 1 has changed.

## Is it still right? Verification

The check in step 5 uses the readings the profile was made from. A **verification**
is a harder test: it prints *new* colours *through* your profile and measures how
close they come. Do it once after building, and again after a few months.

1. Set **Run type** to **Verification**.

   <img src="images/features/run-type.png" alt="The list Run type is open and offers Profiling and Verification" width="640">

2. Choose **FROM PROFILE GAMUT** at the top of Create Chart, if it isn't chosen already.
   It is the check we recommend for everyday use. *Gamut* means all the colours your printer can reach on this paper.
   ChromIQ picks colours your profile says it can print, and works out what to send
   for them. So a difference really is an error, and not just a colour no printer
   could make. Press **Generate Chart**.

   <img src="images/features/verification-chart.png" alt="The Create Chart tab with Run type Verification and FROM PROFILE GAMUT chosen, and a finished verification chart in the preview" width="860">

3. Print it with **the same paper, media type and quality**. The profile is already
   worked into the chart, so ChromIQ sets **Colour** to **Raw** by itself. Let it dry
   and measure it as before.
4. Open **Tools → Measurement report (accuracy & trends)**. The report says how close
   the print came, marks each value, and draws a graph once you have several.

Each verification is kept with its date. It never changes your profile or the
measurement it was made from. The report itself is explained in
[Everything ChromIQ can do](features.md#measurement-report).

**And Calibration?** That is the third run type. You see it only when **Enable
calibration options** is switched on, and most people with an inkjet don't need it.
[What it is for](features.md#calibration).

## When to make a new profile

Make one when something changes that the profile describes:

- another paper, even from the same maker,
- another ink, or refilled cartridges from another source,
- another media type or quality in the print settings,
- another printer, even of the same model.

**For another paper, make a new project**, so that each paper keeps its own name and its
own files. A **new run** is for trying the same paper again with other settings.

If nothing has changed but the prints look different, run a nozzle check first. Then
print a [verification](#is-it-still-right-verification). If its numbers are clearly
worse than last time, it is time for a new profile. Your old one stays in the project.

## Common mistakes

| What happened | What to do |
|---|---|
| The printer's colour correction was on while the chart was printed | Print the chart again with it off, then measure again. Working on the profile doesn't help |
| Colours are too strong, too dark or have a cast when you print photos | Often the colours are corrected twice: once by the program and once by the driver. Switch the driver's correction off |
| Chart and photo were printed with different media types | Use for photos exactly what you used for the chart |
| The chart was measured too early | Let it dry and measure it again |
| The chart lay on a dark or coloured table | Lay a few sheets of plain white paper under it and measure again |
| Many strips fail | Go slower and more evenly, start on white paper before the first patch, and use a ruler |
| The profile isn't in the list of your program | Install it with **Install Profile** and restart the program |
| Guided has disappeared | Untick **Enable calibration options** in Preferences → General, then click **GUIDED** at the top of the tab |

More help is in the [README](../../README.md#troubleshooting) and in the
[FAQ](../FAQ.md).

## Where to go next

- [Ready-made charts](../../README.md#ready-made-charts), if you don't want to think
  about pages and patches.
- [Everything ChromIQ can do](features.md): the report, your own charts, comparing
  profiles, the tools.
- [Profile a scanner](scanner-profiles.md) or [a camera](camera-profiles.md).

Did something in this guide not match what you saw? Please
[tell us](https://github.com/itsab1989/ChromIQ/discussions). Thank you, and enjoy
your prints.
