# The X-Rite i1iO table in ChromIQ: quick start (Beta)

This page is for owners of an X-Rite i1iO scanning table who would like to try
ChromIQ with it. The pictures are from ChromIQ 4.3.86; what has been tried on
real tables was last updated for 4.3.124 (December 2026). The table
support is a **Beta**: it works, but it has been tried on very few real
tables, so please read the "What has been tried" part before you start.

The short version: ChromIQ makes a chart for the table, you print it, lay it
on the table and aim the arm at three small marks, and ChromIQ drives the arm
and reads every patch with the i1Pro 2 in it. You do not need i1Profiler for
this, but it must be closed while ChromIQ uses the table.

---

## 1. Which tables are supported

| Table | Instrument in the arm | In ChromIQ |
|---|---|---|
| **i1iO 2** (USB id 0971:2004) | **i1Pro 2** | **Supported (Beta)** |
| i1iO 2 | original i1Pro (first generation, Rev A to D) | **Supported from 4.3.122 (Beta), M0 only.** Tried on one real table so far: 528 patches, mostly in whole rows, and 2,000 small hexagons patch by patch. See below |
| **i1iO 3** | i1Pro 3 | Not supported yet |
| The first **i1iO** | original i1Pro | Not supported yet |

- **Any firmware of the i1iO 2 is accepted** (since 4.3.82). Tables with
  firmware 1.07 and 1.08 have both been seen. ChromIQ sends the same commands
  to every firmware, and writes the firmware it found into the app log at
  START.
- **How ChromIQ checks the table.** At START it asks the table who it is. An
  i1iO 2 answers in a known form that contains its firmware. Anything else is
  not a table ChromIQ knows: it sends nothing more, and the arm does not move.
  A second question the table answers about itself is only written into the
  log (since 4.3.84).
- **How ChromIQ checks the instrument.** Exactly one i1Pro must be connected
  (USB 0971:2000; both generations have this number), and no other measuring
  instrument. Before it reads, the instrument must report itself as an i1Pro 2
  or, from 4.3.122, as an i1Pro of the first generation.
- **With an i1Pro of the first generation (Rev A to D, from 4.3.122).**
  ChromIQ notices it by itself; there is nothing to set.
  - Patch by patch works as with an i1Pro 2, only slower: its lamp needs a
    longer rest before each patch.
  - Whole rows are a first try. ChromIQ reads the first row patch by patch,
    then one whole row near the middle of the page, and goes on with whole
    rows only when that one is confirmed. After two whole rows in a row that
    cannot be used, it reads the rest of the measurement patch by patch. With
    patches shorter than about 10 mm many whole rows cannot be confirmed.
    If the arm does not move at a whole row, ChromIQ asks you to switch the
    table off. When the lamp of the instrument did not start the arm, it reads
    patch by patch the next time you press START MEASUREMENT; the page after
    the calibration then has a button "Try whole rows again". After any other
    end, such as a lost connection, it tries whole rows again by itself the
    next time. When that happens a second time before a whole row was
    confirmed, it reads patch by patch from then on, with the same button to
    try again.
  - It gives M0. The dual scan (M1 and M2) needs an i1Pro 2.
  - Its measurements are saved in GMDI, X-Rite's older colour standard, exactly
    as when you measure with it by hand. An i1Pro 2 uses XRGA. The file says
    which one it is. If you want XRGA from the older instrument too, choose it
    with ArgyllCMS's option `-A A`, as for a measurement by hand.
  - A measurement begun with one of the two instruments is only continued or
    refined with the same one. When you build a profile from a refined
    measurement and merge in its pre-conditioning data, and the other
    instrument read that, ChromIQ asks first. It converts nothing.
