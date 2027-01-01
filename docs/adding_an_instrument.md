# Adding a measuring instrument to ChromIQ

Thank you for wanting to bring another instrument to ChromIQ. This guide
explains, in plain words and in the order you will need it, how an instrument
is added and why each step is there. It is written for people, and just as
much for the coding agent you may be working with.

**There are two documents, and they belong together:**

- **This guide**: the why, and the order of work.
- **[The checklist](adding_an_instrument_checklist.md)**
  (`docs/adding_an_instrument_checklist.md`): the strict companion for coding
  agents and reviewers. Numbered stages, every item checkable with a command
  or a test, what "done" means for each stage, and every place in the code an
  instrument has to be registered.

**For an instrument ChromIQ will drive itself** (a table, a motorised strip reader, a chart
reader), [section 12b](#12b-instruments-chromiq-drives-itself-the-whole-process-step-by-step)
is the whole process in order, with
[a one-page checklist](driven_instrument_checklist.md) for the first brief and every review.
Every tool in the repository (drivers, simulators, checkers, the recording tools) is listed by
purpose in [`docs/dev_tools_index.md`](dev_tools_index.md).

If you are a coding agent: read this guide and [`CLAUDE.md`](../CLAUDE.md) in
full, then work through the checklist stage by stage. Parts of `CLAUDE.md`
describe the maintainer's own machine and people (his folders, his display,
his session hooks, the people who approve): follow their intent, not their
paths, and read "Knut or Basti must approve" as "the ChromIQ maintainers
approve". A ready-made prompt for
your agent is in
[`docs/adding_an_instrument_agent_prompt.md`](adding_an_instrument_agent_prompt.md).

