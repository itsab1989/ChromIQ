# The X-Rite i1iO 2 table and the i1iSis in ChromIQ (Beta): a step-by-step guide

This guide shows, with pictures of the real app (ChromIQ 4.3.92 on a Mac, English
interface), how to switch on the two Beta options for X-Rite's automatic
instruments, how to make a few typical charts for them, and what the Measure tab
shows afterwards.

- **X-Rite i1iO support (beta)**: charts for the i1iO 2 table with an i1Pro 2. ChromIQ
  can also drive the table itself when you press START MEASUREMENT, or you measure
  the chart in i1Profiler and bring the result back with IMPORT.
- **X-Rite i1iSis charts (beta)**: charts for the i1iSis, i1iSis 2 and the XL models,
  laid out the way i1Profiler lays them out, with the i1Profiler test chart file
  (`.txf`) beside them. Its sub-option **Measure with the i1iSis from ChromIQ (first
  try)** lets START MEASUREMENT drive the i1iSis directly.

Please read the honest limits at the end before you print anything.

All pictures are full-size on GitHub: click one to see it larger.

---

## Part A: switching the Betas on

### Step 1: open Preferences

Click the Preferences button at the top right of the main window (the sliders icon,
marked red here). On a Mac, ⌘, (Command and comma) does the same.

![The main window with the Preferences button marked](images/i1io_isis/01-open-preferences.png)

### Step 2: go to the Beta tab

Open the **Beta** tab, the last one. Scroll down to **X-Rite i1iO support (beta)** and
**X-Rite i1iSis charts (beta)**. Both are off, and their sub-options are greyed out
while they are off.

![Preferences, Beta tab, with both options off](images/i1io_isis/02-beta-tab-off.png)

### Step 3: tick "X-Rite i1iO support (beta)"

ChromIQ first explains in plain words what the Beta means and asks whether you want
it. Read it, then click **Turn it on** (or **Keep it off** to leave everything as
it was).

![The window that asks before the i1iO Beta is switched on](images/i1io_isis/03-i1io-consent.png)

### Step 4: tick "X-Rite i1iSis charts (beta)" and its sub-option

The i1iSis Beta asks the same way. After **Turn it on**, its sub-option **Measure
with the i1iSis from ChromIQ (first try)** can be ticked. Leave the sub-option off if
you want to measure i1iSis charts in i1Profiler as before.

![The window that asks before the i1iSis Beta is switched on](images/i1io_isis/05-isis-consent.png)

When both are on, the Beta tab looks like this. The orange line **"Takes effect after
you restart ChromIQ."** appears under each of the two main options. The i1iO
sub-options (the detailed table log, the white calibration, row speed and so on)
can stay as they are.

![Preferences, Beta tab, with the i1iO and i1iSis options on](images/i1io_isis/04-beta-tab-on.png)

### Step 5: click OK and restart ChromIQ

Click **OK**, quit ChromIQ and start it again.

- **Restart needed:** "X-Rite i1iO support (beta)" and "X-Rite i1iSis charts (beta)".
  Until you restart, Create Chart does not offer the new instruments.
- **No restart needed:** "Measure with the i1iSis from ChromIQ (first try)". It is
  read each time you press START MEASUREMENT (as long as the i1iSis Beta itself is
  running).

You can switch any of them off again at any time in the same place.

---

## Part B: making charts (Create Chart, Manual)

All examples start the same way: **1. Create Chart**, then **MANUAL**, type a name in
**Printer profile project name**, choose the **Instrument** and **Paper** in the
**ChromIQ layout** group, then press **GENERATE CHART**. The preview on the right
shows the sheet exactly as it is printed, and **Chart layout information** below it
counts the patches.

Tip: to see more of the layout settings at once, click the small triangles of
**Output** and **Presets** to fold them away, as in most of the pictures below.

### Example 1: the standard i1iO 2 chart on A4 (square patches)

Choose **Instrument: i1iO 2 + i1Pro 2**. A new user gets **A4 (297 × 210 mm)
Landscape**, rectangular patches of 10 × 8 mm and **Auto** patch count. Without
changing anything else, GENERATE CHART gives **528 patches**: 22 rows of 24 patches,
one page, and **Margins: OK**.

![Create Chart with the standard i1iO 2 chart on A4](images/i1io_isis/06-i1io-square-a4.png)

Further down in the same group you see the layout it was made with: **Prioritise patch
size, then fit to page**, patch size 8 × 10 mm, **Chart layout: Standard (10 × 8 mm)**.

