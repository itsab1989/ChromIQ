# X-Rite i1iSis family: chart creation (Beta)

> **These specifications are binding.** They must be consulted before changing
> code in the area they cover, and a fault that contradicts one is reported and
> approved before it is implemented; the specification may be the part that
> needs to change.

## ⏳ Awaiting confirmation: what the i1iSis chart Beta does (2026-11-14)

**Confirmed by:** *nobody yet.*

*Written from the owner's requests and rulings of 2026-11-14 (the Beta; the
old entry removed for everybody without migration; the header notes band in
the first version, off by default; every layout option open unless it has no
meaning or makes the chart unreadable) and the study
`ChromIQ-work/2026-11-14_isis_chart_study` (REQUIREMENTS v2, PROPOSAL v2, the
challenge and the response). What the app does, verified by tests and on
screen without an instrument. Nobody on the project owns an i1iSis. Since
2026-12-04 a tester has measured ChromIQ i1iSis charts on a real i1iSis XL with
i1Profiler (the measurement the drive was built from; see "Page format and column
names from the first real i1iSis XL test" below); other models and paper sizes
have not been tried.*

### The option

* Preferences > Beta, "X-Rite i1iSis charts (beta)", off by default, restart
  to apply (`workflow/isis/support.py`, setting `isis_charts_beta`).
* Ticking it opens a consent window first (no icon, "Keep it off" the
  default, "Turn it on" marked as the risky choice). Cancel leaves it off;
  unticking asks nothing; ticking again asks again.
* Its text (revised 2026-12-05 for 4.3.93, PROPOSED, shown in the app):
  "This option on its own sends nothing to the instrument", followed by a
  paragraph that names the sub-option "Measure with the i1iSis from ChromIQ
  (first try)", off by default, as the one that talks to the i1iSis over USB
  when it is ticked as well. Until 4.3.92 it said "ChromIQ sends nothing to the
  instrument", which stopped being true when the drive sub-option arrived
  (`settings_dialog.isis_consent_text`). This is a Preferences window, not a
  §M measurement message, so it has no catalogue id.

### Off: ChromIQ is 4.3.37, with one deliberate exception

The printtarg instrument "i1iSis (via i1Profiler)" and its help bullet are
gone (the owner's ruling, see `issue_182_answers.md` §2y/§2z and the note
below §2z); a stored `isis` (Save as Defaults, a preset, a target's settings,
a 4.3.36 project) reads as no instrument (i1Pro, A4; the entry's own A3+, -n
and -P with it) with one log line, nothing written back until the person
saves (`data.patch_db.REMOVED_INSTRUMENT_CODES`,
`ui.tabs.tab_chart._saved_beta_instrument_is_off`). Start on an i1iSis chart
shows M-ISIS-SUPPORT-OFF. Nothing else of the i1iSis is offered, loaded or
read; a target made with the Beta on keeps its stored values untouched.

### On: Create Chart

* One entry, "i1iSis family" (code `XRISIS`), in Guided, Manual and the
  layout panel, with a model width: "i1iSis / i1iSis 2" (sheets up to 230 mm,
  right marker up to 218 mm from the paper's left edge) or "XL models" (330
  and 318 mm). Laid out by ChromIQ's layout engine only.
* Furniture as i1Profiler 3.8.8 draws it: the black bar 6 mm high, its top
  at header + 0.5 mm (header 32 to 80 mm, default 32), across every column of
  a full page; 6 mm clear under it (20 mm with the barcode); a 5 x 2.5 mm
  diamond at both ends of every row, 5 mm from the chart edge and 5 mm from
  the patches (4 and 3 with tight margins); patches side by side without
  gaps, 6 to 20 mm each way (default 6 x 6); trailer at least 25.5 mm; chart
  at least 171 mm long and at least 60 mm wide (white beyond the right
  markers when narrower); two feed arrows in the diamond columns; a dashed
  outline; the name and page line and the corner labels in the first 12 mm,
  the bottom corner labels in the last 3.5 mm.
* The name and page line ends in THE ChromIQ wordmark, drawn by the engine's
  own routine (`raster._draw_wordmark_h`, as the clip border's branding and
  the notes design draw it: Instrument Serif "Chrom", the magenta italic
  "IQ" after it on the same baseline), never the word typed as text. Its
  capital C stands as tall as the line's capitals, the text and the
  wordmark share one baseline, and its ink stays 0.75 mm under the outline
  and clear of the strip letters' zone and of the 20 mm before the bar (set
  smaller, down to half, when the band cannot hold it). On every page.