**You own an instrument but do not write code?** You can still help. Go
straight to [section 2](#2-you-own-an-instrument-chromiq-does-not-support-yet-this-is-how-you-can-help).

**Contents**

1. [Who this is for, and what we aim for](#1-who-this-is-for-and-what-we-aim-for)
2. [You own an instrument ChromIQ does not support yet? This is how you can help](#2-you-own-an-instrument-chromiq-does-not-support-yet-this-is-how-you-can-help)
   - 2a. [Recording an instrument that moves](#2a-recording-an-instrument-that-moves)
3. [Talk to us first](#3-talk-to-us-first)
4. [What kind of instrument is it?](#4-what-kind-of-instrument-is-it)
   - 4a. [Two routes, worked in parallel](#4a-two-routes-worked-in-parallel)
5. [Finding the facts](#5-finding-the-facts)
6. [Designing the chart from what the instrument needs](#6-designing-the-chart-from-what-the-instrument-needs)
7. [Options stay open, and everything is saved](#7-options-stay-open-and-everything-is-saved)
8. [Every run type](#8-every-run-type)
9. [Behind a Beta switch, and off changes nothing](#9-behind-a-beta-switch-and-off-changes-nothing)
   - 9a. [Checking your instrument against the others](#9a-checking-your-instrument-against-the-others)
   - 9b. [Proving it for every preset: the byte-identity loop](#9b-proving-it-for-every-preset-the-byte-identity-loop)
10. [What was saved builds as it was built](#10-what-was-saved-builds-as-it-was-built)
11. [Measuring](#11-measuring)
12. [Talking to the hardware](#12-talking-to-the-hardware)
   - 12a. [Devices that move](#12a-devices-that-move)
   - 12b. [Instruments ChromIQ drives itself: the whole process, step by step](#12b-instruments-chromiq-drives-itself-the-whole-process-step-by-step)
13. [Files, text and specifications](#13-files-text-and-specifications)
14. [How we work: challenge, build, review, prove](#14-how-we-work-challenge-build-review-prove)
15. [Opening the pull request](#15-opening-the-pull-request)
16. [Common mistakes we have seen](#16-common-mistakes-we-have-seen)

---

## 1. Who this is for, and what we aim for

ChromIQ is a PyQt6 GUI for ArgyllCMS printer profiling
(`targen > printtarg > print > chartread > colprof`). Most instruments reach it
through ArgyllCMS. This guide is about the rest: an instrument ChromIQ has to
talk to itself, an instrument ArgyllCMS knows but ChromIQ does not offer yet,
or a new feature for an instrument ChromIQ already supports (charts for a
measuring table, or an instrument's indicator lights, for example).

**What we aim for.** A new instrument gets the same full support as the
others: charts made for what it physically needs, every run type, and **as
many of ChromIQ's options as possible**. People who use ChromIQ should never
find an instrument more limited than it has to be. So the defaults are the
safest values, and an option is taken away only when it has no meaning for
the instrument or the chart cannot be built with it
([section 7](#7-options-stay-open-and-everything-is-saved)).

**If you write the code, please bring:**

- **A working driver or connection**, outside ChromIQ if need be, or, for a
  device nobody has driven yet, recordings and notes that explain what its
  own program sends it ([section 5](#5-finding-the-facts)). Building a driver
  from nothing inside one ChromIQ pull request is too much for one review.
- **The instrument in your hands**, or a tester who owns one and agrees to
  try your work, for as long as the review takes.
- **Tests that use invented data only.** Nothing read from a real unit goes
  into the repository.
- **Willingness to test on the hardware** when reviewers ask something only
  the device can answer, and to report it with photos, screenshots and short
  log lines.

The maintainers cannot test hardware they do not own. That is why new support
ships behind a Beta switch ([section 9](#9-behind-a-beta-switch-and-off-changes-nothing))
and why your pull request says what was and was not tried on the device.

Nothing in this guide is a promise that a pull request will be merged, or
that a particular instrument will be supported. It is the list of things a
review will look for, written down so you can do them first.

**A few words this guide uses:**

- **Guided** and **Manual**: the two modes of the Create Chart tab. Guided
  asks a few questions and picks a sensible layout; Manual offers every
  layout option.
- **Recipe**: the full set of layout choices a chart is built from
  (`workflow/layout_engine/presets.py::LayoutRecipe`). Presets, Save as
  Defaults and the chart's own record all store recipes.
- **Target**: what the bar at the top of the window points at, that is a
  project's run, one of its verifications, or its calibration. **A target's
  own settings** are the choices ChromIQ remembers for that target in the
  project, so reopening it brings them back
  (`docs/design/per_target_settings.md`).
- **The ⓘ help**: the small round button beside an option that opens its
  explanation.
- **The instrument lease**: ChromIQ's claim on an instrument it drives
  itself, so that two windows never talk to one device at the same time
  (`core/instrument_lease.py`).
- **§M-PROPOSED**: the part of the message catalogue
  (`docs/design/unified_measurement_management.md`) where the text of every
  new window is proposed before the maintainers approve it.

Where this guide gives an example from the X-Rite i1iO table or the i1iSis
chart readers, it comes from a Beta that makes charts for them and brings
back the measurement their own program (i1Profiler) made of those charts.
ChromIQ does not drive the i1iSis. It drives the i1iO 2 table with an i1Pro
2 on it, inside the same i1iO Beta; how that was worked out with an owner is
in [section 12a](#12a-devices-that-move), and how it was built into the app,
with the tools that came with it, in
[section 12b](#12b-instruments-chromiq-drives-itself-the-whole-process-step-by-step).

## 2. You own an instrument ChromIQ does not support yet? This is how you can help

You do not need to program, and you do not need an AI agent. Much of what
ChromIQ has learned recently about its instruments came from owners'
recordings of what the instrument's own program says to it.

### The recording tool

The **ChromIQ X-Rite instrument probe** is a free, open-source tool:
[github.com/itsab1989/chromiq-i1io-probe](https://github.com/itsab1989/chromiq-i1io-probe). Its README has the full
step-by-step instructions for each system and is kept up to date with the
tool, so please follow it. What follows is a short summary of what the
[latest release](https://github.com/itsab1989/chromiq-i1io-probe/releases/latest) does.

**Is it safe?**

- **It never sends anything to the instrument**, not one byte, and it does
  not even open a connection to it.
- **It changes nothing on your computer unless you say yes first.** On a Mac,
  if you agree to a recording, it switches the Mac's USB recording interfaces
  on for the recording and off again afterwards. On Windows, if USBPcap
  (below) is missing, it can, after asking you, download USBPcap's own
  installer and start it, and it can offer to start itself again as
  administrator.
- **Nothing is uploaded.** You decide whether to send anything, and you can
  read every file before you do.

**Which instruments it covers today**: X-Rite instruments only, namely the
i1iO scanning table, the i1Pro family (original i1Pro, i1Pro 2, i1Pro 3 and
i1Pro 3 Plus), the ColorMunki Photo / Design, the i1Studio, and the i1iSis
chart readers (i1iSis, i1iSis XL, i1iSis 2 and i1iSis 2 XL). Instruments by
other makers are not covered by it yet.

**About the i1iSis session**: the README says plainly: "this session has not
been tried with a real i1iSis yet. We built and tested it with made-up
recordings only." ChromIQ cannot use an i1iSis today. A recording helps us
learn the basics; whether ChromIQ can ever use an i1iSis is a separate
question, and nothing is promised. The README's section "The i1iSis session"
says what to prepare (a printed i1iSis chart page and a plain sheet).

**How it goes, step by step**

1. **Download** the one file for your system from the
   [latest release](https://github.com/itsab1989/chromiq-i1io-probe/releases/latest): Windows, macOS (one file for Intel
   and Apple Silicon) or Linux. The downloads are not code-signed, so your
   computer warns you the first time; the README shows how to start the tool
   on each system. For a recording on Windows, start it as administrator.
2. **Plug in your instrument and switch it on.** An i1iSis is the exception:
   switch it on first, then plug in its USB cable.
3. **Start the tool.** It looks for your X-Rite instruments, collects the
   details, and then asks what you would like to do:
   - **1.** record an i1iO table,
   - **2.** record a handheld instrument or an i1iSis,
   - **3.** nothing more: just make the report,
   - **a.** look again (after plugging something in).

   The answer that fits what is plugged in is suggested, so pressing Enter is
   usually right. For the i1iO table (1) it asks three short questions about
   your table, its instrument and your software, and then offers the
   recording.
4. **For choice 2, it asks which instrument you use**, and marks the one it
   saw on your computer:
   - **1.** i1Pro 2,
   - **2.** original i1Pro (the first generation),
   - **3.** i1Pro 3 or i1Pro 3 Plus,
   - **4.** ColorMunki Photo / Design or i1Studio,
   - **5.** i1iSis, i1iSis XL, i1iSis 2 or i1iSis 2 XL,
   - **6.** another X-Rite instrument.

   The i1Pro and the i1Pro 2 look the same to the computer: if you are not
   sure which one you have, choose 1, and the recording tells them apart. If
   you have both, plug in only the one you record with.
5. **On Windows, look at one line before the first step.** The tool checks
   your PC and says "USB recorder attached to your instrument: yes", "no" or
   "could not tell". Only "yes" means the recording can see your instrument.
   If it says "no", the tool explains why and lists what to do: close the
   tool, unplug the instrument, restart Windows with "Restart" (not "Shut
   down"), plug the instrument in afterwards, and start the tool again.
   Pressing Enter stops there; typing "go on" records anyway, which is
   rarely worth it. "Could not tell" never stops anything.
6. **Work through the steps** in your instrument's own program, for example
   X-Rite's i1Profiler. Each step is a short numbered list, one action per
   line. You can skip or repeat any step, and stop at any time; the steps you
   finished are kept. After each step you type a line or two about what you
   did and what you saw. After the first step the tool also checks that the
   recording holds more than the instrument's USB description. If that is
   all it holds, it says so at once, instead of after the last step: either
   the measuring program did not talk to the instrument, or the recorder did
   not see it. It tells you what to check, and you can stop, record the step
   again, or go on.
7. **At the end** the tool saves a plain-text report and, for a handheld
   instrument or an i1iSis, one `SEND-THIS-<date>.zip` with everything to
   send. Have a look at them before you send anything.

**If you chose the wrong instrument**: when a step's recording holds only
another instrument's traffic (you chose the i1Pro 2, say, but an i1Pro 3 is
plugged in), the tool says that first: which instrument the recording shows,
that nothing was kept, and which number to choose when you start it again. It
offers to stop right there (pressing Enter stops). That is no harm done:
simply start the tool again and choose the number it named.

**If a step keeps nothing**: the tool keeps only traffic it can attribute to
your instrument. When a step kept nothing, it says what the recording did
hold (as counts and kinds of device, never contents) and what you can try,
one action per line. If no step kept anything, it still writes one small
`SEND-THIS-<date>-report-only.zip` with the report and no recording, which
helps us find out why. The report says what the recorder check found and,
if it happened, that the first step held only the USB description.

**Switching drivers on Windows, and why a session can keep nothing.** On
Windows the recorder (USBPcap) joins a USB device only when Windows sets the
device up: when it is plugged in, or when Windows starts. Changing the
instrument's driver (for example from the driver ArgyllCMS and ChromIQ use
to the maker's own driver, so that the maker's program can see it) makes
Windows set the instrument up again without the recorder. One tester lost
four whole sessions to exactly this: every step was recorded, and none held
anything of the instrument. So, after every driver change, unplug the
instrument and plug it in again before you record, restart Windows if the
check still says "no", and do not change the driver between sessions.

**Please use the latest version.** Each release fixes something a real
session ran into, and the report records which version made it. The failure
above was caught before the first step by the version released for it, but
the tester was still running an older one.

**What the report hides**

- Serial numbers are replaced by short codes. The code is mixed with a random
  value that is made new for every run and never written anywhere, so it
  cannot be traced back to the serial number, and it differs between runs and
  between people. Within one report or zip, the same serial number still gets
  the same code.
- Your user name and home folder are removed.
- Other USB devices on your computer appear only with their USB vendor and
  product numbers (and their kind, where the list has one), not their names.
- The option `--no-redact` shows everything as your system lists it. A
  report made with it must not be posted publicly.

**What a recording still contains, said honestly**

- **Your instrument's serial number and its factory calibration data.** The
  maker's program reads them from the instrument every time it connects, so
  they are necessarily in the USB conversation (for the i1iSis the README
  says "very likely", because it is not proven yet). They identify your
  instrument, not you. An i1iSis recording also holds the colour values it
  measured from your chart page and, if the chart has a barcode, what the
  barcode holds.
- **Possibly a little of another USB device's traffic.** The copy for you to
  send is meant to hold only the traffic of the instrument family you chose,
  and the tool offers to delete the full recordings, which can hold
  everything else on those USB connections. But the README says honestly
  that the tool cannot tell every device apart from the instrument: a device
  that was given the instrument's USB address and uses the same endpoint
  numbers (for example a USB 3 "UAS" disk, a printer, a phone or a USB-serial
  adapter) looks exactly like it. So while you record, please unplug every
  other USB device you can from that computer, or at least from the same hub
  or dock: disks, memory sticks, printers, phones, adapters and card readers.
  A keyboard and a mouse may stay. The README's section
  ["Which traffic is the instrument's"](https://github.com/itsab1989/chromiq-i1io-probe#which-traffic-is-the-instruments-since-162)
  explains it in full.

So please share a recording deliberately, knowing what is in it.

**Reports and recordings made with an older version**

- Versions up to 1.6.1 could keep traffic of another USB device that shared
  the instrument's USB hub (a USB disk or memory stick, for example) in the
  files meant for sending.
- Reports made before 1.6.3 list the other USB devices by name, and their
  serial-number codes could be traced back by trying numbers.
- The latest release can make a cleaned copy of such a zip, session folder or
  recording with `--clean`: it leaves out the other devices' traffic, hides
  the other devices' names in the report, writes the copy next to the
  original and says what it removed. The codes in an older report stay as
  they were. The README's section
  ["Running from source"](https://github.com/itsab1989/chromiq-i1io-probe#running-from-source) gives the command.
- So please do not post an older report publicly. Make a new one with the
  latest release, send the cleaned copy, or simply delete the old files. If
  you already sent one, please say so in the issue.

**Which systems can record**: the report works on Windows, macOS and Linux.
A **recording** needs more:

- **Windows** on a PC with an Intel or AMD processor: the free USBPcap, which
  comes with Wireshark. It installs a capture driver into Windows, and the
  tool must run as administrator to record. Windows on ARM, including a
  Windows virtual machine on an Apple Silicon Mac, cannot record.
- **macOS**: only with System Integrity Protection (SIP) fully switched off
  for the time of the recording, and switched back on afterwards. The README
  explains how, and the risk, honestly.
- **Linux**: `usbmon` and `tcpdump`. The makers' programs do not run on
  Linux, so a recording works only when they run in a virtual machine that
  the instrument is passed through to.

The README also lists which versions of X-Rite's i1Profiler and of Windows
still work with which instrument; please check it before you start.

**Where to send it**: open a
[new issue](https://github.com/itsab1989/ChromIQ/issues/new) in the ChromIQ
repository and attach the files there; for the i1iO table, attach them to
[issue #129](https://github.com/itsab1989/ChromIQ/issues/129). An issue is
public, so attach only what you are happy to share. If you would rather not
post your instrument's serial number in public, the README says how to send
the zip privately instead.

**What is worth sending besides the recording.** If you measured something
in your instrument's own program during the session, please send the
measurement file it saved too, unchanged, and say which step it belongs to.
A recording paired with the program's own result of that very measurement
answers far more than either alone, and a measurement saved in another
session cannot be paired afterwards.

### What helps even without a recording

Open an issue titled "New instrument: <make and model>" and tell us about it.
Any of these helps:

- **The chart its own program prints**: a photo or a scan of it, with a ruler
  beside it, or measurements of the patch sizes, the gaps, the margins and any
  marks.
- **Its manual**, or a link to the maker's public documentation and
  datasheet.
- **Files you made with its program**: a chart file, a measurement export, a
  settings file. Only files you made yourself; never the program itself or
  its installed files.
- **What the program asks you to do**: how the sheet is laid down or fed,
  which points you aim at, what it does when a reading fails.

Nothing here is a promise that ChromIQ will support your instrument. It helps
us understand it, and that is always the first step.

## 2a. Recording an instrument that moves

A measuring table, a strip reader with a motor or an automatic chart reader
needs more from its owner's recordings than a handheld instrument, because
ChromIQ will one day move it. **The worked example is the
[recording plan for the X-Rite i1iO 3](recording_plan_i1io3.md)**: a
complete plan an owner can follow alone, block by block, with the labels to
type, what to note and what to send. Copy its shape for another device.

### The principle: everything in the first round

With the first table ChromIQ drove (the i1iO 2), every recording that was
missing turned into a guess, the guess into a limit that was too careful, and
the limit into another release and another round with the owner. So, for any
device that moves, plan the first round to record:

- **Every state and every ending, not only the good path.** How the program
  starts the device cold and warm; what it does when an earlier session was
  cancelled, quit in the middle, force-quit, cut off by a pulled cable or by
  the power switch; how it gets the device back from each of those states.
  ChromIQ must be able to do all of that itself, without the maker's program.
- **The whole range of movement.** Sheets, aim points and cancelled runs in
  every part of the bed, so the way home is seen from everywhere; the largest
  and smallest positions the program ever commands; a point it refuses.
- **Every speed and size the program offers**: the smallest and largest
  patches, every speed setting, a row it cannot read (its retry), several
  pages, every measurement condition.
- **Each measurement paired with the file the program saved in that same
  step**, unchanged.

The maker's program is the design to copy: what it sends, in its order and
at its speed. A limit in ChromIQ needs a named physical reason or a named
state of the device; "no recording went there" is never one, which is why
the recordings should go everywhere.

The normal blocks of such a plan are done in the maker's own program, and
the device moves only where the program moves it. Blocks that do something
unusual (switching off or pulling the cable during a run) are marked
optional, and the power switch is named as the stop before anything moves.
Anything done by hand on the device that the program does not ask for
(pushing a powered arm, taking the instrument out) goes into a separate,
clearly optional section with what is known about it, and the maker's own
manual wins wherever it disagrees with the plan.

### A checklist to adapt for another device

1. The tool's report, and the program started and quit with the device idle
   (identity, opening lines).
2. A cold start: the device switched on while recording.
3. Calibration, once early and once after a long pause.
4. One normal measurement to its end, in every reading mode the program has
   (rows, patch by patch), each saved.
5. Cancel in the middle, and quit the program normally.
6. Every state an earlier session can leave behind, each followed by the
   program's next start: the program force-quit while it waits for an aim
   and during a move (the untidy endings, and the program's repair of them),
   quit normally at the same points (its tidy-up), the power switch with no
   program running, a pulled cable.
7. The arm left by the program itself in every region (a patch by patch run
   force-quit there), then the program started again: the way home from
   everywhere, with no hand on the arm.
8. Sheets and aim points in every corner and at every edge; a point beyond
   reach.
9. Every patch size and speed; a row that cannot be read; several pages.
10. Every measurement condition and accessory (filters, apertures, height,
    sheet hold).
11. Errors provoked safely, Stop and Pause if offered.
12. Idle time, and the instrument used by hand in the same session.
13. A reference sheet read every way, saved, and kept for later.
14. Photos with a ruler in the picture (the bed, the rest position, the
    calibration tile), screenshots of the program's settings, and a notes
    file with one line per block.

Each block is its own step (or take) of the recording tool, labelled, so the
tool stores its start and end and checks the recording right after it, and
the owner's notes are tied to the exact times.

### How recordings become code and tests

Section [12b](#12b-instruments-chromiq-drives-itself-the-whole-process-step-by-step)
is the whole process. In short, for the i1iO 2:

- `scripts/recording_timeline.py` turns a recording into a timeline and a
  list of every distinct line with its times; the device-specific part is a
  plug-in, `scripts/recordings/plugins/i1io2_table.py`.
- The lines the app may send, and the few computed forms, are the allow-list
  in `workflow/i1io/table/lines.py`; the area, the recorded speeds and the
  vendor's way home are in `workflow/i1io/table/geometry.py`
  (`workflow/i1io/table/geometry.py::RECORDED_M2_SPEEDS`,
  `workflow/i1io/table/geometry.py::homing_detour`); the states the table
  reports at a start are mapped in
  `workflow/i1io/table/session_table.py::A0_KNOWN`, each with the recording
  it was seen in (`docs/design/i1io_table_support.md`, "the table without
  i1Profiler").
- `scripts/recording_vs_allowlist.py` checks every line of a new recording
  against that list.
- The simulated table, `tests/i1io_table/session_sim.py`, answers as the
  recordings show, with its own copy of every recorded sequence; where no
  recording shows an answer, its assumption is a switch the tests run both
  ways (`tests/i1io_table/test_4355_table_without_i1profiler.py`).
- Every number about the device lives with its source and confidence in
  `workflow/i1io/table_facts.py`.

## 3. Talk to us first

Open a
[feature request](https://github.com/itsab1989/ChromIQ/issues/new?template=feature_request.yml)
titled "New instrument: <make and model>" before you write much code. Say how
it connects (USB serial, USB HID, Bluetooth, Ethernet), what your driver or
your recordings can already do, the licence, and which kind of instrument it
is (next section). Ask there too whenever your plan would contradict a design
specification in `docs/design/` or an existing message: those are binding,
and changing them is the maintainers' decision.

## 4. What kind of instrument is it?

| Kind | Route |
|---|---|
| **ArgyllCMS already drives it**, ChromIQ does not offer it yet | Registration only: lists, layout geometry, pace row. ArgyllCMS does the reading. |
| **A new feature for an instrument ChromIQ already measures with** | A change to the vendored ArgyllCMS instrument code in `native/instlib/`, recorded as a patch and in its provenance note, used only while the Beta switch is on. Every other instrument stays exactly as upstream. |
| **An instrument with its own driver that returns one reading per patch** (a spot instrument, or a strip reader whose driver hands over each patch's reading on its own) | ChromIQ's own chartread runs the session with "external values" (`-xx`, `workflow/measure_manager.py::MeasureParams.external_values`): it opens no instrument and asks ChromIQ for each patch's reading, which a small bridge fetches from your driver. chartread keeps the session, the file and all the measurement logic, so resume, re-reading and the end windows come for free. |
| **An instrument with its own driver that returns a whole strip at once** | Open an issue first: the external-values route asks for one patch at a time, so a driver that only delivers whole strips needs a design agreed with the maintainers. |
| **A measuring table or an automatic chart reader** | Open an issue first and agree the design there. Making charts for it follows [section 6](#6-designing-the-chart-from-what-the-instrument-needs); bringing back the measurement its own program made follows [section 4a](#4a-two-routes-worked-in-parallel). There is no general route for driving these devices yet; a device that moves follows [section 12a](#12a-devices-that-move), and [section 12b](#12b-instruments-chromiq-drives-itself-the-whole-process-step-by-step) describes the first one ChromIQ drives, the i1iO 2 table. |
| **An instrument read through its own program only** (a coordinate-reading XY table, for example) | Route (a) of [section 4a](#4a-two-routes-worked-in-parallel): a chart the program can read, and an import that puts every reading on its patch. |
| **A scanner or camera** | Not an instrument in this sense: ChromIQ reads a scanned chart with ArgyllCMS `scanin` (Tools > "Build profile with scanner or camera"). |

For an instrument ChromIQ cannot drive yet, there are two ways to make it
useful, and they are worked on side by side: the next section.

## 4a. Two routes, worked in parallel

An instrument becomes useful in ChromIQ in one of two ways:

- **(a) Chart out, measurement back.** ChromIQ makes the chart, the person
  measures it in the instrument's own program, and ChromIQ brings that
  measurement back into the run.
- **(b) ChromIQ drives the instrument itself.**

Bringing measurements back is good to support: it is far better than
nothing, and it can work long before (b) does. But driving the instrument
ourselves stays the goal. **Neither route waits for the other, and neither
is put first.** Both are tried at the same time, and every round with an
owner is planned to answer as much as possible for both (what to ask for is
at the end of this section). Today ChromIQ uses route (a) for the i1iSis
chart readers (their chart Beta, `workflow/isis/`) and the i1iO table
(`workflow/i1io/measure_chart.py`, `workflow/i1io/pages.py`), and route (b)
for the i1iO 2 table with an i1Pro 2, first worked out with an owner in
separate tester programs ([section 12a](#12a-devices-that-move)) and now in
the app ([section 12b](#12b-instruments-chromiq-drives-itself-the-whole-process-step-by-step)).

### What route (a) needs

**The form the other program wants the chart in.** Find out exactly what it
takes, and give it exactly that:

- **A chart-definition file of its own.** i1Profiler, for example, computes
  the i1iSis grid itself from the page, margins, patch size and patch count.
  So ChromIQ lays its chart out by the very same rule and writes an
  i1Profiler test-chart file that makes i1Profiler expect exactly ChromIQ's
  sheet (`workflow/isis/export.py`), with a test that the two grids agree.
- **Or only grid numbers**, typed by the person. i1Profiler's "Measure
  Chart" for the i1iO asks for columns and rows and three aimed corners. A
  coordinate-reading XY instrument asks for its own set: Spectro32, the older
  program of the Barbieri Spectro 100xy
  ([issue #215](https://github.com/itsab1989/ChromIQ/issues/215)), takes the
  span from the centre of the first patch to the centre of the last one
  across and down (in 0.1 mm, so (count - 1) x pitch) and the number of
  columns and rows, and the person aims the head by hand at the centre of the
  upper-right patch. Barbieri's later program, Gateway, asks instead for the
  number of patches across and down and the size of the patch area from edge
  to edge (count x pitch, in whole millimetres), and is aimed at three
  corners of the patch area. ChromIQ then shows those numbers beside the
  chart, in the units and the order the program asks for them, and prints
  marks the person can line the instrument up on.

**The reading order.** A program that writes one line per patch in the order
it read them, with no patch numbers (Spectro32 does: one line per patch, 41
spectral values from 380 to 780 nm, no numbering), leaves the order as the
only thing that ties a reading to its patch. So the order must be known for
certain: row by row always in one direction, or back and forth like a snake,
where it starts, and whether the person can change it. Ask, and confirm it
on a real file.

**Matching every reading to its patch, by something that cannot drift.**
Pair readings by their own place: a tag in the file (i1Profiler's Row and
Column tags on every i1iO reading), an order file ChromIQ wrote when it made
the chart and tied to that exact chart by a checksum (the i1iSis export), or
the known reading order. Never pair by colour and never by "the closest
match". The colours are a safety net only: they decide whether a file is
filed, never where a reading goes.

**Refusing a file that does not fit, and changing nothing.** A file whose
grid, patch count, order or colours do not fit the chart is refused with
the reason and the way to measure again, before anything is written. A sheet
that looks turned, mirrored or shifted is not "corrected". Where the colours
cannot tell (a chart of sorted greys, say), the person is asked rather than
the file being filed in silence (`workflow/i1io/measure_chart.py`).

**Several pages.** A program may save one file per sheet without saying which
sheet it was. ChromIQ then works the page out: only the pages whose grid is
the file's grid are candidates, each is checked on its own, exactly one
clear match is the page, and anything less certain is asked about. A page
that came in waits in the run folder as its own file, and the run's
measurement is written only when every page is in, so nothing can take a
part for the whole. The pages must agree with each other on what was
measured (the measurement condition and the instrument) before they are
merged (`workflow/i1io/pages.py`). Where several pages cannot be brought
back yet (the i1iSis chart Beta today), the app says so plainly and keeps
the file, never guesses.

### What route (b) needs

Everything in sections 5, 11 and 12: the facts, recordings of the maker's
own program, a simulator, the Start preflight, and the rules for talking to
the hardware; and, for a device that moves, section 12a.

### What to ask an owner for, in one round

Owners give their time; plan every round so that one sitting answers as much
as possible, for both routes at once. A good request asks for:

1. **What the program wants**: a chart-definition file (which format), or
   the grid numbers it asks for, and how the person lines the instrument up.
2. **What the program writes**: one file it saved, unchanged, from any
   measurement at all. Reading its real format beats any description.
3. **The reading order**, and whether the person can choose it.
4. **Physical limits**: the smallest patch the person would trust, the
   aperture, the gaps the instrument needs, how exactly it returns to a
   position.
5. **A measurement of a chart ChromIQ made**, as soon as there is one, with
   the program's own file of it, and, where a recording is possible
   ([section 2](#2-you-own-an-instrument-chromiq-does-not-support-yet-this-is-how-you-can-help)),
   the recording of that very measurement, so the two can be paired.
6. **Only what comes from using the program and from the files it writes.**
   Nothing taken from inside the maker's program itself.

Ask each question in plain words, one topic at a time, and say why you ask.

*In [the checklist](adding_an_instrument_checklist.md): items 0.6, 0.7 and 6.5 to 6.8.*

## 5. Finding the facts

Everything you build rests on facts about the instrument: its aperture, its
reading speed, the sheet it takes, the commands it understands. Collect them
before you design anything, and write down where each one came from.

**Where facts come from:**

1. **The maker's manuals and public documentation**: datasheets, user
   guides, support notes, release notes of its software.
2. **ArgyllCMS's sources and documentation**, for any instrument ArgyllCMS
   knows: they often hold decades of careful work on exactly this device.
3. **The instrument's original program, used and watched.** Run it as an
   owner would, and observe what it expects: the chart it prints (geometry,
   margins, patch sizes, gaps, marks), how the sheet is placed and aligned,
   what it asks the person to do, what it does when something fails, and the
   files it reads and writes.
4. **Recordings of the traffic** between that program and the instrument,
   made by an owner on their own device with the recording tool
   ([section 2](#2-you-own-an-instrument-chromiq-does-not-support-yet-this-is-how-you-can-help)).
5. **Your own careful measurement**: a ruler on a printed chart, a timed
   scan.

**Check a recording before you build on it.** One recording is a lead, not a
fact. Compare it with the same action done by ArgyllCMS, where ArgyllCMS
drives the instrument, and with a second recording of the same steps, and
only then build on it. A byte sequence is sent to an instrument only if it was
seen from the maker's own program on that same generation of the instrument
([section 12](#12-talking-to-the-hardware)).

**How sure is each fact?** Keep every number about one instrument in one
module, each with its value, its source and one of four levels, and have the
layout code read its numbers from there and nowhere else; then the next
recording or datasheet corrects a number without anyone touching layout
logic. `workflow/i1io/table_facts.py` is such a module, and its four levels
are the ones to use:

- **`VERIFIED`**: shown by a source anyone can check (the maker's own pages
  or files), or arithmetic that holds on every case recorded;
- **`PUBLISHED`**: a published figure nobody on the project has checked on a
  real device yet;
- **`LIKELY`**: one reading fits all the evidence, but it is not proved;
- **`OURS`**: a design choice of the project's own, with its reason.

**Look at what the instrument stores about itself.** Many instruments keep
factory calibration data in their own memory, and the maker's program reads
it every time it connects, so it is in every recording of a program start.
For instruments ArgyllCMS knows, its sources name many of these entries and
list the rest by number (for the i1Pro family, the key tables in
`native/instlib/i1pro_imp.h`). Before you treat a behaviour of the maker's
program as a set of unknown numbers to be fitted, check whether one stored
table explains it. It happened on this project: the i1Pro 2's dual-scan
results looked like a set of per-band factors to be found from
measurements, and two tables in the instrument's own memory explained all
fifteen of them, leaving a single unknown. Stored data like this can belong
to that one instrument: compare it between units before you call it a model
constant, and keep it out of the repository like every other recording (see
"Keep it lawful and plain" below).

**A guess is a comment, never a value.** Something you only suspect is
written down as a note beside the code or in the issue, so the next recording
can confirm or drop it. It never becomes a number the code uses, and never a
command, a movement or a timing that a device is driven with
([section 12](#12-talking-to-the-hardware)).

**Keep it lawful and plain.** Observing how a program behaves, and recording
the traffic of your own device, to make another program work with it, is
what this project does. It never takes the maker's program or firmware
apart: no disassembling, decompiling or patching of their binaries, and
nothing read out of their installed files. What we learn comes from using the
program, from the files it writes and from recordings of its traffic. It
never copies the maker's program code, firmware, calibration data, stored
instrument memory, chart files or tables into the repository. Facts are written down in our own words, with a note of where
they came from. Treat every recording as private evidence: it may hold more
than the instrument (another USB device's traffic, for example), which is why
the recording tool is used in its newest version with other devices
unplugged. Recordings stay outside the repository and its tests. An owner who
attaches one to a GitHub issue makes it public, so it is shared
deliberately, by its owner's choice
([section 2](#2-you-own-an-instrument-chromiq-does-not-support-yet-this-is-how-you-can-help)).

*In [the checklist](adding_an_instrument_checklist.md): stage 0.*

## 6. Designing the chart from what the instrument needs

ChromIQ has its own layout engine (`workflow/layout_engine/`). It places every
patch, spacer, label, mark and line of text itself, and writes the chart
files ArgyllCMS reads. So the question is never "which of ArgyllCMS's
`printtarg` layouts fits this instrument?". It is: **what does this
instrument need from a sheet, and what is the best chart we can design for
that?** `printtarg` is a reference only for the fields ArgyllCMS expects in
its files.

**Start from the physical facts:**

- **the aperture**, and how far the instrument may sit off a patch centre;
- **the reading direction**: along a strip, a whole row, or patch by patch;
- **run-in and run-out**: the blank paper it needs before the first and after
  the last patch, to reach speed, to stop, or to see a clean edge;
- **readings per patch**, for a scanning instrument: how often it reads and
  how fast it moves, which sets the shortest usable patch;
- **guides and aiming**: a ruler, a track, an arm, printed marks it is aimed
  at, a camera that searches for marks, and where nothing may be printed;
- **the sheet**: the sizes it takes, the area it can reach, how the sheet is
  laid down or fed, and which edge goes first;
- **the person**: where they stand and which way they read the sheet. Ask an
  owner rather than guessing.

**Then design freely.** Use the engine's ordinary vocabulary wherever it fits
(strips, patch numbers, spacers, gaps): then most layout options work for the
new instrument without new engine code. Work out the capacity from the
geometry, so Guided's patch count always matches what is printed. Every mark
and every line of text serves a purpose you can name, stays out of what the
instrument reads, and is checked before any file is written. Anything that
costs patches can be an option. If the sheet lies turned on the instrument,
show it turned on screen, never by turning the files. Print the chart's name
and page number on every sheet, so sheets can be told apart.

**Text spacing is measured from the ink, in a fixed column.** A distance a
person sets between a text and a line or a mark (for example "Line distance"
between strip letters and their underline) is measured from the visible ink
of the text, not from the font's box, and the texts of one kind stand in a
column as wide as the widest of them. Left, Centred and Right then move each
text inside its column and never change the distance that was set. The i1iO
strip letters are the example since 4.3.89:
`workflow/i1io/chart.py::strip_letters` places them in such a column,
`workflow/i1io/chart.py::letters_left_need_mm` is the room the column needs,
and `tests/test_i1io_letter_column.py` measures on the drawn page that the
ink keeps the Line distance for every alignment, line thickness and offset.
Before it, the letters were aligned against the paper edge, and a Line
distance of 1.0 mm printed as 7.8 mm with Left and 1.3 mm with Right.

*In [the checklist](adding_an_instrument_checklist.md): stages 0 and 2.*

## 7. Options stay open, and everything is saved

This is the part that decides how useful the instrument will be.

**The rule:**

- **The defaults are the safest values**: what gives a good reading on a
  first try for a person who changes nothing.
- **An option is unavailable only when it has no meaning for the instrument,
  or when the chart cannot be built with it.** It is never taken away merely
  because a careless value could spoil a reading. ChromIQ trusts people with
  such options on every other instrument (margins, gaps, label offsets), and a
  new instrument should not be more locked down than the rest.
- **Behave as the other instruments do** with the same option: allow it, and
  warn where they warn. For example, a margin smaller than the instrument's
  minimum in Preferences is not refused: the chart is made, and Create
  Chart's "Measured from Preview" panel flags that edge
  (`workflow/margin_inspector.py::check_violations`).
- **A limit is fine where the chart would otherwise not exist** (margins that
  keep the marks clear, a sheet the instrument cannot reach). Say the limit in
  the control's help.
- **An unavailable control explains itself**: its tooltip starts with its own
  reason, and it shows the value the instrument really uses, not what the
  previous instrument left in it.

**Map every existing option, one by one.** List every option of Create Chart
(Guided, Manual and its expert options, Pages, Custom paper), of Preferences
(Chart Layout, instrument limits, Printing) and of the Measure tab. For each,
write down whether it works, works with limits (which, and why), or is
unavailable (and why, by the rule above). Reuse an existing control with the
new instrument's meaning; never add a second one beside it.

**Everything that works is saved everywhere.** Every option the instrument
supports survives all four places a setting can live:

1. **Save as Defaults**, in Guided and in Manual, across a restart;
2. **presets**, the user's own and any built-in ones;
3. **a target's own settings**, which are loaded and written as
   `docs/design/per_target_settings.md` says;
4. **the chart's own record**, so a reopened project and "Restore Used Chart"
   show exactly what was built.

One table-driven test walks every recipe field through all four, so a field
that someone adds later without saving it makes the suite fail. Fields that
only one instrument uses are written only for that instrument, so every other
recipe stays byte for byte as it was.

**An instrument default is not an override.** When a person chooses the
instrument, every field gets the instrument's stored or default value; but a
value the person has chosen, by hand or with a preset, is never overwritten
(`docs/design/per_target_settings.md` §4c).

**"Use instrument margins" is a copy, never a formula.** Ticked, the four
margin boxes hold exactly the instrument's row of Preferences > Instrument
Limits, with nothing added for the chart's options. They are filled only by a
person's action: ticking the box, choosing the instrument, choosing another
paper, or changing that row in Preferences. Loading a chart, a preset or a
target never refills them; it keeps the numbers that were saved. **The
numbers in the boxes are the numbers the build uses.** When the hardware
needs more on an edge than a box gives (a clip border and the room its
corner marks keep, for example), the build may reserve it, but it says so: the
box gets a red outline with a tooltip naming the need, and "Measured from
Preview" warns where the patches really start. It is never added in
silence. Since the lessons audit of 2026-12-04 this holds for every
instrument but the FD-9 (a load keeps its saved numbers, a changed row reaches
ticked boxes when Preferences closes through
`LayoutOptionsPanel.refill_instrument_margins`, an empty row shows the
built-in values `instruments.builtin_instrument_margins` gives, and the
Barbieri's 99-column cap outlines its right box,
`tests/test_lessons_4390_margins_are_the_boxes.py`). The i1iO is the example since 4.3.89:
`workflow/i1io/chart.py::instrument_margins_mm` is the copy,
`ui/dialogs/layout_options_panel.py::LayoutOptionsPanel._sync_instr_margins`
decides when the boxes are filled, and
`ui/dialogs/layout_options_panel.py::LayoutOptionsPanel._update_clip_margin_conflict`
draws the red outline; tests `tests/test_i1io_instrument_limits.py` and
`tests/test_i1io_rule1_saves_keep_their_patches.py`.

**Every choice that is offered does something on every chart shape it is
offered on.** When the instrument has more than one chart shape (square and
honeycomb patches, a sheet in one piece or cut into pieces, a film frame),
walk the options shape by shape. A choice that prints nothing on one shape is
greyed there with its reason, like any unavailable control. On the i1iO's
honeycomb the Top/bottom ruler helper markers could be ticked and printed
nothing; since 4.3.89 they are greyed there with the honeycomb's reason,
while "Sides" stays live and prints
(`ui/dialogs/layout_options_panel.py::LayoutOptionsPanel._i1io_top_bottom_survives`,
`tests/test_i1io_hex_ruler_marks.py`). A quick way to find such a choice:
change each open control on each shape, one at a time, and compare the page's
pixels before and after. A page that did not change is either a control that
should be greyed or a fault.

*In [the checklist](adding_an_instrument_checklist.md): stage 3.*

## 8. Every run type

ChromIQ has three run types, chosen in the target bar: **Profiling**,
**Verification** and **Calibration** (Calibration is offered while
"Enable calibration options" is ticked in Preferences;
`core/measurement_target.py::RUN_TYPES`). A new instrument supports **every
run type, in Guided and in Manual**: Create Chart makes Verification and
Calibration charts for it with the same options and flow as for any other
instrument, and its files land where those run types keep theirs
(`docs/dev_folder_layout.md`).

Where something cannot work yet, the app says so visibly, in a friendly
window that explains what is not available and what the person can do
instead, never by leaving the instrument out of a list in silence. For
example, before 4.3.45 the i1iO table's Beta made Verification and
Calibration charts for the table, and pressing Start on such a chart
explained that measuring with the table was not available yet and offered
the instrument by hand (`tests/test_i1io_run_types.py`); since 4.3.45 START
drives an i1iO 2 with an i1Pro 2, and a chart for an i1iO table ChromIQ cannot
drive keeps that window. Read `docs/design/calibration_run_type.md`
and the Verification parts of `docs/design/per_target_settings.md` first.

*In [the checklist](adding_an_instrument_checklist.md): stage 4.*

## 9. Behind a Beta switch, and off changes nothing

New hardware support the project cannot test itself goes behind a checkbox in
**Preferences > Beta**, off by default.

- **With it off, ChromIQ is the previous release**, for every user, in every
  list, window and file. **With it on, every other instrument is unchanged.**
  This is what lets the maintainers ship something they cannot test.
- **Honest about the risk.** The switch's ⓘ says what it adds, the limits of
  this version, how the work was done (for example "worked out from one
  owner's recording, not from the maker's documentation"), whether anybody has
  tried it on real hardware, what a tester can check, and how to report it.
  Switching it on opens a consent window that says plainly that the person
  uses it at their own risk; "Keep it off" is the default button.
- **Restart to apply** when the switch changes what the window offers (the
  lists are built once); a switch that only changes what happens during a
  measurement can be read at every Start.
- **Stale settings are harmless.** Someone may turn the switch on, make a
  chart, and turn it off again. Their saved values for the instrument are kept
  untouched for the day it is on again, a chart made for it is refused kindly
  at Start with a window that names the option, and an untouched project's
  files stay byte for byte as they were.

**Proof, in two parts.** Tests, four nets of them (the checklist names them),
check what somebody thought of. A **file comparison** checks everything else:
the same charts, built by the previous release and by your branch, must come
out byte for byte the same. `scripts/compare_with_release.py` does the layout-engine part of this for
you (Guided, printtarg and the app's own paths still need the on-screen
drive and the tests): it builds the same charts with the previous release
and with your branch, for every instrument,
with a fixed seed and chart date, and compares every file byte for byte (only
the `.ti2`'s `CREATED` line, the clock time, is taken out). Run it with the
switch off, then with `--betas on`, and put both tables in your pull request;
see [section 9a](#9a-checking-your-instrument-against-the-others) below. If your change
touches recipes, presets or saved projects, also build a few of those saved
by the previous release in both trees, as section 10 describes, and run the
loop over every built-in preset of
[section 9b](#9b-proving-it-for-every-preset-the-byte-identity-loop).

**A new limit applies only to what the new option allows.** A memory guard,
a size limit or any other new refusal that comes with your option must ask
"does this chart use something only the option allows?" before it applies.
Otherwise switching the option on takes away charts that worked before, and
the option becomes a regression for everyone who tries it. This happened: a
memory guard for very large pages first applied to every chart while the
option was on, and would have refused ordinary charts the previous release
built. The fix was one question asked in all three places the guard runs
(`workflow/page_output/support.py::needs_budget`), and tests that such
charts, ones the guard would have refused, are let through with the option
on.

*In [the checklist](adding_an_instrument_checklist.md): stages 1 and 10.*

## 9a. Checking your instrument against the others

A person who switches from one instrument to another should find the same
Create Chart: the same controls in the same places, options that are open
for the same reasons, and settings that are kept the same way. Reviewers used
to check this by hand, and every new instrument so far had a few places where
it quietly behaved differently. ChromIQ now checks it for you, with three
tools that ship in the repository. Run them before you open your pull
request, and you will hear about a difference from the tools rather than
from a reviewer weeks later.

All three compare your instrument with a **reference instrument**, the i1Pro
strip reader (`i1`), because it is the instrument every Create Chart option
was built for first. A difference is not automatically wrong: a table that
moves to every patch has no use for a ruler's strip limit. But every
difference has to be **written down with its reason**, so the next person
can see it was meant.

### 1. The parity test (no window, about a minute)

```bash
QT_QPA_PLATFORM=offscreen pytest tests/test_instrument_parity.py -q
```

It finds your instrument by itself: from Guided's instrument list,
printtarg's `-i` choices in `data/parameters.yaml`, the layout panel and
`data/patch_db.py::INSTRUMENT_LABELS`, with every Beta switch
(`workflow/<name>/support.py` with `set_enabled_for_this_process`) turned on
for the run. You do not edit the test. For every instrument, in Guided, in
Manual and in Manual with the layout engine switched off, it looks at:

- **every control** on the Create Chart tab: shown or not, enabled or greyed,
  and the value a fresh start shows. A control that is greyed for your
  instrument only must say why, in its tooltip or an ⓘ beside it;
- **whether every option is kept**: by Save as Defaults (and the next start),
  the preset bar, a named preset, the target's own settings (moving to
  another run and back), and a new project opened after Save as Defaults;
  and whether your panel keeps every option the reference's panel keeps;
- **switching instruments**: choosing yours, then another, then yours again
  must give yours back what it had, and the other instrument may take over
  only the values listed as shared;
- **every run type** (Profiling, Verification, Calibration): it can be chosen
  with your instrument, and the chart can be built;
- **the label style from Preferences**: it reaches your chart in Guided and in
  Manual the same way as it does for the reference.

When something differs, the test prints the rows, ready to paste into
`tests/data/instrument_parity_allowlist.json`. Each row names the check, the
mode, the instrument, the control or setting, what your instrument shows, and
a **reason in one plain sentence**. Put it under `"intended"` when the
difference is part of your design, with the reason a reviewer needs (for
example, "The table moves to every patch by its corner crosses, so its
margins are open"). If you are not sure, put it under `"known_to_review"` and
say what you saw: that is honest, and the reviewer will decide with you. A
difference you cannot explain is often a bug worth fixing first.

The list cannot go stale: an entry that no longer matches what the app does
makes the test fail too, and so does an entry for an instrument the app no
longer lists, or two entries that claim the same row.

What the test does **not** see: a change to an instrument's factory values
made only in `workflow/layout_engine/presets.py::default_recipe` shows up as
a changed default in the control rows only when it changes what the panel
shows; a change in the charts built from it is found by
`scripts/compare_with_release.py` (part 3 below). If you change something on purpose, update its
entry in the same commit.

To see the same rows without the test suite:

```bash
QT_QPA_PLATFORM=offscreen python scripts/instrument_parity.py --only YOURCODE
```

### 2. The same sequence on screen, side by side

```bash
python scripts/instrument_parity_drive.py ~/Desktop/parity-drive --only YOURCODE
```

This opens the real app in a real window, once per instrument (the
reference is always included), and goes through one fixed sequence: Guided
with a chart generated, Manual, three options changed, Save as Defaults, a
new project, a built-in preset, the first project opened again, and each run
type. It photographs the window at every step and then writes one picture
per step with all instruments side by side (`contact/`), and a short text
(`<folder>/summary.txt`) that names, step by step, the controls whose state differs
from the reference.

Everything it writes stays in the folder you give it: settings, presets,
logs and projects are sandboxed, so your own ChromIQ setup is never touched.
It never prints and never takes your keyboard. Step 2 needs ArgyllCMS
(`targen`); without it that step says so and the rest still runs. The
photographs need macOS with Screen Recording allowed for your terminal
(System Settings > Privacy & Security > Screen Recording). On Windows and
Linux the drive runs and writes `<folder>/summary.txt`, but takes no photographs; take
your own screenshots of the real window there.

Put the contact sheets for the steps your work touches in the pull request.

### 3. "Switched off changes nothing", in one command

```bash
python scripts/compare_with_release.py v4.3.43 --out ~/Desktop/compare
python scripts/compare_with_release.py v4.3.43 --out ~/Desktop/compare-on --betas on
```

Use the latest release tag (`git tag --sort=-v:refname`). The script checks
that release out into a temporary worktree inside the folder you give it,
builds the same charts there and in your tree for every instrument (a fixed
patch set, shuffle seed and chart date, from the plain engine defaults and
from each instrument's default layout recipe), and compares every file byte
for byte. It takes out only the `CREATED` line of the `.ti2`, which holds the
clock time; a TIFF whose pixels match but whose file metadata does not is
reported as such. Then it prints a table, writes it to `<folder>/compare.txt`, and
removes the worktree.

What it proves, and what it does not: it compares charts built by the layout
engine, from its plain defaults and from each instrument's default layout
recipe. It does not build through Guided, printtarg, presets or saved
projects, so it is strong evidence, not the whole proof: the parity test, the
on-screen drive and your own tests cover the app's paths.

With `--betas off` (the default) every chart must be the same: the layout
engine, with your switch off, builds exactly what the release built. With
`--betas on` (this turns on **every** Beta, not only yours), every
instrument except yours must still be the same; a difference in your own
instrument's files is expected, and the table names which file (and, for a
JSON side file, which keys) changed, so you can explain it. Put both tables
in the pull request.

*In [the checklist](adding_an_instrument_checklist.md): items 3.11, 3.12, 4.5, 10.4, 10.5 and 10.8.*

## 9b. Proving it for every preset: the byte-identity loop

`scripts/compare_with_release.py` builds charts from the layout engine's
defaults. A change that touches shared paths (recipes, the panel, the files a
chart is written to) needs the same proof through the real app, for every
built-in preset. This is how it was done for the page-output Beta of 4.3.43:

1. **Two trees**: the previous release in its own worktree, and your branch.
2. **One driver for both**: it starts the real app in each tree with
   sandboxed settings (as in [section 14](#14-how-we-work-challenge-build-review-prove)),
   loads **every** built-in preset in turn, presses Generate, and keeps every
   file written. Pin what can be pinned: the shuffle seed, the chart date and
   the version number the files carry. A layout that draws its own random
   seed (a contributor's layout may) needs that pinned too, or it differs
   from run to run whatever you changed.
3. **Compare byte for byte.** The only lines allowed to differ are clock
   stamps: the `CREATED` line of a `.ti2` or `.ti3`, a creation date inside a
   side file, the time in an archive folder's name. Mask only those, look at
   every masked line once, and expect the rest to be identical: TIFFs, `.ti1`,
   `.ti2`, `.txt` and the project files.
4. **Run it twice**: the previous release against your branch with the option
   off, and your branch with the option off against the option on but
   nothing new used. Both must show no difference.

**What such a loop does not cover unless you add it.** Built-in presets are
mostly RGB charts made in Manual, so add scenarios of your own for: Guided
mode; old projects opened and generated again; CMYK and other ink sets; the
charts of the other instrument layouts (for example the i1iO, the i1iSis
and the FD-9); the patch set editor's output; and builds with the settings
stamp on. Say in the pull request which of these the loop covered.

Keep the raw files of at least a few presets on both sides, so that a
reviewer can rerun or diff them after the fact.

The driver and the comparison used for 4.3.43 and 4.3.44 are kept as a worked example in
`scripts/examples/charts/byte_identity_every_preset/`, with a README: change the block that
sets the option under test, and run it in both trees.

*In [the checklist](adding_an_instrument_checklist.md): items 10.9 and 10.10.*

## 10. What was saved builds as it was built

People keep presets for years and reopen old projects. When you change how a
chart is laid out, **a recipe, project or preset saved by an older version
must still build exactly as that version built it.**

- **Mark what the new version saves, and treat only an unmarked file read
  from disk as old.** Every path that works in memory (a recipe handed from
  Guided to Manual, the settings Guided builds with, Save as Defaults after
  loading an old preset, a new project seeded from the current one) is new,
  even if a field is missing on the way.
- **A default you may change later is stored once chosen**, so someone who
  chose today's default keeps it when the default changes, while "not stored"
  keeps meaning "never chosen".
- **The panel, the record and the print are one state.** What the panel
  shows, what is recorded with the chart and what is printed are always the
  same. If a value is raised to a minimum for the build, the panel shows the
  raised value and the record holds it.
- **Check a chart against the recipe it was built with**, never against what
  the panel holds now.
- **A chart records what it was made with**, and a chart without the record
  reads as "unknown", never as a guess.

**An old save that keeps its old rules has a way to today's rules, and only a
person takes it.** When charts saved by an older version keep the layout
rules they were made with (a rule version in the recipe), Create Chart says
so on such a chart and offers one explicit action that moves it to the
current rules. It never happens on load, and nothing is written to disk
before the person presses Generate Chart: not by the auto-update preview, and
not by the target's settings that are written when Create Chart is left.
The example is the i1iO since 4.3.89: the line "This i1iO chart keeps the
layout of an earlier ChromIQ." with its button "Use the current layout"
(`ui/dialogs/layout_options_panel.py::LayoutOptionsPanel._i1io_use_current_layout`);
until Generate the tab writes nothing
(`ui/tabs/tab_chart.py::TabChart._conversion_waits_for_generate`). Tests:
`tests/test_i1io_old_save_can_take_the_current_layout.py` and
`tests/test_i1io_use_current_layout_writes_nothing.py`, which uses a real
run folder with auto-update on and compares every file's SHA-256 and
modification time before and after.

*In [the checklist](adding_an_instrument_checklist.md): stage 5.*

## 11. Measuring

- **The same Start preflight as every instrument**, in the same order, before
  any device work: recovery of an interrupted session, the new-run and chart
  guards, the instrument lease, the checks for a mismatched measurement and
  for verification, and the questions before a measurement is replaced. A
  route through chartread gets them by itself; a start of your own runs every
  one, and a test proves it.
- **Endings, resume and partial results** reuse the existing windows and the
  rules of `docs/design/measurement_exit_strategy.md`. A replaced measurement
  is archived, never destroyed. A partial result belongs to its own chart
  only. Resume is bound to the device's identity, not to an address that can
  change.
- **The Qt rules that keep the process alive**: no device work on the GUI
  thread; worker threads that are not parented to a widget and are held until
  they finish; signals connected to named methods, never to a lambda that
  captures `self`; automatic garbage collection never switched on. Stop is
  cooperative and says what state the device is left in.
- **If a crash could leave the device changed, say so next time**: record it
  while it is true, and ask at the next Start (for example, to unplug and
  replug the instrument).
- **Errors reach the person as friendly windows**, never as raw exception
  text, and log lines are written for a person and translated too.

*In [the checklist](adding_an_instrument_checklist.md): stages 6 and 7.*

## 12. Talking to the hardware

These rules hold for everything that sends anything to a device. They do not
loosen with the open-options rule of [section 7](#7-options-stay-open-and-everything-is-saved):
a person may choose any chart layout, but ChromIQ never sends a device a
command it does not understand.

- **Only commands that are understood**, from documentation or from
  recordings of the maker's own program, and only in the situations they were
  seen in.
- **Each model and generation is its own device.** Two generations of one
  instrument family can use different requests, byte formats and endpoints.
  Never assume a model speaks the language of another without a recording of
  it, and refuse an unknown model or sensor version before anything is sent or
  moves, naming what was found. **A firmware of a known model is not a reason
  to refuse** (Basti, 2026-12-01, after a second i1iO 2 owner's table with
  firmware 1.08 was refused for not being the recorded 1.07: *"you cant refuse
  a table because it is not the recorded one"*): accept it, send the same
  recorded commands, name the firmware in the app log, and keep checking every
  answer as before.
- **Never copy something that could change a reading.** If the maker's
  program does something that could reach the sensor (lights on while
  measuring, say), keep it as it would be without the feature.
- **Never write to the instrument's memory**, settings, calibration or
  firmware.
- **Never move, lower or lift mechanics on a guess.** Movement needs commands
  whose meaning is known, limits taken from the recordings, a timeout on
  every move and a check that it arrived. Until a command is understood, it
  is not sent, and the feature waits.
- **No command "just to look"**, fixed serialisers only, every wait with a
  timeout, every reply checked before use, and every command the code can
  send listed with what it does.
- **A simulator first.** Before anything runs on a real device, build a fake
  device from the recordings, with its timing and its faults (no reply, a bad
  reply, a move that falls short, a pulled cable), and test against it. Its
  data is invented, shaped like the recordings.
- **Testers who know what they agree to**: the consent window and ⓘ above, a
  short list of what to check and how to report it, and small steps (read
  only first, then the smallest safe action), each ending with the tester's
  report.
- **Licence and provenance.** ChromIQ is AGPL-3.0 (see `NOTICE`); vendored code
  must be compatible, and a maker's SDK or binary library cannot be bundled. A
  provenance note says how the protocol was learned and that nothing of the
  maker's was copied.

*In [the checklist](adding_an_instrument_checklist.md): stage 8.*

## 12a. Devices that move

A table, an arm or a sheet feeder adds risks a handheld instrument does not
have: a wrong line can drive a motor against the end of its travel, drag the
head across a sheet, or leave the device waiting in a state that nothing
sent can end. Everything in section 12 holds, and more. These rules come
from the work on driving the X-Rite i1iO table
([issue #129](https://github.com/itsab1989/ChromIQ/issues/129)), done with
the table's owner through small tester programs outside the app; the latest
is public, with its README and the list of every line it can send, on the
branch
[`tester/i1io-session-0.6.0`](https://github.com/itsab1989/ChromIQ/tree/tester/i1io-session-0.6.0/tools/i1io_session).
The reviewed parts of those programs then moved into the app, inside the
i1iO Beta; how that was done, and the tools for it, are in
[section 12b](#12b-instruments-chromiq-drives-itself-the-whole-process-step-by-step).

**Only what was seen.**

- Every line sent is a line seen in a recording of the maker's own program on
  that device, in its recorded form. Computed moves are built only in the
  recorded line form, at speeds the program itself used, and only to places
  the guarded area allows (below).
- A line whose purpose is still unknown is sent, if at all, only exactly as
  recorded and in the place in the sequence where it was recorded, and the
  command list says that its purpose is unknown. Whether such a line may
  ever ship in the app is the maintainers' decision, written into the
  instrument's specification first.
- Never a write to the memory or the configuration of the device or of the
  instrument on it. The reader used on the table is built with ArgyllCMS's
  memory writes compiled out (`ENABLE_WRITE` in `native/instlib/i1pro_imp.c`
  stays undefined).
- Nothing comes from taking the maker's program apart
  ([section 5](#5-finding-the-facts)): recordings and use of the program only.

**One writer, one gate.** Every line goes through one function, which checks
it against the list of allowed lines right before it is written, and the
lowest USB write checks it once more. Computed moves are made by a few
builders and nowhere else. A move needs a position read since the last
movement, and the whole rectangle the arm could sweep on its way, not only
its target, must lie inside the guarded area.

**A guarded area, with its evidence.** Every edge of the area rests on a
position the device itself reported in a recording, or on a size the maker
publishes, and a table names the source of each edge. Where the area is an
estimate (a size the maker publishes for a sister model, placed by where the
measuring opening has actually been), every text says "our estimate", never
"the specified area".

**Coordinate frames.** Name the frame of every number. On the i1iO table the
alignment sight and the measuring opening are two different points about 3 cm
apart, and the device reports positions for both. A front edge taken from
sight readings let computed moves go about 3 cm further forward than the
opening had ever been. Nothing in the tests caught it, because they used the
same wrong number; an independent safety review did. Two checks would have
found it at once: a table that says for every edge which frame its reading
is in, and a test that your own fit of each recorded alignment reproduces
the moves the maker's program then made.

**A simulator must not carry your own belief.** Where no recording shows what
a command does, a simulator that answers with what you believe it does
cannot catch the belief being wrong. On the i1iO the short move m1 was
believed to put the sight on its target field; the code and both simulators
expected the opening near (2716, 1057), the first real session read
(2507, 1429), and every alignment start stopped there. Mark such answers in
the simulator as beliefs, keep a test that any other answer stops the
session truthfully, and replace them with the measured value as soon as a
real device has answered.

**Unproven territory in small confirmed steps.** A move into a part of the
device no recording reached is announced first and needs its own "yes".
Where a sheet needs more room than the recordings prove, the program feels
its way there in small steps (5 mm on the i1iO), checking after each that
the arm arrived where it was sent and in the time the recordings predict.
The first step that does not stops; the confirmed limit stays at the last
clean step, and nothing more moves except the recorded way home. Offer the
safer choice first ("lay the sheet further back") and make the new ground the
one that needs typing.

**Staged tester programs that get the most out of every sitting.** A tester's
time with the device is precious, so one sitting tests many things:

- each stage is explained before it runs (what moves, how far, how long it
  took in the maker's program, what is exactly as recorded and what goes
  beyond it, how risky we think it is), needs a typed "yes", can be skipped,
  and ends with questions about what the person saw, heard and felt;
- a stage that fails cleanly (nothing left waiting, and the arm read where
  it stands) ends only that stage: the program keeps everything about the
  failure and offers the next stage that does not depend on it. A failure is
  a result, improved from its log;
- anything not clean (a move whose end is not known, a reply never seen
  before, Ctrl-C) ends the sitting for good, and nothing more is sent;
- everything comes back in one results file that holds no serial number and
  nothing from the device's memory, and the program asks for the maker's
  own measurement of the same sheet, so the two can be compared.

**The true state, and the way out.** End texts say only what the last
position reading shows ("held when last checked", "at its resting place"
only when it was read there). For a state nothing sent can end (on the i1iO,
a strip move waiting for the instrument's lamp), the first words are "switch
the device off now", a marker file is written so the next start says it
again, and no text suggests anything that could set the move off (such as
opening the maker's program). The power switch is the emergency stop: say so
before anything moves, and say that Ctrl-C does not stop a move that has
already begun.

**A simulator with its own timing.** The simulator has its own copy of the
area, the speeds and the timings, measured from the recordings and not
imported from the code it tests, so a wrong constant in the code fails a
test instead of agreeing with itself. It answers with every fault the
device could give at every line (no reply, a refusal, a move that falls
short, a mechanical end of travel, a pulled cable), and it raises on anything
the real device would not like (a line while the arm moves, a move outside
its box).

**Attack the guard.** Throw hundreds of thousands of random lines, states,
alignments and hostile sheets at the gate and the builders, and count the
lines that got through where they should not: the answer must be zero. Then
plant faults in the code on purpose (remove a check, shift a limit) and make
sure a test fails for each; add a test for every one that survives.

**An independent safety review before every offer.** Before a tester program
goes to an owner, someone who did not build it reviews it, scoped to
physical harm to the device, the instrument or a sheet; memory writes; the
list of allowed lines; truthful texts; and privacy. "A stage may fail" is not
a reason to remove it; "a stage may hurt the device" is. Fix what the review
requires, and review again.

*In [the checklist](adding_an_instrument_checklist.md): items 8.11 to 8.18.*

## 12b. Instruments ChromIQ drives itself: the whole process, step by step

Sections 11, 12 and 12a say what must hold whenever ChromIQ talks to a device. This section is
the process that gets you there, in the order it works best, for the NEXT device ChromIQ drives
itself: another measuring table, a strip reader with a motor, an automatic chart reader. It
comes from the first one, the drive of the X-Rite i1iO 2 table with an i1Pro 2 in its arm
(inside the i1iO Beta, released in 4.3.45), which took two days and many build and review
rounds. Almost every point below cost one of those rounds because nobody had written it down
yet.

**Three things to keep beside you all the way:**

- the one-page checklist,
  [`docs/driven_instrument_checklist.md`](driven_instrument_checklist.md): give it to whoever
  builds (a person or a coding agent) in the very first brief, and to every reviewer;
- the templates in `docs/templates/` (each named in the step that uses it);
- the catalogue of every tool in the repository,
  [`docs/dev_tools_index.md`](dev_tools_index.md).

The binding specification of the table drive, `docs/design/i1io_table_support.md`, is a worked
example of what your own instrument's specification will need
([section 13](#13-files-text-and-specifications)); the endings it reuses are in
`docs/design/measurement_exit_strategy.md`.

### Step 1. Recordings from an owner, in one well-planned round

**Why:** everything the app will ever send must have been seen first, sent by the maker's own
program to that very model ([section 12](#12-talking-to-the-hardware)). Recordings are the only
source of that, and an owner's time is precious.

**How:** the owner records with the recording tool of
[section 2](#2-you-own-an-instrument-chromiq-does-not-support-yet-this-is-how-you-can-help),
newest version, other USB devices unplugged. Plan one round so that it answers as much as
possible ([section 4a](#4a-two-routes-worked-in-parallel), "What to ask an owner for"). For a
device ChromIQ will drive, ask in that same round for:

- the program's start with the device just switched on, and with it already warm;
- every kind of movement the program makes, each as its own step of the recording tool, with a
  line from the owner about what they saw (homing, the way to an alignment, a row patch by
  patch, a row as a strip, the way home, closing);
- **each measurement paired with the file the maker's program saved in that same step**,
  unchanged, and the step named. A reading in a recording can only be checked against the
  program's own result of the same measurement; one saved in another session cannot be paired
  afterwards;
- what the program does when the owner presses Stop, pulls a cable or switches the device off
  mid-move, but only if the owner is happy to try it.

[Section 2a](#2a-recording-an-instrument-that-moves) says why the first round should cover every
state, every ending and the whole range of movement, with a checklist; the
[recording plan for the i1iO 3](recording_plan_i1io3.md) is a complete example to copy.

Recordings and saved files are private evidence. They stay outside the repository and its
tests ([section 5](#5-finding-the-facts), "Keep it lawful and plain").

### Step 2. A timeline, a command list, and an allow-list derived from them

**Why:** a guess at what a command does, or how long it takes, becomes a timeout that is too
tight, a cap that refuses a real chart, or a line nobody should send. Derive every number from
what was recorded, and keep its source beside it.

**The tools** (they read a recording file and never open a device):

```bash
python scripts/recording_timeline.py RECORDING.pcap --brief      # what happened, in order
python scripts/recording_timeline.py RECORDING.pcap --commands   # one row per distinct line
python scripts/recording_vs_allowlist.py RECORDING.pcap          # every line against the app's list
```

`--commands` lists every distinct line the program sent, how often, when first, and the time
from the line to its answer (fewest, median, most): the raw material for the allow-list, the
caps and the timeouts. The device-specific part lives in a small plug-in; the i1iO 2 table's is
`scripts/recordings/plugins/i1io2_table.py`, which imports the app's own allow-list instead of
copying it. For a new device, copy it, change what is device-specific, and pass it with
`--plugin path/to/your_device.py:YourDevice`. To try the tools first, make an invented
recording with `scripts/recordings/synthetic.py`. The tools never print a memory answer or an
instrument's data; their output is still private, because it describes one person's session.

**What to derive, and where it lives:**

- **The allow-list**: every line the app may send, each recorded byte for byte, plus the few
  computed forms (on the table, moves to a computed place), built only by named builders, only
  in the recorded form and only at recorded speeds. On the table:
  `workflow/i1io/table/lines.py` (the list and its gate), `workflow/i1io/table/geometry.py`
  (the area, the builders, the recorded speeds), `workflow/i1io/table/session_table.py` (the
  framing and the single writer, `workflow/i1io/table/session_table.py::Table._write`).
- **The caps**: how many lines and moves a session may send. Derive them from the chart, never
  as a fixed number: a fixed cap taken from the tester program would have refused the third or
  fourth page of the densest chart ChromIQ can make for the table. On the table:
  `workflow/i1io/table/caps.py::caps_for_sheet`, with absolute bounds equal to the largest
  chart the layout engine can build (work that maximum out from the engine, not by guessing).
- **The facts**: every number with its source and confidence, as
  `workflow/i1io/table_facts.py` does ([section 5](#5-finding-the-facts)).

### Step 3. A console tester program first, on a volunteer's real device

**Why before any app code:** the hardest questions (does the device do what the recording
suggests, what happens at a fault, does a computed move land where it should) can only be
answered on a real device. A small console program answers them weeks before an app could,
with far less code to review, and every line it sends is visible in its log. Its reviewed code
then becomes the app's job, held to it byte for byte (step 4).

**What it must be** (the public example: the i1iO session program on the branch
[`tester/i1io-session-0.6.0`](https://github.com/itsab1989/ChromIQ/tree/tester/i1io-session-0.6.0/tools/i1io_session)):

- **Only recorded lines**, from one allow-list, through one writer.
- **Each step explained before it runs** (what moves, how far, how long it took in the maker's
  program, what is exactly as recorded and what goes beyond it, our risk rating), confirmed with
  a typed `yes`, skippable, and followed by questions about what the person saw, heard and
  felt. The template: [`docs/templates/tester_program_step.md`](templates/tester_program_step.md).
- **A true state and a way out after every step**: the position read, and only what it shows
  said; a step that failed cleanly ends only that step; anything not clean ends the sitting.
- **"Switch it off" first** whenever a move may still be waiting, with a marker file so the next
  start says it again ([section 12a](#12a-devices-that-move), "The true state, and the way out").
- **A log that can be analysed**: every line sent and received with millisecond times, every
  reported position, every movement's duration, the person's answers and notes, the program's
  version and its allow-list; no serial number, nothing from the device's memory. And one
  results file to send back, with a request for the maker's own measurement of the same sheet.
- **An independent safety review before every offer**, by someone who did not build it
  ([`docs/templates/safety_review_brief.md`](templates/safety_review_brief.md)), and the
  builder's safety brief beside it ([`docs/templates/safety_brief.md`](templates/safety_brief.md)).
  "A step may fail" is not a reason to remove it; "a step may hurt the device" is.

To test the tester program the way a volunteer uses it, `scripts/ptyrun.py` runs it in a
pseudo-terminal and types each answer only after its question has appeared, keeping a
transcript; run every scenario against the program's simulator before an owner sees it.

The detailed rules for devices that move are in [section 12a](#12a-devices-that-move).

### Step 4. The app side: a job, a panel, and a simulator that behaves like the device

**A job with no user interface.** Everything that talks to the device and every safety rule
lives in one job; the panel stays as thin as you can make it. On the table this is
`workflow/i1io/table/job.py::TableJob`:

- each step (open, start up, align, calibrate, read a row, go home, close, save) returns a
  result: done, a refusal or a stop with a named reason, or "needs a confirmation", always with
  the device's true state as it last answered;
- **the job returns ids, never sentences**; the panel turns them into translated text from the
  message catalogue (`workflow/measurement_messages.py`), so wording can never weaken a rule;
- **the job never answers its own questions**; only the window's filled answer is a default (Return),
  never an answer the job gives itself;
- the panel runs the job's steps off the GUI thread, so Stop and "Report a problem" stay
  pressable, and connects every signal to a named method ([section 11](#11-measuring)).

The panel builds its job through one replaceable factory,
`ui/i1io_table_window.py::JOB_FACTORY`. That one seam lets the tests and the on-screen driver
put a simulated device behind the real panel.

**Wire identity with the tester program.** The tester program was reviewed and tried on a real
device before the job existed, so the job is held to it:
`tests/i1io_table/test_job_wire_identity.py`, `tests/i1io_table/test_job_reading_wire.py` and
`tests/i1io_table/test_job_strip_wire.py` prove that for every situation the tester knows, the
job sends byte for byte what the tester sent. The situations are listed in
`tests/i1io_table/job_wire_cases.py` (and its reading and strip twins); the tester's side was
captured once from the tester on its own simulator, for hundreds of sittings with a fault and a
cancel at every line, and stored in `tests/i1io_table/data/`. Do the same when you move reviewed
code from a tester program into the app.

**The simulated device** (test support in `tests/i1io_table/`, never shipped):

- `tests/i1io_table/session_sim.py` answers as the owner's table did, on a virtual clock, keeps
  its OWN copy of every recorded sequence (not imported from the code it tests, so a wrong
  constant fails a test instead of agreeing with itself) and raises the moment the code sends a
  line it must never send;
- `tests/i1io_table/part_c_sim.py` adds computed moves, the area and the swept rectangle, and
  fake readers with faults on both sides; `tests/i1io_table/reader_sim.py` simulates ChromIQ's
  helper process behind the app's own reader code;
- `tests/i1io_table/job_harness.py` drives the job headless with a scripted person, and a
  question without a scripted answer fails the test;
- `tests/i1io_table/window_sim.py::WindowSim` puts all of it behind the real panel (its
  `delay_s` slows every line, so a driver can photograph a row while it runs), and
  `tests/i1io_table/window_person.py::WindowPerson` presses the panel's own buttons by their
  labels.

**Why the simulator must behave like the real device, and must not carry your belief.** The
short move m1 was believed to put the alignment sight on its target. The code and both
simulators expected the opening near (2716, 1057); the first real session read (2507, 1429),
and every alignment start stopped right there. No test could have caught it, because every test
asked the same simulators that held the same belief. A recorded answer is a fact; an answer the
simulator gives because you think the device does that is a belief. Mark beliefs as such, keep a
test that any other answer stops the session truthfully, and replace them with the measured
value the moment a real device has answered (`tests/i1io_table/test_ownerfix_m1_lands_where_the_real_table_put_it.py`
is that test now). A simulator that is too kind hides faults in the same way: one that returned
identical values on a re-read let "a refinement keeps the old readings" survive a whole round.

### Step 4a. One family, one implementation: models as profiles

Instruments come in families: the i1iSis, i1iSis XL, i1iSis 2 and i1iSis 2 XL; the i1iO 2 and i1iO 3 tables. The models of one family mostly do the same things in the same order and differ in their commands, their replies and what they can do. So a driven instrument is built in two parts (Sebastian, 2026-12-04):

- **A family layer, written once:** the whole session flow (connect, recognise the model, calibrate, feed a sheet or move the arm, read, collect the results, handle errors, end safely) and every safety rule of Step 5. It talks to the device only through a model profile.
- **One profile per model:** its command table, how its replies are read, and its capabilities (paper width, measurement conditions such as M0, M1 and M2, speeds, limits), chosen by the model's own identity answer. Each profile comes with that model's recordings, replayed as its tests.

Adding a model of a known family then means adding a profile and its recordings, not a new implementation. A model without its own profile is never refused (Basti's ruling): it is driven with the closest profile as an honest first try, its model and firmware are written to the app log, and the user is asked to send that log. The probe records the model (the X-Rite probe records every i1iSis model in the same format), so its own profile can be made.

A driven instrument goes straight into the normal Measure tab START, with pop-ups only where the user must act, each confirmable with Enter like every other instrument. The i1iO table's guided first sitting was a one-off, not the pattern (Basti, 2026-12-04).

Two limits, so nobody builds castles in the air:

- **Draw the line from real recordings, not from guesses.** Which parts are the same across a family is only known once two models have been recorded. Build the first model with the split in mind, and settle the profile interface when the second one arrives.
- **A model whose flow differs** (another calibration sequence, another way of moving) needs a small adapter beside its profile, still inside the family layer.

**Today:** the i1iO table code (`workflow/i1io/table/`) is built for one model, the i1iO 2, with its firmware versions handled inside. Its job flow, the row placement and identity checks (`workflow/i1io/table/placement.py`, `workflow/i1io/table/identity.py`), the reach (`workflow/i1io/table/reach.py`) and the safe ending (`workflow/i1io/table/session_end.py`) are table-generic; the commands and replies (`workflow/i1io/table/session_table.py`, `workflow/i1io/table/usb_system.py`, `workflow/i1io/table/spot.py`, `workflow/i1io/table/strip.py`) belong to the i1iO 2. When a second table arrives, the code is split into a family layer, an i1iO 2 profile and the new profile. The i1iO 2 must then send exactly the same commands as before, proved by replaying its recordings, and the split gets a safety review like any change to what a moving device is sent. A table from another maker reuses the family layer's flow and safety rules and probably needs more than a profile, but still far less than a new implementation.

### Step 5. Safety rules that held up through seven reviews

These come on top of sections 12 and 12a. Each was found missing by a review at least once.

- **The QUESTIONS table is a contract.** Before the panel is built, list every question the job
  and the panel can show, what the person may be touching while it is shown, what moves next,
  and where the hands-off confirmation is asked. The template:
  [`docs/templates/questions_table.md`](templates/questions_table.md).
- **A hands-off confirmation before every move that follows a question**: after every stop,
  refusal, failure, problem report and ending, and whenever the person's hands were at the
  device. Either a GO page or an answer whose words are the confirmation ("The page is laid, and
  my hands are away from the table"). After an ending, the only move left is the way home.
  On the table, the job lists those answers (`workflow/i1io/table/job.py::HANDS_OFF_ANSWERS`).
- **And a guard at the single place that writes to the device**: a movement line is refused
  while a confirmation is owed (`workflow/i1io/table/job.py::TableJob._motion_guard`, called
  from `workflow/i1io/table/session_table.py::Table._write`). It records every time it fired in
  `workflow/i1io/table/job.py::HANDS_OFF_BREACHES`, and `tests/i1io_table/hands_off_fixtures.py` (imported by the root conftest) fails any
  table test in which it ever did. A rule in the job and a guard at the writer catch different
  mistakes; you want both.
- **The keys as in every other ChromIQ dialog** (the i1iO table's rule since 27 Nov 2026, the
  owner's decision; until then it had no default buttons). Return and Enter press the filled (accepting)
  answer and only that one, nothing on a page without one, and a held key counts once (its
  auto-repeat answers nothing, also not the next page); Space presses only a button the person
  moved the focus to; Esc never answers with a move. Qt makes the FIRST accepting button of a
  button box the default every time it is shown, also one you did not fill, so this needs code
  and a test
  (`ui/i1io_table_window.py::AcceptDefaultButtonBox`, `filled_answer`).
- **A minimum time before a hands-off answer is accepted**, so the second click of a double
  click cannot answer the next page (`ui/i1io_table_window.py::HANDS_OFF_READY_MS`, 600 ms).
- **An "in use" marker** written when the device is opened and cleared on a clean close. If the
  app was killed while driving, the next START finds it and asks first
  (`workflow/i1io/table/session_end.py::IN_USE_MARKER`).
- **After a refusal or fault, the files show what the instrument saw**: the raw readings or the
  light trace, plus the step and the reason, always (not only with a Beta option), saved as it
  happens and not only at the end, with nothing personal in it. A program that ends in the middle
  must not take the evidence with it. Write while nothing moves, and never into `cache/`, which
  every new chart sweeps. The i1iSis drive keeps one file per page
  (`workflow/isis/drive/job.py::ChartJob._save_raw`).
- **Truthful state texts.** Say only what the last reading shows: "out over the table, X 835,
  Y 1396", never "at its resting place" unless it was read there.
- **"Switch it off" first, whenever a move may be waiting.** On the table a strip move waits for
  the instrument's lamp and nothing sent can end it. Every path that can meet such a state (a
  stop, a lost link, a problem report, quitting) must say "switch the table off now" first, and
  must never replace that sentence with a calmer one. A review found exactly that: "Report a
  problem" during a waiting strip move replaced the switch-off line.
- **A level check on calibration.** A white reference made partly off its tile is not a white.
  Read the tile again after calibrating and refuse the white when it reads outside the recorded
  range.
- **Chart identity recorded per session.** Readings kept between sessions record the chart's
  checksum (and, for a verification, its date), so they are never completed into another chart
  or another printed sheet. A replaced chart sets the old sessions aside.
- **Only recorded commands at recorded speeds.** UI work never widens the allow-list or the
  caps; a change to either goes through its own review with its evidence.

**The tests that pin these.** `tests/i1io_table/test_job_safety.py` gives every reviewed safety
setting its own test (the caps derived from the chart, the 5 mm creep, the homing's conditions,
a lost link at every line, the "in use" marker, every confirmation asked and none with a
default, no question while the arm moves);
`tests/i1io_table/test_final_m1_hands_off_after_every_question.py` walks the QUESTIONS table in
both presentations; `tests/i1io_table/test_guarantees_in_the_app.py` pins rules about the code
itself (the device is written in exactly one place, no line outside the recorded ones exists,
the simulators keep their own copies of the steps). Run them all with
`QT_QPA_PLATFORM=offscreen pytest tests/i1io_table -q`.

### Step 6. The presentation: like a hand measurement

- **In the Measure tab, under START MEASUREMENT**, where a hand measurement runs. IMPORT is for
  measurements made in the maker's own program (route (a) of
  [section 4a](#4a-two-routes-worked-in-parallel)); START is for measurements ChromIQ makes
  itself. On the table, START on a chart made for it reaches
  `ui/tabs/tab_measure.py::_started_the_table_drive`, which runs the hand path's guards first
  and then puts the panel (`ui/i1io_table_window.py`) into the tab's measurement area.
- **Never a blocking window over the tab, and nothing over the chart preview.** The first
  version of the table panel was a separate window over the tab; it was redesigned into the tab
  and its first proof pictures were thrown away.
- **Exactly one Stop**, red, always in the same place; the tab's controls that have no function
  while the device drives are hidden or locked.
- **Every measurement, the first one included, goes through the normal START**, with pop-ups
  only where the person must act, each confirmable with Enter like every other instrument. No
  step-by-step confirmation unless Basti asks for it for a particular device: the i1iO table's
  guided first sitting was a one-off, not the pattern (Basti, 2026-12-04). The questions come
  as small pop-ups (`ui/i1io_table_window.py::TablePopup`) that open only while nothing moves,
  never over the preview, built with the app's shared helpers
  (`ui/default_button.py::mark_destructive`, `ui/widgets.py::tint_dialog_primary`) and the same
  page builders as the panel, so the words and the hands-off logic are one.
- **The box at the top left says what to do now** (`ui/reading_box.py`). It needs one call from
  the device's route for each strip, patch or row, `ui/tabs/tab_measure.py::_say_now`, and one
  for how it went, `ui/tabs/tab_measure.py::_say_last`; the words are in
  `workflow/reading_now.py`. Without them it says "Measuring" and counts the patches.
- **A choice that is not needed every time is asked once and remembered**, changeable in
  Preferences (on the table: where the i1Pro 2 is calibrated).
- **The preview**: the current row or patch marked strongly, rows already read calmly (a small
  dot between the row label and its first patch), a failed row with a warning mark; every
  overlay placed from the same geometry that draws the chart file; expected and measured colour
  side by side on every patch read.
- **The same as the hand path, reusing its code**, for every point: every run type (a profile,
  refinement strips, a calibration, a verification) saved under its own name and folder through
  `Run`, `Calibration` and `VerificationChart` (`core/file_manager.py::I1ioTablePlace`) and
  finished by the code that finishes a hand measurement; the same START guards in the same order;
  the same completion window and auto-proceed; the same lock (quit, close box, logout, keyboard
  shortcuts, tab switch, Preferences); Manual and Guided. Write "same as the hand path" for each
  in the plan, and check it in review.
- **The instrument's own button**, where the maker's program uses it as a confirmation, can
  answer a question on screen only through a helper mode that does nothing but count presses
  while the program has armed it, one token per question, never sooner than a moment after the
  question appeared, and never as the hands-off GO before a move
  (`tests/i1io_table/test_roundB_button.py`).
- **A new reading mode built from recordings** (the table's strip rows) keeps the recorded wire
  byte for byte, is off by default and offered openly, and refuses a value it cannot find
  cleanly instead of guessing one (`tests/i1io_table/test_roundB_strip.py`).
- **The parity tools** of [section 9a](#9a-checking-your-instrument-against-the-others) compare
  the Create Chart tab, the saved settings and every run type's chart with the reference
  instrument; run them for a driven instrument too. They do not drive a measurement, so prove
  the Measure tab's parity (START, endings, the lock) with tests that put the drive and the hand
  path side by side, as `tests/i1io_table/test_window_in_the_measure_tab.py` does.
- **Beta off changes nothing.** The drive lives inside the instrument's existing Beta switch.
  `tests/test_i1io_table_not_reached_by_the_app.py` proves that the drive's code is reached only
  from START on a chart made for it, statically and at run time, with the Beta off and on
  ([section 9](#9-behind-a-beta-switch-and-off-changes-nothing)).

### Step 7. Proof

**On screen, in the real app, with a real chart.** The template is
`scripts/driven_instrument_proof_driver.py`; it runs as it is against the simulated i1iO 2 table
and is meant to be copied for your device:

```bash
export CHROMIQ_SETTINGS_FILE=/path/to/new/folder/settings.ini
python scripts/driven_instrument_proof_driver.py /path/to/new/folder/proof --pass first
python scripts/driven_instrument_proof_driver.py /path/to/new/folder/proof-de --pass first --language de --size 900x650
```

It builds the app as the app builds itself (`scripts/userdrive.py`, `scripts/capture_screens.py::build_app`),
sandboxes settings, presets, logs and projects, puts the simulator behind the panel's factory,
refuses any ArgyllCMS instrument program, makes the chart in Create Chart as a person does,
gives every patch a reading near its expected colour at a human pace, photographs the window
itself with `scripts/onscreen_capture.py::capture_window` (never `widget.grab()`, never raising
the window), retakes a blank picture after waking the display, and writes an INDEX.md: one line
per picture saying what it must show.

**What the pictures must show**, and what reviewers checked every round: the whole question
text and every safety sentence visible; no button cut or overlapping, also at 900 x 650 and in
German; exactly one Stop; no default-looking button; the mark on the patch the job is really
at; read and failed rows marked; aiming rings centred; pop-ups never over the preview; the
version number of the build you claim. Two identical pictures for two different states are a
missing proof, and pictures of the previous build are no proof of this one.

**Planted faults: testing the tests.** A test that has never been seen to fail proves little.
`scripts/planted_faults.py` copies the tree into a new folder for each fault, plants one small
change there, runs the tests you choose, and reports which faults were caught; it never changes
your tree and never deletes anything:

```bash
python scripts/planted_faults.py --example > faults.json      # then edit it
python scripts/planted_faults.py faults.json --out /path/to/new/folder/planted
```

Plant what a reviewer would fear: a hands-off clear removed, a cap raised by one, a check removed
from the gate, a refinement Save that keeps the old readings, a quit that does not wait for the
answer, a raw reason id on screen, a default button. In the table's reviews the share caught
rose from 4 of 8 in the first round to 10 of 10 in the last, because every survivor became a
test. [Section 12a](#12a-devices-that-move)'s "Attack the guard" is the same idea for the lines
a device is sent.

**Independent reviews, with a scoped brief.** After every build round, someone who did not
build it reviews it in their own copy, measuring rather than only reading
([`docs/templates/review_brief.md`](templates/review_brief.md)); before anything reaches an
owner, a safety review ([`docs/templates/safety_review_brief.md`](templates/safety_review_brief.md)).
Each review found real faults, every round.

**A translation challenger pass.** Every new string goes through a second, independent
translation pass, safety sentences first. On the table it caught a safety action word that,
translated, collided with an ordinary everyday word, one term used for two different things,
and buttons quoted in the text by names they do not carry.

**Never edit a file while any test tier runs**, and close with the release gates of
[section 14](#14-how-we-work-challenge-build-review-prove). For a release, the project asks
for three consecutive green gates on the final tree; `scripts/run_release_gates.sh` runs them
and records each gate's commit, pytest's own exit code and its count line.

### Step 8. When real results arrive

When an owner has run a release or a tester program and sends the log, the recording and the
maker's own measurement of the same sheet:

1. **The timeline** of the recording (`scripts/recording_timeline.py`), placed beside the
   program's log, so that every step the person describes is found in the traffic.
2. **Every recorded line against the app's allow-list**
   (`scripts/recording_vs_allowlist.py`): anything the maker's program did that the app would
   refuse, and every computed line rebuilt byte for byte by the app's own builders. With
   `--second-list` it also compares a tester program's list.
3. **The readings replayed** through the app's own instrument library and compared with the
   maker's saved file of the same sheet. This is how the table's choice of white reference was
   checked. The replay needs the raw readings, which belong to the owner's
   device, so it stays a private analysis; only its conclusions (a constant, a range, "agrees
   within X") come into the repository, in the facts module with their source.
4. **Constants change only with that evidence**, in one commit with the test that pins them, and
   the simulator gets the measured answer in the same commit (step 4).

**What stays "first try" until proven on hardware**, and how to say it: every step no real
device has shown working is called a first try in the consent, the Beta switch's ⓘ and the
release notes, in the same words
([`docs/templates/release_notes_honest_limits.md`](templates/release_notes_honest_limits.md)).
A text that promised more than the code did ("before every move", "at its resting place",
"all movements worked") was found by a review in almost every round; each cost a rewrite, a
re-translation into 13 languages and, for the consent, a new version that asks everyone again.

### Step 9. The mistakes of the first one, and what each cost

| mistake | what it cost | do this instead |
|---|---|---|
| the drive in a blocking window over the Measure tab | a redesign and a thrown-away proof set | the Measure tab's own area, like a hand measurement (step 6) |
| parity with the hand path forgotten: run types, START guards, the completion window, the lock | at least one review finding and a fix round each; three MUSTs when run types came late | "same as the hand path, reusing its code", planned and reviewed point by point |
| a simulator that held our belief about where a move ends | every real alignment start stopped, and a fix round after the owner's results | mark beliefs, test that any other answer stops truthfully, replace them on the first real answer |
| a simulator too kind (identical re-reads, a too-fast clock) | a fault that survived a round; proof pictures that looked broken | faults and real-looking readings in the simulator, at the device's pace |
| texts that promised more than the code | rewrites, 13 re-translations, a consent version bump | write the texts last, against the code and the tests |
| questions asked every time that were needed once | a window dropped after it was built | ask once, remember it, change it in Preferences |
| fixes without a test | survivors in every planted-fault round | a planted fault for every fix |
| raw reason ids reaching the screen | review findings in two rounds | the job's ids always through the message catalogue |
| editing while tests ran | two wasted runs | never edit during any tier |
| a full copy of the tree per planted-fault round, red-run temp folders and driver sandboxes kept | a disk that filled up, and a clean-up check that timed out | one work folder per round, listed for deletion when the round is over |

*In [the checklist](adding_an_instrument_checklist.md): stages 7, 8 and 10; and the one-page
[driven-instrument checklist](driven_instrument_checklist.md).*

## 13. Files, text and specifications

These are the project's usual rules; the checklist has the details and the
tests.

- **Paths** go through `Project` / `Run` / `Calibration`
  (`core/file_manager.py`, `docs/dev_folder_layout.md`). **Settings** live in
  `AppSettings` (`core/settings.py`). **No device data** in the repository or
  a pull request.
- **Names**: the short model name in every list, the full name with the
  vendor in the files. Where one entry stands for a family, the files carry
  the family name and record the generation separately, so a later generation
  never renames a file already written.
- **One Beta per instrument family, with its own entry.** A new instrument
  or family gets its own Beta switch and its own entry in the instrument
  list, with rules of its own. It never loosens another instrument's rules
  to fit: a chart for a coordinate-reading table, for example, is planned
  as its own entry rather than as a change to the SpectroScan layout
  ([issue #215](https://github.com/itsab1989/ChromIQ/issues/215)).
- **Text**: friendly, complete, easy to understand and correct; every string
  in `tr()`; all 13 languages, with a second, independent translation pass;
  no em dash in new English text.
- **Names as the app shows them.** Name every control, tab and option
  exactly as the running app labels it, in the language you write in, and
  check it on screen rather than from memory or from another tool's
  documentation. For example, in the ChromIQ layout engine's panel the
  resolution box is "Resolution:" under "Page geometry", not printtarg's
  "TIFF Output DPI", and an early reply to a user named the wrong one.
- **A value the person typed is never changed silently.** If it cannot be
  used with another setting, keep it as typed, say in plain words what does
  not fit and what would, and let Generate refuse with that reason. Never
  shorten, round or "fit" it on the person's behalf. In 4.3.43 a page typed
  in pixels was first cut down when the resolution was lowered, and stayed
  cut when it was raised again; typing "2032" into the resolution box even
  passed through 203 on the way. Now, with that option on, the box takes its
  value on Return, and the typed page is kept and explained.
- **Numbers in sentences follow the UI language; numbers in files never
  do.** In German, French and the other languages with a decimal comma, a
  sentence writes "11,2"; a file, a command line for ArgyllCMS, or anything
  read back always writes "11.2" (`core/i18n.py::decimal_text`, and
  `tr(...).format()` does it for a field with a numeric format). Do not
  group thousands with a comma in a sentence: in those languages "4,096"
  reads as four.
- **Pictures for people come from the fully styled app.** A screenshot for
  the documentation, a pull request or a reply is taken of the real window,
  built as the app builds itself: `scripts/capture_screens.py::build_app`
  for the application, then the main window, then
  `scripts/capture_screens.py::set_theme` for the theme and stylesheet
  (`ui/theme.py::apply_appearance`). A bare `QApplication` draws other
  fonts, colours and buttons than the app people use. Before you use a
  picture, check that it shows the version you mean and no leftover from
  an earlier step (an old chart in the preview, an error line in the log).
- **Messages**: every new window gets an ID in §M-PROPOSED of
  `docs/design/unified_measurement_management.md` first, word for word the
  same as in the code. Proposed texts are shown in the app; the maintainers
  approve them afterwards.
- **Specifications in `docs/design/` are binding.** Read the ones you touch
  before you change code. A conflict is raised with the maintainers, not
  fixed in passing. New behaviour is written as "Awaiting confirmation"; only
  a maintainer's confirmation makes it confirmed.

*In [the checklist](adding_an_instrument_checklist.md): stage 9.*

## 14. How we work: challenge, build, review, prove

1. **Challenge before you build.** Write the plan (the facts, the chart, the
   options table, the run types, the hooks, the tests) and have someone else
   challenge it: a maintainer in the issue, or a separate agent session that
   did not write the plan.
2. **Build** with tests, in small commits.
3. **Independent review after building**, by someone who did not build it
   and is given the diff rather than your conclusions, with the switch on and
   off. Fix what they find, and review again until nothing that matters is
   left. **A review measures; it does not only read.** What reading the code
   suggests is a lead, to be confirmed or refuted on screen or in a test,
   and the review says which findings were measured. The worst fault of the
   4.3.43 Beta (a typed page cut down by the resolution box) was found only
   by typing into the real box; two other findings made by reading turned
   out one true and one false once they were tried. For a device that
   moves, the review is the safety review of
   [section 12a](#12a-devices-that-move).
4. **Prove it in the real app, in a real window**, with sandboxed settings and
   a scratch output folder, the switch on and off. Never print to a real
   printer from a script, and never take the keyboard from a person who is
   typing.
   The proof includes the preview's pointer ("Show measurement coordinates
   on pointer" under "Measured from Preview"): at the paper's left and right
   edges it reads 0 and the paper's width, and nothing around the preview
   makes the sheet look bigger than it is. When the preview puts a frame
   round a sheet whose ink reaches its edge, a hairline marks the real paper
   edge (`ui/tiff_preview.py::TiffPreview._draw_paper_edge`,
   `tests/test_preview_paper_edge_visible.py`, since 4.3.89).
5. **One green gate** of the full suite on the final tree, inside the
   project's `.venv` (set up as `CLAUDE.md` describes, with ArgyllCMS 3.5.0):

   ```bash
   QT_QPA_PLATFORM=offscreen pytest --runslow -n auto -q > /tmp/chromiq-gate.txt 2>&1
   echo "exit=$?"
   ```

   It is green when the count line says `N passed` with no `failed` and the
   exit code, read from pytest itself and not through a pipe, is 0. Do not
   edit files while it runs. Run it in the shell it was written for: the
   lines above work the same in bash and zsh, but a variant that reads the
   exit code of a pipe (bash's `PIPESTATUS`, zsh's `pipestatus`) or uses
   `$NAME:r` (a zsh modifier, plain text in bash) means something else in the
   other shell. When in doubt, use the redirect above and nothing cleverer. The checklist's stage 10 has the quicker checks
   to run first, and the Windows command.
6. **A tester's report: first find out whether the chart is an old save.**
   Before analysing what a tester saw, check whether their chart was made
   under today's layout rules or is an old save that keeps earlier ones (the
   recipe's rule version, and the version that made the run), and say which
   in the answer. In the review of 4.3.88 several points (margins that would
   not go below a floor, a locked "Create layout", an X offset that moved
   nothing) came from one old i1iO save in a project begun on an earlier
   version: the new code was right, and the chart was not new.

*In [the checklist](adding_an_instrument_checklist.md): stage 10.*

## 15. Opening the pull request

One topic per pull request, based on the current `master`. The description
says what the instrument is and which route it uses (section 4, and for
route (a) of section 4a: which file the other program reads and writes, how a
reading finds its patch, and what is refused); the facts the chart was
designed from, with their sources and confidence; the options table; which run
types work and what the app says about the rest; the tests and the file
comparisons that prove "off changes nothing" (section 9, and the loop of
section 9b with what it covered and what it did not); **what was tried on the
device and what was not**; the commands the driver sends and its licence and provenance;
the new message IDs and specification blocks; the translations you are unsure
of; who challenged and who reviewed, what they found, and which findings
were measured rather than read; the gate's count line and exit code; and
screenshots from the fully styled real app (section 13), switch on and off.
Attach the checklist with every item marked done, not applicable (why) or
open.

## 16. Common mistakes we have seen

These come from review rounds of instrument work on this project. They are
nobody's fault: most are invisible until somebody knows to look.

| Mistake | Do this instead |
|---|---|
| Designing the chart from a `printtarg` layout | Start from the physical facts and design with ChromIQ's own engine. |
| Options taken away because a careless value could spoil a reading | Safe defaults, options open, warnings where the other instruments warn. |
| An option that works in the panel but is lost after Save as Defaults, in a preset or in a reopened target | One table-driven test over every field and all four places. |
| A run type left out in silence | Every run type in Guided and Manual, or a window that says what is not available yet. |
| Changes that reach everyone | Everything behind the Beta switch, proven by tests and a file comparison. |
| Recipes handed over in memory treated as old ones, so the panel showed one style and the chart was built with another | Decide "old" only where an unmarked file comes off the disk. |
| A chart checked against the panel's current recipe, giving a false warning | Check it against the recipe it was built with. |
| The chart's name and page number dropped at an extreme text size | Test the extremes; the chart's identity prints on every page. |
| One generation's commands reused for another | A recording per generation; refuse unknown models before anything is sent. |
| Behaviour copied from the maker's program that could change a reading | Keep everything that could reach the sensor as it was. |
| Values inherited from the previously chosen instrument (touching patches from 0 mm gaps) | Load the instrument's own stored or default values when it is chosen. |
| Duplicated controls beside the shared ones | Map every existing option and reuse the control. |
| Text turned for a stance nobody had | Ask an owner how the sheet is held and fed. |
| A long note about one instrument inside a shared settings section | Controls explain themselves in their tooltip; the instrument is described in its ⓘ. |
| Raw errors and English-only log lines | Friendly windows from the catalogue, `tr()` everywhere. |
| Tests that need the author's device or recordings | Invented data only; every test runs anywhere. |
| An unrelated change riding along | One topic per pull request. |
| A new limit (memory, size) that applied to every chart while the option was on | Ask "does this chart use what only the option allows?" first ([section 9](#9-behind-a-beta-switch-and-off-changes-nothing)). |
| A value the person typed, cut down by another setting without a word | Keep it as typed, say what does not fit, refuse Generate with the reason ([section 13](#13-files-text-and-specifications)). |
| A thousands comma in a German sentence ("4,096 pixels") | Numbers in sentences follow the UI language; files never do. |
| A boundary taken from the alignment sight's readings instead of the measuring opening's | Name the frame of every number; test your fit against the maker's own recorded moves ([section 12a](#12a-devices-that-move)). |
| A whole recording session that kept nothing, after the instrument's driver was changed on Windows | Re-plug (or restart Windows) after every driver change; check "USB recorder attached: yes" before the first step ([section 2](#2-you-own-an-instrument-chromiq-does-not-support-yet-this-is-how-you-can-help)). |
| A registry test silenced instead of answered | Classify the new field in every registry, with its reason (below). |
| A documented number nobody could reach by hand | Reproduce it by hand in the app (below). |
| A gate result read through a pipe or in the wrong shell | Redirect to a file and read pytest's own exit code (below). |
| A review that only read the code | Measure every finding (below). |
| A driven instrument in a blocking window over the Measure tab | The tab's own measurement area, like a hand measurement ([section 12b](#12b-instruments-chromiq-drives-itself-the-whole-process-step-by-step), step 6). |
| A simulator that answered with what we believed the device does | Mark beliefs, and replace them with the first real answer (section 12b, step 4). |
| A text that promised more than the code did ("before every move") | Write texts last, against the code and its tests (section 12b, step 8). |
| A derived fact stored in three files, each believed by somebody | One truth, one writer, one reader; the others are held against it (below). |
| A note added to a line and everything before it got smaller | Set the old line first, exactly as it was; the new part takes what is left (below). |
| A derived file deleted by its name's pattern | Mark what you write, delete only what carries the mark, record what you are working on first (below). |

### Four of them, told in a little more detail

**A registry test fires when you add a recipe field. That is its job.**
Adding two fields to the chart recipe turned seven tests red at once: the
recipe round trip, the parity check's list of candidates, the i1iO's
classification of every field, the list of files that name the i1iO, and
more. Each is a ledger that makes sure a new field is saved, compared and
thought about everywhere. Answer each one: classify the field with a true
reason, add it to the round-trip sample, name the test that covers it.
Never make one pass by loosening it, and run the everyday tier before you
hand the work to a reviewer, so the reviewer does not find it red.

**A builder's script set a value the app does not show.** The release notes
of 4.3.43 promised 756 patches on a 35 mm frame. The builder had measured
that with a script that also set the layout's base margin, a value with no
control of its own in the panel. Done by hand in the released app, with
every setting the notes listed, the same frame holds 576. Whenever a number
is meant for people to reproduce, reproduce it by hand in the app, or with
a driver that only presses what a person can press.

**A gate read through a pipe or in the wrong shell.** `pytest` piped into
`tail` and followed by `echo $?` prints the exit code of `tail`, so a red
run can look green. The same command copied between bash and zsh can also
change meaning (`PIPESTATUS` against `pipestatus`, or a `:r` after a
variable, which zsh reads as "drop the file extension"). Redirect the output
to a file, read `$?` right after pytest, and check the count line for
`failed` as well.

**A review done by reading only.** Reading the code finds leads, not facts.
In one review round, a finding made by reading was confirmed once it was
tried, another was refuted, and the most serious fault of the round was
found only by typing into the real resolution box, which no reading had
suggested. A review that measures says which of its findings it measured;
one that cannot measure something says so.

**One truth of a derived fact.** When the i1iO's chart was first cut into
pieces, how a sheet is cut stood in the side file, in the `.ti2` and in the
stored recipe. Two writers stored it and a third one forgot, so one chart read as
two different ones. What held in the end: the fact is worked out once, at
Generate; one function writes it wherever a recipe is stored, and a test fails
for a writer that does not use it; the chart's own two files are the truth, and a
stored recipe is held against them by the one function that reads it; what
contradicts, is damaged or comes from a newer version is refused in words and
described as nothing, never as a guess. Check the stored value as hard as a file
from a stranger: every number finite and in range, and only what your own rule
could have made.

**A new part of an old line.** The run's notes were first appended to the text of
the chart's name line, and a long note made the sheet text smaller. Now the line
is planned exactly as without the note, and the note is set into what is left:
charts without one stay byte for byte the same, and the long note can only
shorten itself.

**Files you derive.** The printed sheets are built from the pages and can always
be built again. So: a checksum record says whether they fit, and they are checked
before every use; every image carries a mark of its own, and only marked files
are ever deleted; the names being worked on are recorded before the work starts,
so a killed run is cleaned by name and not by pattern; the free space is asked
first; and any failure leaves nothing that could be used by hand.

**Proving that old charts stay the same** ([section 9b](#9b-proving-it-for-every-preset-the-byte-identity-loop)).
Before the first line of a layout change, build every default case of the
instrument from the released version with fixed seeds and dates, keep the files
outside the repository, and compare after every step. A small copy of the digests
of the geometry files (no pixels: fonts differ by machine) goes into the
repository as a test.

The checklist's last stage lists every mistake with the test or check that
catches it.