- **Why only this table:** everything ChromIQ knows about driving the table
  was learned from USB recordings of an i1iO 2 with an i1Pro 2. The first
  i1Pro uses the same recorded movements. X-Rite has
  never published how the table is controlled. If you own a first i1iO or an
  i1iO 3 and would like to help, please say so in
  [issue 129](https://github.com/itsab1989/ChromIQ/issues/129).

### How to tell which i1iO you own

- **The instrument in the arm.** An i1Pro 2 is usually sold in packages with
  "Pro 2" in the name (for example i1Basic Pro 2). An i1Pro 3 is labelled as
  such and has a larger, newer body. If you are not sure, start a normal
  hand measurement in ChromIQ with the instrument: the Measure log shows a
  line "Instrument Type:", which reads "i1Pro2" for an i1Pro 2.
- **The table.** X-Rite's i1Diagnostics, and i1Profiler's device information,
  name the table and show its firmware. Firmware 1.07 and 1.08 belong to the
  i1iO 2 with the i1Pro 2; X-Rite's firmware 1.09 is for tables with an
  i1Pro 3. The label under the table also names the model.
- **i1Profiler.** X-Rite removed the i1Pro 2 and the i1iO 2 from i1Profiler in
  version 3.8.7. If your table only works with 3.8.6 or older, it is very
  likely an i1iO 2.

---

## 2. Which computers

Here is plainly what has run where, on real hardware:

| System | What has run with a real table |
|---|---|
| **macOS** | The most. One table owner has measured full pages with ChromIQ on a Mac: patch by patch and as strips, hexagonal charts of up to 2,000 patches, the automatic patch-by-patch reading of a refused row, a second page, the dual scan, and an i1Pro of the first generation. |
| **Windows 11 (Intel or AMD)** | A second owner has measured full pages of 528 patches with an i1Pro 2, patch by patch and in rows. |
| **Windows on ARM** | Tried only in a virtual machine without a table. Use the ARM64 download; the x64 download refuses to drive the table on an ARM PC. On Windows 11 on ARM ChromIQ installs a USB driver signed by Microsoft (not tried with a table): [more about it](FAQ.md#windows-on-arm-the-usb-driver-is-not-installed). |
| **Linux** | Not tried at all. |

New changes run on our **simulated table** first, and some of them have not met
a real one yet. The [changelog](../CHANGELOG.md) says so where that is the case.
Your test is what tells us whether they work.

**What the computer needs:**

- **macOS:** ChromIQ needs macOS 13 or newer. Nothing else to install: the app
  brings its own USB library for the table. On a Mac, opening the i1Pro
  stops X-Rite's small background helper for the instrument, as measuring by
  hand in ChromIQ always has. If i1Profiler later does not find the table or
  the instrument, quit ChromIQ and unplug and replug the table's USB cable.
- **Windows:** the table and the i1Pro 2 need the libusb-win32 driver, as the
  ArgyllCMS instruments do. With the Beta on, ChromIQ offers it: Preferences,
  Instrument drivers, "Install Driver for the Table", and the same for the
  i1Pro 2. START also offers it when it is missing. Note that i1Profiler
  cannot use the table while that driver is installed; the Instrument drivers
  window describes the way back to X-Rite's driver in Device Manager.

---

## 3. Switch the Beta on

1. Install or update to the latest ChromIQ
   ([releases](https://github.com/itsab1989/ChromIQ/releases/latest)).
2. Open **Preferences > Beta** and tick **"X-Rite i1iO support (beta)"**.
3. A window explains what this means (unofficial, learned from recordings,
   your own risk). Choose **"Turn it on"**.
4. Press OK and **restart ChromIQ**. The option takes effect only after a
   restart.
5. The first time you press START MEASUREMENT with a table chart, ChromIQ
   shows a longer consent page about driving the table. Please read it once,
   completely, and confirm it. It is shown again only when its text changes.

Under the same option in Preferences > Beta you also find the table's own
settings. The defaults are right for a first test:

- **"Table charts start with "Patch-by-patch mode (-p)" ticked"**: on. The
  table then reads one patch at a time, the careful way. Untick "Patch-by-patch
  mode (-p)" on the Measure tab to read rows as strips, which is much faster.
- **"If a row cannot be read as a strip, read it patch by patch
  automatically"**: on.
- **"Row speed"**: 1.00.
- **Calibration** on the table's white tile, as i1Profiler does it.

---

## 4. Make the chart

1. Go to **Create Chart** and choose **"i1iO 2 + i1Pro 2"** as the
   instrument, in Guided or in Manual.
2. Since 4.3.86 an i1iO chart is an **ordinary landscape chart**: what the
   preview shows is the sheet as it lies on the table, with the strips
   running across it. ChromIQ hands the printer an upright (portrait) page,
   A4 or Letter by default, as it does for any landscape chart.
3. **"Strip label position"** reads **Left**: the strip letters stand to the
   left of the patches, the patch numbers along the top, and the line with
   the chart's name at the bottom.
4. **The standard controls work as the preview shows the chart:** the
   margins, the text distances **T** (top), **B** (bottom) and **Sides**
   (left and right; it used to be called "Clip"), the label offset, the
   letter alignment, the chart offset, the helper markers and "Measured from
   Preview". "Prioritise chart area, then fit patches to it" works too.
5. **Margins have no fixed minimum** on a new chart. Below ChromIQ's own
   values you get a warning instead. Generate refuses only what would harm
   the measurement or the table: a strip's run within 2 mm of the paper's
   edge, or a corner mark in the printer's edge. ChromIQ's own values are in
   **Preferences > Instrument Limits**, in the i1iO row, and "Use instrument
   margins" uses them.
6. **Chart layout:** the standard layout has 10 x 8 mm patches (528 on A4);
   **Compact** has 8 x 8 mm patches (638 on A4). In Manual you can choose any
   patch size from 5.5 mm. For a first test, the standard layout is the
   safest choice.
7. **Patch shape:** "Square" (the default) or **"Hexagonal (patch by patch
   only)"**. Hexagons fit together like a honeycomb. A hexagonal chart is
   always read patch by patch, never as strips, so a new one leaves out the
   blank runs at the strip ends: **540 patches on A4 and 525 on Letter**.
   Leave "Straight strips (turn the honeycomb 30°)" ticked.
8. **Aiming marks:** **"Corner brackets"** (the default) prints a thin bracket,
   two short lines at a right angle, just outside three corners of the
   patches, with both lines pointing back along the patch edges. "No aiming
   marks" leaves them off, and you aim at three corner patches instead.
   Hexagonal charts always have their brackets.
9. **Paper:** A4, Letter, or any size the table takes. A larger sheet (A3, A2,
   Tabloid, 13 x 19 inches) is printed whole and cut into pieces along grey
   lines; the table then reads one piece after the other, and each piece
   carries its number. Cut pieces have not yet been measured on a real table.
10. Press **Generate Chart**.

![Create Chart in ChromIQ 4.3.86: i1iO 2, a square chart with 528 patches, "Strip label position: Left", the preview showing the sheet as it lies on the table](i1io_4386/1-create-chart-square.png)

![Create Chart in ChromIQ 4.3.86: a new hexagonal chart, 540 patches on A4](i1io_4386/2-create-chart-hex.png)

**Charts you made before** keep building and measuring exactly as they were,
including older hexagonal charts with their runs. A chart printed with an
older ChromIQ that used aiming **crosses** cannot be used on the table any
more: make it again (Create Chart, Generate) and print it.

---

## 5. Print and lay the sheet

1. Print the chart from the **Print Chart** tab, as for any other chart.
2. **Quit i1Profiler** if it is open. ChromIQ does not close it for you.
3. Switch the table on, with the arm at its resting place over the small white
   tile, and **nothing on the bed except your sheet**.
4. Set the arm's height for the paper, as X-Rite's guide for the table
   describes.
5. Lay the sheet the way the Measure tab shows it, as in ChromIQ's preview:
   strip A at the top, patch 1 at the top left.

---

## 6. Measure

1. On the **Measure** tab, choose the run with your table chart and press
   **START MEASUREMENT**. The table's own panel opens in the tab
   ("MEASURE · X-RITE i1iO TABLE (BETA)").
2. ChromIQ connects to the table and the i1Pro 2. If the table was just
   switched on, it asks before it starts it (the arm may go to its resting
   place).
3. **Calibration.** The i1Pro 2 calibrates on the table's white tile, with the
   arm at rest.
4. **Aim at the three brackets.** The table lets go of the arm so that you can
   move it by hand. Push the arm until the cross hairs of its sight sit on the
   **corner of the bracket**, the point where its two lines meet, with one
   hair along each line. Then press **Aimed** in ChromIQ, or press the button
   on the i1Pro 2 once. The order is: **top left, then bottom left, then
   bottom right**. The panel says which bracket comes next, and the preview
   rings the point.
   ![A square chart's corner bracket (4.3.84), as the sheet lies on the table: the corner sits just outside the patch corner, and both lines point back along the patch edges](i1io_4384/2-square-corner-bracket.png)
   ![A hexagonal chart's corner bracket (4.3.84): the same shape](i1io_4384/3-hex-corner-bracket.png)
5. **Take your hands away.** Before the arm moves after a question, ChromIQ
   asks you to confirm that your hands are away from the table.
6. **The arm reads the sheet**, row by row. The panel shows which row and
   patch is being read, and the preview frames the row.
7. **A row that cannot be read as a strip** is read again **patch by patch
   automatically**, once, and the next row is read as a strip again. A yellow
   notice under the preview says which row and why. This is normal and not a
   fault: on the first real test, 3 of 22 rows were refused as strips because
   the sheet lay a fraction of a degree turned, and all three were then read
   patch by patch. ChromIQ asks you only when the reason points at the sheet,
   the table, the instrument or your hand, or when the patch-by-patch reading
   fails too.
8. **Several pages:** when a page is done, ChromIQ asks you to lay the next
   one and to aim again.
9. **At the end** ChromIQ saves the measurement into the run, and the arm goes
   back to its resting place. You can then build the profile as usual.

**Stop.** The **Stop** button stops after the current step and keeps the arm
where it is; ChromIQ then asks what to do (save what was read, discard it, or
measure on). After a Stop, a problem report or a fault, ChromIQ asks you
before every further step for the rest of that sitting. **"Report a problem"**
is there for anything that looks or sounds wrong.

---

## 7. Safety, in plain words

- **Stay beside the table while it works.** This is a Beta, made without
  X-Rite's documentation.
- **The power switch stops the arm at once.** If anything looks or sounds
  wrong, switch the table off at its power switch. That is always allowed, and
  ChromIQ will never ask you not to. Leave it off for ten seconds before you
  switch it on again.
- Keep your hands away from the arm while it moves, and keep the bed free of
  anything but your sheet.
- ChromIQ writes nothing into the memory of the table or of the instrument.
- Connect exactly one i1Pro. If you own an i1Pro 2 and one of the first
  generation, unplug the one that is not in the arm before you start.
- Never unplug the table or the i1Pro in its arm while ChromIQ is using them.

---

## 8. What to send us

Every test helps, good or bad. Please send these two things:

1. **The sitting folder.** Each START makes its own folder, named with the
   date and time, inside the run's folder:
   `<your project>/runs/run<N>/i1io-table/<date-time>/`
   (by default the projects are in the **ChromIQ** folder in your home
   folder; Preferences > Paths shows where yours are). It holds the table's
   session log, what was sent and received, the times and the readings, but
   no serial numbers, no names and no folder paths. Please zip it.
2. **The app log.** Press the **?** at the top right of the main window, and
   on the first page of the Help window press **"Show the log file"**. It is
   also shown in Preferences > Paths, at "Log file:". Its usual place:
   - macOS: `~/Library/Logs/ChromIQ/chromiq.log`
   - Windows: `%LOCALAPPDATA%\ChromIQ\Logs\chromiq.log`

Attach both to [issue 129](https://github.com/itsab1989/ChromIQ/issues/129),
with a few words on what you saw: the table, the instrument, the firmware,
your system, which chart, and anything that surprised you. If you would rather
not post in public, say so in the issue and we will find another way.

---

## 9. In short: this is a Beta

- It has run on very few real tables: most of it on one i1iO 2 on a Mac, and
  full pages on a second one on Windows.
- Large sheets cut into pieces, Linux and Windows on ARM have not been tried on
  a real table.
- With the option off, ChromIQ works exactly as before, and nothing of the
  table is offered anywhere.
- With **IMPORT** on the Measure tab you can still bring back a measurement of
  a ChromIQ chart that you made in i1Profiler.

Thank you for trying it. Every report makes it better for every table owner.