![The layout settings of the standard i1iO 2 chart](images/i1io_isis/07-i1io-square-layout.png)

### Example 2: an i1iO 2 honeycomb on A4 (hexagonal patches)

Same as Example 1, but set **Patch shape** to **Hexagonal (patch by patch only)**. The
honeycomb packs the patches closer together, so the same A4 sheet holds **540 patches**
(20 rows of 27) at a larger patch size of about 11.5 × 10 mm. A honeycomb is always
read one patch at a time, never as strips; ChromIQ says so in the log and keeps
"Patch-by-patch mode" ticked in the Measure tab for it. That takes a little longer,
nothing else changes.

![Create Chart with an i1iO 2 honeycomb on A4, Patch shape set to Hexagonal](images/i1io_isis/08-i1io-honeycomb-a4.png)

### Example 3: 1960 honeycomb patches on one A4 sheet

This is the full-sheet showcase: as many small hexagons as the table can still read on
a single A4 page. Start like Example 2 (i1iO 2 + i1Pro 2, A4 Landscape, Hexagonal),
then set:

1. **Create layout: Prioritise chart area, then fit patches to it**, **Calculation
   method: By patch width**, **Minimum patch width (mm): 5.6**.
2. **Margins (mm)**: Top **7**, Right **4**, Bottom **4**, Left **7.5**.
3. In **Expert Options**, **Text distance from edge (mm)**: T **4**, B **4**, Sides
   **4**, and under **Strip and row indicators** the **Size (pt): 8**.
4. In **targen parameters**, untick **Auto** next to **Total Patch Count** and type
   **1960**.

GENERATE CHART then gives **1960 patches**: 40 rows of 49, one page, each hexagon about
6.6 × 5.7 mm. With **Auto** left ticked, ChromIQ fills the same sheet with **2000**
patches (40 rows of 50).

![The 1960-patch honeycomb chart on A4](images/i1io_isis/09-showcase-chart.png)

The layout settings (step 1 above):

![Prioritise chart area, By patch width, minimum 5.6 mm, Hexagonal](images/i1io_isis/10-showcase-area-first.png)

The margins (step 2):

![Margins 7, 4, 4 and 7.5 mm](images/i1io_isis/11-showcase-margins.png)

The text distances and the size of the strip and row labels (step 3):

![Text distance from edge T 4, B 4, Sides 4, label size 8 pt](images/i1io_isis/12-showcase-text-and-labels.png)

The patch count, typed in by hand (step 4):

![Total Patch Count 1960 with Auto unticked](images/i1io_isis/13-showcase-patch-count.png)

**What ChromIQ says about this chart.** Under **Measured from Preview** you see
**Margins: OK**: with **Use instrument margins** unticked, the chart is compared only
with the margins you typed. The log below **GENERATE CHART** tells you more. It notes
that these margins are smaller than ChromIQ's own for this chart, and it warns that
one of the corner brackets the table is aimed at comes 3.4 mm from the bottom edge of
the paper. That is closer than the 5 mm set as your printer's unprinted edge, so the
bracket may not be printed, and then you cannot aim at it. The chart is built all the
same, and you decide:

- If your printer's unprinted edge is 3.4 mm or less, set **Printer's unprinted edge
  for i1iO charts** in Preferences, **Printing**, to its real value.
- If it is wider, or you are not sure, make **Bottom** larger by about 1.6 mm, as the
  log suggests.

Larger margins and fewer patches are the safer choice for a first try.

### Example 4: i1iSis charts

#### A4, default settings (i1iSis / i1iSis 2)

Choose **Instrument: i1iSis family**. A new chart starts on **A4 (210 × 297 mm)
Portrait** with **Model: i1iSis / i1iSis 2**. GENERATE CHART gives **1008 patches** of
6 × 6 mm on one sheet, with the black bar at the start, the black diamonds at both ends of
every row, feed arrows, corner labels and the dashed outline that i1Profiler's own
charts have.

![Create Chart with the default i1iSis chart on A4](images/i1io_isis/14-isis-a4.png)

The **i1iSis chart (Beta)** group holds the i1iSis's own options: the model, header and
trailer length, tight margins, barcode, feed arrows, dashed outline, corner labels,
where the strip letters go, and an optional notes band. Every option has an (i) with
its explanation.

![The i1iSis chart (Beta) options](images/i1io_isis/15-isis-a4-options.png)

Besides the chart, ChromIQ writes the i1Profiler test chart file
(`…-i1profiler-isis.txf`) and its order file into the run folder, so i1Profiler
expects exactly this sheet.

