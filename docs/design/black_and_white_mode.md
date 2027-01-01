# The printer's own black and white mode (Beta)

> **These specifications are binding.** They must be consulted before changing
> code in the area they cover, and a fault that contradicts one is reported and
> approved before it is implemented; the specification may be the part that
> needs to change.

## ⏳ Awaiting confirmation: what the black and white mode Beta does (4.3.138, 2026-12-29)

**Confirmed by:** *nobody yet.*

*Written from the owner's decisions of 2026-12-28 and 2026-12-29 and from what
the app does, checked by tests and on screen with a simulated instrument. The
method itself was tried on paper once, before it was built: one Epson printer,
one paper, one tone. Never yet with a Canon.*

### What it is for, and what it is not

Many photo printers have a black and white mode of their own that mixes the
greys inside the driver, so the usual colour profiles do not fit it. ChromIQ
measures what that mode does with 51 greys and prepares copies of the person's
pictures that make up for the difference. ChromIQ does not print the chart or
the pictures in this mode, has no run type and no tab of its own for it, and is
not a picture printing program. The tint of the greys is the printer's and is
not changed. "Even steps" is promised nowhere: the aim is the picture's own
tones, with black fitted to the darkest black of the ink and paper.

### The switch

* Preferences > Beta, "Pictures in the printer's own black and white mode
  (beta)", off by default, restart to apply (`workflow/bw_mode/support.py`,
  setting `bw_mode_beta`).
* Off: nothing of it is shown, offered, loaded or read, and every chart is
  built as in 4.3.137 (`tests/test_bw_mode_beta_off.py`).

### The charts (Create Chart)

* One group in the Presets list, "Black and white mode", each chart for A4 and
  Letter: i1Pro and i1Pro 3 Plus 51 greys three times, ColorMunki and i1Studio
  with a rig three times and by hand once, CR30 once (patches about 14 mm).
  i1iO 2 and FD-9 (three times) are listed only while their own Beta is on as
  well. No i1iSis, no Barbieri, no small cards.
* On the sheet: the usual band with notes on the left and, beside it, only what
  is needed after printing. How to print is in the window that opens with the
  preset (M-BW-CHART-INFO, "Don't show this again") and on Print Chart.
* The mark `bw_mode` in the chart's stored layout says what it is. It counts
  only while every patch is grey, is kept by copying, importing and renaming,
  and is gone with a new chart.
* Refused with a message, nothing changed: as a verification chart
  (M-BW-CHART-NOT-VERIFICATION) and with a printer calibration
  (M-BW-CHART-NO-CALIBRATION).

### Print Chart and Measure

* Route is held on "In another application" for these charts
  (`verification_printing_and_target.md` §4). M-BW-PRINT gives the steps. The
  page files carry sRGB inside. Not a line of the print code is different.
* Measuring is unchanged, averaging included.

### Build Profile

* The colour options give way to one box: Paper, Tone, Colour tone, Quality
  (all may stay empty; they do not change the profile), what the run holds, and
  Build Profile. "Build from" (M0, M1, M2) stays whenever the measurement holds
  more than one. With any other measurement the tab is as it was.
