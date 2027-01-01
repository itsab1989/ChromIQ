# M0, M1 and M2 from an X-Rite i1Pro 2: the dual scan, step by step

This guide shows how to measure a chart by hand with the **dual scan** of an X-Rite i1Pro 2, from
installing ChromIQ to the finished profile. You do not need to know ChromIQ or ArgyllCMS. If you
also have X-Rite's i1Profiler, [a section of its own](#9-the-same-sheet-in-chromiq-and-in-i1profiler)
shows how to measure the same printed sheet in both programs and compare them.

Several people have used the dual scan with their own i1Pro 2, and where the same sheets were
measured in both programs, M1 and M2 came very close to those of i1Profiler. Some parts are new in
ChromIQ 4.3.137 and have so far run with a simulated instrument only: please read
[Honest limits](#honest-limits) too.

> The pictures in this guide were made with the real ChromIQ app in a real window, but with a
> **simulated instrument**: the readings are invented, and so are the "suspected misreads" (patches
> with a frame) in some of them. The paths in the pictures were shortened to `~/ChromIQ/...`.

**The short way**, if you know ChromIQ: make a chart for the i1Pro, print it, choose **MANUAL** on
the Measure tab, tick **"Spectral filter type (-F)"**, choose M1 or M2 and press **START
MEASUREMENT**. ChromIQ then guides you through two passes for each strip.

## What the dual scan is, and what it is for

M0, M1 and M2 are three ways of measuring the same colour. They differ only in how much
ultraviolet (UV) light reaches the paper:

* **M0** is what the instrument's own lamp gives. Until now this was all an i1Pro 2 gave ChromIQ.
* **M1** adds the amount of UV that daylight has (the ISO 13655 condition for D50).
* **M2** leaves the UV out altogether ("UV cut").

They matter for papers with optical brighteners, which glow blue under UV light. On such paper
the three conditions give noticeably different numbers, and a profile made from the condition
that matches how your prints will be viewed can be the better one.

An i1Pro 2 has a small UV light beside its lamp. X-Rite's own software uses it to read each strip
a second time. With the dual scan, ChromIQ does the same: it reads every strip twice, first
as usual with the lamp, then once more over the same strip with the UV light, and works out M1
and M2 from the two readings and the data X-Rite stored in your instrument at the factory.
ChromIQ does this itself: you do not need i1Profiler or a licence for any X-Rite software.

## What you need

* An **X-Rite i1Pro 2** (ArgyllCMS calls it the "Eye-One Pro Rev E"), with its **white
  calibration tile** and its **position ruler** (the guide the instrument slides along when you
  read a strip). **The dual scan by hand needs the ruler**: ChromIQ matches the two passes patch
  by patch with the instrument's position readings. Without the ruler, ChromIQ measures M0 only.
* **ChromIQ 4.3.137 or newer** and **ArgyllCMS** (step 1). Both are free.
* A printer and one sheet of A4 or Letter paper. A paper that looks very white is the most
  interesting one: it probably has optical brighteners.

Which instruments cannot do it:

* The **first i1Pro** (ArgyllCMS: Rev A, B or D; also sold as the EFI ES-1000) has no UV light.
* Some **OEM i1Pro 2** units, such as an EFI ES-2000, were built without the UV light (ArgyllCMS
  names the part number EO2-XR-UF for them), and some units may lack the factory data the dual
  scan needs. You do not need to find out which kind yours is: choose "i1Pro 2" for it all the
  same. ChromIQ notices it by itself at the start of the measurement or at the calibration, and
  such an instrument then measures as always, without the dual scan (so without M1 and M2). The
  Measure log says why.
* The **i1Pro 3** and **i1Pro 3 Plus** need no dual scan: they can measure M1 and M2 directly.
  ChromIQ keeps all three from one pass when "X-Rite i1Pro 3:" in the group "Save M0, M1 and M2" of
  **Preferences > Measurement** is set to "Always". If you used an earlier version, it may still say "Off".

Not available with the dual scan: **"High resolution spectral mode (-H)"** (the instrument's
factory data for M1 and M2 is given only at 10 nm steps). Switch it off before a dual-scan
measurement: with it on, ChromIQ does not start the measurement and says why.

## 1. Install or update ChromIQ

If you already have ChromIQ, update it as usual. Your settings and projects stay as they are.

If ChromIQ is new to you, follow [Download & install](../README.md#download--install) on the start
page. In short:

* **Mac:** the easiest way is [Homebrew](https://brew.sh). If you have it, type
  `brew install --cask itsab1989/chromiq/chromiq` in Terminal: this installs ChromIQ and ArgyllCMS. If you
  install ChromIQ by hand, macOS asks you once to allow the app, and you install ArgyllCMS yourself. The
  start page says how for both.
* **Windows:** download the ZIP for your PC, choose **Extract All…** and start `ChromIQ.exe`. If
  Windows shows a blue warning, choose **More info**, then **Run anyway**. Then install ArgyllCMS as the
  start page describes.
* **Windows, the driver:** ArgyllCMS cannot use X-Rite's own driver for the i1Pro 2. Connect the
  instrument, open **Preferences > General > ArgyllCMS Binaries > Instrument drivers…** and click
  **Install Driver**. Accept the Windows prompt, unplug the instrument, plug it in again and click
  **Check again**. While the instrument uses that driver, i1Profiler may no longer see it.
  [The FAQ](FAQ.md#measuring-instruments) shows how to switch back and forth. A Mac needs no driver.

When ChromIQ starts for the first time, the window **Welcome to ChromIQ** opens. You can simply close it.

## 2. The setting

You do not have to switch anything on: choose M1 or M2 on the Measure tab (step 6), and the dual
scan runs. It is no longer a beta option. **If ChromIQ is new to you, leave the setting as it is.**

If you want it to work differently, open **Preferences** (the icon with the sliders at the top right of
the window) and choose **Measurement** there. In the group **"Save M0, M1 and M2"**, the list beside **"X-Rite i1Pro 2:"** has three
choices. Where ChromIQ names this setting, it says "Save M0, M1 and M2: X-Rite i1Pro 2".

* **"Only when M1 or M2 is chosen"** (the default): the condition you choose on the Measure tab
  decides. With M0 chosen, each strip is read once and only M0 is saved. With M1 or M2 chosen,
  each strip is read twice, and M0, M1 and M2 are all saved. Keep in mind that a chart measured
  with M0 chosen has no M1 or M2, and you cannot add them later without measuring the chart again
  as a new measurement.
* **"Always"**: every strip is read twice, and M0, M1 and M2 are saved, whatever condition you
  choose on the Measure tab.
* **"Off"**: no new measurement is a dual scan. M1 and M2 you have already measured stay usable,
  and a measurement started as a dual scan can still be continued as one.

If you used the beta: "Always" is kept for you when you had chosen "always" there. In every other
case the setting starts at "Only when M1 or M2 is chosen".

Below it, **"Instrument for the dual scan:"** shows what ChromIQ remembers about your
instrument: "Ask before the next measurement" (nothing remembered yet), "i1Pro 2", or "Another
instrument (not an i1Pro 2)". You can change it here at any time. The ⓘ beside the setting
explains everything in more detail.

![Preferences > Measurement with the group "Save M0, M1 and M2": the settings for the i1Pro 3 and the i1Pro 2, and "Instrument for the dual scan:"](i1pro2_dual_scan/01-preferences.png)

## 3. The chart: ready-made, or your own

### The easy way: open the test project

We have made a project with a finished chart for you, one for A4 and one for Letter, one page each. It works for
everything in this guide, also if you want to measure the same sheet in i1Profiler later.

1. Download [ChromIQ-dual-scan-test-project.zip](https://github.com/itsab1989/ChromIQ/raw/assets/dual-test-project/ChromIQ-dual-scan-test-project.zip) and unpack it.
   On a Mac, double-click it. On Windows, right-click it and choose **Extract All…**.
2. In ChromIQ, click **Open Project**, the first icon at the top left of the window.
3. Go to the unpacked folder (usually in **Downloads**) and open the folders inside it until you see
   `Dual-Scan-Test-A4` and `Dual-Scan-Test-Letter`. Open the one that fits your paper and choose the file
   `project.json`. Windows may show it as just `project`, with the type "JSON".
4. ChromIQ says that the project is outside your working folder. Press **COPY IT INTO MY WORKING
   FOLDER**, then **CONTINUE**. Now you can delete the download.
   Your copy is in the folder `ChromIQ` in your home folder: on a Mac `/Users/<your name>/ChromIQ`, on
   Windows `C:\Users\<your name>\ChromIQ`. This guide writes it as `~/ChromIQ`. The quickest way there: in
   the small folder line below "Profile run" at the top of the window, click the last name. It opens the
   folder of the run.
5. On the right you see the sheet: 22 strips (A to V) of 30 patches on A4, or of 28 patches on Letter. Go on
   with [step 4](#4-print-it).

![Print Chart with the test project for A4 opened](i1pro2_dual_scan/21-test-project.png)

The chart has many light tints and greys, because that is where M1 and M2 differ most on paper with optical
brighteners. No colour is on it twice. Its layout is like that of two A4 sheets that a tester has read in ChromIQ
and in i1Profiler: the same spacers, and patches of almost the same size. On A4 the strips are about 9 mm
shorter than on those sheets, and on Letter they have 28 patches instead of 30. This very chart has been checked in ChromIQ and by its files, but it has not been read with a real
instrument yet. You may be the first.

### Or make your own chart

If you want to measure your own chart in **i1Profiler** too, make it as described in
[section 9](#the-chart-for-both-programs) instead.

1. Open the tab **1. Create Chart**. **GUIDED** is chosen already.
2. **Printer profile project name:** type a name, for example your printer and paper.
   ChromIQ keeps the project in a folder `ChromIQ` in your home folder: on a Mac
   `/Users/<your name>/ChromIQ`, on Windows `C:\Users\<your name>\ChromIQ`. This guide writes it as
   `~/ChromIQ`. The quickest way there: in the small folder line below "Profile run" at the top of the
   window, click the last name. It opens the folder of the run.
3. **Instrument:** **"i1Pro / i1Pro 2 / i1Pro 3"**.
4. **Paper size:** A4 or Letter, the paper you print on. **Number of pages:** 1.
5. Press **GENERATE CHART**. After a moment you see the sheet on the right: 22 strips of 22 patches
   on A4, 23 strips on Letter. The strips run from top to bottom and are named A, B, C and so on.

![Create Chart in GUIDED after pressing Generate Chart: an i1Pro chart of one A4 page](i1pro2_dual_scan/13-create-chart.png)

## 4. Print it

1. Open the tab **2. Print Chart** and press **PRINT CURRENT PAGE**.
2. In the print dialog, choose the media type and quality that fit your paper, and the real size
   (100 %, no "fit to page"). ChromIQ sends the chart without colour management. On Windows, also
   switch the colour adjustment off in the printer driver. The yellow box on the tab says what to
   watch for on your system.
3. Let the print dry: at least 1 hour, and 24 hours for pigment inks.

## 5. First M0, one pass per strip (you may skip this)

If ChromIQ is new to you, measure the sheet once in the simplest way. You learn how a strip is read,
and you have an M0 measurement to compare with. If you skip it, go on with step 6: the dual scan
gives M0 as well.

**So that both measurements are kept,** make a second run with the same chart first. A run is a
folder in your project that holds one chart, one measurement and one profile. Click the icon
**Duplicate** at the top of the window (the small chart with a plus sign), then **DUPLICATE RUN**.
"Profile run" at the top then shows **Run 2**. Set it back to **Run 1** for this step.

![Duplicate this run? The button Duplicate run makes a second run with the same chart](i1pro2_dual_scan/14-run-duplicate.png)

1. Connect the i1Pro 2. If i1Profiler is open, quit it: only one program can use the instrument.
2. Open the tab **3. Measure**. **GUIDED** is chosen. Press **START MEASUREMENT**.
3. Put the instrument on its white tile and press **START CALIBRATION**. ChromIQ tells you when it
   is done and how to read a strip.
4. Read each strip once: put the instrument on the ruler, on the white paper before the first patch
   of the strip, hold its button, wait for the beep and slide to the white paper after the last
   patch at an even speed. Three to five seconds for a strip is a good speed.
5. After the last strip, **All Strips Read** appears. Press **CLOSE**.

## 6. Now M1 and M2: the dual scan

If you made a second run in step 5, choose **Run 2** at the top. Then:

1. On the tab **3. Measure**, click **MANUAL**.
2. Under **Additional Options**, tick **"Spectral filter type (-F)"** and choose
   **"M1: D50 daylight (with UV)"**.
3. Look at the line under the log: it says **"Dual scan: each strip is read twice, on the
   ruler"**. Press **START MEASUREMENT**.

![The Measure tab before START: the filter row on M1 and the dual-scan line with "Don't show this again"](i1pro2_dual_scan/02-measure-before-start.png)

### What the filter row does

The row **"Spectral filter type (-F)"** is in MANUAL only. For an i1Pro 2 it chooses
**which condition your profile is made from**: "M0: no filter (lamp as it is)", "M1: D50
daylight (with UV)" or "M2: UV cut (no UV)". With an i1Pro 2 it is not sent to the instrument
(an i1Pro 2 has no filter ArgyllCMS could switch); ChromIQ records your choice. With the row
switched off, the profile is made from M0. With **"Only when M1 or M2 is chosen"** (step 2), this
row also decides whether the dual scan runs: M0 = one pass per strip, M1 or M2 = two passes. GUIDED
has no such row: it then reads one pass per strip and keeps M0 only, so measure in MANUAL for M1
and M2. With "Always", GUIDED reads both passes too, and the profile is made from M0 (Build Profile
can still build from M1 or M2). A calibration chart is always read once, with the lamp.

**You measure the chart once**, not once for each condition: each strip is read twice, right
after each other, and all three conditions come from that one measurement.

When the dual scan will run, the line under the log says **"Dual scan: each strip is read twice,
on the ruler"**, and the log explains it: first as
usual with the lamp, then once more over the same strip with the UV light, without lifting the
instrument. If the patches of your chart are in fixed order (not shuffled), it first reminds you to
leave the ruler where it is until both passes of a strip are done: neighbouring strips of such a
chart can look very much alike, and ChromIQ then cannot always notice a second pass over the wrong
one. If you asked for a dual scan and it cannot run, the line says why, for example **"Dual scan:
cannot run while “High resolution spectral mode (-H)” is on"**. Hold the pointer over the
line for the whole note. Beside it, **"Don't show this again"** switches that note off for good
(only that kind: a note for another reason still shows). The app's log file still records the
reason at every start. Restore Factory Defaults brings the notes back.

Two things refuse the start, with a window that says what to change:

* **"Spectral filter type (-F)"** set to a choice an i1Pro 2 does not have (a polarising filter
  or D65).
* **"Skip initial calibration (-N)"** ticked: the dual scan needs a new calibration at the start of
  every measurement, because only then is the white tile read with the UV light too.

### Which instrument?

The first time, if ChromIQ cannot tell from the USB connection which instrument is connected, it
asks **"Which instrument do you measure with?"** and explains how to tell the instruments apart.
Choose **i1Pro 2**. Not sure? Choose **Not sure**: ChromIQ then starts as for an i1Pro 2. Your
answer is remembered (see step 2). If you have measured with this instrument in ChromIQ before (step 5),
ChromIQ knows it already and does not ask.

At the start of every measurement the instrument reports itself (the Measure log shows a line
"Instrument Type:", which reads "i1Pro2" for an i1Pro 2), and that report always wins: if it is
not what ChromIQ assumed, ChromIQ starts the measurement again the right way before anything is
read, and says so.

![Which instrument do you measure with?](i1pro2_dual_scan/03-which-instrument.png)

### The calibration: keep the instrument on its tile

Put the instrument on its white tile and start the calibration as usual. With the dual scan the
calibration also reads the tile with the UV light, which takes a few seconds more. **Keep the
instrument on the tile** until ChromIQ says you can lift it: the box at the top left says
"Keep the instrument on its white tile" for as long as that is needed.

![The calibration: keep the instrument on its white tile](i1pro2_dual_scan/04-calibration-keep-on-tile.png)

When the window **Calibration Complete** says that the white tile was read with the UV light too,
you can lift the instrument.

![Calibration Complete: the tile was read with the UV light too](i1pro2_dual_scan/05-calibration-complete.png)

If the UV reading of the tile did not succeed, the window says that M1 and M2 cannot be worked
out from this calibration. To keep M1 and M2, calibrate again (press the **K** key; there is also a Calibrate button, if you have
ticked "Show a Calibrate button while measuring" in **Preferences > Measurement**)
before the next strip. If you read a strip without calibrating again, ChromIQ reads it once,
does not keep it, and asks you once more to calibrate (**"Calibrate again to keep M1 and M2"**
in the Strip Read Failed window). Press **Retry** in that window, then calibrate before you
read the strip again. ChromIQ asks only once for each calibration: the next strip you read
without calibrating (the same one after Retry, or another one after Skip Strip) is kept with M0
only, and M1 and M2 end for the rest of the measurement. The line under the log says so before
you read it (**"Strip A: calibrate now, or M1 and M2 end"**).

### Each strip twice: pass 1 with the lamp, pass 2 with the UV light

Put the instrument on the ruler at the strip the preview marks (the green arrows at both ends of
the strip). The box at the top left names the strip and tells you which pass is due.

**Pass 1 of 2 (lamp).** Start on the white paper before the first patch. Hold the instrument's
button, wait for the beep, slide along the strip at an even speed, and let go of the button on the
white paper after the last patch. **Then leave the instrument on the ruler.**

If **"Play sounds during measurement"** is on (Measure tab), you hear two short, soft notes when pass 1
has been read. They mean: one more pass, please. When the whole strip is done, the strip has a sound
of its own: usually the bell, or "Slow down" if it was read too quickly. Always wait for the
instrument's beep before you slide.

If pass 1 was not read, ChromIQ does not ask for pass 2. The instrument then waits for **one press**
of its button: press it once, without sliding (ChromIQ uses nothing from that press), then read
pass 1 again.

**If pass 1 looks wrong**, ChromIQ tells you before you read pass 2 (from version 4.3.145 on). The box says
what it noticed, for example "Strip B: pass 1 looks like strip C", or that the strip looks back to front or
shifted. Press the button on the instrument once, **without sliding**: this clears pass 1. Then read pass 1 of
the strip again. Do you want another strip next? Press the button once first, then click the strip you want.

Are you sure that pass 1 was right? Then do not press in place: slide along the same strip again, as pass 2.
ChromIQ recognises it by the movement and asks you afterwards whether to keep the strip. A strip you keep has M0,
M1 and M2. When ChromIQ doubts the same strip twice in a row, the box names this way too.

![Strip A, pass 1 of 2 (lamp)](i1pro2_dual_scan/06-strip-pass-1-lamp.png)

**Pass 2 of 2 (UV light).** Hold the button again, wait for the beep, and read the **same strip** once more, **without lifting the instrument
off the ruler**: from the white paper before the first patch to the white paper after the last,
at an even speed. **Either direction is fine**: the ruler tells ChromIQ which way you went. This
time the instrument reads with
its UV light.

![Strip A, pass 2 of 2 (UV light)](i1pro2_dual_scan/07-strip-pass-2-uv-light.png)

Take a little more time than for a normal strip: about 5 seconds for each pass is comfortable.

What to look for:

* The box at the top left names the strip and the pass. Read pass 2 only when it says
  "pass 2 of 2" and "UV light". Two small dots beside it show the two passes.
* The green arrows in the preview mark the strip that is due. Both passes are of that strip.
* You will hardly see the UV light of pass 2: it is almost invisible to the eye, and its faint violet
  glow stays under the instrument. ChromIQ measures the light instead, on the white tile and on every
  strip, and tells you if it did not come on.
* While pass 2 is due, ChromIQ does not move to another strip or patch: a click on the preview,
  an arrow key or "I read strip B" is held, and the lower half of the box says for a few seconds
  what to do first, for example **"Another strip? Read pass 2 first"**. The same for a click while pass 1 is being
  read: it is held, and the box says so as soon as pass 2 is due. Read pass 2, then choose again. When pass 1
  was not read or looks wrong, press the button once, without sliding, then choose again. A calibration you ask for then starts
  after pass 2. Stop still ends the measurement at any time.

ChromIQ checks that the second pass really belongs to the same strip: it matches the two passes
patch by patch with the ruler's positions and compares their readings. A second pass over the
wrong strip, one too short, too fast, too slow, one that jumped part of the way, one that ChromIQ
cannot line up with the first, or one that brought back almost no light, is **refused**.

### The bars under the chart

While you read, ChromIQ draws one bar for each strip, right below it. If you show the chart turned
(the small round button with the two sheets, in the corner of the preview), the bars stand beside it:

* The bar shows how long the **second pass (UV light)** took. The title over the bars says so.
* The thin line marks the shortest good time, and "min" at the bars says how long that is. **A bar that
  reaches the line took long enough.** The longer you took, the longer the bar.
* A small **×** beside a bar: this strip was refused and has no reading yet.
* A small **1** beside a bar: the bar shows the first pass (lamp) instead, because the first pass
  failed, only M0 was kept for this strip, or the dual scan had already ended.
* The box at the top left names the times of both passes of the strip you read last.

![The strip reading times during a dual scan: strip C has a small 1 (only M0 was kept), strip M a cross (refused and skipped)](i1pro2_dual_scan/16-reading-times.png)

### Read a strip again, stop, go on later

* **Read a strip again:** click it in the chart preview, when no second pass is due. Then read both
  passes as before. The new reading replaces the old one. If other strips are still unread, ChromIQ
  asks once how to go on: **JUMP TO UNREAD** takes you to the next strip that has no reading.
* **Stop:** press **STOP**, then **SAVE AND STOP**. Every strip you have read is kept.
* **Go on later:** tick **"Refine / resume existing measurement (-r)"** on the Measure tab. The
  button now says **CONTINUE MEASUREMENT**: press it. ChromIQ calibrates again and goes on. When you
  open the project again another day, ChromIQ may ask first: **"This chart already has a
  measurement"**. Choose "Refine / resume this measurement" there.

## 7. A refused second pass: both passes are read again

When a pass is refused, the window **Strip Read Failed** says why and what to do. For now
ChromIQ always reads the two passes of a strip together, so **both passes are read again**:
press **Retry** and read the strip with the lamp, then with the UV light. **Skip Strip** leaves
the strip for later in this session, **Save and stop** keeps what was read so far.

If the two passes of the same strip **cannot be lined up a second time**, the window also offers
**Keep M0 Only**. This happens now and then with strips whose patches look almost alike under the
UV light: there is then nothing to match the two passes by, and another try may not help. With
**Keep M0 Only**, ChromIQ keeps the good first pass of that strip as M0 and goes on; the next
strips are read with both passes again. Until that strip has its M1 and M2, a profile can only be
made from M0. You can add them after the measurement, and for such a strip the way to do it is
**patch by patch** (see [below](#a-strip-whose-passes-cannot-be-lined-up-patch-by-patch)).

If you are reading a strip again that **already has M1 and M2**, the window says so. **Skip Strip**
then leaves its earlier readings exactly as they are; **Keep M0 Only** would replace them with M0
only.

![Strip Read Failed: the second pass of strip B failed](i1pro2_dual_scan/08-second-pass-refused.png)

![The two passes of strip C could not be lined up again: the window with Keep M0 Only](i1pro2_dual_scan/15-keep-m0-only.png)

### When M1 and M2 stop for the rest of a sitting

In a few cases M1 and M2 cannot go on for the rest of the sitting. The Measure tab then says
**"Dual scan: M1 and M2 stop for the rest of this sitting"** with the reason, that the strips
already read with both passes keep their M1 and M2, and that from here on ChromIQ reads M0 as
always, one pass per strip: carry on measuring. The cases are:

* the ruler cannot be used for the rest of the measurement (it gave no usable positions, or a
  second pass was left unread with Esc);
* the instrument is not an i1Pro 2, or does not offer what the dual scan needs;
* a strip was read twice after a calibration that could not give M1 and M2, without calibrating
  again in between (the first time, ChromIQ does not keep the strip and asks you to calibrate);
* a value was typed in by hand;
* the files for M1 and M2 could not be saved, or something unexpected happened (the app's log
  file has the details).

A strip read after that has M0 only. **Nothing already read is lost**: the strips that have both
passes keep their M1 and M2. The same holds when you read a strip again later without its second pass, for
example from Check & Refine's list: that strip has M0 only from then on (its old M1 and M2 go
with its old reading), and every other strip keeps its own.

Only when the files cannot be saved, or the computer runs out of memory, do M1 and M2 end for
good; the Measure tab then still says **"Dual scan: M1 and M2 stop for this measurement"**.

### Completing the strips that have M0 only

To give those strips their M1 and M2, stop as usual (**Save and stop** if strips are
still missing), then tick **"Refine / resume existing measurement (-r)"** and press **Continue
Measurement**. Before you press it, the line under the log
names the strips (**"Dual scan: Continue Measurement also reads strips B, C again"**; without
the tick it says how to do it: **"Dual scan: M1 and M2 are missing from strips B, C"**). ChromIQ asks for a
calibration first, as at every start, reads the strips not read yet with both passes, and takes
you to each strip that has M0 only, as the refinement guide does, to read it again with both
passes. When every strip has both passes, Build Profile offers M1 and M2 again. Until then,
Build Profile offers M0 only and says which strips are missing their M1 and M2.

#### A strip whose passes cannot be lined up: patch by patch

If you chose **Keep M0 Only** for a strip, reading it again in one sweep may meet the same refusal.
Patch by patch there are no two passes to line up: one press reads a patch with the lamp and with
the UV light.

1. In **MANUAL**, tick **"Refine / resume existing measurement (-r)"** and **"Patch-by-patch mode (-p)"**, and press
   **Continue Measurement**.
2. After the calibration, click the first patch of the strip in the chart preview.
3. Read the patches of the strip one by one. For each patch, press the button once and keep the
   instrument still until both readings (lamp and UV light) are done. If other patches of the chart are not read yet, ChromIQ
   may ask how to go on after a patch: choose **Continue to next** to stay on this strip.

When every patch of the chart has its M1 and M2, Build Profile offers them again. 

![Patch by patch: strip C is read again, one press for each patch](i1pro2_dual_scan/17-patch-by-patch.png)

This way has been
checked with ChromIQ's reading program and a simulated instrument, not yet with a real i1Pro 2.

## 8. The end of the measurement and Build Profile

When every strip has both passes, **All Strips Read** appears as after any measurement. Press **GO TO BUILD
PROFILE TAB**. If the window names "suspected misreads", press **RE-READ INDIVIDUAL STRIPS** first, read those
strips again (both passes), and press **d** when you are done.

![All Strips Read](i1pro2_dual_scan/09-all-strips-read.png)

The measurement is saved in M0 as usual, with M1 and M2 beside it. **Build Profile** then starts
with **"Build from:"** set to the condition you chose in the filter row of the Measure tab (here
M1), once every strip has both passes. The profile description gets the condition's name.

![Build Profile with "Build from:" set to M1](i1pro2_dual_scan/10-build-profile-build-from.png)

To build from another condition, open **"Build from:"** and choose it. Your choice stands.

![The choices of "Build from:": M0, M1 and M2](i1pro2_dual_scan/11-build-from-choices.png)

**Now make the profile:** press **BUILD PROFILE**. When it is done, a window offers to install the profile:
press **INSTALL PROFILE** (on a Mac: **INSTALL ON THIS MAC**). Your printing programs can then use it.

## 9. The same sheet in ChromIQ and in i1Profiler

This section is for people who own **i1Profiler** as well. You print **one** sheet from ChromIQ and
measure it in both programs. This is the best check of ChromIQ's M1 and M2 that you can make.

> **Your version of i1Profiler matters.** For the i1Pro 2 you need **i1Profiler 3.8.6 or older**.
> X-Rite removed the i1Pro 2 from version 3.8.7. Newer versions open the i1Pro 2 file without a
> warning, but as a chart for the i1Pro 3, and its rows would not match your sheet.

This part of ChromIQ is a beta option. The layout has been checked patch for patch in i1Profiler.
With a real instrument, two printed A4 sheets have been compared so far. Both had thin black and white spacers
(the narrow bars between patches) of about 0.3 mm, and patches about 8 mm long.

### The chart for both programs

**The easy way:** the [test project](#the-easy-way-open-the-test-project) of step 3. It fits already, and its files
for i1Profiler are in it. You do not have to switch anything on: go on with
[the files for i1Profiler](#the-files-for-i1profiler).

**Your own chart:** make it in **MANUAL**, where you can shape it as you like. This recipe comes close to the two
sheets that were read in both programs:

1. Open **Preferences > Beta**, tick **"Also write an i1Profiler chart that matches the printed
   ChromIQ sheet (i1Pro 2, i1Pro 3 and i1iO, beta)"** and press **OK**. **Do this before you make the chart.**
2. Open the tab **1. Create Chart**, click **MANUAL** and type a **Printer profile project name**.
3. **Instrument:** "i1Pro / i1Pro 2 / i1Pro 3". **Paper:** A4 or Letter. **Pages:** 1.
4. **Calculation method:** "By columns / rows". Then **Strips (columns):** 22, and **Patches per strip (rows):**
   30 for A4, 28 for Letter.
5. Open **Expert Options** and find **Patches & spacers** there. **Spacers:** "Black & white". **Spacer size:**
   0.3 mm.
6. Leave everything else as it is and press **GENERATE CHART**. You get 660 patches on A4 or 616 on Letter, each
   about 8 mm long.
7. Print it from ChromIQ as in [step 4](#4-print-it). Do not print i1Profiler's own chart.

![Preferences > Beta with the i1Profiler chart option ticked](i1pro2_dual_scan/12-preferences-beta-i1profiler.png)

![Create Chart in MANUAL with the black and white spacers of 0.3 mm, and the finished A4 chart](i1pro2_dual_scan/20-manual-chart.png)

### What you can change freely, and what must stay

**Change as you like:**

* the patch set, how many patches there are, and the number of pages (up to about 100 strips in all);
* the paper size, the margins, the labels and the chart notes;
* the width of the strips. i1Profiler may draw its rows a little higher or lower than yours: only the number of
  rows and columns has to match.

**Within these limits:**

* **Patch length** along the strip: 7 to 25 mm. On long strips this means at most 34 patches per strip.
* **Strip length**: at most 249 mm from the first to the last patch. This matters on paper longer than A4.
* **Spacers:** at most 1 mm wide, or none. Black and white ones of about 0.3 mm have been tried, coloured ones
  not yet.

**This must stay:**

* the instrument "i1Pro / i1Pro 2 / i1Pro 3", and ChromIQ's own layout engine (the box **"Use the ChromIQ
  layout engine instead of printtarg"** stays ticked);
* **every strip is full.** With "By columns / rows", ChromIQ fills the sheet by itself. With a patch set of your
  own, ChromIQ completes a short last strip with white patches;
* the clip border, if there is one, on the left. This guide counts on it. With another choice, turn the sheet as
  the note beside your chart says.

You cannot go wrong without noticing: if your chart does not fit, ChromIQ writes only the note, and the note says
why.

The simple GUIDED chart of step 3 fits as well, once the option in Preferences > Beta is ticked. Its spacers are
coloured and about 1 mm wide, which nobody has tried in i1Profiler yet.

### The files for i1Profiler

They are in your project, in `~/ChromIQ/<your project>/runs/run1/exports/`:

* `<project>-i1profiler-turned-i1Pro2.txf`: **this is the file for i1Profiler** and the i1Pro 2.
* `<project>-i1profiler-turned-how-to.txt`: a note with every step for exactly this chart. **Read it
  before you start**, and keep it open while you measure.
* `<project>-i1profiler-turned.json`: leave it where it is. ChromIQ needs it to bring the
  measurement back.

There is also a file ending in `-i1Pro3.txf`. It is for the i1Pro 3: you do not need it.

### Measure in i1Profiler

These steps come from ChromIQ's note. For this guide we opened i1Profiler up to the Test Chart page, to check
the names and to take the two pictures. We had no instrument there, so the measuring itself was not gone through
again. The names in the text are those of the English i1Profiler.

1. Quit ChromIQ first: only one program can use the instrument. On Windows, switch the instrument
   back to X-Rite's driver ([FAQ](FAQ.md#measuring-instruments)).
2. **Turn the printed sheet a quarter turn clockwise.** The wide margin that was on the left is now
   at the top, where the clip holds the paper. The strip letters are on the right, and strip A is
   the top row.
3. On i1Profiler's start page, under **Application Settings**, set **Default display device** to the
   i1Pro 2 family. Leave **Use legacy charts** off.
4. Set **User Mode** to **Advanced**, choose **Printer**, then **Profiling**, and go to the
   **Test Chart** page (leave **Scramble patches** off on the page before it, and press **Next**).
   Under **Page Data** press **Load** and
   choose the file ending in `-i1Pro2.txf`. If i1Profiler asks whether to copy it to the assets
   folder, either answer is fine.

   ![i1Profiler's start page: the Printer section with the Profiling button](i1pro2_dual_scan/22-i1profiler-start.png)

   ![i1Profiler's Test Chart page: the Load button under Page Data, and the workflow below it](i1pro2_dual_scan/23-i1profiler-test-chart.png)

   The pictures show i1Profiler 3.8.8 in German: *Drucker* is **Printer**, *Profilieren* is **Profiling**,
   *Laden* is **Load**, *Weiter* is **Next** and *Messung* is **Measurement**. They only show where to find the
   buttons. For the i1Pro 2 you need 3.8.6 or older, as said above.
5. **Check the grid.** For the test project and for the recipe above, i1Profiler must show:

   | Paper | Columns | Rows | Patch width |
   |---|---|---|---|
   | A4 | 30 | 22 | 7.97 mm |
   | Letter | 28 | 22 | 8.27 mm |

   For another chart, the note names the numbers. If i1Profiler shows another number of columns or another patch
   width, stop: the rows would not match your sheet.
6. Press **Next** to the **Measurement** page and choose **Dual scan (M0,M1,M2 and OBC)**. Calibrate,
   and read the rows from top to bottom. i1Profiler reads **each row twice, forwards and then back**.
   The first pass of a row goes from left to right. Start and end on the white paper beside the row. If
   i1Profiler asks for a row again, read it again: that is how it notices a row read in the wrong
   place.
7. When **every** row is read, press **Save** under **Page Data** and save the measurement as an
   **.mxf** file. Do not change the page settings after measuring.

If a step looks different on your computer, please ask in the forum thread where you found this guide. Questions
are welcome there, and people who have measured in both programs can help.

### Bring it into ChromIQ, without losing your own measurement

It does not matter which program you use first. ChromIQ keeps both measurements, each in its own run.

**You have measured in ChromIQ already** (the usual case):

1. Open the project and choose the run that holds your ChromIQ measurement.
2. On the tab **3. Measure**, click **IMPORT**, choose the `.mxf` file with the folder button and
   press **IMPORT MEASUREMENT**.
3. ChromIQ asks **which condition** to import: M0, M1 or M2. It brings in one at a time.
4. ChromIQ says **"That run already has a measurement"** and offers **MAKE A NEW RUN**. Press it. The new
   run gets a copy of the chart and the imported measurement. **Your own measurement stays exactly
   as it is.**
5. If you want M0 or M2 as well, import the same file again and choose the other condition.

![IMPORT on the Measure tab: the box says that an import never writes over a measurement](i1pro2_dual_scan/18-import.png)

**You have measured in i1Profiler first:** import the file as above. Before you measure in ChromIQ,
click **Duplicate** at the top of the window and then **DUPLICATE RUN**, and measure in the new run.
The new run starts with a copy of the imported measurement, so **START MEASUREMENT** says **"This chart is
fully measured"**. Press **MEASURE ANYWAY**: only that copy moves to the new run's "old" folder. The
imported measurement stays in the first run.

### Compare the two

1. Click the toolbox at the top right of the window (**Tools**) and choose **Inspect a
   measurement**.
2. Click the folder beside **Measurement:** and open your ChromIQ measurement in
   `~/ChromIQ/<your project>/runs/runN/`. For **M0** this is `<project>.ti3`. For **M1** it is the
   file in the folder `conditions/` whose name ends in `-M1.ti3`, for **M2** the one that ends in
   `-M2.ti3`.
3. Under **Other readings:**, press **ADD...** and choose the `.mxf` file. ChromIQ takes the same
   condition from it: M1 is compared with M1.
4. Read **Another reading of this chart**. "Average" and "95th percentile" show how far apart the two
   programs are. A difference of 1 is about what you can just see. On the two sheets compared so
   far, the typical difference was 0.1 to 0.3.

The window may say that the readings were taken with different instruments, although you used the same
one. The reason is only that i1Profiler's file does not name the instrument the way ChromIQ does. With
the test project, all patches are compared. In other charts a few may be left out, because their colour is on
the sheet more than once: add the imported measurement (`.ti3`) instead of the `.mxf` file, and all are compared.

**SAVE INSPECTION...** saves the comparison as a text file, by default in the run's folder `reports/`. This
file holds file names, but no folder paths and no serial number. Please send it to us if you like.

![Inspect a measurement: ChromIQ's M1 beside the M1 from i1Profiler, both invented](i1pro2_dual_scan/19-compare.png)

## Where the files are

All of it stays in the run's folder (`~/ChromIQ/<your project>/runs/runN/`):

* `<project>.ti3`: the measurement, in M0, as always.
* `conditions/<number>-M1.ti3` and `conditions/<number>-M2.ti3`: the same patches in M1 and M2.
  The number is made from the measurement's readings, so the files stay paired with them.
* `conditions/<number>-M1.partial.ti3` and `-M2.partial.ti3`, instead, while some strips have
  M0 only: the M1 and M2 of the strips that have them. Build Profile does not use these files;
  Continue Measurement takes them up again.
* `dual_scan/<project>.passes.json`: ChromIQ's record of both passes of every strip and of the
  calibration's UV reading. It holds no serial number.

## Honest limits

* **How much it has been tried on real instruments.** Several testers have used the dual scan
  by hand with their own i1Pro 2 instruments, on papers with and without optical brighteners, and
  one tester has used it on a real i1iO 2 table. On one print read by ChromIQ and by X-Rite's
  i1Profiler 12 minutes apart, ChromIQ's M1 agreed with i1Profiler's to 0.03 ΔE00 on average
  (0.15 at most, once the small difference in M0 between the two readings is taken out). ChromIQ
  learnt the instrument's commands from USB recordings of i1Profiler, made with two i1Pro 2
  instruments; it sends them in the forms seen there, and nothing is written into the instrument.
  If ChromIQ cannot use an instrument's factory data for M1 and M2, it measures M0 only, says
  so, and writes into its log which check refused the data and its values, so that the check
  can be looked at again.
* **What is new in 4.3.137 has run with a simulated instrument only:** the refusal of a strip whose
  two passes cannot be lined up, **Keep M0 Only**, adding M1 and M2 patch by patch, and the bars for
  the second pass. If you see one of them with your real i1Pro 2, please tell us how it went.
* **How close M1 and M2 come to X-Rite's own values.** On the recorded readings, ChromIQ's M1 and
  M2 agree with i1Profiler's values to a few hundredths of a ΔE00 on average (about 0.05 to 0.08)
  when the instrument's own factor is known. That factor differs from instrument to instrument,
  and ChromIQ uses a **standard factor** (1.156) for every i1Pro 2. With it, M2 was off by about
  0.2 ΔE00 on average (up to about 0.5 on single patches) on strongly brightened paper for one of
  the two instruments, and by less for the other; M1 by less. Papers without optical brightener
  should not be affected, but that has not been measured yet.
* By hand, the dual scan needs the ruler; if one pass of a strip fails, both passes are read
  again; strips read with M0 only are completed by Continue Measurement, after a new
  calibration, by reading them again with both passes (a strip's second pass cannot be read on
  its own).

## What to look for, and what to send us

We would like to hear from you, also when everything works. Please tell us:

* whether ChromIQ said that the **UV light did not come on** (you do not have to see it yourself);
* whether a pass was **refused**, with which message, and whether the next try worked;
* whether M1 and M2 **stopped** for the measurement, and what the Measure tab said;
* which **paper** you measured, and whether it has optical brighteners;
* anything in ChromIQ or in this guide that was unclear.

These files help most:

* from the folder of the run with your ChromIQ measurement (`~/ChromIQ/<your project>/runs/runN/`):
  `<project>.ti2`, `<project>.ti3` and the folders `conditions/` and `dual_scan/`, together in one ZIP
  file. Please leave the folder `reports/` out: its files name the folder on your computer, and with
  it usually your user name;
* if you measured in **i1Profiler** too: the `.mxf` file. **It contains the serial number of your
  instrument.** If you do not want to share that, send `<project>.ti3` from each run with an
  imported measurement instead (one run holds one condition);
* the app's **log file** (the **?** at the top right opens Help; press "Show the log file", left of Close). It says at every start
  whether the dual scan ran, and why not. ChromIQ replaces serial numbers, your user name and your
  home folder in it before it writes them. It does keep the names of your projects and, usually, of
  your printers.

ChromIQ writes no serial number into its measurement files (`.ti3`) or into the record of the
passes. The files do contain the name of your project.

The Measure log (the text box on the Measure tab) shows your instrument's serial number, on the line
"Serial Number:". If you would
rather keep it to yourself, send the app's log file instead of a picture or a copy of that box.

**Where to:** open an issue on [GitHub](https://github.com/itsab1989/ChromIQ/issues) (put the files into a
ZIP file first: GitHub does not take every kind of file), or answer in the
forum thread where you found this guide. Everything there can be read by everybody. If you do not want
to post a file in public, say so there and we find another way.