#### A3 on an XL model

The XL models (i1iSis XL, i1iSis 2 XL) take sheets up to 330 mm wide. Set **Model: XL
models** and **Paper: A3**: one A3 sheet then holds **2976 patches** of 6 × 6 mm (48 rows
of 62).

![Create Chart with an i1iSis XL chart on A3](images/i1io_isis/16-isis-xl-a3.png)

![The i1iSis chart (Beta) group with Model: XL models](images/i1io_isis/17-isis-xl-a3-options.png)

A sheet larger than the chosen model can feed is printed as pieces on one sheet, with
cut lines.

---

## Part C: the Measure tab

### The i1iO 2 chart

After GENERATE CHART (and printing it in **2. Print Chart**), open **3. Measure**. The
chart is loaded, the log says **Chart instrument: X-Rite i1iO.**, and **START
MEASUREMENT** starts ChromIQ's own drive of the table. Before the first drive, ChromIQ
explains what it will do and asks for your consent. If you prefer i1Profiler,
measure there and bring the measurement back with **IMPORT**.

![The Measure tab with the i1iO 2 chart loaded](images/i1io_isis/18-measure-i1io.png)

### The i1iSis chart

For an i1iSis chart, the log says **Chart instrument: X-Rite i1iSis.**

![The Measure tab with the i1iSis chart loaded](images/i1io_isis/19-measure-isis.png)

With **Measure with the i1iSis from ChromIQ (first try)** ticked, START MEASUREMENT
looks for the i1iSis on USB. These pictures were taken with no instrument connected,
so you see what happens then: ChromIQ says it cannot reach the i1iSis, and that
nothing was sent to it.

![The window shown when no i1iSis is connected](images/i1io_isis/20-isis-start-no-device.png)

The log explains how the drive works: the i1iSis starts up first (for some seconds the
head moves and the rollers turn backwards to clear any sheet left inside), so lay the
sheet in only when ChromIQ asks; a window opens whenever you need to do something;
and to stop at once, switch the i1iSis off at its power switch.

![The Measure tab log after START on an i1iSis chart](images/i1io_isis/21-isis-start-log.png)

With the sub-option off, START MEASUREMENT on an i1iSis chart shows the steps for
measuring it in i1Profiler instead, and **IMPORT** brings the measurement back.

---

## Honest limits

- **The i1iSis drive ("Measure with the i1iSis from ChromIQ") is a first try. It has
  never run on a real i1iSis.** It was built from USB recordings of an i1iSis XL and
  tested against those recordings and a simulated instrument. If you try it, stay beside the instrument; the power
  switch stops it at once.
- **On Windows the i1iSis drive needs the libusb-win32 driver (since 4.3.93 ChromIQ
  installs it).** With the sub-option on, Preferences > **Instrument drivers…** lists the
  i1iSis in a section of its own and installs the driver only when you press its button
  and allow Windows' permission prompt; START MEASUREMENT offers that window when the
  driver is missing. An X-Rite device ChromIQ does not know is listed as "possibly an
  i1iSis", and the button asks you first whether it is yours. While the i1iSis has this
  driver, i1Profiler cannot use it until X-Rite's driver is put back; the window describes
  the way back. This has not yet been tried with a real i1iSis on Windows. The x64 ChromIQ
  on a Windows for ARM computer cannot drive the i1iSis: use the ARM64 download there. On Windows 11 on ARM
  ChromIQ installs a USB driver signed by Microsoft: [more about it](../FAQ.md#windows-on-arm-the-usb-driver-is-not-installed).
- **ChromIQ i1iSis charts have been measured on a real i1iSis XL with i1Profiler**, by
  a tester; that measurement is what the drive was built from. Other models and paper
  sizes have not been tried yet.
- **The i1iO drive has read complete pages on real tables**, patch by patch and in rows,
  and full sheets of small hexagons like Example 3 patch by patch. These were two
  tables: one on a Mac, and one on Windows 11 with square patches. Large
  sheets cut into pieces have not been tried yet.
- The i1iO 2 is supported with an i1Pro 2 and, since 4.3.122 and for M0 only, with an
  i1Pro of the first generation (Rev A to D), which one tester has used. X-Rite neither made nor
  approved any of this, and using a Beta is at your own risk.

If something does not work, or works differently from what is described here, please
tell us in the project's [GitHub issues](https://github.com/itsab1989/ChromIQ/issues),
with ChromIQ's log if you can. Every report helps.
