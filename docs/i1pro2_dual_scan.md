# M0, M1 and M2 from an X-Rite i1Pro 2: the dual scan, step by step

This guide shows how to measure a chart by hand with the **dual scan** of an X-Rite i1Pro 2,
what to look for at each step, and what helps us if something goes wrong. Several people have
used it with their own i1Pro 2, and where the same sheets were measured in both programs, M1 and M2
came very close to those of X-Rite's i1Profiler. Please read [Honest limits](#honest-limits) too.

> The pictures in this guide were made with the real ChromIQ app in a real window, but with a
> **simulated instrument**: the readings are invented, and so are the three "suspected misreads"
> in picture 9. The paths in the pictures were shortened to `~/ChromIQ/...`.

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
* A chart made in **Create Chart** for the i1Pro (the "i1Pro" entry covers the i1Pro 2).

Which instruments cannot do it:

* The **first i1Pro** (ArgyllCMS: Rev A, B or D; also sold as the EFI ES-1000) has no UV light.
* Some **OEM i1Pro 2** units, such as an EFI ES-2000, were built without the UV light (ArgyllCMS
  names the part number EO2-XR-UF for them), and some units may lack the factory data the dual
  scan needs. You do not need to find out which kind yours is: choose "i1Pro 2" for it all the
  same. ChromIQ notices it by itself at the start of the measurement or at the calibration, and
  such an instrument then measures as always, without the dual scan (so without M1 and M2). The
  Measure log says why.
* The **i1Pro 3** and **i1Pro 3 Plus** need no dual scan: they can measure M1 and M2 directly.
  To keep all three from one pass there is an option of their own in **Preferences > Beta**.

Not available with the dual scan: **"High resolution spectral mode (-H)"** (the instrument's
factory data for M1 and M2 is given only at 10 nm steps). Switch it off before a dual-scan
measurement: with it on, ChromIQ does not start the measurement and says why (since 4.3.49).

## 1. The setting

You do not have to switch anything on: choose M1 or M2 on the Measure tab (step 2), and the dual
scan runs. Since ChromIQ 4.3.135 it is no longer a beta option.

If you want it to work differently, open **Preferences > Measurement**. **"X-Rite i1Pro 2: M1 and
M2 by a dual scan"** has three choices:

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

![Preferences > Measurement with the setting "X-Rite i1Pro 2: M1 and M2 by a dual scan" and "Instrument for the dual scan:"](i1pro2_dual_scan/01-preferences.png)

## 2. The Measure tab before START

Load your chart in the **Measure** tab as usual and switch to **MANUAL**: the row **"Spectral
filter type (-F)"** is under Additional Options there. For an i1Pro 2 it chooses
**which condition your profile is made from**: "M0: no filter (lamp as it is)", "M1: D50
daylight (with UV)" or "M2: UV cut (no UV)". With an i1Pro 2 it is not sent to the instrument
(an i1Pro 2 has no filter ArgyllCMS could switch); ChromIQ records your choice. With the row
switched off, the profile is made from M0. With **"Only when M1 or M2 is chosen"** (step 1), this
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

![The Measure tab before START: the filter row on M2 and the dual-scan line with "Don't show this again"](i1pro2_dual_scan/02-measure-before-start.png)

Two things refuse the start, with a window that says what to change:

* **"Spectral filter type (-F)"** set to a choice an i1Pro 2 does not have (a polarising filter
  or D65).
* **"Skip initial calibration (-N)"** ticked: the dual scan needs a new calibration at the start of
  every measurement, because only then is the white tile read with the UV light too.

## 3. Which instrument?

The first time, if ChromIQ cannot tell from the USB connection which instrument is connected, it
asks **"Which instrument do you measure with?"** and explains how to tell the instruments apart.
Choose **i1Pro 2**. Not sure? Choose **Not sure**: ChromIQ then starts as for an i1Pro 2. Your
answer is remembered (see step 1).

At the start of every measurement the instrument reports itself (the Measure log shows a line
"Instrument Type:", which reads "i1Pro2" for an i1Pro 2), and that report always wins: if it is
not what ChromIQ assumed, ChromIQ starts the measurement again the right way before anything is
read, and says so.

![Which instrument do you measure with?](i1pro2_dual_scan/03-which-instrument.png)

## 4. The calibration: keep the instrument on its tile

Put the instrument on its white tile and start the calibration as usual. With the dual scan the
calibration also reads the tile with the UV light, which takes a few seconds more. **Keep the
instrument on the tile** until ChromIQ says you can lift it: the amber line under the chart says
"Keep the instrument on its white tile ...".

![The calibration: keep the instrument on its white tile](i1pro2_dual_scan/04-calibration-keep-on-tile.png)

When the window **Calibration Complete** says that the white tile was read with the UV light too,
you can lift the instrument.

![Calibration Complete: the tile was read with the UV light too](i1pro2_dual_scan/05-calibration-complete.png)

If the UV reading of the tile did not succeed, the window says that M1 and M2 cannot be worked
out from this calibration. To keep M1 and M2, calibrate again (press K or the Calibrate button)
before the next strip. If you read a strip without calibrating again, ChromIQ reads it once,
does not keep it, and asks you once more to calibrate (**"Calibrate again to keep M1 and M2"**
in the Strip Read Failed window). Press **Retry** in that window, then calibrate before you
read the strip again. ChromIQ asks only once for each calibration: the next strip you read
without calibrating (the same one after Retry, or another one after Skip Strip) is kept with M0
only, and M1 and M2 end for the rest of the measurement. The line under the log says so before
you read it (**"Strip A: calibrate now, or M1 and M2 end"**).