* Never colprof: an own calculation (`workflow/bw_mode/correction.py`). Greys
  read several times: the middle reading counts. Since 4.3.147 the curve is
  smoothed as far as the readings are uncertain (see "Soft gradients without
  rings" below).
* A patch that stands out is named before the build (M-BW-STANDS-OUT): go back
  and measure, leave it out, or use it as measured. A measurement that cannot
  give a profile is refused with its reason (M-BW-NOT-BUILT).
* The white and the black patch decide more than any other, and the check can
  only name the grey beside them. When the named patch lies beside one that
  this chart cannot check (read once, or twice with readings more than 1 L*
  apart), the question names that one as well.
* The result is `greyscale.icc` with its record `greyscale.json` in the run's
  folder: settings, facts, patches left out, and the readings it belongs to.
  When those readings change it is not used any more. It is never the run's
  colour profile: no Check & Refine (M-BW-NOT-CHECKED), no verification
  (M-BW-NO-VERIFICATION), no pre-conditioning, no installing.
* On Check & Refine the yellow notice M-BW-NOT-CHECKED stands where the options
  usually stand. Guided / Manual, the options, "Analyse Profile Quality" and
  "Save as Defaults" are hidden, because none of them has a meaning here; the
  two file fields stay, and with another measurement everything is back. In a
  low window the banner goes first, then the log becomes smaller, and only
  then the notice (or the box on Build Profile) scrolls.
* The window after the build says how far the greys were off, what should be
  left (calculated, not measured), and how to go on. On a chart that holds most
  greys once (ColorMunki by hand, CR30) nothing is promised about what will be
  left. When the chart has only one patch of the paper white, or its two readings differ by
  more than 1 L* (the ColorMunki chart ends with a second white patch), the
  window names the patches to look at. The calculation is the same.

### Prepare black and white pictures (Tools, and from the window after the build)

* Always in Tools while the Beta is on, with or without an open project. It
  lists the black and white profiles of all projects, newest first. A profile
  whose chart was measured again is greyed out. None anywhere: M-BW-NO-PROFILE.
* It never takes the profile of another project by itself. Selected is the one
  of the open run (after a build: exactly the new one), else the one used last.
  When that one is out of date, not built yet or gone, nothing is selected, the
  yellow box says why and what to do, and nothing can be saved until the person
  has chosen. Never used before: the only one there is, and with several none.
* It can be made smaller than it opens. Where it is too narrow for one row,
  "Save in" and "File type" stand in two, and below that the buttons above the
  picture. Where the rows still have no room (a small or strongly enlarged
  screen), everything between the title and the buttons scrolls; "Save Corrected
  Copies" is always in sight (4.3.139). It never opens wider than the screen.
* Left: the profile, the settings to print with, and the list of pictures.
  Right: one picture place that keeps its size and place whatever it shows.
  "Side by side" shows your picture, the black and white version (only of a
  colour picture) and the corrected copy; "One picture" shows one of them as
  large as it can be. A click on a small picture opens it large. The window
  starts with "Side by side" and comes back with the view used last.
* Below the pictures stands one line: the corrected copy may look lighter or
  darker here, and it comes out right in the print. A second line comes only
  when the colour profile of a picture is broken, when transparent parts become
  white, or to say why a copy was not saved. Room for two lines is always kept,
  so nothing moves. That a colour picture is converted, and that a picture
  without a colour space is taken as sRGB, stands in the info texts.
  Before the first picture the place says "Drop pictures here", and it takes
  dropped files, as the list does.
* There is no box for messages. The progress is shown beside the buttons, and
  only while saving; afterwards one line there says how many copies were saved.
  Why a picture cannot be used stands in the picture place when it is selected.
  The app's log keeps every line.
* Every picture shown goes from its own colour space straight to the profile of
  the screen (the black and white version and the copy from sRGB), as the
  Soft-proof window finds it: that of the main screen, read when the window opens.
  Moving the window to another screen, or another profile meanwhile, changes
  nothing until it is opened again. Without a usable profile they are shown as
  sRGB. The saved copies never depend on the screen.
* TIFF, JPEG and PNG with 8 or 16 bits, grey or colour, up to 175 megapixels.
  Greys keep their tones; a colour picture becomes black and white by lightness.
  All bits of a file are used.
* File types: TIFF with 8 bits (the default), TIFF with 16 bits, JPEG (quality
  95, from 60 to 100; below 90 one sentence says what can change). Both choices
  are remembered at once and for every project, until Restore Factory Defaults.
  Beside them: about how large the copy of the selected picture will be, worked
  out from strips of it. A JPEG cannot have a side of more than 65,500 pixels;
  such a picture is refused with its reason.
* Saved with 8 bits (TIFF and JPEG), a grey between two numbers becomes a fine
  mixture of both (4.3.147, see below); 16 bits are saved as they are.
* Every copy has sRGB inside, R = G = B and the picture's size and resolution,
  and says in its description that it is corrected already. It is saved into the
  folder `To be printed` of the profile's project or a
  folder the person chose. When that folder is not there (a drive that is not
  connected), one line beside the buttons says so before anything is saved, the
  copies go into the project, and the choice is kept. The name says paper, settings and date. The
  originals are never changed, no file is ever overwritten, and a corrected
  copy is not corrected again (M-BW-ALREADY-CORRECTED). It is recognised by
  the note inside, or by its name together with the folder `To be printed`.
* The profile is read only: no project is opened or changed.

### Install Profile (4.3.139)

* A second way to print, for people whose driver keeps its black and white mode
  while the picture program manages the colours: the program prints the original
  picture through an installed profile. The corrected copies do not depend on what
  the driver allows then; the profile does. Either the one or the other, never
  both: said in the window after the build, in the window after installing, in
  the (i), in the help of "Prepare black and white pictures", in the overview of
  the Betas and in Preferences > Beta.
* The button stands in the window after the build, between the other two and
  without an (i), like the window for colour profiles, and in the black and white
  box on Build Profile with its (i), there while the profile is valid. It is never pressed by
  ChromIQ. It goes through the same door as every Install button
  (`ui.install_profile`, `workflow.profile_builder`), with the question about a
  profile of the same name.
* The file is `Black and white only.icc` in the run (`Run.greyscale_print_icc`),
  named in the build log (4.3.140; `greyscale.icc` is not),
  written at the build, and again after every successful installation (4.3.147;
  what is installed is made in a temporary folder, so a project that may only be
  read can be installed too). It is another one than
  `greyscale.icc`, which stays inside ChromIQ. No run has it as its colour profile,
  and no project can have its name, because project names have no spaces.
* A project may be called "Greyscale". Its colour profile then has the name of
  `greyscale.icc`, in the same or in another case. What is in the file decides
  which of the two it is (`core.file_manager.is_greyscale_icc`): the black and
  white one is a grey profile. It is never the run's colour profile, and it and
  `greyscale.json` keep their names when the project is renamed. A new project
  name that would put a colour profile in its place is refused.
* Its name inside and as an installed file: "Black and white only", project, run
  (from the second one on), paper, quality, tone, colour tone; at most 80 letters.
  Letters are left out in the middle of the longest part ("\u2026"), never of the
  run. So two runs never share a name, and neither do two papers that differ only
  at the end. A part without a letter or a number is left out. Under another
  file name, "Black and white only" is put before it inside. "Name the installed
  copy after the description" has no influence. No date: after a new build the
  usual question comes, and "Replace" puts the new one in place of the old one, as
  with colour profiles. Until then programs use the old one. With another paper,
  quality, tone or colour tone the name is new, and the old one stays installed.
  The (i) says both.
* Class RGB, ICC version 2, red, green and blue always equal. With relative
  colorimetric and black point compensation, or perceptual, it sends the greys of
  the corrected copy: at most 1.0 L* off for any tone and 0.2 on average
  (littleCMS and ColorSync, `tests/test_bw_mode_icc_export.py`). Without black
  point compensation the shadows are lost, and the texts say so. Colours become the
  grey of their lightness. The preview shows the tint of the print.
* ChromIQ has no list of installed profiles. Somebody who picks the file by hand in
  one of the file windows (soft proof, gamut, device link, pre-conditioning, Check &
  Refine) gets what the file says: a printer that prints greys only. No project
  changes by it.
* Calculated, not printed. Which drivers allow it is known for three printers
  only, and the (i) names them.

### Soft gradients without rings (4.3.147)

**The change of the calculation was approved by Sebastian, 2027-01-01**
("smoothing within the measured noise, and fine noise for stretched 8-bit
pictures if it really helps"). How it is done, below, awaits confirmation like
the rest of this section. All numbers are calculated; nothing was printed yet.

* **Why.** A tester saw rings in a round gradient, in the print and in the
  preview. The curve went through every one of the 51 readings. On a matte paper
  that measured unevenly (about 0.4 L* a grey) each reading made a kink, and one
  number of the picture was printed 0.46 to 3.96 times as large a step as wanted.
* **Smoothing** (`correction.smooth`). Of all curves that lie as close to the
  greys as the greys are certain, the one that bends least. How certain:
  from equal greys on the chart when there are at least 10 repeated readings;
  otherwise ASSUMED from how far each grey lies off its neighbours. Never more
  than 0.6 L*.
  * Paper white and the darkest grey are not moved. The curve never turns back.
  * No grey moves by more than 2.5 times its uncertainty. Where the readings
    bend more than three times as much as chance can make them, the bend is the
    printer's and stays (a matte paper's flat shadows with a steep rise behind).
  * A single grey read once or twice that spoils an otherwise smooth place
    alone counts for next to nothing, unless it is so far off that the person was
    asked about it (M-BW-STANDS-OUT): then the answer counts. On a chart that
    holds each grey once, a dirty patch in the dark bend itself cannot be told
    from a real bend; it stays as it did before.
  * The measured values are kept and shown as they are; "what should be left"
    counts from the readings to the curve.
* **Fine noise** (`pictures._eight_bits`). Only where a copy has 8 bits. Plain
  rounding makes some steps of a stretched picture twice as large as others. Now
  a grey between two numbers becomes a mixture of both, right on average. At
  most one number of 255 in a pixel (about 0.15 L*, seen from 30 cm about
  0.015), the same on every run and computer, never a colour. Paper white, the
  darkest grey and every exact number stay as they are. Not in 16 bit files,
  where it brings nothing that can be seen, and not in the preview. In a JPEG
  the compression takes part of it away again.
* **One curve for all:** the copies, the preview, the window after the build, and
  both profiles.
* **Older projects.** Nobody has to measure or build again. The next copy and the
  preview take the new curve from the readings in `greyscale.json`. Nothing that
  exists is rewritten: copies already saved, `greyscale.icc`, `Black and white
  only.icc` and an installed profile stay as they are. When the run's profile for
  picture programs differs from today's calculation by more than half a number
  of 255, the box on Build Profile says so until "Install Profile" has
  installed today's. Only then is the file in the run made again: after Cancel
  or a copy that failed, it and the reminder stay. In a project that may only be
  read the reminder ends when the installed copy is today's (if it has the name
  that ChromIQ gives it).