* *(2026-11-15, awaiting confirmation; the owner: "when the clipborder is
  turned on the information included in it don't need to double on the
  chart")* With the notes band on, the name line leaves out what the band on
  the same page prints legibly: the notes design's wordmark always, its
  profile name and "page x/y" when its text is set at 1.5 mm or more (the
  default 24 mm band sets 1.69 mm); the branding's wordmark when it fills the
  band; nothing for plain text or an image. With nothing left (no sheet text
  either) the line is not drawn; nothing else moves (`band_shows`).
* The name line never touches the top corner labels: measured with the
  real type (accents and other scripts included), 1.5 mm from each label.
  Too wide: the sheet text goes, the name is shortened with "…" in its
  middle (at least 8 characters; the files keep the full name), then the
  line is set smaller down to 1.8 mm; then, when the strip letters are not
  at the top, two lines (the wordmark between the corner labels, the name
  and page under them between the feed arrows); last the least needed part
  is left off and said (the M-ISIS-KEEP-OUT log line): the wordmark, then on a one-page
  chart the page, then the name. Never the page of a multi-page chart, never
  the corner labels. Strip letters and row numbers are measured in their
  own face and set smaller until neighbours cannot touch. *(4.3.40)* The
  row numbers end at least 0.5 mm (the
  outline's own line width) before the dashed outline's line
  (`ROW_NUMBER_GAP_MM`); set against the line itself they read as touching
  it.
* The grid is i1Profiler's rule (T = ceil(N / Cmax), P = ceil(T / Rmax),
  R = ceil(T / P), C = ceil(N / (R x P)); column-major; unused cells at the
  end white), reproducing all 38 layouts measured in i1Profiler.
* Placement: the chart's outline top-left inside the page margins (default
  5 mm), moved by Manual's patch area alignment and the chart offset.
* The cut rule: a sheet may be fed as printed when, from the paper edges, the
  paper is 60 to 230 (XL 330) mm wide and 170 to 660 mm long, the right
  marker within 218 / 318 mm, the bar's top within 80 mm of the leading edge
  and the left marker at least 3 mm in; otherwise the chart is still made and
  every instruction says to cut along the dashed outline. Refused
  (M-ISIS-SHEET-CHECK) only what cannot be read even when cut. More than 3000
  patches a page, or a chart over 660 mm, takes more pages instead.