## 5. Each strip twice: pass 1 with the lamp, pass 2 with the UV light

Put the instrument on the ruler at the strip the preview marks (the green arrows above and below
the strip). The line under the log tells you which pass is due.

**Pass 1 of 2 (lamp).** Read the strip as usual.

![Strip A, pass 1 of 2 (lamp)](i1pro2_dual_scan/06-strip-pass-1-lamp.png)

**Pass 2 of 2 (UV light).** Read the **same strip** once more, **without lifting the instrument
off the ruler**: from the white paper before the first patch to the white paper after the last,
at an even speed. **Either direction is fine**: the ruler tells ChromIQ which way you went. This
time the instrument reads with
its UV light.

![Strip A, pass 2 of 2 (UV light)](i1pro2_dual_scan/07-strip-pass-2-uv-light.png)

What to look for:

* The line under the log names the strip and the pass. Read pass 2 only when it says
  "pass 2 of 2 (UV light)".
* The green arrows in the preview mark the strip that is due. Both passes are of that strip.
* During pass 2 the instrument's UV light should come on. Please tell us whether you saw it.
* While pass 2 is due, ChromIQ does not move to another strip or patch: a click on the preview,
  an arrow key or "I read strip B" is held, and the line under the log says **"Strip A: read its
  second pass first"**. The same for a click while pass 1 is being read: it is held, and the line
  says so as soon as pass 2 is due. Read pass 2, then choose again. A calibration you ask for then starts
  after pass 2. Stop still ends the measurement at any time.

ChromIQ checks that the second pass really belongs to the same strip: it matches the two passes
patch by patch with the ruler's positions and compares their readings. A second pass over the
wrong strip, one too short, too fast, too slow, one that jumped part of the way, one that ChromIQ
cannot line up with the first, or one that brought back almost no light, is **refused**.

## 6. A refused second pass: both passes are read again

When a pass is refused, the window **Strip Read Failed** says why and what to do. For now
ChromIQ always reads the two passes of a strip together, so **both passes are read again**:
press **Retry** and read the strip with the lamp, then with the UV light. **Skip Strip** leaves
the strip for later in this session, **Save Partial & Quit** keeps what was read so far.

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
passes keep their M1 and M2 (since 4.3.49; before, they were thrown away at the end of the
sitting). The same holds when you read a strip again later without its second pass, for
example from Check & Refine's list: that strip has M0 only from then on (its old M1 and M2 go
with its old reading), and every other strip keeps its own.

Only when the files cannot be saved, or the computer runs out of memory, do M1 and M2 end for
good; the Measure tab then still says **"Dual scan: M1 and M2 stop for this measurement"**.

### Completing the strips that have M0 only

To give those strips their M1 and M2, stop as usual (**Save Partial & Quit** if strips are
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

1. Tick **"Refine / resume existing measurement (-r)"** and **"Patch-by-patch mode (-p)"**, and press
   **Continue Measurement**.
2. After the calibration, click the first patch of the strip in the chart preview.
3. Read the patches of the strip one by one. If other patches of the chart are not read yet, ChromIQ
   may ask how to go on after a patch: choose **Continue to next** to stay on this strip.

When every patch of the chart has its M1 and M2, Build Profile offers them again. This way has been
checked with ChromIQ's reading program and a simulated instrument, not yet with a real i1Pro 2.

## 7. The end of the measurement and Build Profile

When every strip has both passes, **All Strips Read** appears as after any measurement.

![All Strips Read](i1pro2_dual_scan/09-all-strips-read.png)

The measurement is saved in M0 as usual, with M1 and M2 beside it. **Build Profile** then starts
with **"Build from:"** set to the condition you chose in the filter row of the Measure tab (here
M2), once every strip has both passes. The profile description gets the condition's name.

![Build Profile with "Build from:" set to M2](i1pro2_dual_scan/10-build-profile-build-from.png)

To build from another condition, open **"Build from:"** and choose it. Your choice stands.

![The choices of "Build from:": M0, M1 and M2](i1pro2_dual_scan/11-build-from-choices.png)

### Where the files are

All of it stays in the run's folder (`~/ChromIQ/<your project>/runs/runN/`):

* `<project>.ti3`: the measurement, in M0, as always.
* `conditions/<number>-M1.ti3` and `conditions/<number>-M2.ti3`: the same patches in M1 and M2.
  The number is made from the measurement's readings, so the files stay paired with them.
* `conditions/<number>-M1.partial.ti3` and `-M2.partial.ti3`, instead, while some strips have
  M0 only: the M1 and M2 of the strips that have them. Build Profile does not use these files;
  Continue Measurement takes them up again. ChromIQ 4.3.48 and earlier ignore them.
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
* A measurement that ChromIQ 4.3.48 or earlier continued after M1 and M2 had ended was saved
  without its dual-scan record; it continues as M0 only.

## If something goes wrong

Please tell us on [GitHub](https://github.com/itsab1989/ChromIQ/issues). These files help most:

* from the run's folder: the **`conditions/`** and **`dual_scan/`** folders and the measurement
  (`<project>.ti3`);
* the text of the **Measure log** (select it in the Measure tab and copy it);
* the app's **log file** (Help window, "Show the log file", left of Close): it says at every start
  whether the dual scan ran, and why not;

And please tell us:

* whether the **UV light came on during pass 2** (a faint violet glow under the instrument);
* whether any pass was **refused**, and with which message;
* whether M1 and M2 **stopped** for the measurement, and what the Measure tab said;
* which paper you measured, and whether it has optical brighteners.