* A record from before 4.3.147 knows only the plain spread of equal greys, which
  a few dirty patches "used as measured" blow up. When it is more than twice what
  the neighbouring greys say, theirs counts (`correction.plain_spread`).

### Quitting while copies are saved (4.3.139)

* \u2318Q, Quit in the app menu and Quit in the Dock work while "Prepare black and
  white pictures" is open, also with an (i) over it: the copy that is being
  written is dropped, the finished ones stay, the windows close and ChromIQ ends.
  macOS does nothing at all on Quit while a modal window is open that does not
  allow it; this window does (`core.macos_quit`). Driven on screen, 2026-12-30.
  Other windows since 4.3.140: `measurement_exit_strategy.md`, last section.
* The main window's own close button is switched off by the system meanwhile, as
  behind every modal window. The window's own close button stops the saving and
  leaves the window open, as Cancel does.
* On Windows and Linux Ctrl+Q does the same, but not while an (i) is open. Not
  driven there.

### The words

One name for the result everywhere: "black and white profile". One name for the
output: "corrected copy". The sentences on how the profile is used are together in `ui/dialogs/bw_mode_help.py`. All messages are in §M-PROPOSED of
`unified_measurement_management.md` (M-BW-*).

### Open questions

1. The heading "Black and white mode" in the Presets list is English in every
   language, like the other headings and the names of all presets.
2. Whether the usual warning about colours in the printer driver needs a word
   for Canon, once somebody has tried one.