* Options: every engine option that has a meaning on this chart works.
  Greyed, each with its own reason, are only the spacers and gaps, edge
  spacers and the strip-indicator gap (an i1iSis chart has no gaps), patch
  and spacer scale (no base size to scale), the mode row (one layout),
  offset strips and hexagons (the i1iSis reads a plain grid), "Don't cap
  strip length" (the page decides the rows), the side clip band and "Sides" (once "Clip")
  (the band is the header or the trailer), the ruler helper markers (no
  ruler), and (⏳ lessons audit 2026-12-04, F6, **Confirmed by:** nobody
  yet) T and B under "Text distance from edge" and the chart text's
  typeface, size, bold, italic and alignment, which print nothing on this
  chart (the chart text goes into the name line in that line's own style);
  "Line distance" under the strip letters is measured from their ink (F10).
  Area-first, and the engine's own "Show strip indicators" and
  "Show row indicators" with their face, size, rotation, alignment,
  underline and offsets, draw the strip letters (top or trailer) and the
  row numbers, held inside their zone: clamped, or left off and said
  (M-ISIS-KEEP-OUT). Every option persists through Save as Defaults,
  presets, the target's settings and the chart's record.
* The notes band (off by default): in the header (the header grows by the
  band's height, up to 80 mm; the band ends 20 mm above the bar) or the
  trailer (from 22 mm after the last row), filled by the clip-border content
  and drawn for each page (its page number and the i1iSis's name, never the
  code). With the band off the run's chart notes and the settings line are
  printed in the trailer, one line each, shortened with "…" when too long.
* Papers in Guided: A4, Letter, A5, 5 x 7 in, 8 x 10 in; with XL also A3,
  11 x 17 in and A3+ (329 x 483). Manual: every engine paper and Custom.
* Every run type (profiling, verification, calibration) makes i1iSis charts
  in its usual folder.

### On: a paper the model cannot take, cut into pieces (2026-11-29, ⏳ awaiting confirmation)

**Confirmed by:** *nobody yet.*

The owner's rulings of 25 Nov 2026 (the Beta may change freely, no
compatibility with earlier i1iSis charts; no extra choice):

* A paper the chosen model takes is ONE chart, as before: its short side is
  at most 230 mm (XL 330 mm) and its long side at most 660 mm, decided from
  the paper and the model only (never from margins or from whether the chart
  could be fed as printed). Its landscape code (A4R, LetterR; on the XL also
  420 x 297 and 483 x 329) is the same sheet, laid out upright, never cut.
* Any other paper is printed whole and cut into pieces along thin grey lines
  (0.25 mm, 40 % black) with today's 5 mm margins, so 5 mm of white lies on
  both sides of every line. Pieces are at most 226 x 356 mm (XL 326 x
  483.5); a sheet a little too wide is ONE piece trimmed to the model's
  width at full length. Candidates: equal shares, the same trimmed to the
  largest piece, A4 / Letter (XL also A3 / Tabloid); score = patches less
  100 a piece and 50 a cut. On a piece the instrument's reach counts 5 mm
  less: the whole white beyond its line, the most a hand cut can stray
  outward without cutting into the next piece. Conservative, not measured:
  it only costs columns (226 mm piece: 30 instead of 31) and never moves a
  marker out of reach; the texts ask for "not more than 2 mm off", and a
  2 mm allowance alone would allow 31 columns with no room to spare.
* Pinned (the app's own layout code, `tests/test_isis_pieces.py`): standard
  A3 2 x A4 = 2016, A2 4 x A4 = 4032, B4 one piece = 1350, 12 x 18 in =
  2220, 18 x 24 in = 4440, 17 x 22 in 4 x Letter = 3828; XL 13 x 19 in =
  2961, A2 2 x A3 = 4704, A3 / A3+ one chart. Fewer patches, fewer pieces
  (500 on A3: one piece; 1100: i1Profiler's even split, 2 pages of 28 x 20).
* Every piece is a chart page (its own page line, barcode, corners); the
  `.txf` and the order file are the same as for pages on separate sheets.
* The division is resolved once at Generate and lives only in the chart's
  own record: the token `isis1;<model>;...` in the recipe kept in
  `channels.json`, the `.ti2` keyword `CHROMIQ_ISIS_PIECES` and the side
  file (schema 2, a `sheet` block, every page's piece; `paper` is the sheet,
  `paper_mm` the piece). Never in presets, Save as Defaults or the
  per-target settings. An i1iSis chart is told by its `.ti2` (it names the
  i1iSis) and the Beta, never by a side file beside it.
* One check (`pieces.judge`) holds a stored recipe against that record for
  Restore Used Chart, Regenerate, the patch set editor and Manual after a
  Restore: agree, as made; contradiction, damage, a newer record, or a chart
  of an earlier version on a paper that today divides or turns: refused in
  words (M-ISIS-PIECES-REFUSED) before anything is drawn and, at Generate,
  before a run's results are moved aside, with the way out "Make a new
  chart on today's layout". Manual keeps a restored division until the
  paper or the model changes.
* **Decision, Basti, 2026-12-04 (lessons audit, F1 dropped): an earlier
  i1iSis chart opened through its run's own settings is redrawn in today's
  layout, accepted; no refusal or upgrade path is built for that route.**
  The check above runs for the four routes it names. Opening a project,
  coming back to Create Chart, a layout change with Auto-update preview on
  and Generate Chart take the run's stored settings without it, so an
  i1iSis chart of an earlier version (for example a standard-model A3 chart
  made before the pieces of 4.3.67) is laid out again in today's pieces and
  written to the run before Generate, and Generate shows no
  M-ISIS-PIECES-REFUSED (measured on screen by the audit,
  `~/Desktop/ChromIQ-work/2026-12-04_lessons_isis_barbieri/AUDIT.md`, L1).
  Basti's reason: nobody has used the i1iSis Beta yet, so no earlier i1iSis
  chart is in anyone's hands. Checklist 5.8 is therefore not applied to the
  i1iSis on this route. Should an earlier i1iSis chart ever matter, the
  audit's F1 (judge the per-target recipe with `pieces.recipe_token` and
  hold the auto-update until a person chooses) is the way to do it.
* Guided offers, after the sheets a model takes: A3, 11 x 17 in, B4,
  12 x 18 in, A2, 17 x 22 in, 18 x 24 in (XL: 13 x 19 in, A2, 17 x 22 in,
  18 x 24 in); 11 x 17 in is one code in both lists. Counts: sheets and
  pieces; Manual counts with its own group's model. Explanations only
  behind the (i) (M-ISIS-PIECES-INFO).
* The printed sheets are put together in `exports/` (`<stem>-sheet_NN.tif`,
  `<stem>-sheets.json`) by the i1iO's composer through its `record`
  keyword: pieces pixel for pixel, cut lines only where the plan cuts,
  unused places plain paper. The Print tab shows and prints them on both
  routes; the preview names them "Sheet n of N"; the printer-edge check
  takes the grey lines for no ink. A page size typed in pixels is refused
  on a paper that is cut. PDF: one page per piece. CMYK: the sheets in the
  chart's inks, no `.txf` (as for every CMYK i1iSis chart).
* Unproven: no i1iSis has read a sheet in pieces; nothing here was tried
  with an instrument.

### On: Files

`<stem>.isis.json` (every element in mm, the grid, the barcode text per page,
fed as printed or cut); in `exports/`, `<stem>-i1profiler-isis.txf` (device
"i1iSis" or "i1iSis XL", a custom page half a patch larger than the grid both
ways, the margins, patch size as slider percent, header percent, tight
margins, barcode, the patch list in placement order with ChromIQ's names) and
`<stem>-i1profiler-isis.order.json`; the `.pxf` beside every chart names the
device i1Profiler writes. RGB charts only for the `.txf` in this version.

### On: the raw scans of "Measure with the i1iSis from ChromIQ" (2027-01-01, ⏳ awaiting confirmation)

**Confirmed by:** *nobody yet.*

* What the i1iSis sent is kept in `isis-scans/` beside the chart, one file per
  page, for every run type and without an option of its own. Until 4.3.147 it
  was one file in `cache/`, written only when the measurement ended; a crash
  lost it, and so did the next chart made in the run.
* A page's file is written once its sheet is fed out (lamp off, motors off,
  nothing sent until the next sheet question is answered), and after the safe
  ending when the measurement stops or fails. A crash loses at most the page
  being read.
* It holds the scans of the page (the bar, the dark and the white before each
  pair of rows, every row), after a fault also the last scan, even one that came
  broken or in part, the chart's checksum and numbers, the model and firmware,
  and how the page ended (kind, step, row, reason). No serial number, no memory
  bytes, no name.
* A file that cannot be written is a log line; the measurement goes on.
* The app log's line "isis drive end" names the page, row, step, reason, whether
  the safe ending finished, and the raw scans' file.

### Page format and column names from the first real i1iSis XL test (2026-12-04, ⏳ awaiting confirmation)

**Confirmed by:** *nobody yet.*

- **F1:** on A4 (no pieces) the `.txf` names the real A4 page (i1Profiler's
  own A4, code `2`, 210.06 x 296.93 mm) when i1Profiler's rule finds
  ChromIQ's grid on it; otherwise, and on every other paper, the custom page
  above. The order file then carries `txf_paper_format: "2"`. When the page
  is custom, the Start steps (M-ISIS-NOT-YET) add M-ISIS-CUSTOM-PAGE: why
  i1Profiler shows a custom page size.
- **F2:** the printed column letters and cell names follow i1Profiler's
  naming: A to Z, then 2A to 2Z, 3A and so on (i1Profiler's own preview of
  the tester's 28-column chart: corners A1 / 2B1 / A36 / 2B36). A chosen
  strip pattern other than the default is kept. The chart file's
  `SAMPLE_LOC`, the `.txf` `SampleName` and the order file keep the chart's
  names (AA after Z), so measurements and reports inside ChromIQ are named as
  before; only past 26 columns does the sheet differ from them.

### On: Measure and import

Start shows M-ISIS-NOT-YET before anything is armed: the i1Profiler steps, the
grid to check, the cut instruction, and for several pages that they are
measured in one go, in the order of their page numbers, and saved as one
measurement. Import Measurement pairs a measurement through the order file (by
position, checked by the device values).

*(2026-11-27, part 1 of the i1iSis pieces work, awaiting confirmation)* A
measurement of SEVERAL pages is brought back (until 4.3.67 it was refused,
"needs a later version"), paired by position as one page is: entry j is on
page j // (columns x rows). It is filed only when, randomised or not:

* every patch is in it once; a file that holds some pages whole names the
  missing ones (M-IMPORT-ISIS-PAGES-MISSING), part of a page is counted
  (M-IMPORT-ISIS-PARTIAL);
* i1Profiler's grid, when the file records it, is the test chart's columns
  and rows a page on its pages (M-IMPORT-ISIS-PAGES-GRID); "0 pages" says
  nothing about the pages;
* its places, when it records them, run page by page as ChromIQ's test chart
  writes them (the columns of each page from 0 or counted on): the two forms
  ChromIQ's own `.txf` predicts, not yet seen in a real measurement. Places in
  another form are taken only when every page's colours clearly sit on their
  own patches; otherwise the file is refused and asked for
  (M-IMPORT-ISIS-PAGES-FORM). A file that numbers its patches again on every
  page is always refused (the same message);
* the colours: every page by the one-page judge, and the whole chart against
  every way the pages can go in wrongly (two swapped, one twice, another
  order). One that fits clearly better is refused and named
  (M-IMPORT-ISIS-PAGES-MIXED); a page that does not fit its own patches is
  refused (M-IMPORT-ISIS-COLOURS). Where the pages look alike the person is
  asked, Cancel the default (M-IMPORT-ISIS-PAGES-CANNOT-CHECK); a single page
  of a chart that is not randomised that cannot be checked asks
  M-IMPORT-ISIS-CANNOT-CHECK, as one page does; on a randomised chart such a
  page is filed as one page is.
* a randomised chart that repeats its colours so that the readings fit its
  patches in more than one order (one colour above all) is refused, one page
  or several, with its own sentence (M-IMPORT-ISIS-ORDER-UNKNOWN: switch
  Randomise off for such a chart); before it was refused with the turned
  chart's sentence, which asked to measure the sheet in ChromIQ.

Unproven: no i1iSis measurement of several pages is on record. The forms
taken are predicted from ChromIQ's own `.txf` and from i1Profiler's own saved
test chart (columns and rows a page, the pages), not seen.

*(2026-11-25, item 63, awaiting confirmation)* Randomise does not decide
whether a measurement is checked. Pages, every patch once, i1Profiler's grid
and the colours are checked on a chart that is not randomised too; what its
colours cannot show (one colour, ramps, fewer than 20 patches) is asked before
anything is filed (M-IMPORT-ISIS-CANNOT-CHECK), never refused for it and never
filed in silence. Without the order file the order is worked out from the
chart and its side file; without both the measurement is refused
(M-IMPORT-ISIS-FILES). See §I.17 point 8 of the measurement specification.
**Not protected:** a single row or a single column slipped by one patch, and
half a sheet slipped by a column, can be filed, above all on a chart whose
colours are regular.

*(4.3.40)* ChromIQ never reads an i1iSis chart, so the Measure tab says
nothing about reading strips for it: its log names the chart's instrument
only ("Chart instrument: X-Rite i1iSis.", no strip-recognition clause) and
Guided's "Scan each strip with a slow, steady motion." under "Keep calm!" is
hidden. The i1iO table chart (also measured in i1Profiler) is treated the
same way; with each Beta off the tab reads as before.
