# X-Rite i1iO scanning table: preparation step (Beta)

> **These specifications are binding.** They must be consulted before changing
> code in the area they cover, and a fault that contradicts one is reported and
> approved before it is implemented; the specification may be the part that
> needs to change.

## ⏳ Awaiting confirmation: what the preparation step does (2026-11-13)

**Confirmed by:** *nobody yet.*

*Written 2026-11-13 from Basti's request ("prepares the implementation ... so
maybe we can already create a chart for it? of course hidden behind the beta
option") and his decisions of the same day: the goal is fast automated
scanning of rows; only the i1iO 2 with an i1Pro 2; only commands whose meaning
is known; a consent window when the option is switched on. What the app does
now, verified by tests and on screen without a table.*

### The option

* Preferences > Beta, "X-Rite i1iO support (beta)", off by default, restart to
  apply (`workflow/i1io/support.py`, setting `i1io_support_beta`).
* Ticking it opens a consent window first (the profile engine's pattern: no
  icon, "Keep it off" is the default, "Turn it on" is marked as the risky
  choice). Cancel leaves it off. Unticking asks nothing; ticking again
  asks again.
* The ⓘ and the consent window say: what the table is; **"With this beta,
  ChromIQ can also drive an i1iO 2 table with an i1Pro 2 when you press START
  MEASUREMENT: it asks you once before the first time, and explains what it
  does."** (since 4.3.45, the release that drives, as the step-4 proposal
  section 4 has it: this sentence replaced "this version sends nothing at all
  to a table and only makes charts" and "only known commands will ever be
  sent", in both texts; the ⓘ's Measure line now says that START MEASUREMENT
  drives the table and IMPORT still brings back an i1Profiler measurement);
  that the commands were worked out from one owner's recordings, not from
  X-Rite's documentation; that nobody on the team owns a table; that
  X-Rite ended support (i1Profiler 3.8.7 removed the i1Pro 2 and the i1iO 2);
  that only the i1iO 2 with an i1Pro 2 is supported and other owners are
  welcome on GitHub; own risk. The confirm button reads "Turn it on", the
  cancel "Keep it off".

### Off: ChromIQ is 4.3.32, with one deliberate exception

No i1iO in any list, no i1iO chart code loaded (only the switch module), no
chart read for it, no key written. A target made with the option on keeps its
stored i1iO values while it is opened with the option off (the shared carry
rules, `workflow/beta_chart_carry.py`); a saved Guided default naming the
i1iO, and its sheet, read as none. **The exception:** Start on an i1iO chart
shows M-I1IO-SUPPORT-OFF, where 4.3.32 would have shown the "names an
instrument ArgyllCMS cannot use" window, whose repair could not tell which
instrument to name.

### On: Create Chart

* Guided and Manual: "i1iO 2 + i1Pro 2" (code `IO2`) in the Instrument lists,
  the layout panel and Preferences > Chart Layout.
> **Superseded by the redesign (2026-12-01):** the i1iO chart is now a landscape chart (strips across, letters on the left), not a portrait sheet laid across the table, and every preview shows a new chart as it is. See "⏳ Awaiting confirmation: the i1iO chart on the standard layout, "Strip label position: Left" (the redesign, 2026-12-01)" below. Kept here as the record of 4.3.84 and earlier; a chart made by those versions still builds this way.

* An ordinary ChromIQ strip chart on a PORTRAIT A4 or Letter sheet (Guided
  picks Letter for someone on a US sheet, A4 otherwise), laid ACROSS the table
  a quarter turn clockwise (its top edge to the right), so its strips run
  along the arm (the table's scan moves change its X, along the 32 cm side:
  PROTOCOL 3.1, 4.4). Each strip is one line the arm scans in one move; strip
  letters, patch numbers ("C7" = the 7th patch of strip C), the spacers
  between the patches of a strip, the strip gap and the `.ti2`'s strip
  structure mean what they mean on every ChromIQ chart. The engine refuses a
  landscape sheet or one larger than the reach.
* Held as it lies on the table (landscape, cross 1 top left, 2 bottom left, 3
  bottom right), the sheet reads like text (the owner, 2026-11-13): strip A
  at the top, every strip's letter at its LEFT end, patch 1 at the left and
  the numbers 1, 2, 3 rising to the right along the top, every text upright.
  For this the patches of an i1iO strip run from the page's bottom up
  (`Geom.reverse_steps`, False for every other chart), the patch numbers are
  the engine's row labels beside strip A, and the strip letters are drawn by
  the i1iO at the strips' other end.
> **Superseded by the redesign (2026-12-01):** a new chart's TIFF and PDF are landscape; only the print routes are handed the upright page. Old charts are still shown turned. See "⏳ Awaiting confirmation: the i1iO chart on the standard layout, "Strip label position: Left" (the redesign, 2026-12-01)" below. Kept here as the record of 4.3.84 and earlier; a chart made by those versions still builds this way.

* Shown the way it is used: every preview (Create Chart, Print Chart,
  Measure, soft proof) turns an i1iO chart a quarter turn clockwise on screen
  through the preview's own view rotation, so overlays, the pointer readout,
  clicks and the strip highlight turn with it; the paper lists name the sheet
  "A4 (297 × 210 mm) Landscape" and "Letter (11 × 8.5") Landscape"; the Print
  tab says that the page prints upright and how to lay it on the table. The
  files, the PDF and printing stay portrait. The patch set editor's page
  view turns with the same rule (its clicks, marquee and highlight follow);
  the measurement report shows no picture of the chart, so it has nothing
  to turn.
* Defaults, chosen for ChromIQ's own reading with the table and to be
  confirmed by the first real scan: patches 10 mm along the strip x 8 mm
  across, Coloured contrast spacers of 1 mm between them (the layout
  ArgyllCMS gives every i1Pro strip, read by the same driver's patch finder),
  no gap between strips, 10 mm of blank paper before the first and after the
  last patch of every strip, the strip letters beyond every strip's left end and the
  patch numbers along the top (both upright on the table), the numbers 10 mm
  in from the paper edge so a printer's unprinted edge leaves them whole,
  three numbered aiming crosses, on by default and an option (see "Aiming
  crosses" below; the Instrument (i), the Beta's (i) and every greyed
  control's tooltip say so) (on the table 1 top left, 2 bottom left, 3
  bottom right; each digit beside its cross along the strip direction, so
  the side bands are only the cross and its clearance and the marks cost one
  strip on A4 and none on Letter), the ChromIQ wordmark, the page "N/M", the chart name and
  Manual's sheet text as one group centred between crosses 2 and 3 along
  the table's bottom edge, each part's visual middle on the line through
  their centres (a long text is shortened before the logo shrinks); the
  wordmark set as on every other chart, one baseline for Chrom and IQ.
  **Nothing is printed on a scan line outside the patches** (no edge
  spacers, no labels in a run). No arrow, no helper markers, and no clip
  border unless one is switched on (see "Clip border" below).
  Per sheet: A4 528 (572 without spacers), Letter 506 (552); without the aiming crosses more (see below). Every number,
  its source and its confidence are in `workflow/i1io/table_facts.py`.
* Manual: margins (down to the safe minimum), patch area alignment (any of
  the nine places; nobody's pick: centred with the crosses, at the patch
  numbers without them), patch size (from 5.5 mm both ways: the 4.5 mm opening
  and the arm's 0.5 mm landing error on each side; upwards what the page
  holds), spacers (Coloured, Black & white, None), spacer size (from
  0.5 mm), own spacer colours, Inter-patch gap (along a strip) and Strip gap
  (between strips), both as wide as the page has room for, the aiming crosses, strip letters and patch numbers
  on/off and size (at most the strip pitch less 1 mm, and what two digits
  along the patch pitch leave; a larger size moves the strips down, never
  into the letters), their label patterns, face, underline and alignment,
  sheet text with its Insert menu, face and size, the clip border, paper,
  pages, randomisation, calibration and output are live (see "Label
  options" and "Clip border" below). Every other layout
  control was reviewed one by one (2026-11-13) and is greyed only for a
  concrete reason (ink where the aperture passes, leaving the area a printer
  prints or the table reaches, breaking the scan, or no meaning on a table);
  its tooltip gives that control's own reason first, and it shows the value
  that applies.
* The ChromIQ logo never costs a patch: it is no layout input, it is drawn in
  the turned text line beside the strips, shrunk down to 2 mm before it is
  left off.
* Generate refuses, before anything is written, a layout where a patch, a run
  or a mark leaves the sheet or touches a mark.
* Files: `.ti2` `TARGET_INSTRUMENT "X-Rite i1iO"` (the family), declared
  keywords `CHROMIQ_I1IO_LAYOUT "1"` and `CHROMIQ_I1IO_TABLE "i1iO 2"`;
  `<stem>.i1io.json` with every mark, strip, run and patch centre in mm on
  the page, the turn, the spacers and gaps used. A later i1iO / i1iO 3 entry
  gets its own code and writes the same family name, so no file already
  written is renamed.
* The patch set editor lays an i1iO chart out again as one (switch on).
* The separate Beta "Also write an i1Profiler chart that matches the printed
  ChromIQ sheet" says, for an i1iO chart, that it cannot write a matching
  i1Profiler chart for the table yet and what has to be measured first.

### On: Aiming crosses, an option (2026-11-13)

*The owner, relayed 2026-11-13: "in theory we could add an option to turn on
the crosses (or not in turn) and then make even more patches fit a single
sheet? the info should then mention what to aim at. it either knows from how
the chart was created what to tell or should mention both things"; "without
the crosses then the chromiq logo and probably sheet text would also go
away"; "guided mode gets the option as well".*

* "Aiming crosses", on by default, in Guided (on the instrument's own option
  line, where a SpectroScan or CR30 shows "Hexagon patches") and in Manual
  (in the slot of "Print helper markers", which an i1iO chart does not use;
  the group is titled "Aiming marks" while the i1iO is chosen). Its (i), the
  same in both, says what the crosses are for, that the table needs three
  points and not crosses, the patch count both ways on the current sheet,
  page 1's three aiming patches by name, what else changes on the sheet, and
  that the chart records the choice. Kept by the recipe, presets, Save as
  Defaults (`chart_i1io_crosses` for Guided), the run's Guided row and, with
  the Beta off, carried untouched.
* Off: a side needs only the printer's edge (5 mm) and, on the left, the
  patch numbers' band; the block starts at the numbers and what is left goes
  to the table's bottom edge. The page's three aiming points are the centres
  of its corner patches, as the sheet lies on the table: the first strip's
  patch 1 (top left), the last strip's patch 1 (bottom left) and the last
  strip's last patch (bottom right), named as printed (A1, W1, W24 on a
  full A4 page; the letters run on across pages). The engine's own page
  filling pads the last strip, so they always exist.
* The four corner slots of every page then hold clearly visible patches of
  the set: L* at most 60 and C* at least 25 or L* at most 45, never L* 85 or
  more, each the one that differs most from the paper and its neighbours.
  Only positions change (swaps); the set and its count do not, the order is
  reproducible from the seed, and the `.ti2`, the TIFF, the `.strips.json`,
  the side file and the `.cht` are written from one order. Every other
  instrument's order is untouched.
* Every page is aimed at on its own (each sheet is laid down by hand). A
  page of one strip, or one whose corner holds no visible patch, keeps its
  crosses, recorded for that page: nobody is told to aim at paper.
* The text line (name and page N/M, sheet text, logo) is printed only where
  it costs no patch and at least 10 mm from every paper edge (the patch
  numbers' own distance, past every unprinted edge ChromIQ knows: a Canon
  PRO-300 leaves 6.4 mm of a Letter sheet): beside the last strip (the
  table's bottom edge), else between the paper's edge and the patch numbers
  (the top edge, only when the numbers are off or a margin is wide). On a
  full A4 or Letter page neither is free that far in, so the line is left
  off there, and the help of "Aiming crosses" says so and asks for the name
  and page number to be written on each sheet by hand. Priority: the name with the page
  number, then the strip letters and patch numbers (their own places), the
  sheet text, the logo; each shrunk (text down to 1.5 mm capitals, logo to
  2 mm) before it is left off, a long sheet text shortened before the logo
  shrinks; centred between the two corner patches of that edge.
* Recorded: `.ti2` keywords `CHROMIQ_I1IO_AIM` ("crosses" or "corner
  patches"), `CHROMIQ_I1IO_AIM_DIGITS` ("yes" when the numbers 1, 2, 3 are
  printed beside crosses, "no" otherwise) and, without crosses, `CHROMIQ_I1IO_AIM_PATCHES` ("1: A1 W1 W24;
  2: crosses"), both declared; the side file's "aim", "labels_printed" and,
  per page, "aim", "digits_printed", "aim_patches" and "aim_points" (in mm on the page and on
  the table, in aiming order). A chart without the keyword is "unknown".
* What to aim at follows the record: the last paragraph of M-I1IO-NOT-YET and
  M-I1IO-NOT-YET-BY-HAND (M-I1IO-AIM-CROSSES, -CORNERS with the patch names
  per page, -CORNERS-UNLABELLED with position words only, -UNKNOWN with both
  ways), and the Print tab's note on how to lay the sheet down.

| Per sheet | A4, crosses | A4, none | Letter, crosses | Letter, none |
|---|---|---|---|---|
| default (10 x 8 mm, coloured spacers) | 528 | 552 | 506 | 528 |
| no spacers | 572 | 598 | 552 | 576 |
| Compact (8 x 8 mm, coloured spacers) | 638 | 667 | 621 | 648 |
| 7 mm across x 8.9 mm along, no spacers (the smallest until 4.3.65) | 725 | 783 | 702 | 729 |
| maximum (5.5 x 5.5 mm, no spacers) | 1536 | 1632 | 1452 | 1540 |

The "none" columns are Manual at its floor. Guided, which has no margin
boxes, keeps the right edge's room for the name and page line without the
crosses (review 5, item 4, awaiting confirmation; the owner: the name and
page number come first), so there the count is the same as with them.
A chart offset is fitted into the layout (review 5, item 2): the floor on the
side the patch block moves towards grows by the offset, so fewer patches fit
and the chart builds as estimated; only an offset that leaves no room for one
strip is refused.

### On: Clip border, an option off by default (2026-11-13)

*The owner, 2026-11-13: "the clip border should be possible to enable if a
user wants it as an option. just off by default".*

* The table holds the sheet, so the band holds no clip: it is the engine's
  notes band (Notes box, custom text, ChromIQ branding or an image, the
  "Clip-border content" group), as on a ColorMunki, SpectroScan or CR30
  chart. Manual: the "Clip border" Off/On selector those instruments have,
  shown for the i1iO, Off by default; the content controls live; "Side"
  greyed on Left with its reason. Guided: its own "Clip border" box on the
  i1iO's option line, unticked by default (setting `chart_i1io_clip_border`),
  the Notes box at 26 mm. Recipe field `i1io_clip_border` (written only when
  on), never `clip_content_mode`, whose default "notes" would have switched
  the band on for every recipe saved before.
> **Superseded by the redesign (2026-12-01):** the band runs along the TOP of the landscape sheet; its content starts at "T" and the patch numbers keep at least 1 mm from it and from the patches (new charts). See "⏳ Awaiting confirmation: the i1iO chart on the standard layout, "Strip label position: Left" (the redesign, 2026-12-01)" below. Kept here as the record of 4.3.84 and earlier; a chart made by those versions still builds this way.

* Always on the page's LEFT edge (the table's top edge): the other long edge
  holds crosses 2 and 3 and the name line. Width from the paper edge, at
  least 20 mm (default 26). Content from 10 mm in (the "Sides" distance, once "Clip", the
  patch numbers keep) and 10 mm from the page's top; at the bottom it ends
  21 mm from the edge, 1 mm above cross 1's zone, with the crosses on or off
  (without them a short last page still keeps its crosses).
* Clear of every run, cross, strip letter and patch: `check_sheet` refuses a
  band touching a cross or a run, or content within 1 mm of a patch; the
  patch numbers follow the band (the engine's own row-label rule) and the
  left margin's minimum includes it. Without crosses the free "top edge"
  spot for the name line starts past the band.
* Capacity from the one geometry, shown live: A4 528 -> 480 with crosses,
  552 -> 504 without; Letter 506 -> 462 and 528 -> 484 (26 mm, defaults).
* Side file `"clip_border": {"side", "width_mm", "content", "area_mm"}`
  (written only when on); the `.ti2` gains nothing.

### On: Label options (2026-11-13)

*The owner, 2026-11-13: "cue up the label options for later" (queued after
4.3.33: label patterns, and the font / underline / alignment controls for
the sheet text and the labels).*

* With every option at its default the chart is 4.3.33's, file for file
  (the `.ti2`, the TIFF, the PDF, the `.strips.json` and the side file's
  geometry compared byte for byte on eleven charts).
* Strip and patch label patterns: the recipe's, as on every chart; the
  `.ti2`, the patch numbers, the strip letters, the side file, the aiming
  patch names and the Measure tab follow; an unreadable pair is refused.
* Label face, Bold, Italic: the strip letters (drawn by the i1iO) and the
  patch numbers (the engine's).
* The strip letters' band (bottom margin): 4 mm edge + the longest label the
  strip pattern can print in that face (never less than two letters of the
  engine's face, which is today's band) + 1 mm + the underline's gap and
  thickness. The longest label is the widest glyph of every position of the
  pattern, so the estimate and the build agree without a strip count.
* Underline: the engine's rule between the labels and the patches, here
  1 mm past every run-out (never on a run): Black across the block,
  Coloured (5 segments) across it, Coloured (per strip) per strip.
> **Superseded by the redesign (2026-12-01):** letter alignment, the label offsets and the text distances are live and in the landscape sheet's words: Right (the default) puts each letter next to its strip, Label offset X moves right and Y down. See "⏳ Awaiting confirmation: the i1iO chart on the standard layout, "Strip label position: Left" (the redesign, 2026-12-01)" below. Kept here as the record of 4.3.84 and earlier; a chart made by those versions still builds this way.

* Letter alignment, the engine's rule for a side-turned label: Left ends
  each letter at its strip (today's place), Centre centres it in the band,
  Right starts every letter 4 mm from the paper edge.
* Sheet text face, size, Italic: the sheet text part of the name line only;
  the page number, the chart name and the logo keep Inter Bold 3 mm
  capitals. Auto size = those capitals in the chosen face; a size the band
  cannot hold across is reduced to the largest that fits. Bold is the
  i1iO's own (on, as the whole line was in 4.3.33) unless unticked
  (`LayoutRecipe.i1io_text_bold`, written only when False).
* An i1iO recipe 4.3.33 saved loads with the values it carries (fields it
  lacks take their defaults) and is built like any other: what the panel
  shows is what prints (the owner, 2026-11-13: the Beta is hours old, so a
  4.3.33 i1iO chart may lay out differently when generated again). With
  the Beta off, `i1io_text_bold` and `i1io_clip_border` are carried
  untouched.
* Still greyed, each with its reason: the sheet text's alignment (the line
  sits in free paper, between crosses 2 and 3 or two corner patches, with no
  margin to align to), the label rotations, the strip-indicator gap, the
  label offsets and the text distances.

### On: Options open, defaults safe (2026-11-13, Job D)

**Confirmed by:** *nobody yet.* (The owner's rule, 2026-11-13: "our defaults
should be safe but advanced users should be able to tweak as much as
possible"; what follows is how it was built, awaiting confirmation.)

> **Superseded by the redesign (2026-12-01):** B is now the Sheet text (the line with the chart's name) at the bottom, "Sides" the left and right edges (a limit for the strip letters on a new chart), T the top edge (the patch numbers and the clip border's content); the area-first layout is live on a new chart and the clip border's side is Top; "Use instrument margins" reads the i1iO's Instrument Limits row. See "⏳ Awaiting confirmation: the i1iO chart on the standard layout, "Strip label position: Left" (the redesign, 2026-12-01)" below. Kept here as the record of 4.3.84 and earlier; a chart made by those versions still builds this way.

* Live on the i1iO as on every instrument, defaults unchanged (a chart with
  the defaults is byte-identical to 4.3.33's): Chart offset X / Y, Edge
  spacers (switched off when the i1iO is chosen), Max strip length / Don't
  cap, the ruler helper markers (their group is now "Aiming crosses and
  ruler helper markers"), text distance B (the strip letters' distance from
  the page's bottom edge, and always past the markers' ink + 1 mm), Clip
  (the patch numbers' own distance from the page's left edge, its own
  field `i1io_numbers_edge_mm`, default 10 mm), the strip-indicator gap
  (extra paper beyond the 1 mm clearance), the strip letters' label offsets,
  and the sheet text's Alignment (its own field `i1io_text_align`: "Left
  margin" starts the line at the left end of its paper, either centre
  option centres it, the default).
* Still greyed, each with its reason: patch and spacer scale, Mode, the
  area-first layout, the clip border's side, Offset every second strip,
  Use instrument margins, straight strips (hexagons), the layout summary
  stamp, text distance T (nothing is printed at the top) and the label
  rotations.
* Refused (nothing is built, the reason is shown): an aiming cross off the
  sheet, a patch off the sheet, a patch touching a cross, a patch in the
  clip border, the clip border touching a cross, the clip border's content
  over a patch. The first two name the chart offset among the fixes.
* Built and said in the log as `[WARNING] The i1iO table may not read this
  layout well: ...`: a strip's blank paper near the paper edge or touching a
  cross or the clip border, the clip border's content within 1 mm of a
  patch, edge spacers, ruler helper markers along the top and bottom.
* Every option is kept by Save as Defaults, the layout preset bar, a named
  preset and the target's own stored state (§4 of
  `per_target_settings.md`); `tests/test_i1io_every_option_persists.py`
  walks every recipe field. An i1iO recipe that carries "Use instrument
  margins" no longer locks the four margins at the table's minimum. The
  preset bar compares an i1iO layout on the fields its chart reads, so a
  fresh i1iO layout is not "modified".

### On: Review 3 corrections (2026-11-13)

**Confirmed by:** *nobody yet.*

* Choosing the i1iO from another instrument shows the i1iO's own values of
  the options opened above (what it had when last left in the session,
  else the safe factory values); leaving it gives the other instrument
  back what it had.
> **Superseded by the redesign (2026-12-01):** in the landscape sheet's words the patch numbers are placed by "T" (4.3.83's "Clip" is converted to T); "Sides" limits the left and right edges. See "⏳ Awaiting confirmation: the i1iO chart on the standard layout, "Strip label position: Left" (the redesign, 2026-12-01)" below. Kept here as the record of 4.3.84 and earlier; a chart made by those versions still builds this way.

* "Sides" (named "Clip" until Knut renamed it on 2026-12-01; stored key
  unchanged) places the printed patch numbers (from 1 mm on the i1iO; unset is
  10 mm).
* "Label offset" X is held inside the side text distance of both paper
  edges, as on every chart; the panel's notice and the build use the same
  answer. Strip letters or their underline on a patch, on an aiming cross
  or partly past the paper's edge, and patch numbers on a cross or partly
  past it, are said in the log and under "Measured from Preview"
  (M-I1IO-FURNITURE-PARTS, proposed); wholly off the sheet is refused.
  So are letters or their underline on the blank paper of a strip's run
  (the table may take them for a patch) and patch numbers left off for
  want of room beside the strips (review 4).
* Opening another project's recipe keeps each instrument's own values: an
  i1Pro project's ruler helper markers do not become the i1iO's.
* A chart 4.3.33 made with the aiming crosses off reopens with its own
  smaller right margin.

### On: Any sheet inside the table's reach (review 5, item 7, 2026-11-13)

**Confirmed by:** *nobody yet.* (The owner asked: "does the i1iO allow for
smaller and custom paper sizes as well?")

* Offered in Guided and Manual: A4, Letter, 8x10", A5, 13 x 18 cm, 5x7",
  4x6", 10 x 15 cm and the postcard; Manual's "Custom..." takes any size.
  Every one is named as it lies on the table (landscape), and printed, like
  A4, on an upright (portrait) sheet.
* How a small sheet lies on the table: like A4, across the table, its long
  edge along the arm's travel, so the strips (which run down the portrait
  page) run along the arm; the corner the strips start from is the same, so
  the aiming crosses, the letters, the numbers and the name line keep their
  places relative to the sheet. The previews turn it as they turn A4.
* The limit is the arm's reach as X-Rite publishes it (`table_facts.
  REACH_MM`, 320 x 230 mm; a PUBLISHED figure, not yet confirmed on a
  table): a sheet that, laid across the table, lies outside it is refused,
  and so is a landscape code and a sheet too small for one strip, each with
  its reason (M-I1IO-SHEET-CHECK-PARTS). A sheet larger than A4 or Letter in
  one direction but inside the reach is built and said to be untested.
* Everything adapts to the sheet: the capacity, the letter and number
  bands, the crosses (on a small sheet they may take paper patches would
  have; they can be switched off), and the name line, which is dropped
  before a patch is lost, and said.
* A4 and Letter charts are byte-identical to before.

### On: Verification and Calibration

*The owner, relayed 2026-11-13: "verification and calibration runs must work
like for other instruments."*

* Run type Verification and Calibration offer the i1iO and make their charts
  for it as for any instrument: the same options and flow, the files in
  `runs/runN/verifications/<stem>-verify.*` and `cal/<stem>-cal.*`, each with
  its `.i1io.json` and the `.ti2` keywords above, laid out with the i1iO's
  rules (a calibration's ink ramps each start their own strip, as on every
  calibration chart). FROM PROFILE GAMUT and printing through the profile
  work on it as on any chart; nothing there depends on the instrument.
* Which instrument a target with nothing stored opens on is
  `per_target_settings.md` §4 S5 / S8 (Knut's ruling): the saved defaults,
  else the factory i1Pro, for every instrument, so a fresh verification of
  an i1iO run opens on the i1Pro unless Save as Defaults holds the i1iO, as
  it does after a ColorMunki run. Once chosen, each target keeps the i1iO
  (§4 S1 to S3).
* A verification build puts the run's profiling chart back with its
  `.i1io.json` (it was archived without it before 2026-11-13).
* Start on a verification or calibration chart for the table shows
  M-I1IO-NOT-YET-BY-HAND: M-I1IO-NOT-YET's i1Profiler way ends in building a
  profile, which those charts are not for, so it names the table's own
  i1Pro 2, measured by hand, instead. (Since round A of the table drive,
  2026-11-17, only for a chart START does not drive: a chart for an i1iO 2
  with an i1Pro 2 is driven by the table in every run type, see the section
  "START drives the table" below.)
* The Measurement Report's evenness check applies to an i1iO chart
  unchanged: its nine areas are whole strips and rows by the chart's own
  labels, each one physical ninth of the portrait page (patch 1 at the
  bottom only mirrors which band is named first), and an area is named by
  the strips and rows printed on it (`tests/test_i1io_evenness.py`).

### On: Measure

Start on an i1iO chart that START does not hand to the table (see "START
drives the table" below; in practice a chart without a readable side file
`<stem>.i1io.json`) shows M-I1IO-NOT-YET before anything is recovered, armed
or written. Since 4.3.47 (2026-11-18) it says why the table needs the side
file, how to make a chart the table can measure, and the way by hand; it used
to say that measuring with the table was being prepared.
Loading such a chart logs "Chart instrument: X-Rite i1iO." without the
strip-recognition detail other strip charts get, since no strip is read
(with the option off the line is 4.3.33's).

### Proposed for the measuring step (not built)

The `.ti3` names the head (its ArgyllCMS name, so FWA keeps working) and adds
a declared `MEASUREMENT_TABLE` keyword for the table. Note
`workflow/reference_convert.py` already maps "i1io" to the i1Pro family.

### ⏳ Awaiting confirmation: START drives the table in the Measure tab (build step 9, 2026-11-17)

**Confirmed by:** *nobody yet.*

Built and proved on screen against the simulated table only (no real table yet). With "X-Rite
i1iO support" on, START MEASUREMENT on a profile run's chart made for an i1iO 2 with an i1Pro 2
(its side file says so) drives the table, in Manual and in Guided; calibration and verification
charts, i1iO 3 and bare "i1iO" charts keep their Start windows; IMPORT is unchanged.

Before anything is opened, these of the hand path's guards: a run that exists, the laid-out
chart, a measurement laid out for an earlier version of the chart (#211,
M-RESUME-LAYOUT-DIFFERS), the i1Pro 2 lights left on (Preferences > Beta, asked for the i1Pro 2
in the table's arm), and the replace question M-REPLACE-*. The hand path's other guards are
covered or have no meaning: a differing -F is the job's own refusal of -F; a differing -H, -l,
-L or -n is the job's field check (the session then measures the rest the way the earlier
readings were measured, keeping the resume, M-I1IO-DRIVE-OPTIONS-FIELDS); unreadable chart
locations do not matter (the job reads by the side file and files by name); an instrument in
use is the app's measurement lock and the job's own instrument check before the USB is opened.
Then the USB library's read-only check, the one-time explanation M-I1IO-DRIVE-CONSENT (kept
with its text version, setting `i1io_table_consent_given`), an interrupted earlier session
(complete or discard), and how the Measure tab's options apply.

The table's questions, its status, Report a problem, End measurement, "To stop the arm at
once, switch the table off at its power switch" and ONE Stop (red, at the bottom of the panel,
the same place on every page) stand in the Measure tab's measurement area, where the options
stand. While the panel is shown, the tab's own START / STOP / SAVE AS DEFAULTS row, "Play
sounds" and "Save measurement report" (its value set before START still applies) and Guided's
"Keep calm!" banner make room, and the log keeps three lines. An answer that only ends the step
on screen is "End this step", never a second Stop. Nothing is modal and nothing covers the
chart preview. The rest of the app is locked as during a hand measurement (the other tabs, the
masthead's buttons and the run bar); in addition, while the table works, Cmd-1 to Cmd-5 never
switch to a locked tab and Cmd-, never opens Preferences (a hand measurement still lets both
through: reported, not changed). Esc anywhere in the main window, except in a text field (the
note field, the log), where it is the field's own key, does what the panel's Close does: it withdraws an open question with its own answer that moves nothing and asks the
ending, or withdraws the ending. Quitting ChromIQ (Cmd-Q, the close box, a logout) during a
session asks the table's own ending in the panel (a step that runs stops at its next pause
first); "Keep measuring" keeps ChromIQ open, any other ending closes it once the job has let go
of the table. If ChromIQ ends without that (a crash, a forced quit, a power cut), a marker
written when the table was opened makes the next START ask "switched off and on" before
anything is sent (M-I1IO-DRIVE-MARKER-APP-ENDED).

The preview follows the job: the mark the arm should point at while aiming; the row being
read in a thick frame in the accent colour with a light fill, a read row only a green dot in the white space between its label and its first patch, a row that could not be read a small cross in the warning colour there (in
both modes); with "Patch-by-patch mode (-p)" also a ring, drawn twice as thick as the hand
path's, on the patch the arm goes to (announced after the stop check, when the arm really
moves). Every reading goes into the live overlay and the "Progress" figure. The panel's state
box counts the rows and readings as they are read and says what the table does now. Every
measurement started from the Measure tab runs unguided (2026-12-01: the asking mode, once the
setting `i1io_table_ask_after_each_step`, is removed; see "the option and the first-sitting rule
removed" below); it asks after every step that moved only for the rest of a sitting that turned
guided after a Stop, a problem report or a fault. Every text is in §M-PROPOSED
(M-I1IO-DRIVE-*). The endings are M-END's three, in the table's own words
(M-I1IO-DRIVE-END-CHOICES) with the table paragraph M-I1IO-DRIVE-END, and M-END-EMPTY's line
when nothing was read; the homing is offered after Save or Discard and asks its own GO. With
the replace agreed at START, the run's measurement is moved to old/ only when the table's Save
writes the new one; if that Save fails, it is put back when the session ends.

The rows the table reads: with Refine / resume and "Refinement strips file" ticked and the
quality check's list loaded, only the list's patches (or, for a list of strips only, every
patch of those strips); the Save replaces exactly their readings and every other reading stays
(M-I1IO-DRIVE-REFINE); a resume reads only the missing patches (M-I1IO-DRIVE-RESUME). For a
chart the table reads, the Measure options with no meaning are greyed with their reason (the
instrument port, strip recognition, the patch consistency tolerance, the spectral filter) and
not sent; patch by patch is ticked and locked; every other option reaches the job. The run
keeps a copy of the chart at START as on the hand path (runs/runN/chart/). A new chart for the
run moves the table's session folders of the old one to old/ (a folder whose "switch the table
off" marker is unanswered stays, marked discarded, so the question is still asked and its
readings are never completed into the new chart).

Fix round 10 stopped short of calibration and verification charts for the two reasons below.
Round A (2026-11-17) answers both; see the next section. Kept for the record:
* A verification is measured into its own dated folder (`verifications/<date>/`, created and
  given its chart snapshot at START) and finished by the verification chain (the dated
  measurement, its report against the profile's prediction, the dated folder's own replace
  rules, `verification_printing_and_target.md` and §6 of the unified model). The table job
  files only into `Run.measurement_ti3`, the profiling run's own measurement, and has no
  `Verification` twin of its session folders; a table verification would write into the wrong
  file.
* A calibration chart lives in the project's one `cal/` folder, and `Calibration.reset()`
  archives files only (`calibration_run_type.md`, amendment of 2026-09-23 and §4.4): table
  session folders under `cal/` would outlive a replaced calibration chart and could be offered
  for completion against the new one, and the job has no `Calibration` twin of the run's
  members.

### ⏳ Awaiting confirmation: every run type, and the answers to review 11 (round A, 2026-11-17)

**Confirmed by:** *nobody yet.*

Built and proved on screen against the simulated table only. The owner's ruling: "it just has
to save the measurement in the correct folder for every runtype with the correct name".

**Where a table measurement is saved, by run type.** START decides the place from the chart's
folder, as the hand path decides a calibration (`ui/i1io_table_window.py::table_place`), and
gives it to the job in place of the run. Every place has the same members
(`core/file_manager.py::I1ioTablePlace`): the chart, the file a reading of the chart is
written to, the `old/` folder and the table's session folders beside the chart.

| run type | chart | the job's Save writes | then | session folders |
|---|---|---|---|---|
| profile (and its refinement, resume) | `runs/runN/<stem>.ti2` | `runs/runN/<stem>.ti3` (`Run.measurement_ti3`) | as before: `measure_finished`, the usual completion window | `runs/runN/i1io-table/<stamp>/` |
| calibration | `cal/<project>-cal.ti2` | `cal/<project>-cal.ti3` (`Calibration.measurement_ti3`, the hand path's own name) | the hand path's calibration ending: the log names the "4. Calibration & Profiling" tab, `measure_finished`, then "Calibration Measurement Complete" with Create Calibration File / Close (no Re-read and no reader keys: the table has let go); never averaged | `cal/i1io-table/<stamp>/` |
| verification (one page and several) | `runs/runN/verifications/<stem>-verify.ti2` | `runs/runN/verifications/<stem>-verify.ti3`, beside the chart, where chartread writes a hand reading (`VerificationChart.measurement_ti3`) | once the table has let go, the hand path's `_finalize_verification`: renamed `-verify` and tagged, moved into the dated folder START made (`verifications/<date>/`, with its chart snapshot), an earlier measurement of that date kept in `<date>/old/`, the how-printed question, the automatic report, and the verification's own "saved" window; a partial one ticks Refine / resume and shows no window, as by hand. Never `measure_finished`, never Build Profile | `runs/runN/verifications/i1io-table/<stamp>/` |

* The hand path's guards of each run type run before the panel: for a verification
  `_verification_guard` (no verification of a run without a profile) and the dated folder's
  chart snapshot at START; a resumed verification is staged beside the chart first and the
  staged copy goes again when the session saved nothing (`_stage_verification_for_resume`,
  `_drop_unused_verification_stage`).
* A quit during a table verification files the readings the same way, without its windows
  (nothing may wait for an answer while ChromIQ closes).
* **A replaced chart takes its table sessions with it, in every run type**, so an interrupted
  session of an old chart can never be completed against a new one: a run's chart as before;
  `Calibration.reset()` moves `cal/i1io-table/<stamp>/` into the archive of a measured
  calibration (`cal/old/<date>/i1io-table/`), and for an unmeasured one into a dated
  `cal/old/<date>/i1io-table/` of its own; a replaced verification chart moves
  `verifications/i1io-table/<stamp>/` into `verifications/old/<date>/`. A folder whose "switch
  the table off" or "in use" marker is unanswered stays, marked discarded. **For the owner:**
  the calibration amendment of 2026-09-02 says an unmeasured calibration chart leaves no
  `cal/old/` folder. A table session's raw readings are kept all the same (set aside, never
  deleted), so a calibration chart that was never saved but was read by the table does leave
  `cal/old/<date>/i1io-table/`. The chart itself is dropped as ruled. Since review 12 (S-5,
  below) only a session that holds a reading is set aside.
* A START anywhere in the project asks about a marker left anywhere in it (each run, each
  run's verifications, `cal/`).

**After a refinement read by the table**, the usual "Re-measurement Complete" window, after the
table has let go, through the hand path's code: the opening line counts the patches read again,
M-REFINE-REBUILD, and the table's own next steps M-I1IO-DRIVE-REFINE-DONE-NEXT (proposed), with
Go to the tab and Close; "Continue Measuring Manually" is left out (no reader waits for keys).
A list of strips to refine that names no strip of the chart is refused at START with
M-I1IO-DRIVE-REFINE-NOT-ON-CHART (proposed) in the log; nothing is opened.

⏳ Awaiting confirmation (4.3.120, **Confirmed by:** *nobody yet.*), such a list on a PARTIAL
measurement. Basti was asked on 2026-12-22 whether the table should then read every patch on the
list in one go, those without a reading and those that already have one (the example given: 11 on
the list, 7 never read, 4 suspicious: all 11), and answered *"i agree"*. Built and tested in the
simulation; not yet confirmed in use.

* Every patch on the list is read, whatever the run type, the chart and the way it is read. With
  Only these strips ticked too: every patch on the list that lies in those strips.
* Patches of the chart that are not on the list and have no reading stay unread. Without the list,
  Continue Measurement reads only what is missing, as before. On a complete measurement nothing
  changed: every listed patch is read again.
* A patch that has a reading keeps it until its new one is accepted AND saved. Ended early,
  refused, stopped, unplugged, discarded or killed, the run's measurement holds the old one.
* An interrupted sitting completed at the next START, with the list still ticked, goes on with the
  listed patches that sitting had not read.
  With the dual scan on, a listed patch of which it had only the
  lamp's reading (M0) is read again.
* The page of a refused row says that the readings the measurement already has of that row stay
  (M-I1IO-DRIVE-ROW-OLD-READINGS). Rows read but not kept, whose old readings are still there: the
  last page says so, and that starting again with the same list reads them again
  (M-I1IO-DRIVE-ROWS-OLD-READINGS). The question at the ending says that the next START with the
  list reads all of it (M-I1IO-DRIVE-END-CHOICES-LIST).
* The Measure tab's log says at START how many are read for the first time and how many again
  (M-I1IO-DRIVE-REFINE-PARTIAL).
* Complete afterwards: "All Patches Read" with M-I1IO-DRIVE-REFINE-NOW-COMPLETE, which counts
  read for the first time, read again and not read this time apart. The sentence about the
  unchanged profile comes only when something was read again.
* Still partial: M-I1IO-DRIVE-REFINE-LIST-LEFT, with the same counts, how many patches of the chart
  are left and how to complete them, on the table's last page and in the log; nothing about the
  profile yet.
* A complete measurement of which not every listed patch was read again: "Not All Patches
  Re-measured".
* A verification's own saved window starts with the same opening.

**Review 11's other answers:** a quit while a step runs (also while the USB is being opened)
never closes the panel under its worker: the step ends at its next pause and its result
decides; a quit while the arm is brought home after Save asks nothing more and closes once the
job has let go. No page shows a step's reason id: every id the job can return has a sentence,
and an unknown one gets "ChromIQ could not do this step. The diagnostics file of this
measurement has the details." The report after a row that could not be read says so. Stop,
Report a problem and the switch-off line appear when the USB is opened, not on the pages
before. At a row's end the ring goes, so the row's dot shows; the next patch is ringed when the
arm goes there. The legend stands in the line above the preview, never on the chart (4.3.141).
App-level in-use markers are removed one month after they were
answered. The question's text gets the room the rest of the panel leaves, never less than three
lines and never under the answers; in a panel too low for six lines the true-state box moves
into the scrolling area under the text; the visible part of a long text ends on a whole line,
and the scroll bar says there is more. The words for a refusal never show a reason id. A chart made for the CR30 loaded after a table chart keeps the CR30's greyed options.


### ⏳ Awaiting confirmation: the instrument's button as "Aimed" (round B, 2026-11-17)

**Confirmed by:** *nobody yet.*

Built and proved against the simulated table and the helper's own replay instrument only. **Not
tried with a real i1Pro 2 in a real table**: whether the i1Pro 2's switch thread reports the press
there as it does by hand is only known after the first real session (its log then has a "button
press received" line for every mark answered that way). If no press ever arrives, nothing is
lost: the panel's Aimed always works.

* While the panel waits at an aiming question (the arm free, nothing moving), ONE press of the
  i1Pro 2's own button is the same answer as the panel's Aimed, for that mark only. The session
  log writes the answer's usual line followed by "(by the instrument's button)", plus a
  "button press received" line.
* A press never moves anything and never counts as the hands-off GO: after the third mark, the
  GO before the check move is asked in the panel as before (the hand is on the arm). The button
  is listened to only during the aims; a press at any other moment is ignored and logged.
* A press sooner than 0.4 s after the question appeared is not taken (it was meant for the
  question before). A press arriving after the panel's Aimed was used is ignored (each question
  has its own token, used once). Stop, Report a problem and End measurement cancel the wait.
* The helper's new mode `--i1io-press-wait` (build 2026-11-17b) opens the i1Pro 2 as every
  reading does, takes no reading, sets no mode, never opens the table, and only reports presses
  while the job has armed it. It is started only after the reader consent, after the same
  instrument check as every reader (exactly one i1Pro, nothing else), and it has let go of the
  i1Pro 2 before any reader opens it. With an older helper (no `+i1io-press-wait` in its build
  string) the button is not offered and nothing else changes. No setting.
* Text: M-I1IO-DRIVE-AIM-BUTTON (§M-PROPOSED), added under M-I1IO-DRIVE-AIM when the button is
  offered, and one status line under the question (ready / cannot be used this time).

### ⏳ Awaiting confirmation: reading rows as strips, a first try (round B, build step 10, 2026-11-17)

**Confirmed by:** *nobody yet.*

Built and proved against the simulated table and tester 0.6.0's simulated table-scan reader
only. **Not tried on a real table**: whether the table starts the scan move on ChromIQ's lamp
(D-1), the live timing of the trigger (D-2), the motion start the cut relies on (D-3), a lamp
pass longer than the recorded ones (D-7) and how strip values compare with spot values and
i1Profiler's (D-8) all wait for the volunteer's results.

* **The option.** The existing "Patch-by-patch mode (-p)" of Guided and Manual decides it for
  an i1iO table chart (STEP4_PROPOSAL section 2): ticked = patch by patch (the default: the box
  is ticked when a table chart is loaded, the person's own value for other charts is kept and
  comes back with them); not ticked = every row as a strip. The box is never greyed; a line
  under it and its tooltip (M-I1IO-DRIVE-STRIP-OPTION) say that strips are a first try, and the
  panel's first page says it again (M-I1IO-DRIVE-STRIP-FIRST-TRY). No new setting.
* **One strip row** is tester 0.6.0's E2 row, byte for byte on the wire (339 sittings compared):
  where the arm is, the first-visit rule for the way to the row start and the run, for a row in
  the front zone first a spot move to each of its two ends, the instrument's lights off, c4,
  the move to the row start at 300, d1, the arrival, the instrument armed (if it is not ready
  to fire at once, the scan move is NEVER sent), the scan move at a recorded speed, a3, c3, the
  lamp trigger on the one path with no stop point, the move's done answer, the arm at the row's
  end. The hands-off GO is asked as for every row.
* **The speed** is the slowest of 54, 61, 87, 88, 110, 118, 137, 138, 168 mm/s (all recorded;
  168 since i1Profiler's two rows on the volunteer's table, 17 Nov 2026) that
  keeps the row within 1,190 readings (the longest recorded pass, D-7) with at least five
  readings in every patch's clean middle. A row no recorded speed keeps inside, or whose run
  with its run-in and run-out leaves the measuring area, is read patch by patch by itself
  (M-I1IO-DRIVE-STRIP-TOO-LONG). So is a row of which only some patches are to be read (resume,
  refinement).
* **The patches** are found in the readings by position, with the tester's own rule (no
  refinement). Nothing is guessed: a row whose readings are missing, fewer than planned, whose
  patch windows hold fewer than five readings, are not on one colour (any band more than 10 %
  from the window's mean) or give values no print can have, is not kept at all, and the person
  chooses: read it again as a strip, read it patch by patch, skip it, or end the step
  (M-I1IO-DRIVE-ROW-FAILED-STRIP). Each of "again" and "patch by patch" asks the hands-off GO
  first and counts as a row read again (two per page at most). ArgyllCMS's own recogniser runs
  beside as a cross-check and is only recorded.
* **The values**: the instrument's own calibrated spectra (the helper's table-scan mode), the
  XYZ computed from them as ArgyllCMS's chartread does (D50, 2 degree observer); the row file
  has the fields a spot row's file has for the same options (-l, -L, -n honoured), so strip
  rows and rows read patch by patch mix in one measurement. -H has no meaning for strip rows
  (the session reads in standard resolution), -A (XRGA) is refused for strip rows.
* **The white**: in strip mode the calibration makes the strip white too, right after the spot
  white and on the same tile (tester C1). A strip session without it does not read a strip row.
* **A scan move that may still wait** (the lamp never came, the trigger could not be handed to
  the instrument, the instrument stopped at the fire): nothing more is sent in the session,
  the way back starts with switching the table off (M-I1IO-DRIVE-SWITCH-OFF), and the marker
  files ask again at the next START.
* **Stop** is honoured before the strip starts, or after the strip move has ended; it never
  cuts the one path to the lamp trigger.
* **App Nap**: on a Mac the job holds macOS's "latency critical" activity around every strip
  move, so a ChromIQ that is not in front is not slowed down while a row runs.
* **Unchanged**: the allow-list, every recorded line, the helper's own limit (2,000 readings),
  the session and step caps (they always counted a strip row as the tester's E2 row step plus
  its front-row ends, 19 lines and 4 movements).

### ⏳ Awaiting confirmation: review 12, where table readings are filed (2026-11-17)

**Confirmed by:** *nobody yet.*

Built and tested against the simulated table only; proved on screen with the simulated table.

* **A saved table verification is always filed.** Whatever closes the panel after a Save (Close
  on the last page, Esc, the panel's close, a quit), the readings are renamed `-verify` and
  moved into their dated folder by the hand path's `_finalize_verification`. Esc on the last page
  ends the panel as its Close does. A verification file left beside the chart and never filed
  (ChromIQ killed between the Save and the filing) is moved to `verifications/old/<date>/` at
  the next table START, exactly as the hand path's START does, so the next reading is never
  refused at Save.
* **A table session belongs to the chart it was read from, and a verification's to its date.**
  When a session starts, its folder records the checksum (sha256) of the chart's `.ti2` and,
  for a verification, the dated verification the target bar selects (`verification:<date>`, or
  `verification:new` for "New verification"). An interrupted session is offered for completion
  ("Complete it") only when both match: a chart replaced, made again, imported or restored by
  Restore Used Chart, or another date of the same chart, never gets those readings. Such a
  session is named on the panel with why (M-I1IO-DRIVE-EARLIER-ELSEWHERE, proposed), kept where
  it is, and never completed; the job refuses an adoption of it whatever asks. A session with
  no record (none exist outside the developers' machines: the table drive is unreleased) cannot
  be proved to be of this chart and is treated the same way.
* **A replaced verification chart takes its sessions with it also when its files were archived
  first** (the Replace of the chart import and of Create Chart): the sessions go into the same
  `verifications/old/<date>/` as the chart.
* **A resumed table verification keeps the date's earlier file in `verifications/<date>/old/`**
  (§2a), as the hand path does, not in the chart's `old/`.
* **S-5:** confirmed, see "Confirmed behaviour: a calibration reset and the table's sessions"
  below.
* No page shows a reason id: every option reason of the table job has a sentence, and an
  unknown one reads "the table measurement cannot use it".
* The ending's question ("Keep what you have measured so far?") keeps its three answers in
  view at every size the main window allows; in the lowest panel its text scrolls above them.

#### ✅ Confirmed behaviour: a calibration reset and the table's sessions (review 12, S-5)

**Confirmed by:** Sebastian, 2026-11-18 (*"in this case i agree for now"*: confirmed for now)

On a calibration reset only the table sessions that hold a reading are set aside into
`cal/old/<date>/i1io-table/`. A session that read nothing stays where it is, marked discarded
and never offered, so an unmeasured calibration chart whose table STARTs read nothing leaves no
`cal/old/` folder, as the ruling of 2026-09-02 says.

#### ✅ Confirmed behaviour: the table's stored white tile values are used by default (D-4b)

**Confirmed by:** Sebastian, 2026-11-18 (*"i guess the tables value because this is more
automated and matches closer"*), for the DEFAULT only

A table measurement uses the white tile values stored in the table, as i1Profiler does, unless
"Use the table's stored white tile values (as i1Profiler does)" is switched off in
Preferences > Beta. How the values are read, checked and applied, and what is said when they
cannot be used, stays under "Awaiting confirmation" (the owner-results section below and the
final fix round's section).

### ⏳ Awaiting confirmation: what the real table showed on 17 Nov 2026, and what changed (owner-results round)

**Confirmed by:** *nobody yet.*

The volunteer (crismi2) ran ChromIQ's tester program 0.6.0 twice on his i1iO 2 with an i1Pro 2 on
a Mac and recorded i1Profiler three times (two rows read as strips, the same chart read patch by
patch, and a single scan with three alignments). Built and tested against the simulated table,
which now behaves as the real one did; the in-app drive itself has still not run on a real table.

* **Where the short move m1 ends.** m1 brings the measuring opening to X 2507, Y 1429 (read twice
  after m1 from the far side, 0.400 s; i1Profiler's own m1 from elsewhere takes the time of a
  plain move to that place: 1.759 s from (999, 1503), 2.751 s for 3,717 units). ChromIQ had
  expected (2832, 1371) or a "sight frame" box near (2716, 1057), so every START would have
  stopped at the alignment start. The check now accepts that one place within the usual 5 units
  and stops the session on any other. The areas taken from m1's target field are gone from where
  the motors are known to have driven the arm.
* **The geometry model.** p0 reads where the measuring opening is. p1, read at each aim while the
  sight's cross hairs sit on a mark, is the coordinate the opening must be sent to so that it sits
  on that mark: a target, with no offset to add. Patch targets are the affine map of the sheet's
  three marks onto the three p1 readings. i1Profiler's scans run straight along the line through
  the p1 points (starting and ending 0.4 mm beyond the end patches' centres), and its spot targets
  are that grid within 1 unit. While a mark is aimed, the opening itself stands about 31 mm behind
  the sight (p0 minus p1 after the third aim); no target is ever computed from that difference.
* **D-5 (the opening lands on the mark with p1 as target, no offset): settled for i1Profiler's own
  path**, scans and spot rows: the values computed from its raw readings at those places agree
  with its saved files to 0.087 dE00 on average (scan) and 0.068 (spot), with the table's stored
  tile values. **Not yet for a row driven by ChromIQ**, which has not run on a real table. So the
  check move to mark 3 and its question "Is the opening on mark 3?" stay as the live safeguard
  before anything is read; the text now says why it is asked.
* **D-4 (where to calibrate): answered.** A white made on the table's tile in the arm and one made
  on the instrument's own tile gave patch values 0.13 dE00 apart on average (at most 0.22), and
  i1Profiler calibrates on the table's tile. The table's tile is the default and is not asked any
  more; the own tile stays a choice in Preferences > Beta and from the first page. A calibration
  on the own tile that did not finish leaves the instrument out of the arm: the next calibration
  is made on the own tile again (never "in the arm" while the instrument is outside it).
* **D-4b (which white reference), an option, ON by default since the owner's decision of
  2026-11-18 (confirmed above, the default only):** "Use the
  table's stored white tile values (as i1Profiler does)". Off: the i1Pro 2's own white reference,
  as in a measurement by hand. On: after each calibration the table's tile is read once at rest,
  and the measurement's spectra are scaled per band by the value stored in the table (bytes 88-231
  of the memory block the app reads when it opens the table, 36 little-endian floats; no earlier
  byte is read, logged or stored) divided by that reading; XYZ and L*a*b* are computed again from
  the scaled spectrum, and the file declares `CHROMIQ_TABLE_WHITE`. Values that are not 36 finite
  numbers between 0.30 and 1.20, factors beyond 0.85-1.15, no tile reading or no spectral values
  (-n) are refused with M-I1IO-DRIVE-STORED-WHITE-REFUSED and the session measures as with the
  option off. Readings with and without it never go into one file. The session log names which
  white was used and the factors' range, never the values. Support from i1Profiler's own raw
  readings on the real table: scan 0.087 / spot 0.068 dE00 with the stored values against
  0.636 / 0.645 without (and 0.22 on a cross-paired comparison of the first analysis). Which is
  closer to the true colour is not known.
* **Recorded values added:** c4 may answer BC (B7..BC; BA, BB, B8 seen too; since 4.3.67 B0..C6,
  the last section of this document); scan speed 168
  (i1Profiler's; used only where no slower recorded speed keeps a row within the readings rule,
  in practice never); 45 button presses in all, each answered by p1 2-5 ms later.
* **A position reading a hair outside the tolerance** after a move is read once more after 0.3 s
  before anything is doubted (i1Profiler's own arrivals: dx -2..+3, dy -5..+1 units); the
  tolerance itself (5 units) is unchanged, and a second reading outside still stops the session.
  The step caps allow that one extra reading per move.
* **Spot rows start at column 0 on every row** (the end of marks 1 and 2), as i1Profiler's spot
  rows do; only strip rows are serpentine. The time estimate per patch is 2.5 s (i1Profiler's
  dual reading took 2.0 s a patch; ChromIQ's single reading with its 1.0 s pace about 2.4 s).
* **The start-up of a just-switched-on table** is offered whenever the table says so, only after
  the person's own yes; it has run once on a real table (3.088 s, the arm travelled and came back).
* **Texts:** the consent (version 2), the start-up, the button, the reader consent on a Mac, the
  calibration place, the check at mark 3, the Beta's (i) and the release notes say what is now
  true.

### ⏳ Awaiting confirmation: the final fix round, review 13 (2026-11-18)

**Confirmed by:** *nobody yet.*

Built and tested against the simulated table; the in-app drive has still not run on a real
table.

* **The hands-off confirmation after every question (M-1).** After ANY question the person
  answers, the job's or the panel's own, the next motor move waits for the hands-off
  confirmation. Either the GO page ("The arm is about to move"), or the question's own answer is
  that confirmation, and then its page says "take your hands away from the table and the arm"
  and names the move that follows: "The page is laid, and my hands are away from the table"
  (the homing and the drive out to the aiming place; no GO is asked before the sheet is laid
  any more), "Make this move, my hands are away" (a first visit), "Start the table, my hands are
  away" (the start-up), "As described, my hands are away" (the report after a step; the page
  names the panel's next step) and "Yes, it is centred, my hands are away" (the mark-3 check;
  the rows follow). Every other answer (the reader consent inside a row, the calibration
  questions, the aims, Go on, Next step, the problem page, ...) makes the next movement ask GO
  first. The table module refuses a movement line while a confirmation is owed (a guard: the
  session stops, nothing moves, nothing more is sent); the table tests fail if it ever fires.
  A Stop pressed on the mark-3 check or the next-page question takes effect once.
* **Where the white is made, and its level (S-1).** The white calibration is made only with the
  arm in the recorded resting box over the tile (Y up to 48 units, where every recorded
  calibration was made); from the wider rest guard (Y 49..80) the recorded homing at rest is
  sent first, after GO. After a white on the instrument's own tile, the table's tile is read once
  at rest with it: its Y must be 82..97 (the volunteer's table read Y 89.78 there; the values
  stored in the table give about 87.6), else the white is refused in plain words, nothing is
  read with it and the calibration can be made again. The same check is made on the tile
  reading of the stored-white option. After a white on the table's tile a reading at the same
  place cannot show a white made partly off the tile; there the resting box is the protection.
* **No reader while the button wait holds the i1Pro 2 (S-2):** a reader starts only after the
  wait has let go (at most 12 s); else the step is refused truthfully and nothing moves.
* **No text below the scroll edge while its answers are in view (S-3):** a question longer than
  the room above the answers scrolls with its answers after it; the failed strip's page names
  the hands-off rule first. The ending's answers stay pinned (nothing moves on them).
* **A held "-p" value never reaches another target (S-5):** a target's stored value loaded while
  a table or CR30 chart's value is held becomes what comes back with that target's own chart.
* **Windows: decided by what loads (S-6):** the bundled libusb-1.0 and, on Windows, libusb0.dll
  are loaded to decide; only a library that truly does not load gets a message (on an ARM64 PC
  the one that says the drive cannot run there yet).
* **A chart without aiming crosses (the owner).** The three aimed points are the centres of the
  corner patches the chart names (top left, bottom left, bottom right, in that order); every
  patch target follows from them exactly as from crosses. The aiming pages name the patch as
  printed ("Aim at patch A1", "the centre of patch A1, the one at the top left"), say that the
  preview shows it ringed, and so do the button line, the check move ("Is the opening on the
  centre of patch X?"), the reports, the status lines and the log; with crosses the texts are
  unchanged. A page of such a chart that names no three aim points is refused before anything
  is opened (the chart module gives a page whose corner patches cannot be aimed at its
  crosses). Aiming at a patch's centre by eye is less exact than at a cross, which has a fine
  centre: the check move's question is what catches a poor aim.
* **The table's own patch-by-patch default (the owner):** see per_target_settings.md §1.9.
* **The white reference, said every time (D-4b on by default):** the panel's first page names
  the reference this measurement uses (the table's stored values, or the i1Pro 2's own); the
  session log says it after every calibration, in both cases; a measurement made with the
  table's values carries `CHROMIQ_TABLE_WHITE` in its file. When the values cannot be read or
  do not validate, the panel says so (M-I1IO-DRIVE-STORED-WHITE-REFUSED) and the measurement
  goes on with the i1Pro 2's own reference; never silently.
* **Preferences and the completion window (S-8):** the calibration place has its (i); after a
  table measurement the completion window says "saved" once and Close only stays on the tab.

#### ✅ Confirmed behaviour: the quiet mode looks like a hand measurement (2026-11-18)

**Confirmed by:** Sebastian, 2026-11-18 (*"i want the left panel in the measure tab to look the
same as for the handheld devices [...] for the other instruments we are using pop up windows when
something needs the users attention ... i would like to keep things similar actually"*)

In quiet mode the tab keeps the hand measurement's layout and the table asks through pop-up
windows like the other instruments.

### ⏳ Awaiting confirmation: the quiet mode's pop-up windows (quiet round, 2026-11-18)

**Confirmed by:** *nobody yet.*

Built and tested against the simulated table (`tests/i1io_table/test_quiet_popups.py`); the
in-app drive has still not run on a real table.

* **Which presentation.** "Ask after each step" ON (the first measurement): the reviewed panel,
  unchanged. OFF (quiet mode): the tab's own layout and the pop-ups. Decided at START, so a change
  (the offer at the end, Preferences > Beta, the first page's tick) acts from the next START on.
  `ui/i1io_table_window.py::QUIET_POPUPS` is the one switch back to the panel.
* **The tab in quiet mode.** Its options greyed as for a hand measurement (`_set_settings_enabled`),
  the live-preview options usable, the mode buttons locked, the log showing what the table does
  (where the arm is, which row and patch is read, the counts, the white reference used, each
  question as "In the table's window: <title>" and each answer as "Your answer: <label>"), its own
  START / STOP row. The tab's Stop is the table's Stop (before the next move; its pop-up then
  offers Next step (until 4.3.66 “Carry on”; renamed, agreed by Basti, 25 Nov 2026), End measurement, Bring the arm home), live whenever anything can move, in the
  tab's own Stop look. While the session is open: "To stop the arm at once, switch the table off
  at its power switch." above the buttons (where Guided's banner stands), with Report a problem at
  its right end, directly above Stop (in the START / STOP row a third button cut the others at
  every size the main window allows).
* **One definition of every question.** The pop-ups host the panel's own page widgets, built by
  the same page builders: no title, text, answer or hands-off rule exists twice, and every row of
  QUESTIONS.md is a pop-up with the same words (tested walk by walk against the panel).
* **Condition 1, the window.** A normal, small, movable top-level dialog, APPLICATION-modal like
  the hand path's measurement windows, never a macOS sheet (never `WindowModal` on a child of the
  main window). It opens over the tab's left column, beside the chart preview, never over it at
  the default window size or the smallest; where the person moves it is kept as a setting
  (`i1io_table_popup_place`) for the session and later ones.
* **Condition 2, only for an answer.** It is open only while an answer is needed; before every
  job call (and so before every move) it is closed.
* **Condition 3, nothing moves while one is open.** The job waits for the answer. Report a problem
  pressed while a step runs first stops the table before its next move, and the problem window
  opens only then. Every pop-up of an open table offers End measurement (in the look of the tab's
  Stop), since the tab's Stop is behind the modal window.
* **Condition 4, the keys as in every other ChromIQ dialog (item 80, decided by Basti, 27 Nov
  2026: "just allow it like for everything else"; it replaces "no default button").** Return and
  Enter press the answer filled in the accent (the AcceptRole one, one per page) and only that one;
  a page without a filled answer (the countdown, the first page's ticks not yet given, the row
  identity check) has no default, and a filled answer that cannot be pressed yet (the hands-off
  answer in its first moment) is not pressed by Return either. A held key counts once, as in an
  ordinary dialog that one press closes: its auto-repeat answers nothing, and a key still held
  when the next page appears does not answer it (a new press is needed). No default follows the
  keyboard focus. Space presses only a button the person moved the focus to (Tab, a click): no button
  starts with the focus, as in every ChromIQ dialog. Esc and the title bar's close box do what
  the panel's Esc does: a question is withdrawn with the answer that moves nothing and the ending
  is asked; Esc on the ending is a withdrawal. Never an answer that leads to a move. The panel
  (guidance on) is part of the main window, where no button is a default, as beside every other
  measurement: Return there presses nothing.
* **The look, as the hand path's windows.** The model windows: M-END ("Keep what you have measured
  so far?"), "All Strips Read", the unread-patches window. The same margins, a bold title above
  the text, no icon, the answers in a button box by role so the application's style
  (`WinButtonLayoutStyle`) gives the platform's order, side by side when they fit and one above
  the other when not, in the height the app's button style gives them; ONE confirming answer per
  window filled in the Measure tab's accent through `tint_dialog_primary` (not while it cannot be
  pressed), Discard and Send nothing more marked destructive (never filled), the rest plain;
  M-END's own roles for the ending. The problem window shows its note field.
* **Sounds** (`measurement_window_sounds.md`, rule W-1, at the moment the window opens): a row
  that could not be read plays "Strip read failed" (as "Patch read failed"); a refusal, a stop, a
  failed opening, an error, the stored-white notice and the switched-off-first question play
  "Instrument error"; every other question plays none (as the hand path's "Calibrate the
  instrument" and the pause after a page). These rows are not in that document's generated tables;
  its §4k points here.
* **Quit, close box, logout** during a quiet session go through the same table ending as in the
  panel: with a pop-up open the ending opens in it; while a step runs the table stops before its
  next move first.

### ⏳ Awaiting confirmation: the last fix round before 4.3.45 (review 14, 2026-11-18)

**Confirmed by:** *nobody yet.*

Built and tested against the simulated table (`tests/i1io_table/test_last_review14_fixes.py`,
and the reviewer's own walker and probes, copied as `test_review14_walker.py` and
`test_review14_probes.py`); not run on a real table.

* **The switch-off message comes first (M-1).** Whenever a move may still be waiting or a movement
  (or the start-up) was not reported as finished (the job's way back is `switch_off_pending`,
  `switch_off_unfinished`, `link_lost_switch_off_first` or `cold_way_out`, or its true state says
  so), M-I1IO-DRIVE-SWITCH-OFF (or its link-lost / start-up sibling) is the first thing shown, in
  both presentations. A step's result that says so is never kept behind the problem window: Report
  a problem pressed during that step (the panel's page, or the tab's button in quiet mode) gives
  way to it, and the note field and Report a problem stay on it. Every later page starts with
  "Switch the table off now with its power switch: a move may still be waiting, or a movement was
  not reported as finished." unless it is a switch-off message itself, and the ending leaves out
  M-I1IO-DRIVE-END (which offers the homing). The switch-off line, Stop and Report a problem are
  never hidden while the table is open in that state (`moving_changed(True)` in quiet mode), and
  the panel's switch-off line stays even after the table has been let go of.
* **Where the arm is, from the true state (M-1).** After a reported problem: the switch-off message
  in that state; M-I1IO-DRIVE-HOME-OFFERED when ChromIQ can bring the arm home; M-I1IO-DRIVE-AFTER-
  PROBLEM ("at its resting place") only when the table reported the arm there (`at_rest`, or the
  recorded homing finished); otherwise M-I1IO-DRIVE-AFTER-PROBLEM-OUT with the place the table
  last reported, the switch-off sentence, and Stop and the switch-off line kept (e.g. after "It
  does not move" at the alignment start, where the homing is refused).
* **One white reference per session (M-2).** The session's reference ("stored" or "own") is
  decided once, at its first calibration (or by its first row under -N), and kept for every later
  calibration. A later calibration that cannot use the table's stored values is refused
  (`stored_white_refused_later`): nothing is read with it, and M-I1IO-DRIVE-WHITE-LATER-REFUSED
  offers "Save what was read and end" and "Calibrate again" (plays Instrument error). A session
  that started with the i1Pro 2's own reference keeps it. A resume, a refinement or an adopted
  interrupted session whose readings were made with the other reference than the option asks is
  refused before anything is opened (`built_on_another_white_reference`), with
  M-I1IO-DRIVE-WHITE-BASE-STORED or M-I1IO-DRIVE-WHITE-BASE-OWN, which name the option in
  Preferences > Beta and the other way (measure the chart again).
* **The hands-off answers wait a moment (S-1).** An answer that IS the hands-off confirmation
  (Go, "Start the table, my hands are away", "The page is laid, and my hands are away from the
  table", "Make this move, my hands are away", "As described, my hands are away", "Yes, it is
  centred, my hands are away") is pressable only 0.6 s (`HANDS_OFF_READY_MS`) after its page is
  shown, in both presentations; until then it is disabled, in the same size, with a dashed frame
  in the pop-up. The instrument's button as Aimed has the same minimum after its wait is armed
  (`BUTTON_MIN_MS`, before 0.4 s).
* **The strip offer (S-2).** "Not now" is the offer's confirming answer (the place and fill of
  Close); "Yes, make strips the default" is a plain answer.
* **How to stop, in every window that moves at once (S-3).** The pages after whose answer the arm
  moves at once (`MOVES_AT_ONCE_PAGES`: go, start_up, sheet_laid, first_visit, check_mark,
  report_after_step) end with "To stop the arm at once, switch the table off at its power
  switch." when their text does not say it already, in both presentations (one definition).
* **The tab's Stop (S-4).** While a quiet table session is open the Measure tab's Stop has the
  panel's red Stop look (`stop_button_qss`, without the panel's own size), disabled grey when
  nothing can move; a hand measurement's Stop is unchanged.
* **On the screen (S-5).** The pop-up's whole frame is kept inside the available area of the
  screen it opens on, on all four edges, after every show and re-fit; a remembered place on a
  screen that is gone opens it at the default place.
* **One wording for both presentations (S-6).** "ChromIQ still asks you on screen" (not "here,
  in this panel"); M-I1IO-DRIVE-REFUSED says the true state "is shown on the Measure tab".
* **Attention (S-8).** A pop-up that opens while ChromIQ is not the active application calls
  `QApplication.alert` (the Dock icon bounces, the taskbar button flashes); nothing is raised or
  activated, so the keyboard stays where the person types.
* **Sounds.** M-I1IO-DRIVE-WHITE-LATER-REFUSED plays Instrument error; `measurement_window_sounds.md`
  §4k points here, and a test checks every `POPUP_SOUND` name against `core.sound`.

### ⏳ Awaiting confirmation: the quiet round's panel fixes (2026-11-18)

**Confirmed by:** *nobody yet.*

* The panel's visible part ends on a whole line of the text or the title; a framed part (the
  true-state box), the ticks or the note wait below the scroll edge instead of being cut.
* M-I1IO-DRIVE-ROW-FAILED-STRIP says the hands-off sentence first.
* In a main window lower than 800 px the tab's mode buttons and chart file box (locked during the
  session) give their room to the panel: at 900 x 650 the ending shows its three answers and at
  least three lines of its explanation.

### Confirmed behaviour: Windows on ARM is supported (2026-11-18)

**Confirmed by:** Sebastian, 2026-11-18 (this one sentence only, his ruling of that day: *"many
modern pcs use arm processors so this should work for them"*)

* Windows on ARM shall be supported: the i1iO table drive is meant to run on a Windows for ARM
  computer too.

### Confirmed behaviour: on Windows the table is treated like the instruments (2026-11-18)

**Confirmed by:** Sebastian, 2026-11-18 (this one sentence only, his ruling of that day: *"the
same issue exists with any other xrite instrument that is held by argylls driver. so nothing
special here and it should be allowed to install it and the app shall help with it."*)

* On Windows, the i1iO table is treated like any X-Rite instrument that ArgyllCMS's driver
  holds: ChromIQ may install that driver for the table, and helps the person to do it.

### ⏳ Awaiting confirmation: the Windows driver for the table, offered like an instrument's (2026-11-18)

**Confirmed by:** *nobody yet.* (The owner's ruling, 2026-11-18, overruling the 4.3.45 rule that
the table's driver was never offered: *"why dont we allow to install the driver on windows? [...]
the same issue exists with any other xrite instrument that is held by argylls driver. so nothing
special here and it should be allowed to install it and the app shall help with it."* The ruling
is his; the behaviour below is what was built from it and awaits his confirmation.)

* **Preferences, Instrument drivers (Windows, the Beta on).** The i1iO 2 table (USB 0971:2004) has
  a section of its own, "The i1iO table (beta)", below the instruments: its line with its driver
  state, a paragraph and its OWN button, "Install Driver for the Table" ("Reinstall Driver for
  the Table" when it has the driver). That button installs for the table alone, with the same
  certificate disclosure and the same permission prompt as an instrument; the instruments'
  "Install Driver" never includes the table (review 446, W-S1), so the i1Pro 2 can get the driver
  while the table keeps X-Rite's, and the reverse. The paragraph says the table is listed because
  of the Beta, that ChromIQ drives the table itself (it is not called a colorimeter that ArgyllCMS
  talks to, W-S2), that while the table has this driver i1Profiler cannot use the table, and the
  way back. The i1Pro 2 in the arm (0971:2000) keeps its own line among the instruments. The
  person's choice for the table is attached only after the table's own button was pressed, built
  from the listed table's own id (`install_winusb` refuses a table device without it). Beta off:
  the window makes exactly the call it always made and never lists the table.
* **START (Windows).** A table without the libusb-win32 driver: M-I1IO-DRIVE-TABLE-DRIVER, with
  "Not now" (installs nothing) and "Install the driver for the table now" (the table window lets
  go, then the same Instrument drivers window opens). The i1Pro 2 in the arm without the driver:
  M-I1IO-DRIVE-I1PRO2-DRIVER, the same two answers. Checked before the table is opened: nothing is
  sent to the table. Afterwards the person presses START MEASUREMENT again.
* **START (Windows, x64), the driver listed but its file missing (review 446, W-S3).** Windows
  lists the table with libusb-win32 and the opening finds the driver's libusb0.dll missing (or
  without a backend): M-I1IO-DRIVE-TABLE-DRIVER-FILE, "Not now" / "Install the driver for the
  table again". It says the window will show the table "driver installed" and names the table's
  "Reinstall Driver for the Table" button, so the offer and the window agree.
* **The way back to i1Profiler (review 446, W-M2).** Said as ArgyllCMS's own installation guide
  documents it for instruments (`doc/Installing_MSWindows.html` of ArgyllCMS 3.5.0, "Using Argyll
  drivers with existing OEM drivers", Windows 8, 8.1, 10 & 11): Device Manager (Control Panel >
  Hardware and Sound > Device Manager), right-click the device, "Update Driver Software...",
  "let me pick from a list of device drivers on my computer", X-Rite's driver from the list,
  "Next", "Close"; the guide's tip of a different USB port for each driver. The menu names are
  quoted exactly as the guide gives them (English in every language, with a note that a Windows
  in another language shows them translated). Said plainly: not tried with a table.
  Re-running X-Rite's installer is not said, because the guide does not document it. The same
  steps in the window's table section, in M-I1IO-DRIVE-TABLE-DRIVER and in
  M-I1IO-DRIVE-I1PRO2-DRIVER.
* **Windows for ARM computer (revised 2026-11-18 after the owner's ruling above).** Decided by
  the PROCESS, not the machine. The ARM64 build (the download ChromIQ-Windows-arm64) lists the
  devices through Windows' cfgmgr32 (no USB library; one entry per device instance, composite
  `&MI_xx` children and hubs skipped, so two i1Pro 2 are still "several instruments"), opens the
  table through the ARM64 `libusb0.dll` the driver package installs, and is offered the driver
  install in the Instrument drivers window and at START exactly like x64. The x64 build running
  there under emulation cannot load that file: no install is offered to it, the window says so
  in one sentence naming the ARM64 version, and START shows M-I1IO-DRIVE-USB-NOT-ON-THIS-SYSTEM,
  which says to use the ARM64 version. That holds on every path into the offer, before the
  opening and at it (review 446, W-M1). The x64 build on an x64 PC lists through cfgmgr32 as well
  (one path for all of Windows; in the virtual machine both lists gave the same answer); nothing
  else changes for it. The self-test line carries `libusb0=<version>|absent|does-not-load` on
  Windows.
* **Not tried on Windows, nor with a real table.** Tried on the Mac in real windows with the
  platform patched and a simulated table; the install itself was not run for the table. A run of
  the built Windows app in the Windows 11 virtual machine is still owed. On Windows for ARM: tried
  in a Windows 11 ARM64 virtual machine without a table or an i1Pro 2 (the ARM64 `libusb0.dll`
  loads in an ARM64 process, pyusb's libusb0 backend starts on it, the cfgmgr32 list works); no
  USB transfer to a table and no measurement has run on an ARM computer.

### ⏳ Awaiting confirmation: review WIN2 of the Windows driver help (2026-11-18)

**Confirmed by:** *nobody yet.*

* **USB hubs are hubs (F-M1).** The cfgmgr32 list carries no device class, and a hub chip can
  carry an instrument maker's vendor id (WCH's CH334/CH335 hubs are 1A86:8091, in very many cheap
  hubs and docks; Microchip's carry 04D8; a hub could carry X-Rite's 0971). Such a hub was
  counted as "another measuring instrument" and START was refused, on x64 Windows too. Hubs are
  now named from the registry entry of each device instance (`Enum\USB\<ids>\<instance>`): a hub
  driver's service (`usbhub`, `USBHUB3`, compared in any case, and the Windows 7 vendor USB 3 hub
  drivers `iusb3hub`, `nusb3hub`, `amdhub30`, `amdhub31`, `asmthub3`), or a hub-class compatible
  id (`USB\Class_09...`, Windows' copy of the device class 9 the libusb route and macOS already
  used). The class test is the main one and catches any other hub driver. When the registry
  cannot be read, no hub is marked (the behaviour before). Nothing here opens a device.
* **A table that is not connected (F-M2).** On Windows, a table that is neither present nor ever
  seen, or only remembered by Windows, gets M-I1IO-DRIVE-TABLE-NOT-FOUND ("ChromIQ did not find
  the table"), not the driver offer, which would lead into an Instrument drivers window that
  lists no table. A table whose USB ids cfgmgr32 lists, but under an instance id the registry
  keys do not rebuild, still counts as present (as in the Instrument drivers window).
* **The x64 build on a Windows for ARM computer is refused first (F-S1).** Before the "ready to
  open" question and whatever the drivers' states: M-I1IO-DRIVE-USB-NOT-ON-THIS-SYSTEM. That
  process can never drive the table, so the person is not asked to prepare the table first.
* **M-I1IO-DRIVE-USB-NOT-ON-THIS-SYSTEM says what is untried (F-S3):** that neither version has
  yet been tried with a table on an ARM computer, and asks to hear how it went.
* **The way back, the Windows 10 and 11 step (F-S2, NOT verified on a real Windows).** The
  Instrument drivers window's paragraph adds: if Windows asks how to search for drivers before
  it offers the choice to pick from a list, choose "Browse my computer for drivers" first (on
  some versions "Browse my computer for driver software"), and says that step is not in the
  guide. Worded so that it is right whether or not Windows asks it; to be checked in the virtual
  machine.
* **cfgmgr32 asked again when the list grew (N1).** A device plugged in between the size call and
  the list call (CR_BUFFER_SMALL) makes ChromIQ ask again, up to three times, instead of "cannot
  tell" and a refused START.

### ⏳ Awaiting confirmation: the arm home without i1Profiler, and one more move beside a patch (4.3.48, 2026-11-19)

**Confirmed by:** *nobody yet.*

* **The homing after a stop (way back `home_after_stop`).** Offered only when the first reason the
  sending stopped is the place check right before a homing (the arm read away from its resting
  place), the answer to that reading was understood and is the last line the table answered, the
  motors hold the arm (`f4` read 00, no hand-alignment mode), nothing moves or may be pending, the
  link works, the person did not choose "Send nothing more", the i1Pro 2 is in the arm, nothing has
  moved in this sitting yet (no movement line, no start-up: an arm out after ChromIQ's own homing is
  a mechanical doubt, never an offer; safety review 448, MUST-1), and the arm stands where i1Profiler's
  recorded homings from a held arm started (X -1434..1179, Y 1202..2560: 16 homings in 9 recordings,
  inside the measuring area's raw box; safety review 448, NOTE 1). It asks the hands-off GO, then sends 4.3.47's homing (s0 p0 i1
  s0 f0 f4 f4 p0), once per session; the table module lets only s0, p0, i1, f0 and f4 through, with
  the homing's own 8 lines and 1 movement on top of the caps, and nothing is sent afterwards. Not
  offered after any other stop (answer not understood, refusal, no answer, lost link, caps, a move
  that did not arrive or was slow, a failed homing, i1Profiler started, the person's stop). *(Superseded for 4.3.52 by "the START rule by state, not by place" below: the place decides nothing but the back strip, and the homing goes straight home.)*
* **A START with the arm out.** The ready question has a third answer, "The arm is out" (only
  the bed ticked). ChromIQ connects with the usual opening, reads the arm once (`;p025`) and moves
  nothing; a held arm inside the area is offered the usual homing (`home`), after which the
  measurement goes on; a held arm elsewhere, a free arm (the opening reads f4 = 01) or a table just
  switched on keep the old advice (i1Profiler, the power switch).
* **The usual homing is not offered for a held arm where it would refuse** (`homing_not_from_here`). *(Superseded for 4.3.52 by "the START rule by state, not by place" below: the place decides nothing but the back strip, and the homing goes straight home.)*
* **One more move beside a patch.** In a patch row, an arrival read twice 6..10 units beside its
  target after a normal move is moved to once more from the fresh reading (the same m0 line); a
  second miss fails the row (`arrived_beside_the_target_again`); at most two such moves per row
  attempt; caps `spot_row_step` + 2 x (3, 1), each page + (rows + 2) x 2 x (3, 1).
* **Fix round after the independent safety review of 4.3.48 (2026-11-19).** The job itself (not
  only the window) refuses the start-up of a just-switched-on table after "The arm is out"
  (`arm_out_start_up_not_recorded`). An unexpected answer about the hand-alignment mode (`f4`) gets
  one sentence per case: still on at the opening, switched on where the motors should hold the arm,
  motors holding where the mode should be on, or a neutral sentence. Every automatic second move to
  a patch is written into the row's result block in the diagnostics (`second_moves`: target, the
  two readings before, the reading(s) after, whether it cured the miss). While a row is read patch
  by patch, the live state says that the arm may move a second time by about 1 mm to a patch.
* **Not tried on a real table.** Driven on screen against the less ideal simulated table only.


### ⏳ Awaiting confirmation: where the arm may go follows what the person aimed at (4.3.49, 2026-11-19)

**Confirmed by:** *nobody yet.*

Basti's direction of 19 Nov 2026 (product direction, the behaviour below still awaits his
confirmation on screen and the independent safety review): the person who aims at a sheet's points
knows that the arm can reach them, so the recorded front cap no longer refuses aims or targets.

* **The front of the targets is the aimed area.** Every computed target (patches, row ends, the
  check move to mark 3, the creep) may lie up to the frontmost point of the area spanned by the three
  aimed points, widened by the plan's run-out (10 mm along a row, 2 mm across), and never in front
  of it. Without an alignment, the proven measuring area only (Y 2723). A fixed absolute backstop
  (Y 3650, 365 mm from the resting place) stays in the line builders and the USB gate against a
  corrupted target; it is not a physical end. The sides (X -1384..1716) and the back (Y 523) are
  unchanged. The aims are refused for where they lie only beyond those sides, that back, or the
  backstop, with how far to lay the sheet.
* **The evidence it rests on.** In the volunteer's recordings of 17 Nov 2026 i1Profiler drove the
  measuring opening to all three points the person had aimed the sight at, within 1 to 5 units
  (three sessions). Those sheets lay in the middle of the table: no recording shows a motor target
  in front of Y 2559, and none shows what the table does when the opening meets the end of its
  travel.
* **The careful approach stays for the first visit.** Beyond the proven area, and beyond where THIS
  table's motors have already arrived, the arm still feels its way forward in steps of at most
  5 mm, each arrival checked (the front-zone question, as in 4.3.48). The first step that does not
  arrive ends the measurement cleanly; the page says how far short the arm stopped and how far to
  lay the sheet back (`creep_step_did_not_arrive` with `short_mm`). Up to 19 steps.
* **The table's remembered reach** (one settings value, `i1io_table_reach`): per table, under a
  salted key made from the table's memory block (never its serial, never the unsalted hash), the
  frontmost and rightmost places its opening was read at (a stable free-arm reading, or after a move
  that arrived) and the frontmost target its motors arrived at. Only the last is used: a later
  sitting on the same table does not feel its way forward again up to there. A stored value that is
  not plausible is ignored. A different table starts from the defaults.
* **Diagnostics for learning** (`reach.json` in every session folder): the salted key, the model
  identity answers, the remembered reach before and now, every stable free-arm reading, the aims,
  the first free-arm reading after the third aim with its difference to that aim (the sight's
  offset), every non-zero status and refusal with where the arm was read before it, every creep that
  stopped.
* **Not tried on a real table.** Driven against the simulated table only.

### ⏳ Awaiting confirmation: after the independent safety review of 4.3.49 (fix round, 2026-11-19)

**Confirmed by:** *nobody yet.*

What changed after the review (its MUSTs and SHOULDs), within the owner's rulings of 19 Nov 2026
(recorded extent is not a fence; targets inside the aimed area are allowed; no extra guided step):

* **The homing starts only where a recorded homing starts.** Its i1 is sent from the measuring
  area's raw box, the home line near the resting place, or a held arm in the front zone up to
  Y 3114 (the frontmost recorded aim plus the arrival tolerance), as in 4.3.48, whatever the aimed
  area. A held arm further forward (the creep met the front end, or a front row ended there) is
  first taken back along the way it came: to the last place a computed move of this measurement
  verifiably arrived at, when it does not stand there, then to the most recent earlier such place a
  homing may start from (over ground driven before, else one place back at a time); at most four
  moves, each one m0 at 300 with its arrival read. Then the homing's own s0 p0 again, and its
  recorded lines. A move back that does not arrive or is slow is a doubt: nothing more is sent and
  the page says to end the measurement and open i1Profiler once, or to switch the table off. The
  person is never asked to pull the arm back by hand. The hands-off GO before the homing covers the
  moves back (they are part of it). *(Superseded for 4.3.52 by "the START rule by state, not by place" below: the place decides nothing but the back strip, and the homing goes straight home.)*
* **The front-zone question says the risk before the arm moves** (M-I1IO-DRIVE-FRONT, revised):
  the small steps go beyond where the arm has been, the front of the sheet may lie beyond where the
  opening can go, the arm then meets the end of its travel in one step and stops there, what ChromIQ
  does next, the power switch, and laying the sheet back instead.
* **The page after such a stop** has its own headline (M-I1IO-DRIVE-FRONT-END, "The arm stopped
  short of the front of this sheet") and says that Bring the arm home first goes back along the way
  the arm came.
* **A remembered reach is validated whole.** Every stored entry carries a version and a tag
  (HMAC-SHA256 with this computer's salt over the key and the values); an entry edited by hand,
  written by another build or stored under another key is ignored whole, and the session's
  diagnostics say so (`reach.json` "ignored", a log line). The motor front is kept only together
  with the front of the area aimed at in the sitting that learned it, never beyond it, and spares
  the front-zone question and the creep only up to the smaller of the two and never beyond this
  sitting's aimed area.
* **Kept, decided:** the check move goes to mark 3 itself, also on a chart with crosses, where the
  cross lies about 9.5 mm in front of the frontmost patch. It is the recorded sequence (i1Profiler
  drives the opening to the very point the person aimed at, 17 Nov 2026) and the person's own check
  of the alignment, and the cross lies inside the aimed area.
* **Not tried on a real table.** Driven against the simulated table only; what the real table does
  when the opening meets its front end is not known.

### ⏳ Awaiting confirmation: the open points of the 4.3.49 reviews (2026-11-19, for 4.3.50)

**Confirmed by:** *nobody yet.*

Built and tested against the simulated table only. Nothing new is sent: no new line, no new
form, no helper change.

* **A creep step answered with an error, refused, or not answered** (safety review 449,
  SHOULD-2). Until 4.3.49 these got the general stop page ("open i1Profiler once"). Now their
  own page (M-I1IO-DRIVE-FRONT-STOPPED): what happened (one sentence per case), that nothing more
  is sent, the reading before the step and the step's target, and the way on: the power switch
  (at once when the step was never reported finished, otherwise when the motor keeps running),
  End measurement, ten seconds off, i1Profiler once. ChromIQ's own homing (with the way back) is
  not offered after these: it is offered only after a stop at which the table answered every line
  as recorded. The page after the ending keeps the same way. A step that ended outside its time
  window says so, with where the arm reads. The front-zone question now says that an error answer
  or no answer stops ChromIQ at once (re-review S-4).
* **The way back before the homing** (re-review 449, S-2, S-3). Its first leg is at most one creep
  step (plus the arrival tolerance) on each axis, or over ground already driven; otherwise there
  is no way back and the homing is refused with nothing sent. A way back never ends in front of
  the frontmost recorded aim (Y 3109), so that an arrival read a few units further forward cannot
  leave the homing refused with no way on. Pinned by tests that turn red when the 4-move bound,
  the ground test of a jump, the clearing at a homing, or the "usual homing only" condition is
  planted out (S-1), and the geometry's own back-strip refusal (safety review G2). *(Superseded for 4.3.52 by "the START rule by state, not by place" below: the place decides nothing but the back strip, and the homing goes straight home.)*
* **A multipage refinement aims every page in its own sitting** (the owner's requirement): pinned
  by a two-page refinement whose second page lies elsewhere, and a census of the code (only the
  aiming gives the job a sheet position; the next page and every homing clear it). *(Changed
  for 4.3.118, see "the aiming points of the last sitting, used again" at the end: the FIRST
  aiming page of a START may take the aims of the last clean sitting on the same page instead;
  another page is never offered, and every later page is still aimed in its own sitting.)*
* **The dual scan's M1 and M2 per row**: `i1pro2_dual_scan.md` section 13.

### ⏳ Awaiting confirmation: after the first complete page on a real table (2026-11-20, for 4.3.50)

**Confirmed by:** *nobody yet.* The removal of the mark-3 check rests on the owner's
**provisional** yes, given on our recommendation, for both modes; it is to be confirmed or
revised by him.

On 19 Nov 2026 a volunteer's i1iO 2 read one whole page with ChromIQ 4.3.49 (528 patches, every
arrival within 0.4 mm, no reading off its patch). What follows was changed from that run and the
owner's comment on issue 129. Nothing new is sent to the table: no new line, form, speed or
order; the helper is not changed. The earlier text above that calls the mark-3 check the live
safeguard, or names its question, describes 4.3.49 and is superseded by this section.

* **No mark-3 check, in the guided and the unguided mode.** After the aims the arm no longer
  moves the opening to the third mark's reading, and "Is the opening on mark 3?" (and its
  corner-patch variant) is not asked: nobody can see the opening under the instrument, and
  i1Profiler's own recordings go from the third aim straight to the first row's move. The first
  row's first move now follows the aims, from the free arm, after its own hands-off GO and a
  stillness reading (as tester 0.6.0's D1 to D3 sitting already did). The marks no longer count in
  the front need: the careful steps go only as far as the frontmost target of the plan (on the
  real page they went 9.5 mm further, to the mark). The three-mark shape checks of the aims stay.
  The table's remembered reach learns from the arrivals of the careful steps and the rows (4.3.52:
  the way back before a homing, which used them too, is gone).
* **The front-zone question is one plain question** (M-I1IO-DRIVE-FRONT, rewritten): first why
  ChromIQ asks (the arm has not been this far forward on this table; it goes there slowly, 5 mm at
  a time, once, and remembers), then two buttons, "Go forward carefully, my hands are away" and
  "I will move the sheet", then, shorter, what happens at the end of the arm's travel and the power
  switch. No distance on the page; it is said after "I will move the sheet". "Go forward
  carefully, my hands are away" is the hands-off confirmation for the careful steps: the separate
  "Feel the way forward?" question, the GO and the first-visit question before the first step are
  gone (the page names the move and its part of the table).
* **The arm goes home as part of the ending.** After Save and stop, Discard and stop or an ending
  with nothing read, when the usual homing can run, ChromIQ starts it at once; its first page is
  its hands-off GO (M-I1IO-DRIVE-HOME-AT-END: "Not now" / "Bring the arm home, my hands are
  away"). Where it may start from is decided as before (back along the way the arm came first,
  then the recorded homing; never a homing from where no recorded one starts). "Not now" (the
  fix round; it was "Leave it there") sends nothing and keeps the homing's question open while
  the table window is open (M-I1IO-DRIVE-HOME-NOT-NOW); Close, End measurement or the window's
  close end the connection, and the last page then says what is true for a table left in its
  aiming mode (M-I1IO-DRIVE-LEFT-OUT). A later START with the arm left out reads where it is,
  moves nothing, and says that the table is still in its aiming mode (M-I1IO-DRIVE-STILL-AIMING).
* **The time window of a computed move** follows the straight-line distance (1102 real and
  recorded moves: 1.006 to 1.068 of it) and has no lower limit up to 10 units (every real move of
  0 to 3 units was answered in 0.016 s); the upper limit is unchanged in form.
* **Words:** no idioms on the table pages ("feel its way" is gone); the aiming page of a chart
  with crosses says that a chart printed with "Aiming crosses" switched off is aimed at its corner
  patches, as in i1Profiler; the Measure tab's window for a table chart that cannot be driven no
  longer says its side file is missing when it is there; the dual scan's fill notes for a table
  chart say that the table reads the rows again.
* **The 4.3.50 integration, after the re-review (2026-11-20).** Both homing pages say not to move
  the arm while reaching the sheet: ChromIQ brings it home only from the place where it left it.
  When the reading right before the homing of the ending differs from that place (the held arm
  was moved), nothing follows the status and position questions, and the page says so
  (M-I1IO-DRIVE-HOME-ARM-MOVED: the arm was moved, no movement was sent, the readings are as the
  ending left them; Close leads to the page with the way on). The page for a table that answers
  its first state question with an unknown value (for example 530000, most likely the aiming
  mode left on) puts "Press End measurement" first, because until then ChromIQ holds the
  connection and i1Profiler cannot find the table. No page promises that i1Profiler brings the
  arm home from a place no recording shows: they say it "should", and to stay beside the table
  with the power switch in reach. The consent page is asked again (version 3), because what has
  and has not run on a real table changed.

### ⏳ Awaiting confirmation: the START rule by state, not by place (2026-11-20, for 4.3.52)

**Confirmed by:** *nobody yet.*

This replaces 4.3.51's section "ONE rule at a START for an arm that is not at its resting place",
which was never confirmed: its places (a home line about 1 mm wide up to Y 815, 4.3.48's area of
recorded homings about 12 to 25 cm out, a "try" over the measuring area and the front, refusals
elsewhere) are gone.

**The source of the rule.** The project owner, Basti, 2026-11-20, after reading the note on 4.3.51
to the table owner: *"reading your reply to the table owner it seems you are overly cautious
again. do you really think it matters for i1profiler or the table how far out the arm is whether
the app brings it to home or not? what else should it do if it is not in the place where it is
expected?"* The evidence: the owner's start-up capture of 19 Nov 2026 shows i1Profiler opening a
started table twice and sending the SAME lines `s0 p0 i1 s0` with the arm at rest (1102, 48) and
76 mm out (1098, 810), deciding nothing from the place; i1Profiler's recorded homings at the end
of a job start from many places over the bed; the tester wrote that i1Profiler always repositions
the arm at its start. The one recorded homing that went wrong (status 3) was a FREE arm in the
aiming mode: a different state of the table, not a place.

* **The rule.** A started table (a0 130000, the aiming mode off: f4 00 four times), the arm HELD,
  the arm found away from its resting place by the first reading of a step (the white's rest
  check, the reading after "The arm is out", the alignment's or the park's own homing check, the
  start-up's own reading before its homing): ChromIQ brings it home from WHEREVER it is, inside
  that step, with i1Profiler's own start homing `s0 p0 i1 s0`, then one `p0` that must read the
  resting place. One recorded sequence for every place. (4.3.51 used two: this one on its home
  line, and 4.3.48's `s0 p0 i1 s0 f0 f4 f4 p0` elsewhere. They differ by `f0`, which is not a
  read-only line: it ends the aiming mode, and i1Profiler sends it at the end of a job or when it
  quits, never at its start; and by `f4 f4 p0`, which are read-only.) The reading right before
  `i1` must lie within 5 units of the one that found the arm (a held arm moved by a hand while the
  question was shown is a doubt, nothing moves). The homing's time window is 0-2.0 s within 25 mm
  of rest and 0.3-8.0 s elsewhere. Then the step goes on: the measurement continues by itself.
  When the sending had been stopped by the step's place check (the alignment's, the park's or the
  start-up's own homing check), it is opened for exactly the homing's lines and, with the arm then
  read at rest, for the rest of the measurement.
* **One page** (M-I1IO-DRIVE-HOME-AT-START): the arm is not at its resting place; ChromIQ brings it
  there now; hands away; the power switch stops it at once. No "try", no recordings, no distances.
  With the guidance on it is the hands-off question (Not now, Bring the arm home, my hands are
  away). "Not now" sends nothing; the page after it offers the same homing
  (M-I1IO-DRIVE-HOME-AFTER-STOP), always as a question.
* **With the guidance off** an arm away from its resting place is not a fault and does not turn
  the sitting guided: the countdown stands in place of the question (its pop-up shows the page's
  first sentences above the countdown), then the homing, then the run goes on by itself.
* **A homing that fails** (a status, no arrival, not at rest afterwards, the arm moved before it)
  is a fault: nothing more is sent, the rest of the sitting is guided, and ONE page says so
  (M-I1IO-DRIVE-HOME-TRY-FAILED, with M-I1IO-DRIVE-ARM-WAY-OUT: End measurement, the power
  switch, the arm by hand only if it moves easily, START again, and only then i1Profiler 3.8.6 or
  older, with the plain statement that 3.8.7 and newer no longer work with the i1iO 2). Once per
  sitting. A homing outside its time window that reads the arm at rest counts as home.
* **A just-switched-on table** (a0 111800) gets its recorded start-up (`i0 s0 f4 f4 f4 f4 s0 p0 i1
  s0`) whatever the person answered about the arm: the start-up is the table's own, and the
  answer no longer changes what is sent, so the question about the resting place is not asked
  (job.START_UP_ASKS_ABOUT_THE_ARM brings it back). When the start-up's own reading before its
  homing finds the arm away from rest, the table counts as started and the rule above applies.
  With the guidance off the start-up comes after the countdown.
* **The states that keep their own handling.**
  * The arm FREE, or the table still in its aiming mode (f4 01 at the opening): nothing that moves
    is sent (M-I1IO-DRIVE-STILL-AIMING). The one recorded homing that went wrong was a free arm in
    that mode, and no recording shows the vendor's software finding a table in it. *(Superseded
    2026-11-21 by "the table without i1Profiler" below: the vendor's software was recorded finding
    such a table, and ChromIQ now does what it does.)*
  * An unknown answer to the first state question (anything but 111800 or 130000): nothing that
    moves is sent; the meaning of the answer is not known.
  * A table that does not answer, or answers a line in a form never recorded: nothing more is
    sent; its state is not known.
  * A reading that is the ARRIVAL of ChromIQ's own movement (a homing reported done whose arm is
    not at rest, safety review 448, MUST-1): a mechanical doubt; nothing is offered. A reading
    taken later (the arm moved by hand after it was read at rest) is a START-rule case again.
* **The one place.** The back strip beside the holder of the white tile (Y below 473, off the home
  line X 1090..1115): nothing is sent (M-I1IO-DRIVE-ARM-OUT-BACK). Physical: the head stands beside
  the tile's holder there, and i1Profiler itself drove the arm out of it before homing
  ((1058, 317), 12 Nov 2026). Nothing else is refused because of WHERE the arm is. *(Superseded
  2026-11-21 by "the table without i1Profiler" below: from the back strip ChromIQ sends that
  recorded way out; from the far side the recorded detour.)*
* **The same eye on the rest of the table code.** The usual homing (the end of a job, after a Stop
  or a problem, at the end of a measurement) is sent DIRECTLY from wherever a held arm stands but
  the back strip, as i1Profiler's end of a job; the move back along the way the arm came
  (4.3.49-4.3.51) is gone. A free arm keeps the measuring area's box (a state rule).
* **Not tried on a real table.** Driven on screen against the simulated table only. What a real
  table does when its homing starts at an end of its travel is not known.

### ⏳ Awaiting confirmation: the two sub-options of "X-Rite i1iO support" (2026-11-20, for 4.3.52)

**Confirmed by:** *nobody yet.*

**Since 2026-12-01 the first sub-option, "Guided, step by step measurement", is removed** (see
"the option and the first-sitting rule removed" below): what this block says of the guidance OFF
is how every measurement started from the Measure tab now runs; what it says of the switch, its
key, its tick and its offer is history.

The owner, 2026-11-19: *"another option then in beta tab in preferences that allows the user to
skip the safe first measurement with the device where he has to confirm every step and directly
make the measurement look like with all the other instrument ... also an option for the extra
logging of the device. both should be suboptions of the i1io beta option, greyed when it is not
active. and the first option should be in a state where the guided, step by step measurement is
default on but if the user disables it after his first measurement it should be reflected there
as well"*, and: *"no with this guidance of the measurement shall be automatic"* (design3 W7, W8).
Built and tested against the simulated table (`tests/i1io_table/test_4352_guidance_off.py`);
nothing of it has run on a real table.

* **Preferences > Beta.** Under "X-Rite i1iO support (beta)", indented: "Keep the table's
  detailed log" (on by default; help M-I1IO-LOG-HELP; "Guided, step by step measurement" stood
  above it until 2026-12-01), and the calibration place, the stored white values and
  patch-by-patch rows. They are always there, show their values, and are greyed only while the
  Beta's box is unticked (nothing else greys them: options open, defaults safe).
* **The guidance key** `i1io_table_ask_after_each_step` was read and written by Preferences, the
  first page's tick and the done page's offer until 2026-12-01; all three are removed and a
  stored value is ignored. The log switch is `i1io_table_extra_logging`, read once at START.
* **With the guidance off** the job, never the window, decides (`workflow/i1io/table/job.py`:
  `BY_SETTING`, `COUNTDOWN_INSTEAD`, `SKIPPED`); the window answers nothing itself (the
  calibration place, which the window used to answer from Preferences, is handed to the job as its
  place). Every question and page of a table measurement:

  | page (message id) | guidance off |
  |---|---|
  | consent M-I1IO-DRIVE-CONSENT (+ M-I1IO-DRIVE-CONSENT-GUIDANCE) | stays, once per version (4) |
  | earlier sessions, option conflicts (-EARLIER*, -OPTION-REFUSED, -WHITE-BASE-*, -OPTIONS-FIELDS) | stay |
  | first page M-I1IO-DRIVE-PREPARE and its notes | not shown; its text and notes go to the Measure tab's log and the app log; the notice area shows a "Row speed" that is not used for the chart, else nothing (its line about the guidance setting is gone since 2026-12-01) |
  | marker M-I1IO-DRIVE-MARKER (-APP-ENDED) | stays |
  | ready M-I1IO-DRIVE-READY | answered "yes" by the setting; the first reading of the arm and the START rule (4.3.52) still decide |
  | table, USB, driver and instrument faults at the opening | stay |
  | just switched on M-I1IO-DRIVE-START-UP | the countdown, then the recorded start-up (4.3.52: nothing is asked about the arm; with job.START_UP_ASKS_ABOUT_THE_ARM on, M-I1IO-DRIVE-START-UP-ARM is asked and "No" sends nothing) |
  | hands-off question M-I1IO-DRIVE-GO (per page, after a question, before a row read again, before a white that needs a homing) | the countdown instead |
  | the START rule's homing M-I1IO-DRIVE-HOME-AT-START | the countdown instead (not a fault; the run goes on); a homing that fails turns the rest of the sitting guided |
  | homing offers on a page (M-I1IO-DRIVE-HOME-OFFERED, -HOME-AFTER-STOP, -ARM-OUT-BACK, -HOME-AT-START-DONE) | stay |
  | sheet laid M-I1IO-DRIVE-SHEET-LAID | answered "yes" by the setting; the countdown before the way out |
  | arm felt M-I1IO-DRIVE-ARM-FELT | not asked; the aim page says "The arm should slide easily. If it resists, do not push it: press “End this step”." (both modes; "Press Stop." until 4.3.118, the page has no Stop); the table's own checks of the freed arm stay |
  | aims M-I1IO-DRIVE-AIM / -AIM-PATCH (+ -BUTTON) | stay; the countdown before the next movement |
  | front M-I1IO-DRIVE-FRONT | answered "go on" by the setting; the countdown before the 5 mm steps; -FRONT-STOPPED / -FRONT-END stay |
  | first visit M-I1IO-DRIVE-FIRST-VISIT | answered "yes" by the setting (no countdown: not between rows) |
  | reader consent M-I1IO-DRIVE-READER-CONSENT (+ -MAC) | answered "yes" by the setting, only after consent version 4 was given |
  | calibration place | from Preferences > Beta (both modes) |
  | own tile M-I1IO-DRIVE-CAL-OWN-TILE, reseat -CAL-RESEAT | stay |
  | report after each step M-I1IO-DRIVE-REPORT | not asked |
  | row failed (-ROW-FAILED, -ROW-FAILED-STRIP, -ROW-M0-ONLY*, -ROW-NOT-AGAIN) | stay; the countdown after "again" |
  | next page M-I1IO-DRIVE-NEXT-PAGE | stays; the countdown before the way out |
  | end M-I1IO-DRIVE-END | every patch of the chart read: answered "save" by the setting; otherwise stays |
  | homing at the end M-I1IO-DRIVE-HOME-AT-END / -HOME-NOT-NOW | after a complete, saved measurement: the countdown, then the homing; otherwise stays |
  | done page M-I1IO-DRIVE-DONE | no guidance offer (removed 2026-12-01); the strip offer stays |
  | stored white notices, dual and refine choices, every fault and stop page, Report a problem, Stop, End measurement | stay |

  The job refuses to answer anything not on `BY_SETTING` (the sitting ends as a fault,
  `automatic_answer_refused`). Every automatic answer is an ANSWER line in the session log that
  says it was answered by the setting, not by the person. On the wire an unguided measurement
  writes exactly the lines a guided one answered "yes / go on / save / home" writes (warm, cold,
  with the 5 mm steps, with a row read again).
* **After a Stop, a problem report or a fault, the rest of the sitting is guided** (fix round
  after the independent safety review, MUST-1). Once a sitting has had the person's Stop (also
  during a countdown), "Report a problem", the person's end of the sitting, "only the homing from
  now on", a 5 mm step that stopped short, or any step that ended on a fault (a refusal, a
  doubt, a stop), EVERY question is asked again for the rest of that sitting: the hands-off
  question included, nothing is answered by the setting, no countdown stands in for a question
  (`job.TURNS_GUIDED`, `TableJob.guided_now`; the policy is the job's, the window only shows
  it). So "Bring the arm home" after a Stop asks the hands-off question, and after that homing
  the sitting does not go on by itself: the sheet laid is asked again before the arm drives out.
  The wire is the guided run's, up to the Stop and after it. The notice area and the Measure
  tab's log say: "The measurement was stopped, or something did not go as expected. So ChromIQ
  now asks every question again until this measurement ends, also before the arm moves." The
  notice area's line goes when the table part of the measurement has ended and nothing moves
  any more, a lost connection for example (4.3.123, awaiting confirmation). While a move may
  still be waiting in the table it says instead: "Switch the table off now with its power
  switch: a move may still be waiting, or a movement was not reported as finished."; where the
  arm stands out over the bed, or ChromIQ still offers to bring it home, it stays. The
  app log has a "table guidance: now=guided was=off why=..." line. Found by the review on the
  simulator and on screen: the arm drove out over the bed again by itself (5 movements).
* **The countdown.** DECIDED BY US, NOT BY THE OWNER (he said "without interruptions"):
  `job.UNGUIDED_COUNTDOWN_S` = 3 s, 0 removes every countdown page. It stands where the hands-off
  question stood: before the first movement of a sitting, after the third aim, after the sheet
  was laid, after any answer to a page that stays, before the homing at the end of a complete
  measurement; not between rows. Nothing is sent during it (the table is only listened to); Stop
  ends it before any line (`stopped_before_the_next_move`), the power switch as always. It is
  what satisfies the hands-off guard: without it a movement after a question is refused. The
  panel shows it as a page (M-I1IO-DRIVE-COUNTDOWN) with Stop below. In the pop-up presentation
  (fix round, safety review S-1: a strip under the preview was easy to miss while the person
  stands at the table) it opens as its own pop-up, its title large, with ONE button, Stop (no
  answer, no End measurement, which is ignored while the job runs), and its first paragraph also
  in the Measure tab's notice area. It is the one pop-up open during a job call (conditions 2 and
  3 as refined here): it asks nothing, and the job tells its end one slice (0.1 s) before the arm
  moves, so it is closed before the first line. As it opens it plays "Instrument error" (W-1;
  through the person's sound settings, so silent with "Play sounds during measurement" off: W-3),
  Knut's "attention" sound (`measurement_window_sounds.md` §4b); later seconds play nothing.
  THE SOUND IS OURS, awaiting confirmation (`POPUP_SOUND["countdown"]`). Its second paragraph is
  the first page's instructions, which cost no click there: "Please check: only your sheet lies
  on the table, and the arm's height is set for this paper." (S-2).
* **The consent page, version 4.** DECIDED BY US, NOT BY THE OWNER: its text gains
  M-I1IO-DRIVE-CONSENT-GUIDANCE (the reader's facts, the guidance and its countdown, "Please stay
  beside the table", the alarm sentence), so every user of the table Beta sees the page once more
  before the next table START (`ui/i1io_table_window.py::CONSENT_VERSION`).
* **The old "Don't ask after each step" is reset once** (REMOVED 2026-12-01 with the option and the
  consent page's tick; kept here as history) (fix round, safety review MUST-2). In
  4.3.50 / 4.3.51 the same key's OFF dropped only the report after each step; a choice given for
  that meaning is not consent to the new, far more automatic OFF. So the consent page of version 4
  shows the guidance switched ON with its own tick ("Guided, step by step measurement (ChromIQ
  asks before each step)"), whatever was stored, and says: "This is switched on now, also if you
  had switched off the earlier question. You can switch it off in Preferences > Beta or below."
  "I understand, drive my table" stores what the tick shows (on, unless the person unticks it on
  that page). After that the person's choice is theirs. The app log has a "table guidance:
  now=on/off was=on/off why=consent_page" line.
* **Sounds: the switch-off alarm.** DECIDED BY US, NOT BY THE OWNER. On a page that tells the
  person to switch the table off now (a movement or the start-up never reported finished, a strip
  move that may still wait, the link lost with something waiting), in both modes: "Instrument
  error" as the page opens (`measurement_window_sounds.md` W-1; W-2: a page that does not open
  plays nothing), again every 3 s while the page is open, for at most 60 s; any button stops it
  for the rest of the session's window. By default it goes through the user's sound settings:
  silent while "Play sounds during measurement" (the Measure tab) is off, which is its default, or
  "Instrument error" is set to Off (W-3: `play_window` is the window sound without the reading
  gate, nothing more). The design proposed that it plays even then, with the bundled "error"
  sound: that is ONE constant, `ui/i1io_table_window.py::ALARM_IGNORES_SOUND_SETTING` (False), and
  the owner's decision, because it contradicts W-3. The app log has a line for each time it plays
  and what the sound layer did ("played", "sounds_off", "sound_set_to_off").
* **The detailed log.** On (the default): the session log as before. Off: a clean sitting's log
  keeps every INFO, STEP, STOP, RESULT, ANSWER, NOTE and DATA line (but the per-move "took" lines),
  one MOVE line per movement (`MOVE n kind target t= took= predicted= status= arrival=`), every
  result block and file the measurement, resume and Save need, reach.json without its long lists;
  the SEND / RECV / move-time lines go into a ring of the last 300, written under "the 300 lines
  before this stop, kept because something stopped" at any stop, refusal, status, timeout, lost
  link, failed row, problem report or ending that is not a clean Save, and from then on every line
  is written. The MOVE lines are written in both cases, and so is one DATA line with the table's
  model answers, "the table's model answers: a1 = ..., k2 = ..." (fix round, S-5: they identify
  the model, not the person; without it a clean sitting with the log off lost them).
* **The app log** (the one log testers send) has the table's lines whatever the switch says, and
  gains: `guided=on/off`, `countdown_s`, `detailed_log=on/off` on the session line; one "question
  answer ... by=automatic answered_by_setting=<kind>" line with the message id for every question
  the job answered itself, and for every countdown; "table alarm" lines.
* **What stays the person's job.** Nothing checks that only the sheet lies on the bed; nobody
  confirms the arm is at rest before the first movement (the first reading of the arm still
  decides); the 5 mm steps towards the front run without a question and can meet the front end
  once on a sheet laid far forward. The help text says so, and (fix round, S-2 / S-6) also: nobody
  is asked before the arm moves; the first page's reminders are not shown, so the arm's height and
  a clear bed are the person's before START; moves into parts not visited before need no answer;
  the end still asks when not every patch was read; after a Stop everything is asked again; the
  power switch in reach; to end while the table reads, Stop first, then End measurement.

### ⏳ Awaiting confirmation: the line under "Patch-by-patch mode (-p)" goes by itself (2026-11-20, for 4.3.52)

**Confirmed by:** *nobody yet.*

The owner, 2026-11-20, about the yellow line under "Patch-by-patch mode (-p)" for an i1iO table
chart: asked whether it needs to be there, then *"can it automatically go away after a
measurement has been completed this way?"*

* **Ticked** (patch by patch, the default): no line. What the box means for a table, and that
  Save as Defaults keeps the choice for every table chart, are in its tooltip
  (M-I1IO-DRIVE-STRIP-OPTION).
* **Not ticked** (reading in rows): one line in the same warning colour: "Reading in rows has not
  been tried on a real table yet. Please keep the table's power switch in reach." Guided and
  Manual show the same; it appears and goes as the box is toggled.
* **It goes by itself** once a measurement in rows has been COMPLETED on the table connected last
  (`TableJob.rows_sitting_completed`: read in rows, ended by Save, no Stop, no problem reported,
  and at least one page with every row read, none of them patch by patch instead). The table is
  remembered by the same salted key as its reach record (no serial): `i1io_table_rows_completed_on`
  lists those tables, `i1io_table_last_key` names the one connected last. Another table, or no
  table known yet, shows the line. The table connected last is learned only from a sitting, so
  after switching to another table the line follows the old table until the first sitting on
  the new one (safety review S-7: acceptable). The app log has a line "table rows note retired" when it goes.

### ⏳ Awaiting confirmation: rows wherever the aimed chart puts them, care once, and group I (2026-11-20, for 4.3.53)

**Confirmed by:** *nobody yet.*

The owner, 2026-11-20 (the sources of this section, his words):

* *"so you tell me he can't do rows / strips now - only patch by patch? ... there is no physical
  reason he should not be able to do it but you block him and make it take another turn of
  fixes."*
* *"you had the recordings from i1profiler and instead of using all of them and copy them you
  were overly cautious and blocked things in our app that we now have to allow again ... i hope
  you made or will make everything in a way that chromiq learns which movements are save at least
  so that after the first carefull attempt everything runs as fast as it is supposed to. like in
  i1profiler"*
* *"for patch by patch you allowed this position because we considered the position where he
  aimed the device as safe. so why not rows? and probably even a little wider than where he aimed
  is safe as well. so if there are no crosshairs for aiming but patches only will be safe as well.
  for both patch by patch and rows"*
* *"and really make sure that enough area outside the aiming points becomes usable without an
  artificial limitation. the device needs enough space on both ends of the patches. before and
  after them without getting an error"*
* *"for a new measurement calibrating should be a default except the user chooses himself to skip
  the calibration which i think there is an option in measure tab manual module"*, and *"the
  calibrated less than an hour ago thing is probably what the option in the measure tab is
  supposed to do when turned on but it is off by default"*.

What 4.3.53 does (driven on the simulated table only; never run on a real table):

* **One reach rule for both ways of reading.** A target (a patch centre, or a row's run-up or
  run-out end from the side file) is judged by the target area only. Its sides are no longer the
  recorded extent (X -1384 / 1716, from where one recording read a free arm; it kept the owner's
  sheet out of rows, whose run-out needed X -1443 while his arm had stood at -1546). They are an
  absolute backstop against a corrupted number, X -1800 and X 2507, which is not an end of travel
  (none is known). The aimed marks' rectangle refuses nothing any more: a chart aimed at its corner
  patches reads its row ends and half of every edge patch outside the aimed points, as a chart with
  crosses does. The back is the back strip's edge plus the 1 mm arrival tolerance (was 5 mm); the
  back strip beside the white tile's holder stays the one physical exception. The front is the
  aimed front or the plan's frontmost target, felt for with the creep once per table, as before.
* **Run-up and run-out are the chart's own.** ChromIQ's chart gives every row 10 mm of blank run
  beyond its end patches' edges (15 mm beyond the centres of 10 mm patches), in both directions;
  i1Profiler's recorded rows ran 0.2 to 0.5 mm beyond the aimed points on its single-scan charts
  (12, 14 and 17 Nov) and 10.1 to 10.6 mm on its dual rows on the owner's table (18 Nov). Nothing
  shortens or caps the run.
* **Known ground, and care only the first time.** Known ground is the vendor's own motor targets
  (row starts to X -1439, the way out to X 2507) widened by what THIS table's opening has been read
  at, free or under motor (the reach record, kept per table by its salted key, now used for the
  sides). A strip row whose start or end lies beyond it is first driven to by one ordinary
  arrival-checked move to each end (the mechanism front-zone rows already had); the arrivals are
  learned and stored, so the next row and every later sitting on that table send exactly the
  recorded row form (c4, m0 to the start, d1, p0, m2, a3, c3). Front-zone rows inside the front
  this table's motors have confirmed no longer get those two moves at every sitting.
* **The true reason when a row is still read patch by patch:** outside the part of the table
  ChromIQ may send the arm to (M-I1IO-DRIVE-STRIP-OUTSIDE-AREA), not one straight run of at least
  10 mm in the side file (M-I1IO-DRIVE-STRIP-NOT-POSSIBLE), or too long (M-I1IO-DRIVE-STRIP-TOO-LONG,
  now only when no recorded speed keeps it within the readings). Until 4.3.52 all three said "too
  long".
* **Group I, nothing new sent to the table:** with the guidance off, no countdown before the
  homing at the end of a page (the rows ran untouched); the countdowns after a sheet is laid and
  after the aims stay (hands were just on the bed or the arm). On the table's tile, the tile
  reading for the white-level check and the stored white is made with the calibration's own
  reader, not a second one (the check is unchanged). The calibration itself stays at every new
  measurement.
* **"Skip initial calibration (-N)"** follows the hand path: the instrument is opened at rest
  first, and calibrated only when it asks for it (no valid calibration, ArgyllCMS's own rule),
  before the aims. With a valid calibration no new white is taken, so no white-level check runs.
* **Not in this round** (written down for the owner): one reader for all rows of a page (tried,
  changes the reader files the measurement is built from, left for its own round); the lamp wait
  inside ArgyllCMS's i1Pro 2 code; i1Profiler's first-pass strip speeds; the back-strip way out.

### ⏳ Awaiting confirmation: the 4.3.53 fix round, what the vendor does and what a table has shown (2026-11-20, for 4.3.53)

**Confirmed by:** *nobody yet.*

The owner, 2026-11-20 (the sources of this section, his words): *"you had the recordings from
i1profiler and instead of using all of them and copy them you were overly cautious and blocked
things in our app that we now have to allow again which costs time and money. i hope you made or
will make everything in a way that chromiq learns which movements are save at least so that after
the first carefull attempt everything runs as fast as it is supposed to. like in i1profiler"*;
of 19 Nov 2026: *"i assume if the user can aim at a crosshair with the device then it is in a safe
area for the arm even if it would be spread out even further than on the data he sent so this
should not be the strict limit either"*; of 20 Nov 2026: *"let chromiq offer to try it and if it
does not work it suggests i1profiler. but the i1io 2 is not supported by the most recent
i1profiler anymore so we should not rely on it"*.

What 4.3.53 does after its fix round (driven on the simulated table only; never on a real table):

* **The speed of a row starts from i1Profiler's first-pass speed for that patch pitch** (110 / 118 /
  137 / 138 / 168 mm/s from the recordings; the rule ~25.3 / s x (pitch - 4.1 mm)); only a recorded
  speed is sent. ChromIQ's own cut needs at least 3 readings in each patch's window (was 5),
  inside a clean border of max(0.5 mm, speed x 18 ms) at each patch edge (fix round 2, the
  re-review: the motion start's measured spread); the fastest recorded speed whose border leaves
  them is used (10 mm patches 88 mm/s, 168 from about 14 mm).
* **A free arm is homed from anywhere but the back strip** (fix round 2), as a held arm.
* **A person's answer brings the countdown back** (guidance off): after any answer in the middle of
  a page the next movement has its countdown with Stop; movements that follow each other with
  nobody asked have none.
* **A patch row whose reading failed with the arm on its patch is read once more by itself**, no
  question, no countdown, the sitting not turned guided; only then the person is asked.
* **No pause after a patch** (it was 1 s); **no limit** on rows read again or runs per page (each
  run a person asked for brings its own lines to the session's caps); **the first-visit question
  once per table** (ground the reach record holds counts as visited); **two f4 after the aims**.
* **No right and no front backstop** as refusals; only the protocol's own number range (a signed
  16-bit field of 0.1 mm) guards against a corrupted number. The left side (where the table's own
  m1 stops the arm) and the back strip stay. The creep takes the 5 mm steps the aimed front needs.
* **A sheet read patch by patch may lie turned by up to 30 degrees** (rows: 3).
* **What is learned is clamped to what is loaded**, so no reading can void a table's record.
* **The way out after a move that did not arrive**: the power switch, then ChromIQ's own START,
  i1Profiler 3.8.6 or older last.
* **The lamp wait of Preferences > Beta reaches the table's patch by patch readers.** After
  4.3.54 there are two (the i1Pro's and the i1Pro 2's); both are passed and the instrument's
  driver takes the one of the model in the arm, so the table's i1Pro 2 waits the i1Pro 2 field
  (default 1.10 s, i1Profiler's 1.06 s recorded on this table). The table's own scan waits are
  unchanged.

### ⏳ Awaiting confirmation: "Row speed", a factor on a strip row's speed (2026-11-21, for 4.3.54)

**Confirmed by:** *nobody yet.* Built on the owner's words of 2026-11-21, quoted as given: *"for
the table you mention in the readme it now reads rows / strips at the speed i1profiler does. but
comparing the numbers i1profiler still seems faster. could you also make an option in the beta
section that allows to increase or decrease the speed within a certain frame by a factor? that
way the user could figure out best speed himself."* Tested on the simulated table and with
synthetic passes; never run on a real table. Tests: `tests/i1io_table/test_4354_row_speed.py`,
`tests/test_4354_dual_scan_mode_row.py`. Safety brief: work folder 2026-11-20_dualmode454,
`safety_brief_speed.txt`.

* **Where.** Preferences > Beta, under "X-Rite i1iO support", in the row of "Table charts start
  with “Patch-by-patch mode (-p)” ticked" (no new line): "Row speed:" with a factor, 0.50 to 2.00
  in steps of 0.05, default 1.00; greyed with the i1iO option. Key `i1io_table_row_speed_factor`,
  named in the session header's Beta list.
* **1.00 is 4.3.53 line for line**: ChromIQ's own choice (the vendor's first-pass speed for the
  pitch, then the fastest recorded speed whose clean border leaves every patch 3 readings).
* **Not 1.00**: ChromIQ's own speed x factor, a whole number, kept inside THE FRAME 40..168 mm/s,
  the slowest and the fastest speed i1Profiler was recorded sending in a single row's scan move
  (`geometry.RECORDED_M2_SPEEDS`; 40 a slow repeat of a failed row, 16 Nov 2026 recordings; 168
  the volunteer's table, 17 Nov 2026). The table's motor was seen driven across that range in
  the same recorded m2 form; any whole number inside it may now go out in that form
  (`geometry.row_speed_ok`, the gate `lines.classify`), never the dual row's 132. Dual rows,
  rows read patch by patch and the careful first-visit steps are not affected.
* **The clean border at the person's speed.** Faster: the rule's border (max(0.5 mm, speed x 18
  ms)) where every patch keeps 3 clean readings; otherwise the border shrunk just enough to keep
  them, and the row is marked in the app log and the detailed table log: "read faster than the
  safe border allows (factor x.xx): border y.yy mm in place of z.zz mm". Where not even no border
  leaves 3 readings, the speed is lowered step by step until one does (logged). Slower: the
  rule's border, never below 0.5 mm; a row the reader cannot take at that speed is raised step by
  step (logged). Every check on the readings stays (readings per patch, uniformity, plausible).
* **The risk, as a number** (synthetic passes, the motion start off by up to the measured 18 ms):
  at factor 2.00 a 10 mm patch can be wrong by up to 8.62 dE00 without a warning (168 mm/s,
  border 1.08 mm in place of 3.02); the help says it in plain words and asks for a comparison
  with a measurement at 1.00 before a fast one is trusted.
* **Logs.** Every strip row: the factor, the speed and the border, in the detailed table log
  and the app log ("table row speed").
* **After the review of 2026-11-21 (M1, M2, S2, S3).** The table's own a3 answer is checked: a
  single row whose answered speed is not the speed sent (in every recorded row it repeated it) is
  not used ("the table ran another speed than was sent", `strip_speed_not_as_sent`); a read again
  of such a row, or of one the table refused at the factor's speed, runs at ChromIQ's own speed
  (factor 1.00). Speeds inside the frame that were never recorded are allowed by the gate only in
  a sitting whose factor is not 1.00 (`row_speed_frame`). A measurement read at a factor other
  than 1.00 carries `CHROMIQ_ROW_SPEED` ("factor F: N of M rows faster than the safe border")
  beside `CHROMIQ_VERSION`, kept through Continue, merge and average; the measurement report
  names it, and one line says it at the end of the table measurement (M-I1IO-ROW-SPEED-END).

### ⏳ Awaiting confirmation: the row placement check, a veto on every row read in one move (2026-11-21, for 4.3.54)

**Confirmed by:** *nobody yet.* The coordinator's decision of 2026-11-21 (the safe first step of
the row placement study, work folder 2026-11-21_row_placement_study, `design.txt` section 6 step
1). The study found, on the volunteer's recorded rows and on synthetic rows built from them, that
the released cut (by time alone, clean border max(0.5 mm, speed x 18 ms)) accepted wrong patches
at its own speeds (1.11 and 2.05 dE00 on recorded rows at 82 and 51 mm/s; 1 to 3 of 20
synthetic ChromIQ rows at 61 and 88 mm/s): the larger errors are the aim points and the print,
1 to 2.5 mm at any speed. Never run on a real table. Code: `workflow/i1io/table/placement.py`.
Tests: `tests/i1io_table/test_4354_row_placement_check.py`, `test_4354_row_placement_job.py`.

* **What it is.** Every row read in one move (a strip row; the lamp pass of a dual row) is
  ALSO placed by the readings themselves (the study's method (d)): the timing gives the rough
  place; each reading is "stable" when it and its two neighbours lie within 0.6 dE00 of their
  median (1.2 below L* 30); the row's start and scale are fitted within the timing's own bound
  (+-(12 ms + 3 mm / speed), +-2 %) so that every patch centre lies deepest inside a stable
  stretch; each patch's run of stable readings is found around its fitted place.
* **A veto only.** The row's values stay the released cut's, unchanged to the last bit. The row
  is accepted only when the readings confirm it: every patch centre on stable readings, one
  place clearly best, that place inside the timing's bound (the consistency check), each
  patch's run within 2 mm of its place and with at least 3 clean readings, and **every patch's
  released window inside that patch's stable run**, its value within 0.5 dE00 of the run's own.
  Anything else, any doubt, any failure of the check itself: not confirmed.
* **A row it does not confirm** is a row that could not be read, with the reason
  `strip_placement_not_confirmed`: the released path unchanged (asked again / patch by patch /
  skip / stop, the countdown rules of 4.3.53), the sentence "the readings did not confirm where
  the patches are in this row, so ChromIQ did not use them". It can cause extra re-reads, never
  a different accepted value.
* **Logs.** The detailed table log and the app log ("table row placement") carry, per row, the
  verdict with its numbers (which patch, by how many mm, the fitted start in ms and mm, the
  scale, the time the check took); the session header and the app log's "table session" line
  say "row placement check: on".
* **The switch.** No option for the person. One constant in the table code
  (`placement.ROW_PLACEMENT_CHECK`, default on) turns it off, for a developer.
* **At every Row speed factor.** A fast row the readings do not confirm is not accepted, which
  closes the factor's measured risk (synthetic, factor 2.00, 10 mm patch: 8.62 dE00 accepted
  without the check; with it none above 0.5 dE00).
* **Unchanged.** Nothing sent to the table, no speed, no border, the released checks.
* **What it cannot see.** A sheet a whole pitch off (aims made on the neighbouring patch): every
  window then lies on the neighbour's clean middle; reading patch by patch would read the same
  wrong patches.
* **Fix round after the independent review (2026-11-21).** (1) The window rule relaxed: a
  window may reach up to 2 readings beyond its stable run when its value lies within 0.3 dE00
  of the run's (checked first on the recorded rows: every wrong cut still refused; and on 2,330
  synthetic rows with 799 wrong released cuts: none accepted); false refusals about halved
  (clean print 11.4 % -> 5.1 %, vendor-like 22.1 % -> 11.6 % over 40-168 mm/s). (2) A row
  whose readings show no patch edge at all (a constant stream, bare paper) is not confirmed
  ("no_patch_edges"); only a row whose CHART gives every patch the same device values is then
  used by timing alone, as in 4.3.53, and the logs say "cannot confirm". (3) After the SECOND
  row of a page the check refused, that row's question is asked once as
  M-I1IO-DRIVE-ROW-PLACEMENT-REST (proposed; since 2026-11-30 only while the auto patch fallback
  is off, see item 80b): "Rest patch by patch" takes the place of "Read it
  patch by patch" and reads this row and every row after it on the page patch by patch (GO
  first; the rows already read keep their values). There is no way to aim again in the middle
  of a measurement; the page names the one that exists (end it, start again, Continue). (4) The
  second pass of a dual row (UV, M1 / M2) is not checked by it, as before.
* **Together with "Row speed" (the 4.3.54 release integration, 2026-11-21).** The order in one
  strip row: the table's own speed answer first (a row the table ran at another speed than was
  sent fails before its readings are cut), the placement check second. A row read at a factor
  other than 1.00 that the check refuses is read again (when the person reads it again) at
  ChromIQ's own speed, factor 1.00, as after a refused speed answer, so a fast setting cannot be
  refused again and again at the same speed; a row read at 1.00 and refused is read again at the
  same speed, as above. The mark `CHROMIQ_ROW_SPEED` counts only the rows the measurement uses: a
  row read again at 1.00 counts at 1.00, so a sitting whose fast rows were all refused and read
  again at 1.00 has no mark, and one with any accepted row read at another factor has it. Tests:
  `tests/i1io_table/test_4354_speed_and_placement_together.py`.

### ⏳ Awaiting confirmation: the table without i1Profiler (2026-11-21, after 4.3.55)

**Confirmed by:** *nobody yet.*

The project owner, Basti, 2026-11-21, after the table owner reported that the arm stayed on the
last patch and asked whether he must open i1Profiler to finish: *"remember that driving the table
should work without involving i1profiler"*. Built and tested against the simulated table only
(`tests/i1io_table/test_4355_table_without_i1profiler.py`); never run on a real table. Sources
(numbers and command forms only): the table owner's ChromIQ 4.3.50 logs of 20 Nov 2026, his five
i1Profiler recordings of 19 and 21 Nov 2026 (R19, N1 to N4), the owner's start-up capture of
19 Nov 2026 (recording A), and the 12 Nov 2026 recording R1.

* **The trap it closes.** Every ending without the homing (Stop with "Leave it there", "Not now"
  and Close, the window closed, the app quit or killed, an error, a lost link) leaves the table in
  its aiming mode (f1 sent, no f0). Its first state answer a0 then carries bit 0x40 (511800 just
  switched on, 530000 or 540000 started), also after a power cycle (seen twice). Until 4.3.55
  every later START refused such a table and the pages sent the person to i1Profiler.
* **START by the table's state** (`session_table.A0_KNOWN`, `TableJob._open`, `repair_at_start`):

  | a0 / f4 at the opening | meaning | seen | what i1Profiler does | what ChromIQ does |
  |---|---|---|---|---|
  | 111800 | just switched on | S1, N4, many | i0, then s0 f4 x4 (00) s0 p0 i1 s0 | its start-up (M-I1IO-DRIVE-START-UP), unchanged |
  | 130000, f4 00 x4 | started, mode off | many | s0 p0 i1 s0 | the START rule (4.3.52), unchanged |
  | 511800 | just switched on, mode left on | recording A; owner 4.3.50 log | i0, s0 f4 x4 (01) s0 p0 i1 s0 | the same start-up (f4 01 expected), then f0 f4 f4 p0 (the mode ended at rest, R19's tail); the start-up page says so (M-I1IO-DRIVE-START-UP-AIMING) |
  | 530000, f4 01 x4 | started, mode left on | N1; volunteer 19 Nov | s0 p0 i1 s0; f0 at its close | after the hands-off question (M-I1IO-DRIVE-REPAIR-AT-START; since 4.3.67 also with the guidance off, unless the arm was read at rest right before: then the countdown): s0 p0 [way home] i1 s0 f0 f4 f4 p0, the arm read at rest; the measurement goes on |
  | 540000, f4 01 x4 | as 530000 (its low digit 4 not understood) | owner 4.3.50 log, ChromIQ only | not recorded | as 530000, logged as itself |
  | a0 with bit 0x40 but f4 00 (530000 / 540000 / 511800 then 00) | the two answers disagree | never | not recorded; the vendor never branches on f4 (N1 mode on, N2 mode off: the same lines) | **fix round:** f4 decides; the same repair (warm) or the start-up with the end tail (cold); f0 with the mode off is recorded (N2 quit 25.676) |
  | 130000 with f4 01 (or 111800 then f4 01 after i0) | the two answers disagree | never | not recorded | **fix round:** f4 decides: the mode is on, the same repair / tail |
  | the four f4 answers differ among themselves | not one answer | never | not recorded | nothing that moves is sent (M-I1IO-DRIVE-STILL-AIMING, rewritten: ChromIQ does not know this state; End measurement, the power switch, START; if the same again, send the log) |
  | any other a0 | not known | 120000 in the simulator only | not recorded | nothing that moves is sent; the page names the power switch and START, never i1Profiler |
  | no answer / a malformed answer | the link or the table | - | - | nothing more is sent (as before) |

  "Not now" at the question sends nothing; the page offers the same homing again and End
  measurement. Every other step is refused (`aiming_mode_left_on`) until the mode is ended. A
  repair that fails is the START rule's failure page (M-I1IO-DRIVE-HOME-TRY-FAILED with
  M-I1IO-DRIVE-ARM-WAY-OUT). Lines sent: only forms in the allow-list before (s0, p0, i1, f0, f4)
  plus the detour moves below; i0 now also on 511800 (recording A).
* **Every Save ends with the homing** (proven on a real table: the table owner's 4.3.54 sitting
  of 21 Nov 2026, a complete page into a run that already held a measurement; the arm stayed at
  (-1317, 3185), the mode on, and the next START refused a0 540000). The window's replace path
  called save() directly, and that result did not carry what follows the end of a page. Now ONE
  decision (`TableJob._after_end`) rides on every ending result (end(), its save / discard, and
  save() / discard() called directly), and the replace refusal no longer turns the sitting
  guided (book-keeping, not a fault): a complete page with the guidance off gets its countdown
  and the homing as after any Save. `tests/i1io_table/test_4355_every_save_ends_with_the_homing.py`.
* **Every ending leaves a table the next START can take.** What the endings send is unchanged:
  the end of a job (Save, Discard, nothing read, "Bring the arm home") sends i1Profiler's end of a
  job s0 p0 [way home] i1 s0 f0 f4 f4 p0 (arm home, mode ended: R19); "Leave it there", "Not now"
  and Close, the window's close, the app's quit and every fault send nothing, as before. f0 with
  the arm OUT is never sent: no recording shows it (i1Profiler sends its quit's s0 f0 f3 only with
  the arm at rest), and the recordings show that a table in its aiming mode is startable (N1,
  recording A); the next START ends the mode with the homing. The pages say so instead of naming
  i1Profiler (M-I1IO-DRIVE-LEFT-OUT, -FREE-LEFT, -HOME-NOT-NOW, -HOME-AT-END, -STOPPED,
  -STOPPED-END-FIRST, -SWITCH-OFF, -LINK-LOST, -LINK-LOST-SWITCH-OFF, -COLD, -COLD-WAY-OUT,
  -ARM-WAY-OUT, -ARM-WAY-OUT-ENDED, -AFTER-PROBLEM-OUT, -STILL-AIMING, -START-UP, -START-UP-ARM,
  the window's unknown-state, arm-out and front-stop texts). The window's close never ends a
  sitting silently: with the table open it asks the ending (as before), and the last page says
  what the next START does.
* **The vendor's way home** (`geometry.homing_detour`, `TableJob._way_home`). i1Profiler drives
  the arm onto the home line (X 1102) before its homing from two places: from the back strip
  (R1, (1058, 317): m0 (1058, 1202) at 200, m0 (1102, 1202) at 200, i1) and from the far side
  (N3, (2134, 1801): m0 (1102, 1498) at 200, i1); from (1281, 1423) (N2), the right-hand end, the
  front and the middle it homes straight. The physical reason, as we read it: the table carries
  out its homing along its own path, and behind the measuring area off the home line stands the
  holder of the white tile (the back strip's reason already); from the back strip and from the
  far side that path may pass beside it, so the vendor first brings the arm onto the home line
  inside the measuring area. The region, a SAFE SUPERSET because two recordings cannot draw the
  far side's edge: the back strip (Y below 473, off X 1090..1115) takes R1's two moves; every
  other place with X beyond 1281 takes N3's move; everywhere else the homing is straight. The
  detour is harmless where it is not needed: a motor move at a recorded speed from where the arm
  stands to a point on the home line the vendor drives to in every session. The back strip is no
  longer refused (its exception is replaced by R1's way out); only a back-strip place beyond the
  left end of the target area (X above 2507) has no way home and keeps the page
  M-I1IO-DRIVE-ARM-OUT-BACK (the power switch and START: the start-up brings the arm home, N4).
  The same way home is taken by every homing ChromIQ sends: the end of a job, the START rule's
  homing, the repair. Each detour move is the recorded m0 at speed 200 (`geometry.detour_line`,
  byte for byte R1 84.153 / 85.529 and N3 1.358), allowed by the allow-list only to its recorded
  targets (`lines.classify`) and only while the job sends the way home (`Table.detour_phase`,
  `lines.make_gate`), out of the back strip only straight ahead; each arrival is read. A free arm
  (or one whose state is not known) is read twice first (still).
* **Logs.** Every START: the a0 answer, what it means and what was offered (session log
  "the start: ...", app log "table start case" with `a0`). Every ending: "the ending: ..." in the
  session log and the app log's "table session end" line: `exit_path` (the window's: window
  closed, app quit, Close after Not now, Leave it there, ...), `sent_at_close` (always nothing),
  `homed_at_end`, `mode_left_on`, `arm_left`, `next_start` (what the next START will do). Every
  way home: one DATA line with its moves.
* **What only the real table can show.** That 540000 behaves as 530000; that the repair's homing
  of a FREE arm in its aiming mode finishes (R19 shows it twice; R1's status 3 came 2 ms after a
  button press); the detour's time from places other than N3's and R1's; that i0 on 511800
  brings an arm home from far out (N4 shows it on 111800).

#### Fix round after the independent safety review (2026-11-21)

**Confirmed by:** *nobody yet.*

* **B-1: the mode answers decide, a disagreement never refuses.** The four f4 answers after the
  opening (and after the start-up's i0) say whether the aiming mode is on, whatever a0 said; the
  table is repaired when either says so (`session_table.Table._f4_take`, `COLD_STEP_JOB`, which reads
  the four answers instead of expecting them). The vendor sends the same lines whether the mode is
  on (N1) or off (N2), f0 included (R19's job end; N2's quit, answer 00), so the repair is the same
  in every case. Every combination is tested on the simulator with its assumptions switched
  (`SimTable.a0_override`, `SimTable.power_cycle`): what a0 answers, what f4 answers on a 540000
  table, whether the bit survives a power cycle. Only four answers that differ among themselves
  still refuse, with a text that says ChromIQ does not know that state.
* **The walk through every state** ("can a user without i1Profiler always get from here to a normal
  START, by steps the text names, and do those steps really work per the recordings?"):

  | state | the steps the text names | evidence | answer |
  |---|---|---|---|
  | 111800 / 511800, f4 00 or 01 after i0 | START, Start the table | S1, N4, recording A; f0 in both modes (R19, N2) | yes |
  | 130000, f4 00, arm at rest | START | every session | yes |
  | 130000, f4 00, arm out, held | START, Bring the arm home | owner capture, N2, N3, R19 | yes |
  | 530000 / 540000 / 130000 with either f4 | START, Bring the arm home (repair) | N1, N2, R19; 540000 only by its physical analogue (R19) | yes, by the recordings' lines; 540000's f4 never read |
  | the arm in the back strip (any X) | START, Bring the arm home | R1 (leg 1 clamped to X 2507 beyond the left end) | yes |
  | a homing that fails (status, not at rest) | End, START (the next sitting tries again), else the power switch, START | R1 272.124 status 3 once; N4 | yes unless it fails every time (then: send the log) |
  | a move that may still wait, a lost link, no answer | the power switch first, START: the start-up | S1, rec A, N4 | yes |
  | four f4 answers that differ | the truthful page, then (the person's choice) "Try to bring the arm home": the repair after its own hands-off question; or End, the power switch, START | never recorded; every line of the repair is recorded with the mode on and off (N1, N2, R19) | **last round: offered**; what the table does is not known (the page says so) |
  | an a0 never seen that ends in 11800 (first byte ending in 1) | the start-up page with the unknown answer said first, always asked | the just-switched-on family (111800 S1, 511800 recording A) | **last round: offered** |
  | any other a0 never seen | End, the power switch, START; if the same again, send the log | never recorded | **open**: no recorded command goes into an unrecorded warm state |

* **M-1, M-2, m-2.** The "no way home" page is chosen only where `homing_detour(p) is None`; since
  the fix round no reading a table can give has none (a back-strip place beyond X 2507 goes straight
  ahead at X 2507 first). The page stays for safety and names the power switch FIRST (a START
  would refuse again while the table answers); what is known: the start-up brought an arm home that
  had been moved off its rest by hand (N4), not from such a place.
* **m-1.** With `job.START_UP_ASKS_ABOUT_THE_ARM` on, "No, the arm is out" now runs the recorded
  start-up (N4) instead of refusing; no page asks the person to answer against the truth.
* **m-3.** The repair page says what Not now does. **m-5.** The wire gate holds the table in every
  session: a detour move only while the way home is sent, at the USB write too.
* **Not proven until the real table answers** (tester_steps.txt, in the reviewer's order): what f4
  answers on a 540000 table; whether the a0 bit survives every power cycle; the homing of a free
  arm in the aiming mode at START; the detour's time from the alignment start.

#### The last round: the open lockouts become offers (2026-11-21)

**Confirmed by:** *nobody yet.* Decided by the coordinator under the owner's rule of 21 Nov 2026.

* **Four mode answers that differ among themselves** (never recorded). The page says ChromIQ does
  not know this state and what moved (nothing at the opening; after the start-up, that the
  start-up has run and nothing since); its first answer is End measurement (nothing
  more), its second "Try to bring the arm home". That asks its own hands-off question
  (M-I1IO-DRIVE-REPAIR-MIXED: what is known, what is not, what will move; asked with the guidance
  off too; Not now goes back to the first page and sends nothing), then sends the repair
  `s0 p0 [way home] i1 s0 f0 f4 f4 p0`, whose every line is recorded with the mode on and off. The
  sitting then ends (the page names End measurement and START): the next START reads the table
  afresh. A try that fails is the failure page (the power switch, START, the log). The same after
  the start-up (the four answers after i0). The raw answers are in the log.
* **An a0 never seen that ends in "11800"** (its first byte ends in 1, as in 111800 and 511800, the just-switched-on family; 131800 or 541800 look like a started table and are refused): treated as just switched
  on; the start-up page says the answer first and that what the table does is not known, and is
  always asked (also with the guidance off); Not now sends nothing. **Any other a0 never seen**
  stays a refusal: no recorded command is sent into an unrecorded warm state.
* **What remains open:** a repair homing that fails on every START (the page names the power
  switch, START and the log).
* The wire gate is unchanged: nothing outside the recorded forms is allowed.


### ⏳ Awaiting confirmation: 4.3.57, the table owner's 22 Nov runs (2026-11-23)

**Confirmed by:** *nobody yet.* Built for 4.3.57 (part B) from the table owner's 4.3.56 runs and
recordings of 22 Nov 2026; every changed command sequence is listed for the independent safety
review.

* **The held arm's own creep is not a refusal.** A held arm moves by itself, nothing sent: up to
  13 units (1.3 mm) measured on the owner's table (`session_table.HELD_ARM_CREEP_UNITS`). One
  limit is drawn from it, `HELD_ARM_MOVED_UNITS` = 30 units (3 mm: more than twice the largest
  creep, under half the 8 mm row pitch). It replaces the 5 unit "within 5 units" of the START
  rule above: within it the START homing (and the homing after a stop, and the ending's homing)
  starts from the new reading; beyond it, before a START homing, nothing moves and the hands-off
  question is asked again saying how far the arm moved (M-I1IO-DRIVE-ARM-MOVED-ASK-AGAIN), at most
  twice, then the doubt as before; the rest of the sitting is guided. A "Not now" to the
  question asked again is the person's choice, as a "no" to the first one: it is not a failed
  homing (fix round, review F2).
* **The ending's homing does not ask again** (fix round, review N2). Beyond the 30 units, the
  homing that ends a measurement refuses (nothing is sent, the doubt as before), while START's
  homing asks the hands-off question again. As built: at the ending the readings are already
  kept and a held arm found that far off was moved by a hand (4.3.50, M-I1IO-DRIVE-HOME-ARM-MOVED:
  the done page gives the way on); at START the measurement is still to come. Both are safe;
  neither is to be changed to match the other unasked.
* **A strip row's arrivals take the table's landing error.** Under i1Profiler 3.8.1 the owner's
  table landed 0 to 4 units from commanded row ends and starts and i1Profiler went on. Row end:
  within 30 units the row stands; beyond, one more reading 0.3 s later, then the doubt. Row start:
  within 13 units the row is read; up to 30 it fails cleanly (read again); beyond, a doubt.
* **A dual row's UV pass keeps 4.3.56's start limit** (fix round, review F3): within 5 units
  (0.5 mm) of its planned start. Its readings are placed by its plan and nothing corrects a shifted
  start afterwards (the row placement check judges the lamp pass only; the UV timing fit only
  refuses, and only when it can see the shift). Beyond it the UV pass is not started (nothing more
  is sent), the row keeps its lamp pass as M0 and may be read again; beyond 30 units after the
  zero-length move, a doubt.
* **The dual scan's white** names the tile the calibration is made on: with the dual scan the
  calibration place is decided before the calibration reader starts.
* **The instrument's button** is offered for a mark only once the helper answered that it listens
  (`press_armed`, within 4 s); otherwise the page asks for Aimed (M-I1IO-DRIVE-AIM-BUTTON-NOT-NOW).
* **Aiming crosses never move a patch** (Create Chart): margins nobody set are the crosses' own,
  the default alignment is centred both ways, the patch order is the seed's. A page keeps its
  crosses when a corner patch is near white, when it has one strip, or when its aimed corner
  patches lie closer than 86 mm (1.5 mm aim error / tan 1 degree: the alignment's angle check,
  which stays, must pass an ordinary aim at a patch centre; covers the page of two strips, whose
  8 mm the alignment could never accept). Margins lowered by hand in Manual lay the page out
  again; a page that then has no room for crosses it would need is warned about (10 to 86 mm) or
  refused (under 10 mm).
* **Every countdown** ends with the switch-off line.

### ⏳ Awaiting confirmation: the page blend check (4.3.69, item 76)

**Confirmed by:** *nobody yet.*

* **Why.** The 4.5 mm opening on an 8 mm row keeps 1.75 mm to each edge. A sheet that lies a few
  millimetres ACROSS the rows from where its marks were aimed (moved after the aims, every mark aimed
  off the same way, or mark 3 off by 3.5 mm: 0.73 degrees, under the 1 degree angle limit) is read
  partly on the neighbouring rows, 36 % of the opening at 3.5 mm. The placement check measures
  along the row, the identity check ranks: every row passed, the readings 15 dE76 off (median).
* **What.** After every row, strips, patch by patch and dual rows, the i1Profiler import's own
  neighbour-strip check (`measure_chart.blend_share`, unchanged, its limit 0.12) runs over the
  rows of the page judged on the present aims (`workflow/i1io/table/page_blend.py`). Above the
  limit, the row is refused with `page_not_where_aimed` (the row identity check's family), and every
  other row of the page read on these aims is emptied as a dropped row is (`dropped_later`); the
  failed-row page shows "aim again" first, and its reason is M-I1IO-DRIVE-PAGE-BESIDE. The way on
  is the identity check's: End this step, the arm home, the sheet laid, three aims, and the rows
  are read again. A trip binds (safety reviews 81 and 81b): once the check has refused a page's
  aims, every later row read on them is dropped without being judged until the homing gives the
  aims up, and the failed-row page offers End this step only (M-I1IO-DRIVE-ROW-FAILED-BESIDE, for
  strips and patch by patch alike). A page the person confirmed at the identity question is judged
  like any other, and the confirmed row is in the check's map, so a later trip removes it too
  (safety review 81c). At End this step after a failed row, the rows on these aims that no passing
  page check has judged yet are emptied (`not_vouched_for_by_the_page_check`) and read again after
  the new aims; rows a passing check judged stay. Nothing new is sent.
* **Not judged** (said in the logs): no expected colours, fewer than two complete neighbouring rows,
  rows whose neighbours differ by less than 12 dE76.
* **Measured** on the owner's real pages (25 and 26 Nov 2026, four pages; numbers only, kept
  privately), through the built code: right pages never above 0.030 after any row; 3.5 mm across
  refused after row 2 to 5, 3.0 mm after row 3 to 9 (on a page of six rows, one direction of
  3.0 mm was not reached), mark 3 aimed 3.5 mm off after row 2 to 3; 2.5 mm (a share of 0.11,
  4.6 dE76 median) is not found. Patch by patch, a sheet off ALONG the row is not covered (the
  opening sees mostly the spacer there): a study item.

### ⏳ Awaiting confirmation: End this step on a chart the page check cannot judge (4.3.95, option A)

**Confirmed by:** *nobody yet.* (Basti chose the direction on 2026-12-05, option A; the text of
the rule awaits his confirmation.)

* **Why.** A table owner's honeycomb (issue 129, 5 Dec 2026): rows 1 to 36 read, each judged "ok"
  by its row identity check, row 37 failed (arrived beside its target), End this step. The rule of
  safety review 81c, F2 (above: the rows no passing page check has judged are emptied) emptied all
  36 rows, 1764 readings, as `not_vouched_for_by_the_page_check`: the page blend check never judges
  hexagonal patches (item 80d), so on a honeycomb no row is ever vouched for. M-I1IO-DRIVE-ROW-FAILED
  tells the person the rows read before are kept.
* **What.** At End this step after a failed row, on a chart the page blend check can never judge
  (hexagonal patches), the rows of the page read on the present aims whose row identity check
  JUDGED them and said "ok" are kept, and are not read again. A row the identity check did not
  judge, or asked about (also one the person then confirmed), is emptied and read again after the
  new aims, as before. The failed row's own readings before the failure are handled as before.
  The detailed table log names the kept rows (`kept_the_page_check_cannot_judge_this_chart`).
* **Only after a failure unrelated to where the sheet lies** (table safety review of 5 Dec 2026,
  B1). Rows are kept only when the failed row was not dropped beside its place and its reason is
  on an allow list (`KEEP_ROWS_AFTER` in `workflow/i1io/table/job.py`): the ARM arrived beside
  its target twice (`arrived_beside_the_target_again`, the owner's case) or its reading place was
  not confirmed, or the INSTRUMENT or its reading program failed (no reading, an error, a
  timeout, a calibration asked for or failed, another instrument, the wavelength scale, the dual
  scan's tile, UV pass or M1 / M2 files). After any other reason the rows are emptied as before
  (F2): the row identity check's own veto (`row_not_in_its_place`, `row_not_of_this_piece`), the
  page check's (`page_not_where_aimed`), a placement refusal, an implausible reading (a reading
  beside the sheet gives one), and any reason not named on the list, also one added later. Such a
  failure says the sheet may have moved, and the rows read before it may lie as the failed row
  did. Measured on the simulated bed: a honeycomb that creeps 3.5 mm along after row 2 reads
  rows 3 to 5 as "ok" at about 21 to 25 dE76 median, and is refused at row 6 when it reaches
  5 mm; End then empties rows 1 to 5, as before this change.
* **Not the check "switched off".** That is a ship constant no person can change; a build with
  the check off keeps F2 on every chart, square ones included.
* **Unchanged.** On a chart the page check can judge (square patches with expected colours), F2
  is as it was: rows a passing check judged stay, rows it has not judged yet (too few rows, or
  neighbours too alike) are emptied, and a page the check judged and refused keeps nothing.
* **What it does not cover (a known gap, not new and not fixed here).** On a honeycomb, a sheet
  that lies about half a row pitch ACROSS the rows from its aims (3 to 4 mm on an 8 mm honeycomb),
  or up to about half a patch ALONG the row (3 to 4 mm), passes the row identity check as "ok"
  while its readings are 10 to 35 dE76 (median) off; measured on the simulated bed (the identity
  check ranks colours, it does not see a shift of less than about half a patch or row). A full
  row pitch across makes the identity check ask (those rows are never kept by this rule), and
  about half a patch along or more makes it refuse the row. Nothing else finds such a sheet on a
  honeycomb, because the page blend check does not judge hexagons (item 80d). So a honeycomb
  sitting WITHOUT a failed row keeps such rows anyway (**until 4.3.121:** a honeycomb has a page
  check of its own since then, see "the page place check of a honeycomb" at the end of this
  document); this rule makes a sitting whose failure is
  unrelated to the sheet behave the same way. It does not close the gap, which stays open until a
  page check is proved on honeycombs.
* **Arm.** Nothing new is sent: the failing sitting's wire, the homing included, is the same
  line for line with and without the change (simulated table). Fewer rows are read again
  afterwards.
* **Logs.** The app log's line for a failed row (`strip: ... result=failed failed_at=...`) also
  names the reason the job knows (`why=`, for example `arrived_beside_the_target_again`).

### ⏳ Awaiting confirmation: Aim at, the outer patch corners (2026-11-29, Beta, after 4.3.70)

**Confirmed by:** *nobody yet.*

* **Why.** The table owner (issue 129): a patch has no fine centre; its corner is a sharp point,
  aimed as a cross is (one hair along each edge). A study (Monte-Carlo, an assumed 1.5 mm two-sigma
  error on a centre, 0.7 mm on a corner) puts the top-right patch's error across the rows from
  2.6 mm to 1.2 mm (p95, A4). Not measured: the owner is asked to aim one page both ways and
  compare `checks.lengths_units` in the app log.
* **What.** The Measure tab's "Aim at (charts without crosses)": Patch centres (the default, as
  i1Profiler) or Outer patch corners, beside "Only these strips" (`ui/i1io_aim_at.py`), stored per
  target, kept by Save as Defaults (`i1io_table_aim_at`), greyed for a chart with crosses on every
  page, read at START and kept for the sitting (`TableJob.set_options(aim_at=...)`). On a page
  without crosses `scan.aims_of(..., "corners")` gives each corner patch's OUTER corner (its centre
  plus or minus half the side file's `patch_mm`, away from the block) as the sheet point its p1
  reading is fitted to. The side file, every patch and run-end target, the B2 rule and every check
  after the fit are unchanged. A page with crosses is aimed at its crosses either way.
* **The aiming page** (M-I1IO-DRIVE-AIM-CORNER) names the corner and its patch ("Aim at the top-left
  corner of patch A1"); the preview rings that point with the crosses' 5 mm frame.
* **The mix-up** (centres aimed while corners are expected, or the reverse) makes both sides a whole
  patch long or short, so the length check always refuses it; the refusal names it
  (M-I1IO-DRIVE-AIMS-WERE-CENTRES / -CORNERS) and never switches the way by itself.
* **Arm.** Nothing new is sent. On the simulated table the wire is 4.3.69's with the centres; with
  the corners every line is the same except the front creep's m0 X, which follows the frontmost aim:
  half a patch further out along the row (5 mm on 10 mm patches, 4 mm on 8 mm), never across, still
  clamped to the target area's sides. The aimed front grows by half a strip (4 mm), a place the
  person reached with the sight. A sheet at the very left edge is refused a few millimetres earlier,
  with the usual advice. For the independent safety review.
* **Logs.** The session log names the way per page and each aim's corner and sheet point;
  `alignment.json` carries `aim_at`; the app log has "table aim at" at START, `aim_at` in "table
  session", and `aimed` and `aimed_sheet_mm` in the align result.

### ⏳ Awaiting confirmation: a dual row's timing without the place along the row (4.3.69)

**Confirmed by:** *nobody yet.*

The lamp pass runs forward and the UV pass back. A row that lies further along the table than the
aims say is met later by the one and earlier by the other: the two best starts move apart,
mirrored, and both timing checks read that place as timing. On the owner's 26 Nov sheet rows 19 and
20 lay up to 1.3 mm along (lamp +2.0 / +1.75 readings, UV -1.25 / -2.25); the lamp verdict passed
only because its fit was unsure, the UV's by an R squared gain 0.0002 under its gate. Now the part
the two passes share with opposite signs (the smaller of the two, the lamp's sign; `dual_rows.
place_part`) is taken out of both before each is judged by its own unchanged limits, and recorded
(`place_readings`, `place_mm`). The place is the row placement check's, which confirms every patch
of the lamp pass. A pass that is off on its own, or both off the same way, is judged as before:
every planted fault of the earlier timing tests is still refused, and of both passes off together
(-4 to +4 readings each) only pairs off in OPPOSITE directions are accepted now. Nothing sent
changes.

### ⏳ Awaiting confirmation: the new chart layout, part 1: limits, sizes and the row identity check (2026-11-25)

**Confirmed by:** *nobody yet.* The order for the build is the design of 25 November 2026 (its
second challenge included); this section grows with the steps that follow.

* **No upper limit but the page.** Patches from 5.5 mm both ways (the 4.5 mm opening and the arm's
  0.5 mm landing error on each side), spacers from 0.5 mm (0 = none), gaps of any width the page
  holds. Under 7 mm, under 10 mm along the strip and under a 1 mm spacer Create Chart says what
  that means (M-I1IO-SMALL-PATCH with the neighbour's share of what the instrument sees at 1.2 mm
  off, M-I1IO-SHORT-PATCH, a line about the spacer). The largest label is the strip pitch less 1 mm
  (and what two digits along the patch pitch leave).
* **A layout of an earlier ChromIQ, or of another instrument** (a recipe without `i1io_limits` 2,
  which recipes made from now on carry; a bad value counts as none). Nothing changes size without
  a word: M-I1IO-OLD-SIZE-REPLACED names what comes out differently, and only that, with the sizes
  and the patches of a full sheet before and now; once, when it is taken over (Manual's panel, a
  retarget: the Create Chart log) or at Generate.

| the layout asks for | what is built |
|---|---|
| a patch outside 8.9 to 20 mm along or 7 to 20 mm across (one side is enough) | the i1iO's own patch, 10 x 8 mm, said |
| a spacer under 1 mm | the i1iO's own, 1 mm, said |
| a strip gap, inter-patch gap, spacer or label size that an earlier ChromIQ held smaller | as asked for (labels up to their largest), said |
| anything else | as before, nothing said |

* **Changed in this version, what ChromIQ allowed until 4.3.65:** patches 8.9 to 20 mm along and 7
  to 20 mm across, spacers from 1 mm up to 0.2 of the patch's length, a strip gap up to 3 mm, an
  inter-patch gap up to 2 mm, labels up to 6 mm. The numbers stay in `workflow/i1io/chart.py`
  (`OLD_*`) only to say what a layout of that time comes out as now.
* **Manual's label size** that the room of a moment held smaller comes back with the room, unless
  another size was set meanwhile.
* **Under 7.6 mm along the strip** no row can be read in one movement: said as that
  (M-I1IO-SPOT-PATCH), from there to 10 mm as M-I1IO-SHORT-PATCH.
* **Generate refuses what START would refuse:** at most 49 patches in a strip, 37 strips, 1813
  patches on a page, 667 pages (54 / 42 / 2268 once larger pieces are signed off; the chart side
  and the table package hold one constant each, pinned equal).
* **Corner patches are aimed at only where one strip off is seen:** the angle mark 3 turns the
  corner by when it is aimed one strip too far in, atan(strip pitch / distance between the aimed
  patches 2 and 3), must be 1.5 degrees or more (the alignment's 1 degree plus the half degree an
  honest alignment was recorded off). Below it the page keeps its crosses, said; without room for
  them it is refused.
* **A run spans at most the reach** (320 mm): the ends of a longer piece with its letters off are
  floored.
* **A row of patches too short for the instrument** is said to be that
  (`strip_row_patches_too_short`; until 4.3.65 "too long").
* **THE ROW IDENTITY CHECK** (`workflow/i1io/table/identity.py`). Every row that can be judged,
  read in one movement or patch by patch, must look like itself: its colours against the chart's
  own expected ones by rank correlation.

| condition | what happens |
|---|---|
| fewer than 12 patches, or expected lightness spread under 20, or under 8 different lightnesses, or more than half the row one colour, or the row resembles itself shifted, or a calibration chart, or no expected colours | not judged: as before; the app log and the session log say why, row by row, and count them at the end of the sitting |
| the row matches itself one or two patches off by 0.6 or more and by 0.25 better than in its place | refused, always; `strip_row_not_in_its_place` / `row_not_in_its_place`; the failed-row page follows; nothing of the row is kept |
| the row matches its place by less than 0.5, or its measured lightness spreads by less than 5 (blank paper, the bed; the expected one spreads by 20 or more) | the person is asked once per laying of a page (M-I1IO-DRIVE-OTHER-PIECE / -OTHER-SHEET), in both modes; the arm is held, nothing is sent |
| "It is the right sheet, and it was not moved" | the row is kept as read, no new reading; the page is not asked about again while the sheet lies there (a new laying is a new question), the refusal above stays; the next movement asks the hands-off GO first (with the guidance off: the countdown). A Stop pressed meanwhile is honoured after it, before anything moves |
| "End measurement" (the footer's button: one way to end, always in the same place; the question itself has one answer), a closed window, a crash | nothing of the row is kept; the existing ending follows; Continue reads it again |
| any other end of the question, Stop pressed at it, and any row the check dropped (also after an early end) unless the person goes on with Skip, or with "read it again" and Go | the page's aims are not used any more: no row is read and no step forward made on them; the homing runs on them as ever, then the sheet is laid and its three marks are aimed at again |
| a row patch by patch that ends early with 12 patches or more read | judged without a question: a bad judgement drops it |
| the lamp pass of a dual row whose second pass failed | judged too; kept only when it looks like itself |

  A dropped row leaves nothing in the records, the row files, the M1 / M2 files, the cut's copies
  of the values or the preview; its raw readings stay in the diagnostics under the reason. Every
  earlier attempt of that row in the same sitting goes with it (a row patch by patch that ended
  early with under 12 patches, a lamp pass, a row read before); an earlier sitting's row stays.
  Rows that could not be judged stay, and the ending after the question names them. It ships on because a run
  with this code on recorded rows of a real table (kept privately) kept 99 of 99 right rows, asked
  about 9 of 9 rows of a wrong sheet and refused 198 of 198 rows moved by one patch.

  **Not protected:** rows of under 12 patches, a shift of less than a patch, calibration charts,
  rows of few colours, ink sets without expected colours.

* **THE ARM NEVER DRIVES MORE THAN 20 mm PAST A CORNER PATCH AIMED AT** (safety review B2): a page
  whose runs would end further out (patches longer than 20 mm) keeps its crosses, with a line that
  says so, or is refused when the margins leave no room for them.
* **START looks at where the chart's file sends the arm** (`pieces.check_places`, S3; charts of one
  piece too): the page no larger than the table, every aim, patch and run end on the page (0.5 mm for
  rounding), the 20 mm above. Otherwise M-I1IO-PIECES-RECORD, and the table is not opened.
* A piece without crosses is laid "with its first strip at the top and patch 1 of it at the top left"
  (S5). The note of a sheet in pieces says that it has run on a simulated table only (S6); so did
  Compact's until 4.3.66 (its rows have been read on one real table since, without the dual scan).
* **A SHEET LARGER THAN THE TABLE IS CUT INTO PIECES** (`workflow/i1io/pieces.py`). The pieces are the
  chart's pages; the printed sheet is put together from them (`workflow/i1io/sheets.py`, in
  `exports/`). Which pieces is decided once, at Generate, and recorded in the side file (schema 2),
  the `.ti2` (CHROMIQ_I1IO_PIECES) and the recipe in `channels.json`. The side file and the `.ti2`
  are the one truth: a stored recipe that says nothing takes theirs, one that says something else, a
  damaged record and a division ChromIQ would not make are refused in words (Generate and Restore
  Used Chart draw nothing, START does not open the table, M-I1IO-PIECES-RECORD) and described as
  nothing.
* **A chart of a newer ChromIQ** (side file schema above 2) has its own window, M-I1IO-CHART-NEWER:
  once in Create Chart, and at START, where the table is not opened.
* **Accepted by the coordinator (2026-11-25), still to be confirmed by a person:** the sheets are put
  together when the chart is generated and again when Print Chart is looked at; when a
  file that is not ChromIQ's has the name, ours is `<stem>-sheet_01-1.tif` and that file stays; Create Chart
  shows the pieces, Print Chart the sheets; the table window and its page between two pieces have
  one End measurement, the footer's.
* **Each piece's number** (`1/2`) stands first in its name line and is the last to go. When there is
  no room for it, one line says so, with the first piece's number as the example; all pieces lose
  theirs. `{sheet}` is filled in only where a sheet holds two pieces or more: on a sheet of one piece
  (Legal) it stays empty even when the chart takes several sheets.
* **Print** prints a chart in pieces as its whole sheets or not at all, whatever other files stand
  beside its pages; its pages are its own record's to say. Only the chart that was opened is asked: a
  neighbour chart in the same folder is never shown or printed in its place. Images chosen by hand are
  left as they are. Sheets that are not there or do not fit the pieces are put together again when the
  tab is looked at and checked again before every print (M-I1IO-PIECES-REBUILD); without them nothing
  is printed. The note says how to print, cut (at most 1 mm off) and lay (M-I1IO-PRINT-PIECES). The
  previews of Create Chart and Measure show the pieces by name.
* **Measuring a chart in pieces:** a piece is a page of the chart, so the order, the aims, Continue,
  Refine, averaging and the row identity check are those of a chart of several pages. The window's
  first page and the question before the arm moves begin with cutting the sheet and laying only this
  piece, with no other paper on the bed and nothing over the white tile
  (M-I1IO-DRIVE-PREPARE-PIECES, -SHEET-LAID-PIECE); the next piece is asked for by its number
  (M-I1IO-DRIVE-NEXT-PIECE); the question whether the right piece lies there names pieces
  (M-I1IO-DRIVE-OTHER-OF-PIECES, one answer, "It is the right piece, and it was not moved"). An uncut sheet, another piece
  or another chart is seen by that question where a row can be judged; nothing of such a row is kept
  unless the person confirms it.
* **The i1iO's edge note** (M-EDGE-NOT-PRINTED's i1iO words) is about a paper the printer's
  description has, of the chart's own size; a paper the printer does not know has no known edge, and
  nothing is said of it. For a sheet of pieces it is worked out on the sheet
  (M-I1IO-EDGE-MARKS-OF-PIECES). The cut lines are no text of the chart.

Tests: `tests/i1io_table/bed_sim.py` (the simulated table reads what lies on it),
`test_row_identity.py`, `test_row_identity_job.py`, `test_row_identity_window.py`,
`test_i1io_layout_rows.py`, `tests/test_i1io_layout_limits.py`, `tests/test_i1io_layout_sizes.py`.

### ⏳ Awaiting confirmation: 4.3.67, what a real table's dual scan sittings showed (2026-11-25)

**Confirmed by:** *nobody yet.* Built from two real sittings with the dual scan (4.3.66); the
changes are tested against the simulated table and helper only. Nothing new is sent to the table
or the instrument: no line, form, speed or order; the homing, the aiming, the hands-off rules and
the calibration rules are untouched.

* **The table's answer to c4 (the line before every strip pass).** *(Since 4.3.124 no range stops a
  row any more: see "the answer to c4 no longer stops a row" at the end.)* What it means is NOT known, and
  nothing is worked out from it. All 115 answers recorded or logged so far on real tables lie in
  B7..BE (B7 1, B8 16, B9 40, BA 20, BB 14, BC 19, BD 3, BE 2). It wanders by single counts: the
  same place asked again within seconds gives the same value or one beside it; consecutive answers
  differ by at most 3, the two passes of one dual row included; the first row of a sitting is
  often the highest; no trend with time, row or place holds through all of them (a temperature or
  a voltage would fit, neither is shown). The range until 4.3.66 (B7..BC) refused BD and BE before
  anything moved, so no row could be read as a strip. Accepted from 4.3.67 to 4.3.123: **B0..C6**,
  the 8 values seen and about as much again on each side. Outside it the pass stops cleanly as
  before (nothing moved in it); an answer of another form or length stays a doubt. The two passes of
  a row are not compared, because recorded rows differ. Every value outside B7..BC is written to
  the session log and the app log in plain words, once per session and value.
* **Measured, for the kept dual tile (no rule drawn from it).** The instrument's wavelength offset
  on a real table: it does not move between the row processes of a sitting (each takes the one its
  calibration saved); every wavelength calibration moves it by +0.01 to +0.03 nm (1.152, 1.161,
  1.187 and 1.187, 1.205, 1.234 nm in the two sittings), +0.08 nm over 8 minutes in all. The kept
  strip tile was made at the offset the rows use, the kept patch-by-patch tile 0.02 to 0.03 nm
  before it. A refusal of a kept tile whose offset differs would therefore have to allow at least
  0.1 nm, or it would refuse the normal flow; none is added.
* **Patch by patch with the dual scan writes M1 and M2.** The folder the reading program is told
  to write them into (`<row folder>/conditions`) is now made by the job, as by hand; the helper
  never makes it, so until 4.3.66 its first write failed and no row read patch by patch on a real
  table could have M1 / M2 (the simulated helper made the folder itself and hid it; it no longer
  does). When the reading program says that it could not write them (its event "conditions",
  active false, why "write"), the row ends right after that reading, before the next move, instead
  of being read on for M0 only. The readings made keep their M0, by the rule of every row that
  ended early. When the folder cannot be made, nothing is read and nothing moves. The row is not
  read again by itself. Only "write" does this; every other ending of the record is as before.
* **The page of a strip row that moved nothing** (M-I1IO-DRIVE-ROW-FAILED-STRIP-NOT-MOVED,
  proposed) takes the place of M-I1IO-DRIVE-ROW-FAILED-STRIP, which says the arm is held where the
  strip move ended. Chosen by what happened: the attempt sent no move, or the arm is free (the job's
  "moved"), never by the reason's name; a row refused after its lamp pass, or after the move to its
  start, keeps the old page. Its first answer says to choose another one when the same reason comes
  again.
* **No "Read it again" where it cannot help.** A row ended because its M1 / M2 could not be written
  has its own page (M-I1IO-DRIVE-ROW-M1-M2-NOT-WRITTEN, proposed): it says what to check and offers
  "Skip it" and "End this step" only. M-I1IO-DRIVE-ROW-M0-ONLY (no reason known) keeps "Read it
  again" and no longer says "as often as you like".
* **The dual row's lamp pass has its own assumed start** (item 70). `scan.DUAL_LAMP_MOTION_START_S` =
  0.365 s, 7 ms before the single strip's 0.372 s, used for the lamp pass's windows, its placement
  check and its timing verdict; everything else of the table and the hand dual scan is untouched.
  Measured on every dual lamp pass on disk (31 of ChromIQ's on a real table, 6 of i1Profiler's): the
  best start lies 0 to 3.25 readings before 0.372, 1.9 on average, whatever the row. A cut is
  harmless (no patch above 0.5 dE00) from 2.5 readings early to 1.5 late of the assumed start, so the
  real passes lay at its early edge and good rows were refused; around 0.365 they lie from 1.75 early
  to 1.25 late. The limits are unchanged, because what is harmless around an assumed start is.
  Speed plays no part (single strips in both directions: 0.369 at 168 mm/s, 0.370 at 61). What
  differs from row to row is where the patches lie along it: opposite in the two directions,
  drifting along the page (aims, opening), and it cancels in the sum of a row's lamp and UV starts
  (-2.0 readings, spread 0.35). 35 of the 37 recorded passes are accepted now (28 before), none
  newly refused, the worst patch 0.40 dE00. Moved by whole readings: a pass 1 to 3 early is now
  often accepted (every patch within 0.35 dE00 of its true value, it cannot be told from a row
  that lies there), a pass 2 to 4 late is refused more often. This verdict never told one row from another,
  before or after: that is the identity check's alone (in the rows it can judge), also when both
  passes come from the same wrong row. A fading lamp is not seen by the identity check; the
  helper's pairing check sees one at half its light, not one 10 % down. Since 4.3.69 (item 77) a
  pairing refusal keeps nothing of the row, its lamp pass included: the
  pairing cannot tell which pass is the bad one, and on the owner's 52 recorded dual rows a lamp at
  half its light from the middle of the row was refused 50 times and kept as M0 50 times (up to
  15.9 dE00). No right row on record was refused by the pairing. A UV pass that fails before or
  while it runs (not the pairing) still leaves the lamp pass as M0. No row is read as a dual row that was not before (planned at
  both starts).
* **START of a chart whose rows are too short for the dual scan** (the chart layout "Compact", rows
  as strips chosen): a question before anything is opened, written or moved
  (M-I1IO-DRIVE-DUAL-SPOT-WHOLE): the table reads every patch by itself, and about how long that
  takes. The pace is measured on a real table: 2.12 to 2.19 s on the patch with both lights, 0.5 s
  for the move, 0.08 s for the arrival; `spot.DUAL_SPOT_PATCH_S` 2.6 to 3.1 s with the ways between the
  rows, so about 28 to 33 minutes for a full Compact page. (1.65 s a patch, about 18 minutes, was
  the pace of rows that had lost their M1 / M2: the lamp alone.) Judged from the side file
  (`spot.dual_rows_too_short`), the same rule as the row planner's.
* **Aims that look like a scaled print** (M-I1IO-DRIVE-AIMS-SCALED): both sides of the aimed triangle
  off the same way by 1.5 to 8 %, by shares that agree within 1 %, and the corner right within 1
  degree (`geometry.print_scale_hint`). The page then says at about which percent the sheet seems to be
  printed, and how to print it again. Words only: the aims are refused as before, and so is every
  move.
* **Every ending offers the homing** (item 74, P1). End measurement, the X, Esc or the quit pressed
  on a question that was open withdraws it and keeps the wish to end. When the question about the
  last step came in between and the ending was pressed again, that wish stayed standing and was
  taken up only after the ending, which then let go of the table without the homing's question: the
  arm stayed out, the aiming mode on. It is now fulfilled by the press that asks the ending; and a
  quit asked while the Save itself runs no longer skips the homing either. Nothing is sent by it.
* **On the page that asks the homing of the ending, End measurement, the X and Esc are its "Not now"**
  (item 74, P2): nothing is sent, the page that says what that means follows, and only its Close (or
  End measurement / the X there) lets go of the table. The app's quit stays on the page, as before.
* **The repair of an aiming mode found at START asks before a move it cannot know to be small** (item
  74, P3). With the guidance off one plain position query (p0) is sent before the question, nothing
  moves: at the resting place (`start_place`, REST_GUARD) the countdown stands in for the question as
  before; anywhere else, and when the start-up found the arm out, the person is asked. After a countdown
  the position that is read right before the homing anyway decides once more: no longer at rest
  (a free arm pushed out meanwhile), nothing moves, and the person is asked; the rest of the sitting is
  guided. In the guided
  mode nothing is added (the question is asked anyway). The rule of 4.3.56 stays: nothing is sent at
  the app's close, and the next START ends the mode.
* **The computer is kept awake while the table's USB is open** (item 74, P5; `core/keep_awake.py`, the
  hand measurement's own): from the answer that opens it until the panel is finished, whatever
  ended it. On macOS the assertion ends with ChromIQ's process in any case.


### ⏳ Awaiting confirmation: 4.3.73, the wavelength offset is kept consistent on the table (2026-11-29)

**Confirmed by:** *nobody yet.* Options A and C of the wavelength study
(`ChromIQ-work/2026-11-29_wavelength_study/STUDY.md`). Tested against the simulated table and helper
and, for the kept tile, the real driver code on a fake USB layer; not yet on a real table. Nothing new
is sent to the table or the instrument: no line, form, speed or order; the homing, the aiming, the
hands-off rules and the calibration rules are untouched.

* **The correction stays as it is.** The i1Pro 2 corrects its own wavelength scale at a calibration
  with its reference LED (X-Rite's design; ArgyllCMS's code, unchanged). i1Profiler does so by hand
  but took no LED reading in either recording of it on the table, and its table readings behave as if
  the LED is not used (how it works inside is not known). ChromIQ's table readings can differ from
  i1Profiler's table readings (about 0.3 ΔE00 on average, about half on greys, about 1 on strong reds,
  on the owner's instrument at about 1.1 nm); whether they agree with i1Profiler's handheld ones on
  the table is not yet checked. Said in the (i) of the calibration place (M-I1IO-WAVELENGTH-HELP).
* **A row on the factory scale is refused** (C1). Every row's reader reports the scale its filters
  use (4.3.59's "wavelength" event, right after it opened the i1Pro 2). Source "factory" (ArgyllCMS's
  calibration file could not be restored, or not for mode 0) refuses the row before anything moves
  (`row_wavelength_factory`, the row's page that moved nothing) and makes a calibration due: the
  existing calibration at home, a new white and LED fit. A reader that reports nothing is not refused
  (the log says "not reported"). Patch by patch, strips and dual rows alike.
* **The kept dual tile keeps its offset** (C2, item 49). The tile file (version 2) holds the offset,
  in nm, of the filters the tile's UV reading was made through; a row's reader takes it up only within
  **0.20 nm** of its own (helper 2026-11-29b; `other_wavelength`, or `wavelength_not_recorded` for a
  version 1 file of an earlier ChromIQ, refused once). The row is refused before anything moves
  (`dual_calibration_other_wavelength`) and a calibration is due, which keeps a tile at the scale the
  rows then use. This replaces "none is added" of the 4.3.67 section above.
* **Why 0.20 nm.** Measured on the owner's real sittings (numbers only): every row reader of a sitting
  takes exactly the offset its calibration saved (4 rows of 28 Nov at +1.125 nm; the 25 Nov sittings
  alike); the kept strip tile is made at that offset, the patch-by-patch tile 0.02 to 0.03 nm before
  it (the strip white's own LED fit comes after it); successive LED fits move it by 0.01 to 0.03 nm,
  two fits of another tester's instrument lay 0.07 nm apart, and a calibration file 5 hours old lay
  0.62 nm from a fresh fit. 0.20 nm is about seven times the normal gap; about 0.08 ΔE00 on average
  (0.42 ΔE00 per nm), below what two readings a day apart differ by. ArgyllCMS's own bound
  (`wl_err_max`, from the EEPROM) limits a single fit, not the gap between two.
* **No loop.** When a row is refused for its scale (either reason) right after the calibration made
  for it, no calibration is asked for again: `row_wavelength_again` says that calibrating once more
  will not help and to send the app log. The guard is cleared once a row passes every scale check.
* **The logs.** Every row's decision is one line in the session log ("wavelength scale") and one in
  the app log ("table wavelength": decision ok / not_reported / refused_calibrate_again /
  refused_again, source, offset, and for a tile its restore word and both offsets), beside the
  reader's own "i1pro2 wavelength" and "i1pro2 dual tile" lines.

Tests: `tests/i1io_table/test_wavelength_consistency.py`, `tests/i1io_table/test_dual_helper_wire.py`
(`native/chartread_helper/tests/i1io_table_dual_test.c`).


### ⏳ Awaiting confirmation: a refused strip row read patch by patch by itself (item 80b, 2026-11-29, Beta)

**Confirmed by:** *nobody yet.* The design: `ChromIQ-work/2026-11-29_row_fallback/DESIGN.md`, with
the coordinator's decisions on its open questions. Tested against the simulated table and helper
only; never run on a real table. Nothing new is sent to the table or the instrument: the automatic
try sends exactly what the person's "Read it patch by patch" answer sends after its GO, proved byte
for byte (table lines, spot reader command lines, charts, readings) for single and dual rows.

* **The option.** Preferences > Beta, under "X-Rite i1iO support (beta)": "If a row cannot be read
  as a strip, read it patch by patch automatically" (`i1io_table_auto_patch_fallback`), **off by
  default** (on by default since 2026-11-30: the section after this one), per computer (not per target, not in presets; Save as Defaults leaves it alone), read
  once at START, greyed only while the i1iO Beta is off. Its explanation is behind the (i) only. Off,
  every question, line, record and row status is 4.3.73's.
* **When it acts.** Only a row read as a STRIP (single or dual) whose scan move ran with both
  arrivals confirmed (for a dual row: both passes) and that was refused for its READINGS: the row
  placement check (`strip_placement_not_confirmed`), the cut (`strip_fewer_readings_than_planned`,
  `strip_patch_not_on_one_colour`, `strip_patch_too_few_readings`, `strip_patch_implausible`,
  `strip_patches_outside_the_readings`, `strip_patch_count_differs`, `strip_readings_unreadable`)
  or, for a dual row, the pairing refusal `uv_pass_wrong_strip`. The table and
  the instrument then stand as after a strip row that was read, from where a row planned patch by
  patch follows today without any question. In guided and unguided mode alike.
* **When it never acts** (the question as before): the row identity and page blend checks, the
  identity question, anything before or during the move (reader, wavelength, c4, not ready, the
  table's refusal, speed not as sent, arrival beside, the free arm), an instrument that delivered
  nothing, a dual pass that left no readings file, the pairing refusal `uv_pass_no_uv_light`
  (it can point at the UV LED), a doubt, Stop, a problem report, a sitting turned guided, any earlier fault, void aims, a
  hands-off GO due or the page's GO not given, a calibration without time for the row patch by patch, a dual row that kept its
  lamp pass as M0 (decision 3), and the page whose second placement refusal offers "the rest of
  the page patch by patch" (decision 4: that stays the question it was; revised 2026-11-30, the
  section after this one: with the fallback on that offer is not made). Once per row in a sitting.
* **How.** As the "Read it patch by patch" answer after its GO: the row planned patch by patch, one
  more row read again, the caps' grant for the row, attempt + 1; no question, no GO, no countdown,
  the sitting does not turn guided (the 4.3.53 rule for a reading read again by itself). A
  Stop, an End or a problem report given meanwhile is honoured before the try's FIRST move as
  well (safety review S-1; nothing is sent for that check). The strip
  attempt's own record stays; the row file is the patch row's. `read_patch_by_patch_because` is
  `strip_refused:<reason>`, so the row counts as a strip fallback (no "strips as default" offer).
* **What the person sees.** The state line, the notice area and the tab's log:
  M-I1IO-DRIVE-STRIP-AUTO-PATCH; when the try has read the row, M-I1IO-DRIVE-AUTO-PATCH-DONE
  takes its place, and a try that did not read it clears the notice. If the patch try fails: the patch row's failed-row page
  (again / skip / stop) with M-I1IO-DRIVE-ROW-FAILED-AFTER-AUTO first and as its title, at the
  first question only and only on the plain failed-row page (the M0-only, M1 / M2 not written and
  page-beside pages keep theirs); "again" reads it patch by patch again, never automatically.
* **The logs.** Session log: "the strip was refused (<reason>) after the move ended at its end; the
  row is read patch by patch by itself (auto patch fallback on)" and "auto patch fallback: row R of
  page P read patch by patch: read | failed (<reason>) | ended; S s". App log: the "table session"
  line's `auto_patch_fallback=on|off`, two "table row fallback" lines per try (result=started, then
  read / failed / ended with strip_why, patches, why, seconds), and the row's StripLog line with
  `patch_by_patch_because=strip_refused:<reason>`; the key is in every header's Beta list.
  `session_summary.json` gets `auto_patch_tries` when there was one.
* **Not built:** the slower strip retry before patch by patch (79c), an automatic try for a dual row
  that kept its M0, an automatic "rest of the page".

Tests: `tests/i1io_table/test_4374_auto_patch_fallback.py` (its first test is the wire proof).

### ⏳ Awaiting confirmation: the auto patch fallback on by default, and no "rest of the page" question while it is on (item 80b, 2026-11-30, Beta)

**Confirmed by:** *nobody yet.* Basti's decisions of 2026-11-30, after the table owner's first
real-table sitting with the sub-option on (4.3.76, square compact chart, 22 rows x 29 patches):
three rows were refused as strips by the row placement check, all three automatic tries read 29 of
29 patches, the wire matched the recorded patch sequence and the next row went back to strips. His
only interruption was the page's second placement refusal, which still asked "Read the rest of
the page patch by patch?" (decision 4 of 2026-11-29). Tested against the simulated table and helper
only. Nothing new is sent to the table or the instrument.

* **On by default.** `i1io_table_auto_patch_fallback` defaults to ON (`core/settings.py` DEFAULTS).
  The switch stays in Preferences > Beta under "X-Rite i1iO support (beta)", greyed only while the
  i1iO Beta is off. **Who gets the new default:** Preferences writes this key only when its box
  CHANGES (`_save_and_close` compares with the stored value; nothing else writes the key, and no
  path writes every default), so a store without the key never touched the box and now reads ON;
  a stored `false` was unticked by hand and stays off; a stored `true` stays on. No migration is
  needed and none is made. **Restore factory defaults** (Preferences) clears the whole store
  except the presets, so the key reads ON again, and it also switches the i1iO Beta itself off
  (`i1io_support_beta` defaults to off), so nothing is driven until the Beta is switched on again.
  The job's own default stays False (the window sets it at START from
  the setting), so a job built without the window is the off net.
* **Decision 4, revised: no "rest of the page" question while the fallback is on.** With the
  sub-option on, the row placement check's second refusal on a page no longer asks
  M-I1IO-DRIVE-ROW-PLACEMENT-REST when that row's automatic try is DUE: the offer is not made (the
  page is not recorded as offered, the rest of the page is not switched to patches) and the row is
  tried. When the try is not due for that row (after a Stop, a sitting turned guided, calibration
  due, void aims, a hands-off GO due, and every other guard), the row is asked with the rest offer,
  exactly as before (fix round of 2026-11-30, the safety review's nit). Every refused strip
  row that qualifies is tried patch by patch by itself, once per row, under every existing guard of
  the section above (never after Stop, End, a problem report, a sitting turned guided, the identity
  and page blend checks, refusals before or during the move, an empty delivery, calibration due, void
  aims, a hands-off GO due, a dual row that kept its M0, and the rest), and the next row is read as
  a strip again. A first refusal that does not qualify is asked on M-I1IO-DRIVE-ROW-FAILED-STRIP as
  before. A row whose automatic try also fails is asked as before, with
  M-I1IO-DRIVE-ROW-FAILED-AFTER-AUTO first ("tried both ways"). **With the fallback off, everything
  is as before, the rest question included.**
* **No cap per page (the coordinator's decision, 2026-11-30).** There is no limit on automatic
  tries per page: one per row, and a page may have as many as it has refused rows. A sheet that
  slid is still caught, because the colour checks and the row identity check turn a misplaced row
  into a question (they are never tried automatically, and the page blend check offers only End),
  so a cap would only add questions about rows whose placement was refused for their readings.
* **The wire.** Each automatic try is byte for byte the person's "Read it patch by patch" answer
  after its GO; for a page of placement refusals, the fallback on (no question) and the fallback off
  with the person answering "Read it patch by patch" every time give the same table lines and the
  same instrument record (`test_decision_4_the_wire_of_a_page_of_placement_refusals_is_the_manual_answers`).
* **The (i) text** of the sub-option (Preferences help, not a §M message; shown from this beta in
  all 13 languages), its third paragraph and its default line now read:

  > ChromIQ always asks you when the reason a row was refused points at the table, the instrument
  > or a hand: when the colours say the sheet may have moved out of place, when anything went wrong
  > before or during the move, and after you pressed Stop or reported a problem. With this option
  > on, ChromIQ does not ask whether to read the rest of a page patch by patch: each row whose
  > patches could not be placed is read patch by patch automatically, once, and the next row is
  > read as a strip again. Without this option, ChromIQ asks that question when a second row of the same page
  > cannot be used because its patches could not be placed.
  >
  > **Default:** on

  Its second paragraph now begins "On: ChromIQ then reads that row patch by patch automatically"
  (was "by itself"; fix round of 2026-11-30, with the translation challenger's corrections).
  (It replaces: "... reported a problem. When a second row of the same page cannot be used because
  its patches could not be placed, ChromIQ asks you too, and offers to read the rest of that page
  patch by patch." and "**Default:** off".)
* **The alignment line of a bracket chart** (session log, English only): "page P: aimed at the
  corner of each of its three corner brackets (hexagonal patches) (aim at: bracket corners; the
  Aim at choice does not apply)". It said "(aim at: centres)", the Aim at choice, which a bracket
  chart does not use. Charts aimed at crosses, corners or centres keep their line.
* **Not yet seen on a real table:** a dual row tried automatically, a refusal other than the
  placement check's, a failed automatic try, Stop / End / a problem report during a try, and a page
  with two placement refusals running through without the question.

Tests: `tests/i1io_table/test_4374_auto_patch_fallback.py` (`test_decision_4_*`,
`test_the_default_*`, `test_the_setting_*`,
`test_never_for_each_condition_on_the_pages_second_placement_refusal`,
`test_the_rest_offer_is_kept_when_the_automatic_try_is_not_due`),
`tests/i1io_table/test_hex_patches.py`.

### ⏳ Awaiting confirmation: "Guided, step by step measurement" and the first-sitting rule removed (2026-12-01, Beta)

**Confirmed by:** *nobody yet.* Basti's decision, 1 Dec 2026: *"the guided step by step
measurement should be off for the first measurement as well. that was the whole purpose of
turning it off. and i dont want this option anymore at all as we are working towards getting
this option out of beta i want to remove some safeguards."* It replaces two blocks that never
reached confirmation: "Guided, step by step measurement off by default, consent version 5"
(2026-11-30) and its first-sitting rule (2026-12-01, 4.3.79). Tested against the simulated table
and helper. Nothing new is sent to the table or the instrument.

* **Removed:** the Preferences > Beta row "Guided, step by step measurement" and its help
  (M-I1IO-GUIDED-HELP); the consent page's guidance tick; the first page's tick; the done page's
  offer ("From now on, run my table measurements without guidance ...") and the job's
  `may_offer_do_not_ask_again` behind it; the notice-area line "Guided, step by step measurement
  is off ..."; the setting's role: `i1io_table_ask_after_each_step` is no longer in the defaults
  and is neither read nor written, a stored value is simply ignored.
* **Removed: the first sitting on a table is no longer guided.** `table_known`,
  `TableJob._first_sitting_check`, `TableJob.sitting_completed` and the list
  `i1io_table_sittings_completed_on` (no longer written or read; a stored list is ignored) are
  gone, and so are the notice "ChromIQ has no record yet of a completed measurement on this
  table, so this measurement is guided step by step." and "Later measurements follow your
  setting in Preferences > Beta.". `i1io_table_rows_completed_on` and `i1io_table_last_key` stay
  (the Measure tab's rows note).
* **Every sitting started from the Measure tab is unguided**, on a table never driven before as
  on any other: the window always builds an unguided job, in the pop-up presentation (the panel
  only with the developer constant `QUIET_POPUPS` off). The table job's own default stays guided
  (a job built without the window: the tests and drivers).
* **Kept:** a sitting turns guided after trouble (a Stop, a problem report, the person's end, a
  homing only, a creep that stopped short, a fault: `job.TURNS_GUIDED`, `TableJob.guided_now`,
  `_trouble_why`), with its notice and its app log line; the consent page itself; the hands-off
  countdown with Stop; the power-switch notices; the switch-off alarm; every refusal; the
  questions that are always asked (the aims, the marker, the calibration place and tile, a failed
  row, the row identity); the homing questions after a Stop.
* **Consent stays at version 5** (`CONSENT_VERSION`; DECIDED BY US, NOT BY THE OWNER): removing a
  paragraph gives nothing new to consent to, and the table owner has just confirmed version 5.
  M-I1IO-DRIVE-CONSENT-GUIDANCE keeps what version 5 already said of a measurement with the
  guidance off, which is now every measurement:

  > ChromIQ does not ask before the arm moves, and it opens the i1Pro without asking. The arm
  > also goes into parts of the table it has not visited before, and towards the front in small
  > steps, without asking. {countdown}Please stay beside the table while it measures, and watch
  > it.

  The sentence about the arm's moves comes from the removed help (the safety review: it was
  said nowhere else any more); it is added without asking for consent again.

  (its title, never shown, is now "How the table measures").
* **The wire.** A sitting on a table never driven before, with the old key missing or stored
  `true`, sends exactly the lines of a sitting on a table on the old record with the key stored
  `false` (4.3.79's unguided sitting), and the helper is asked exactly the same
  (`test_the_wire_of_a_new_table_is_the_wire_of_a_known_table_with_the_key_off`: warm, a failed
  row read again, rows as strips). Across the trees as well: six window sittings (warm, cold, a
  failed row read again, rows as strips; warm and cold with the old key stored `true`) on this
  branch with no table known gave table lines, pages and helper records byte-identical to the same
  sittings on v4.3.79 on a known table with the key stored `false`. The safety review compared 7
  cases against v4.3.79 the same way, Stop cases included. The in-branch test computes its
  reference on the same tree; what guards the unguided wire itself against a change is T7
  (`test_4352_guidance_off.py::test_t7_the_unguided_wire_is_the_guided_wire`) and the tester line
  tests (`test_job_wire_identity.py`, `test_job_reading_wire.py`, `test_job_strip_wire.py`).

Tests: `tests/i1io_table/test_guided_option_removed.py`,
`tests/i1io_table/test_4352_fix_round_consent_migration.py`.

### ⏳ Awaiting confirmation: the detailed log's own-speed line (2026-11-30, Beta)

**Confirmed by:** *nobody yet.*

* **The detailed log's own-speed line** (English only, a fix found in the owner's slow65 sitting).
  "row N: <reason>; it is read again at ChromIQ's own speed S mm/s (factor 1.00), not at F mm/s"
  was written as soon as a strip row read at a "Row speed" other than 1.00 was refused, before
  the automatic patch try was decided, so a row the try then took was said to be read again at
  61 mm/s. It is now written only when the row really is read again at that speed: after the
  person's "Read it again" and its GO. A row the automatic try takes, a skipped row and a row the
  person reads patch by patch carry no such line. What is sent is unchanged (the re-plan itself is
  still made at the same moment).

Tests: `tests/i1io_table/test_4354_speed_and_placement_together.py`.

### ⏳ Awaiting confirmation: hexagonal patches, read patch by patch only (item 80d, 2026-11-29, Beta)

**Confirmed by:** *nobody yet.* Basti approved building it so the table owner can try it (29 Nov
2026); the study is `ChromIQ-work/2026-11-29_hex_i1io/FEASIBILITY.md` ("Rotated" section).
Tested against the simulated table only; never printed, never run on a real table.

* **The option.** Create Chart > Manual, the i1iO's "Patch shape:" (behind its (i)): Square (the
  default) or "Hexagonal (patch by patch only)", and for hexagons "Straight strips (turn the
  honeycomb 30°)", on by default (the CR30's words; the turned honeycomb makes every strip, the
  line the arm follows, a straight line of hexagons touching flat to flat). Shown only while the
  i1iO Beta is on and the i1iO is chosen. Recipe fields `i1io_hex` / `i1io_hex_turned` (written
  only when not the default; saved in presets, defaults and per target as every recipe field);
  never the generic `hflag` (`instruments.hex_capable("IO2")` is False), so a recipe carrying
  another instrument's tick stays square. Guided does not offer it.
* **While Hexagonal is chosen** (fix round, 2026-11-30): the controls a honeycomb does not read
  (the spacers, their width and colours, the edge spacers, both gaps) are greyed, each with its
  reason in its tooltip; their values stay as they were and come back with Square, and so do
  the aiming crosses as the person had them (or the square default). The preset summary names
  the hexagon as printed (6.35 x 5.5 mm on a 4.76 mm pitch at 5.5 mm, straight strips). On the
  Measure tab, the person's own "Patch-by-patch mode" tick of a square table chart comes back
  after a hexagonal (or a CR30) chart. Guided never builds a honeycomb.
* **Off, or Square:** the chart, its `.ti2`, its side file and its pages are those of before,
  byte for byte (tested with a stale `hflag` / `hex_flat_top` in the recipe).
* **The layout.** The CR30 / SpectroScan honeycomb at equal width across the flats: the hexagon
  is as wide across its flat sides as the larger of Manual's two patch sizes, from 5.5 mm, the
  square's own smallest width (Basti, 29 Nov: the same width rule; the (i) says neutrally that a
  hexagon has a little less room towards its corners). No spacers, no gaps, no edge spacers.
  A4 at 5.5 mm without crosses: 1833 patches turned, 1815 not turned (1632 square).
* **The marks.** `.ti2` `HEXAGON_PATCHES "True"`; the side file `patch_shape: "hexagon"`,
  `hex_turned`, `hex_across_flats_mm`, `read: "patch by patch only"`. Every `centre_mm` is the
  centre of the drawn hexagon: `chart.page_patches` applies the honeycomb's stagger exactly as
  `geometry.patch_rects_px` (by the strip's index across the pages when turned, by the patch's
  place in its strip when not); before this, a turned honeycomb's centres would have been a
  quarter patch off on every second strip.
* **Aiming (idea D).** Choosing hexagons unticks the aiming crosses (they can be ticked again). A
  page without crosses gets three hairline right-angle brackets (0.15 mm line, arms 4 mm along
  the strips and 2.2 mm across) 0.5 mm outside the box of its hexagons, at the corners aimed at
  (the table's top left, bottom left, bottom right); their corner points are the page's aim
  points (`target: "bracket"`, `CHROMIQ_I1IO_AIM "corner brackets"`), aimed as crosses are and
  fitted by the unchanged alignment (its 90-degree check holds: the brackets' corners form a right
  angle). A page whose brackets lie too close together to align on (the corner patches' rule, with
  a cross's 0.7 mm aim) keeps its crosses. The aiming page is M-I1IO-DRIVE-AIM-BRACKET; the Measure
  tab's preview rings the bracket's corner point with the crosses' 5 mm frame (the mark path, from
  the side file's point; a square frame as for crosses, while the patch being read, the split and
  the measured marks follow the hexagon in both turns); "what to aim at" is M-I1IO-AIM-BRACKETS; the Print tab says where to aim.
* **Patch by patch only, in three places.** Create Chart: the (i) says so and the chart is marked
  (above); Generate's log says M-I1IO-HEX-PATCH-BY-PATCH as a note, not as a warning. The Measure tab: "Patch-by-patch mode"
  ticked and greyed for a hexagonal table chart (side file or `.ti2`), with its reason in the
  tooltip, as for a CR30; the START log repeats M-I1IO-HEX-PATCH-BY-PATCH. The table job:
  `set_options` refuses strips (`hexagon_chart_patch_by_patch_only`) before anything opens, `open`
  refuses it again, and every strip and dual row plan (`spot.plan_row` kind strip,
  `plan_strip_row`, `plan_dual_row`, `scan.sheet_rows`) is refused; the id is not a fallback
  reason, so nothing is ever read as a row. A side file edited by hand that lost its shape while
  the `.ti2` keeps `HEXAGON_PATCHES` is still a honeycomb (`TableJob.hexagonal`). Item 80b's
  automatic patch try never applies (no strip is ever read).
* **The wire.** Nothing new is sent: a hexagonal sitting sends the line types of a square
  patch-by-patch sitting, in the same order, with other coordinates, every m0 inside the area the
  table reaches (tested against the same side file as a square chart and against a real square
  chart of 47 patches a strip).
* **The maxima, by shape** (safety review S-1): square charts keep exactly 49 / 37 / 1813 (54 /
  42 / 2268 for larger pieces), so every square chart 4.3.73 refused is refused as it was (a
  225 x 310 or 230 x 320 mm sheet of 5.5 mm squares with crosses: "50 / 52 patches in one
  strip"). A chart of hexagons has its own: 56 patches a strip, 42 strips, 2058 a page
  (`table_facts.LAYOUT_MAXIMA_HEX`, `caps.LAYOUT_MAXIMA_HEX`, worked out by the deriving test from
  a 5.5 mm honeycomb in both turns), chosen by Generate from the geometry and by START from the
  side file's `patch_shape` (a record that does not say so is held to the square ones). No
  larger-piece numbers for hexagons. Safe because they count lines, not places: every target
  still goes through the alignment's area check and START's `pieces.check_places` keeps every
  patch centre on its page, which lies inside the reach.
* **The brackets are checked as crosses are** (safety review N-4): one off the sheet or in the
  clip border's band refuses the chart before anything is written (two new lines of
  M-I1IO-SHEET-CHECK-PARTS).
* **The page blend check is not run on a honeycomb** (`page_blend.HEX_NOT_JUDGED`, said in the
  logs): its model mixes a row with its neighbours at the same place along the row, and a
  honeycomb's neighbour rows are half a patch along; not proved, so not used. (Since 4.3.121 a
  honeycomb has a check of its own in its place, `hex_place.py`, see the end of this document.)
  The row identity
  check runs as on every row.
* **The logs.** The app log's "table session" line has `patch_shape`; START adds "table patch
  shape" (shape, turn, width, brackets); the session log says "chart: hexagonal patches (...),
  read patch by patch only" and names the brackets aimed at.
* **Not built:** reading a honeycomb as rows (no row reader for it; the study says no below about
  8 mm); hexagons in Guided; an i1Profiler chart for it.

Tests: `tests/i1io_table/test_hex_patches.py`, `tests/test_i1io_layout_limits.py`.

## ⏳ Awaiting confirmation: a short last strip in an imported measurement (item 66, 4.3.67)

**Confirmed by:** *nobody yet.*

A chart laid out with Randomise off ends with white patches that fill its last strip up. Where half or more
of the neighbours along a strip are alike, only the others judge whether the strip was read in its place
(`turned_colour_check.judge`, for the i1iO's import, the turned i1Profiler chart and the i1iSis alike); with
0 to 2 patches of its own left, its equals must have been read alike and a patch of its own not as one of
them. Right pages with 4 or 8 real patches in the last strip, refused 5 of 5 before, are filed.

* With 0 to 2 real patches in the last strip, one white patch read 14 L* too dark refuses the page (0 to 2 of
  40 filed); with 3 real patches it is filed. The error is on the safe side: the page is measured again
  (third review, note 3).


## ⏳ Awaiting confirmation: corner brackets instead of aiming crosses (2026-12-01)

**Confirmed by:** *nobody yet.*

*Written 2026-12-01 from Basti's product direction (final shape) and the coordinator's binding
decisions after the challenge (D1 to D7). It replaces, where they differ, "On: Aiming crosses, an
option" and the aiming paragraphs of item 80d above: what this section says wins. Verified by
tests and on screen with the simulated table; not yet on a real table.*

### The option

* **"Aiming marks"** in Create Chart, Manual (the "Aiming marks and ruler helper markers" group,
  its own row: the label, a combo box and its (i)) and Guided (the instrument's option line): a
  combo box with **Corner brackets** (the default) and **No aiming marks**. It stores the bool
  of the old "Aiming crosses" box under the same names (`i1io_crosses` in the recipe, presets,
  per-target settings and the run's Guided row; `chart_i1io_crosses` in Save as Defaults): True
  is Corner brackets, False is No aiming marks. Nothing is migrated.
* **A chart of hexagonal patches is always aimed at its corner brackets.** While the patch
  shape is Hexagonal the box shows Corner brackets, greyed, and its tooltip and its (i) say why
  ("A chart of hexagonal patches is always aimed at its corner brackets. The corners and centres
  of hexagons are not reliable places to aim at."). The person's square choice is kept, stored
  and shown again when Square is chosen; on a honeycomb it changes nothing (the same patches,
  brackets and files).
* The (i) says, behind the icon only (no line under the control): what the brackets are and the
  order, what No aiming marks means (the corner patches, their centres or outer corners as "Aim
  at" on the Measure tab says), that switching moves no patch, the live counts, what happens to
  the name line without marks, and the default.

### The marks on the sheet

* **No crosses on any i1iO chart.** Three thin brackets (two hairlines of 0.15 mm at a right
  angle, 4.0 mm along the strips and 2.2 mm across) at the table's top left, bottom left and
  bottom right of the patches (on the portrait page: bottom left, bottom right, top right). No
  digits are printed (`CHROMIQ_I1IO_AIM_DIGITS "no"`, `digits_printed` false); the aiming page
  and the preview's ring say which bracket is next.
* **The corner is the aimed point.** It lies just outside the corner of a FULL page's grid
  (`chart.grid_box_mm`: every slot of a full page at that page's place, printed or not; a
  honeycomb's hexagons with that page's own stagger), so a part-filled last page has its
  brackets where a full page has them and no page falls back to anything.
* **Square charts (4.3.80; the shape changed for 4.3.81, see the next section): the arms point away from the patches,** because every strip's run-in and
  run-out passes the block's corners: 1.0 mm outside the grid across the strips, 0.5 mm along
  them. **Honeycombs keep the form of 4.3.74:** 0.5 mm both ways, the arms along the block (read
  patch by patch, no runs).
* Each hairline is centred on the corner's own pixel, as the crosses' lines were.
* Recorded: `.ti2` `CHROMIQ_I1IO_AIM "corner brackets"`; the side file's page `aim`
  "corner brackets", `aim_points` with `target` "bracket" and the corner as `page_mm` and
  `table_mm`, and `bracket_ink_mm` (the six hairline bars); `marks_mm` is empty.

### Space, patches and the name line (D1)

* **Nothing moves.** A chart with brackets keeps the 15 mm side bands the crosses had
  (`table_facts.DEFAULT_SIDE_MM`), also as Manual's floor; No aiming marks keeps its own lower
  floors for margins lowered by hand in Manual, and margins nobody set are the bands either way.
  Every patch, the page's capacity and the patch order are those of 4.3.79: proved for the 67
  cases of the i1iO baseline (`tests/data/i1io_baseline_4379_marks_masked.json`) with only the
  aim records masked, and every TIFF differs from 4.3.79's only on the crosses' old places and
  the new brackets' ink.
* The name line stays where it stood between crosses 2 and 3 (11 mm in from the right edge, its
  room 22 mm from the page's ends, frozen as `TEXT_LINE_INSET_MM` and `TEXT_LINE_END_MM`); a
  name long enough to reach a bracket is shortened 1 mm short of it. The clip border's content
  ends 21 mm from the bottom edge (frozen `CLIP_BOTTOM_MM`).

### Without aiming marks

* The corner patches, as before. A page whose corner patches cannot be aimed at safely (one
  strip, a pale corner, strips too narrow, runs too long past them, or corners closer than the
  alignment needs where the brackets have room inside the printer's edge) gets its brackets
  instead of crosses, said once (`_I1IO_PAGE_GETS_BRACKETS`). Such a page whose brackets would not
  fit inside the printer's 5 mm edge (margins lowered by hand) is refused in words
  (`_I1IO_PAGE_NO_ROOM_BRACKETS`); a page whose corner patches lie closer than the table's 10 mm
  gets its brackets wherever they fit on the sheet. Where margins lowered by hand leave no room
  for brackets, clearly visible patches are put into the corners as in 4.3.79.

### Checks (D5)

* Refused at Generate: a bracket off the sheet, in the clip border, or on a patch or a strip's
  run (by construction it never is; the guard); a page whose brackets lie less than 10 mm apart,
  which no alignment could use (`_I1IO_BRACKETS_TOO_CLOSE`).
* Said, never refused (options open): brackets closer than `points_far_enough` (a narrow sheet;
  `_I1IO_BRACKETS_CLOSE`); strip letters or a patch number touching a bracket; brackets in the
  edge the chosen printer does not print (the edge note, from `bracket_ink_mm`).

### Measuring

* The alignment, the fit, every target and every command are unchanged: the bracket corners are
  aimed as the crosses were (D2: the containment argument, |target change| at most one table
  unit against the cross chart of the same recipe aimed exactly, and every target kind inside the
  shipped envelope under aim errors of 1 mm; separate safety review).
* The aiming page is M-I1IO-DRIVE-AIM-BRACKET for every bracket page; it says to aim at the
  bracket's corner, not at the corner of the patch beside it (D6). The preview's ring (5 mm) is
  centred on the bracket's printed corner. "Aim at" on the Measure tab is greyed for a chart with
  brackets on every page, its tooltip: "This chart has corner brackets. Aim at applies only to
  charts without aiming marks."
* **A chart printed with crosses (4.3.79 or earlier) is refused** at START, before the table is
  opened and before anything is sent (M-I1IO-CHART-HAS-CROSSES, reason `chart_has_crosses`), and
  again in `scan.aims_of` (D4). The Print tab and the what-to-aim-at paragraph show the same
  words for such a chart. Hand measurement, the i1Profiler import and Measure Chart route do not
  use the printed marks; with brackets the i1Profiler steps name the corner patches only.

Tests: `tests/test_i1io_aiming_marks.py`, `tests/test_i1io_aiming_marks_ui.py`,
`tests/test_i1io_4357_the_aiming_option_never_moves_a_patch.py`,
`tests/test_i1io_square_brackets.py`, `tests/test_i1io_baseline_4365.py`,
`tests/i1io_table/test_hex_patches.py`, `tests/i1io_table/test_fix10_open_points.py`.

## ⏳ Awaiting confirmation: the square chart's bracket takes the honeycomb's shape (2026-12-01, for 4.3.81)

**Confirmed by:** *nobody yet.* Basti asked for it on 1 Dec 2026; built and measured, not yet
confirmed as the behaviour wanted.

* **One shape for every i1iO bracket.** A square chart's bracket has the honeycomb's shape: its
  corner is the aimed point, and both its lines point back towards the patches.
* **The corner** lies 2.4 mm across and 4.5 mm along outside the corner of the full page's grid
  (`chart.bracket_gaps_mm`; honeycombs keep 0.5 mm both ways). The arm across is 1.4 mm, the arm
  along 4.0 mm (`chart.bracket_arm_mm`; a honeycomb's 2.2 and 4.0).
* **The front never passes 4.3.79's cross chart's (D2), at the margin floor too.** On a sheet
  whose grid sits at the 15 mm margin (130x180 at 5.5 mm patches, 127x178), the corner lies 12.6
  mm from the paper's edge, 1.6 mm behind the cross (11 mm). With 1 mm aim errors on every mark
  the aimed front and every target stay at least 0.4 mm behind the cross chart's; with the corner
  0.5 mm further out they would not (proved by mutation). A corner 3.2 mm out (the first build of
  this change) was 0.4 mm IN FRONT at the floor, which is why it was pulled in.
* **Its ink lies inside 4.3.80's.** Across the strips from 1.0 mm to 2.475 mm outside the patch
  columns (4.3.80: 0.925 to 3.2), along them from 0.425 mm to 4.575 mm beyond the grid (4.3.80:
  0.425 to 4.5). No line comes nearer any strip's run-in, run-out or path than before: the
  review's run-clearance check over every Guided paper, layout, spacer mode and aiming choice
  gives 0.50 mm as the smallest clearance with the 4.5 mm opening and a further 1 mm aim error
  (4.3.80: 0.425 mm), and no line touches a run.
* **A chart without aiming marks at Manual's floor:** a page that falls back to brackets (one
  strip, a pale corner) is still refused when its bracket ink would lie within the printer's 5 mm
  edge (Letter at the floor: refused). With the shorter arm across the same A4 chart's ink now
  lies 5.025 mm from the edge, so it builds (4.3.80 refused it).
* **Aiming at the corner patches instead (D6).** All three marks aimed at the corner patches'
  outer corners: the three points lie 4.8 mm and 9 mm closer together than the chart says, and
  the alignment's own check refuses them; nothing moves. ONE mark so aimed, with the other two off
  by up to 1 mm, is NOT always refused: 285 of 84,375 such cases pass (five sheets, the other two
  marks off by up to 1 mm in steps of 0.5 mm, the mis-aimed one by up to 0.5 mm), with targets up
  to 5.1 mm off. Honest aims off by up to 1 mm already move targets by up to 4.1 mm. Those passing
  readings are the readings of an honest aim at a sheet lying slightly turned: the three points'
  shape differs by 0.85 to 1.6 mm from the chart's, where honest aims reach 1.62 mm, so no check
  on the three points can tell them apart without refusing honest aims. It is a reading risk (the
  readings are checked against the chart's colours), not an arm risk (the front holds, D2). The
  aiming page says to aim at the point where the bracket's two lines meet, not at the corner of
  the patch beside it.
* **Charts printed by 4.3.80** keep working: their side files record their own corners (1.0 mm
  and 0.5 mm out), and the table aims at those. Aimed there, every target is the one the same
  chart made now gives, within one table unit. A 4.3.80 chart without aiming marks keeps its
  corner-patch aims and its fallback page's own bracket corners.
* **Nothing else changes:** hexagon charts, charts without aiming marks (pages without a fallback
  bracket) and every other instrument's charts are byte for byte those of 4.3.80 (CREATED
  masked); a square chart's patches, strips and counts are unchanged, and only its side file's
  `aim_points` / `bracket_ink_mm` and the bracket pixels differ.
* The aiming page (M-I1IO-DRIVE-AIM-BRACKET) no longer says "about 1 mm outside the patches": it
  says to aim at the point where the bracket's two lines meet, true of every bracket. The
  what-to-aim-at paragraph (M-I1IO-AIM-BRACKETS) keeps 4.3.80's words, with no direction of the
  lines, because it is shown for 4.3.80 charts too; only the Corner brackets help, which is about
  charts made now, says the lines point back towards the patches.
* **The cut check** (`scripts/i1io_cut_check.py`) finds a bracket's corner where the middles of
  its two hairlines cross, and the chart draws each hairline on the corner's rounded pixel: at
  150 dpi half a pixel is 0.085 mm, so two corners rounding opposite ways can alone use up its
  0.1 mm tolerance on a distance. Its PDF test builds at 300 dpi (half a pixel 0.042 mm).

Tests: `tests/test_i1io_square_brackets.py`, `tests/i1io_table/test_square_brackets_table.py`
(D2 with the floor sheets, D6, the 4.3.80 side files `tests/data/i1io_4380_bracket_chart.i1io.json`
and `tests/data/i1io_4380_nomarks_chart.i1io.json`), `tests/i1io_table/test_fix10_open_points.py`,
`tests/test_i1io_baseline_4365.py`, `tests/test_i1io_cut_check.py`.

### Confirmed behaviour: a table is never refused for not being the recorded one (2026-12-01)

**Confirmed by:** Sebastian, 2026-12-01 (this one sentence only, his ruling of that day after a
second i1iO 2 owner was refused for firmware 1.08, issue 129: *"you cant refuse a table because it
is not the recorded one."*)

* ChromIQ does not refuse a real i1iO table because it is not the table the recordings were made
  on.

## ⏳ Awaiting confirmation: the i1iO chart on the standard layout, "Strip label position: Left" (the redesign, 2026-12-01)

**Confirmed by:** *nobody yet.*

*Written 2026-12-01 from the requirements of Basti and Knut, the coordinator's decisions
after the challenge, Knut's answers of 2026-12-01 (16:47, 17:48 and 20:32) and Basti's
rulings of the same day. What follows is what the app does, verified by tests and on
screen; the rulings quoted are its inputs and do not confirm it.*

**The rulings, quoted:**

> Basti and Knut: "i1iO chart geometry uses the STANDARD layout rules and controls ... in
> the chart's own landscape frame (the chart as it lies on the table and as the preview
> shows it) ... No parallel special path. ... the i1iO chart IS a landscape chart, like any
> landscape chart in ChromIQ; nothing is 'turned'. Only how the sheet is fed to the printer
> (portrait) is an output detail, handled like any landscape page."

> Basti: "in the end the default layout should look and be presented in the preview like
> it currently is".

> Knut, 16:47: the option is named "Strip label position:". Answer 1: rename "Clip" to
> "Sides" everywhere it is used and referenced; "Sides" sets the text distance to the side
> page edges (left and right).

> Knut, answer 2: "When strip label position is set to Left ... it is the 'Sides' that
> should no longer move the strip letters, being placed left of the patches. Same function
> as when strip label position is set to Top, but then, as usual, it is the T that does not
> move the strip labels. If strip label position is set to Left I then assume that 'sides'
> value must still be editable, as the right side of the page may need adjustment of any
> placed text."

> Knut, answer 3: "when strip label position is set to Left, then all the formulas for
> checking of text overlapping warnings etc must be transferred to work for the left page
> edge, with the left margin, and left edge of the patch area and the strip text on the left
> side ... This same transfer of text warning and overlapping functions that work for the
> left and right side of the page when strip label position is set to Top, must be
> transferred to work on the top and bottom side of the page when strip label position is
> set to Left (and in this case the T and B parameters are used in those formulas instead
> of the Sides, previously Clip). The text distance from the page edge to the top of the
> clip-border text shall be the T parameter, and the default should be as for most other
> presets, which I think is 4.0mm. ... When 'Prioritice patch size' is set and used for
> i1iO charts, I assume the actual position of the strip and row tables will follow the
> margin settings, and not the T, B and Sides, but warnings will be given if the margins
> are set so that the strip and row labels start overlapping with the T, B and Sides
> values. I also assume ... that it should be possible to also use the 'Prioritise chart
> area, then fit patches to it' for an i1iO chart. The 'Clip border width' will define the
> distance from the page edge to the patch area edge as usual, but now on the top side of
> the page. Help text for all related parameters must take into account all these
> functional changes."

> Knut, answer 4: "If you want to reduce changes and things to verify, then we can limit
> 'Strip label position' to Left only for i1iO ... Remember that the margin values are the
> limits that any patch area defined shall stay within."

> Knut, answer 5: "The distance from the row numbers to the patch area edge should be
> minimum 1mm. The distance from the row numbers to the clip-border text content should be
> minimum 1mm, in the same way. (1mm minimum on each side of the row numbers)."

> Knut, answer 6: "The B shall define the distance to the Sheet text edge from the page
> edge, as before. ... the line, when enabled, is regarded as part of the Strip label text,
> so if the margin is defined so that the patch area edge starts overlapping with the
> underline-part of the strip label text, then a warning is given, as usual."

> Knut, answer 7: "yes" (landscape TIFF and PDF files are fine).

> Knut, 20:32 (testing 4.3.83): "Setting checkbox Left=ON ... I would expect that the strip
> labels should become left aligned against the Sides parameter ... Setting checkbox
> Right=ON ... I would expect that the strip labels should become right aligned against the
> coloured underline. Label offset X still moves the strip label in the Y direction ... All
> margins still have a bottom minimum, which they should not have".

> Basti (via the coordinator): new honeycomb charts lose the lead-in and lead-out (A4 500
> to 540 patches), for new charts only; old honeycombs match 4.3.83.

### The option

* "Strip label position:" under "Strip indicators only", Top or Left. Built only while the
  i1iO Beta is on and shown only for the i1iO, where it reads Left with Top greyed and its
  reason in the tooltip (Knut's answer 4: Left for the i1iO only, for now). Stored as the
  recipe field `strip_label_side`, written only when it is not "top", so no recipe, preset
  or certificate of another instrument gains a key.
* With Left the strips run across the sheet. The strip letters stand on the LEFT, the
  patch numbers along the TOP, the clip border (when on) along the TOP and the line with
  the chart's name (the Sheet text) at the BOTTOM.

### The chart is a landscape chart

* Its TIFF and PDF are landscape, as the sheet lies on the table and as the preview shows
  it (answer 7); its `.ti2` carries `CHROMIQ_I1IO_FRAME "landscape"`. The side file
  (`.i1io.json`) and the strips file keep their format: page millimetres of the upright
  page, as 4.3.83 wrote them, so the table reads the same targets.
* It is drawn as 4.3.83 drew it and the finished picture is turned once at whole pixels,
  so with default values the chart is 4.3.83's, pixel for pixel (proved against the
  4.3.83 reference set and a frozen copy of the 4.3.83 build path).
* Every print route (PDF, the system dialog, PostScript, the CUPS TIFF) is handed the
  upright page, the sheet 4.3.83 printed; the printer-edge check reads that sheet.
* A chart made by 4.3.84 or earlier keeps its upright TIFF and is shown turned on screen
  as before; its `.ti2` is never changed in place.

### The controls, in the landscape sheet's words

* The margins, the chart offset (X right, Y down), the patch area alignment, the helper
  markers (Top/bottom the horizontal edges, Sides the vertical ones), the pointer,
  Measured from Preview and Instrument Limits mean what they mean on every chart.
* Text distances (answers 1 to 3 and 6): "T" is the top edge, where the patch numbers and
  the clip border's content start (default 4.0 mm for a new chart); "B" keeps the Sheet
  text, the line with the chart's name, that far from the bottom edge; "Sides" is the left
  and right edges: on a new chart it limits the strip letters and does not lay the chart
  out around them (letter alignment Left lines them up at it, Knut 20:32), and it keeps
  any text on the right that far in.
* "Label offset" X moves the strip letters to the right, Y down, as the preview shows the
  sheet (Knut, 20:32). The letters' alignment and the underline: replaced on 2026-12-03,
  see "Knut's check of 4.3.88" below (a column as wide as the widest label beside the
  underline; 20:32's "Left at Sides" is withdrawn).
* The clip border runs along the top; its width is the distance from the top edge to the
  patch area (answer 3) when it is the wider of the two: since 2026-12-03 the "Top" box is
  never raised for it (see "Knut's check of 4.3.88" below). Its content starts at T; the
  patch numbers keep at least 1 mm from it and from the patches (answer 5), and a message
  says when a Top margin leaves them less.
* Both layouts work on a new chart (answer 3): with "Prioritise patch size" the strip
  letters and patch numbers follow the margins and a warning is given where they cross T,
  B or Sides; "Prioritise chart area, then fit patches to it" is live. On a chart of the
  4.3.83 rules it stays greyed, with the reason that the chart keeps its layout.
* No hard minimum on any margin, the i1iO's row in Instrument Limits and the honeycomb
  without runs: see the step-7 section below.

### Old saves

* A recipe saved by 4.3.84 or earlier is converted once into the landscape sheet's words
  when it is read (margins and chart offset by the page turn, 4.3.83's "B" as Sides, its
  "Clip" as T, the label offsets and letter alignment turned, the helper markers' edges
  swapped; the Preferences label style laid over it is turned the same way). Two markers
  are kept: `i1io_field_frame` (how the values are read) and `i1io_rules` (0 = 4.3.83's
  rules, 1 = Knut's). Opening and saving never raises the rule version.
* A chart of the 4.3.83 rules keeps 4.3.83's placement: Sides and T place the letters and
  numbers as 4.3.83's B and Clip did, the clip content and the name line stay where they
  were, the honeycomb keeps its runs.

### Warnings (answer 3)

* Every text-position and overlap check of the standard layout reaches a Left chart (31
  checks, `workflow/warning_frame.INVENTORY`), routed by role: the strip letters at the
  left edge with the left margin and Sides; the side texts at the top and bottom with T
  and B; the Sheet text at the bottom with B; text on the right limited by Sides. A Top
  chart's warnings are unchanged for every instrument.
* The Left notices follow their Top twins' form: three whose Top twins are §M entries are
  §M-PROPOSED (M-CHART-STRIP-LABELS-PAST-SIDES-LEFT, -Y-HELD-EDGE-LEFT,
  -Y-NEAR-NEIGHBOUR-LEFT); the others are plain Create Chart notices like their twins. They
  quote T, B and Sides as each language's own panel labels.
* The i1iO's own build notices (M-I1IO-SHEET-CHECK-PARTS, M-I1IO-FURNITURE-PARTS) name the
  margins and controls in the landscape sheet's words since 2026-12-01 (step 8): the clip
  border with the top margin, the runs with the left or right margin, the patch numbers
  with the top margin and "T", the name line with the bottom margin, the strip letters
  with "Label offset" (X) and the left margin, the helper markers with "Sides (vertical)".

### Help (step 8)

* The (i) texts of "Strip label position", "Text distance from edge", "Clip border" (the
  i1iO's own), "Clip border width", "Margins", "Label offset", the Sheet text and "Patch
  shape (i1iO)" describe the landscape chart: the shared (i) texts carry a paragraph for
  the i1iO only while its Beta is on, so with the Beta off they are what they were. The
  letters' Left / Centered / Right carry the i1iO's own tooltip while it is chosen. The
  greyed controls' reasons name the edges as the preview shows them and claim no scan
  direction.
* The welcome glossary has "Strip label position" (Knut asked for the help cards to cover
  the change).

### Open points (for review, nothing built for them)

* Knut (20:32) expects Left-aligned letters "against the Sides parameter". On a new chart
  they line up at the band's outer edge, 4 mm from the left paper edge (the i1iO's letter
  edge), which is "Sides" only while Sides is at its default 4 mm; a larger Sides gives the
  "closer than Sides" warning instead of moving them. Whether Left should follow Sides is
  his call.
* The strip-indicator help ("The small label printed above each strip ...") quotes "Top"
  for the T box under "Text distance from edge"; the box is labelled "T". The English was
  left as it is (a wording change for review).

## ⏳ Awaiting confirmation: the i1iO's margins, its Instrument Limits row and a honeycomb without runs (2026-12-01, the redesign's step 7)

**Confirmed by:** *nobody yet.* Basti ruled on 2026-12-01 that the i1iO gets a row in
Preferences > Instrument Limits, its defaults the margins ChromIQ's i1iO layouts use, values
editable in both directions, warnings and not refusals below the defaults, "Use instrument
margins" no longer locked. Knut (2026-12-01, 20:32): "All margins still have a bottom minimum,
which they should not have." What follows is how that is built on the landscape i1iO chart; the
wording and the details await confirmation.

> **Partly replaced 2026-12-05** (Basti's rulings Q2 and Q5, section "Knut's test of 4.3.91"
> at the end): with "Use instrument margins" off the chart is judged only against its own
> margins, and the row's built-in values are Knut's. Where this section says otherwise, that
> section wins.

* **Which charts.** Only a chart laid out by Knut's rules (the recipe's rule version
  `i1io_rules` 1: every chart begun on the i1iO in Create Chart now). An old save (projects,
  presets, per-target settings and pieces up to 4.3.84, rule 0) keeps 4.3.83's floor and runs and
  builds as before; nothing a person does on it raises its rule. Guided charts are unchanged.
* **No hard minimum on any edge.** The margin boxes offer everything from 0. A margin below
  ChromIQ's own is laid out as typed (`chart.margins_free`), and the build log says so in one line
  (`_I1IO_MARGINS_BELOW_OWN`, the edges named as the preview shows them). Only the arm's reach
  stays a floor.
* **Still refused at Generate** (they protect the hardware or the measurement): a strip's blank
  run within 2 mm of the paper's edge or past it (`_I1IO_RUN_AT_EDGE`), a corner bracket within
  5 mm of the edge (square, and a honeycomb of the rule, `_I1IO_HEX_BRACKET_IN_PRINTER_EDGE`),
  anything off the sheet or in the clip border, the layout maxima, START's place check and the
  table's target area. Said, never refused: square patches within 5 mm of the edge
  (`_I1IO_PATCH_IN_PRINTER_EDGE`), letters or numbers pushed towards the edge, the name line
  left off when a lowered bottom margin brings the patches into its place (B1,
  `chart.line_in_band`, `_I1IO_LINE_LEFT_OFF_BAND`); on a chart begun now (rule 1, the line at
  “B”) left off, never printed on the patches, when a lowered bottom margin or a large “B”
  would put its ink on them (`chart.name_line_over_patches_mm`,
  `_I1IO_LINE_LEFT_OFF_ON_PATCHES`, 2026-12-02).
* **The row.** One row for every sheet and piece under the stable key `IO2|all`, listed only
  with the Beta on, its edges named as the landscape chart shows them, the same way round as
  Create Chart's margin boxes: Top 16 (the patch numbers, the clip border), Right 12 (the run
  after every strip), Bottom 15 (the corner brackets, the name line), Left 21 (the strip
  letters, the run before patch 1). Only edges that differ are stored; the paper box shows
  "Every sheet size"; a field below its built-in value is outlined in amber.
* **"Use instrument margins"** is the i1iO's own tick (`i1io_instr_margins`), off for a new
  chart: ticked, the margins are the row, copied, since 2026-12-03 (see "Knut's check of 4.3.88"
  below; until then the row plus what the chart's own options need).
* **A honeycomb of a chart begun now has no runs.** It is read patch by patch only, so it keeps
  1 mm of clear paper (`table_facts.HEX_CLEAR_MM`, recorded in its `.ti2` as
  `CHROMIQ_I1IO_HEX_RUN_MM`), and its margins follow: A4 500 to 540 patches, Letter 504 to 525.
  An old honeycomb keeps its runs.

## ⏳ Awaiting confirmation: Knut's check of 4.3.88 (2026-12-03, for 4.3.89)

**Confirmed by:** *nobody yet.*

*Written 2026-12-03 from Knut's 13 points on 4.3.88 (iMessage, 13:26), Basti's point 14
and the coordinator's rulings on the two open questions (Basti delegated the technical
calls). What follows is what the app does, verified by tests and on screen; the rulings
quoted are its inputs and do not confirm it. It replaces the parts of the two sections
above that say otherwise.*

> Knut, point 9: "When Use instrument margins are OFF, all the set margins cannot move
> below these values ... They should be free to change to any value. ... Use same
> functionality as other instruments. Be consistent. ... Values in the Instrument Limits
> tab in preferences shall be copied into the margin fields when Use instrument margins is
> ON." Point 6: "The line should keep the distance to the labels right edge, set in Line
> distance, regardless of defined thickness, Left, Centered and Right alignment, and also
> if offset is moving the text in X direction." Points 3 and 5: "If this shall be locked
> ... then the other option should be greyed. The tooltip and help would explain why".

* **Margins.** "Use instrument margins" ticked: the four boxes are the i1iO row of
  Preferences > Instrument Limits, copied (only the arm's reach can raise top and bottom of
  a sheet longer than it). Unticked: the boxes are free from 0 and a clip border, a label
  size or the text controls never move them. On the clip border's edge (the top) the wider
  of "Top" and the band (with its corner brackets' clearance) is what the top edge
  reserves, as on every chart; the smaller box is outlined in red, and a message says when
  the patch numbers have less than 1 mm to the band's content or the patches.
* **The strip letters.** They stand in a column as wide as the page's widest label, "Line
  distance" from their underline, next to the strips: Right lines them up against the line
  (the default), Left at the column's left edge, Centred in its middle. The line keeps its
  distance whatever the alignment, thickness or label offset. The strip-indicator gap moves
  the letters and the line away from the patches; the patches stay where the margins put
  them (as on the i1Pro). "Sides" is a limit with a message. The "min" of Left under
  "Measured from Preview" is the distance to the first patch at which the letters' ink
  starts exactly at Sides (Sides + the widest label + Line distance + the line + the gap
  + the run).
* **The clip border's content** runs from "Sides" at the left edge to "Sides" at the right
  edge (it stopped 21 mm and 10 mm in), and its preview under "Clip-border content" is the
  band shrunk to the panel again.
* **T, B and Sides** have one range, as on every chart: 0 is "not used, 4.0 mm", 0.5 mm the
  closest real distance (T stopped at 1.0 mm).
* **Greyed choices.** "Strip label position" (Left only) and the clip border's "Side" (Top
  only) keep their other entries in the list, greyed (they now look greyed in every
  theme), with a tooltip on the box and a line in the (i) saying the instrument decides.
* **Ruler helper markers on a honeycomb.** The patches of neighbouring strips are half a
  patch apart along the strips, so only "Sides (vertical)" can line up with them; "Top/
  bottom (horizontal)" is greyed with that reason on an i1iO chart of hexagons, as on every
  honeycomb (it was offered, ticked, and printed nothing). A square chart keeps both.
* **An old save** (rule 0, a chart set up with 4.3.85 or earlier) keeps its layout and
  builds as it was made. Create Chart shows "This i1iO chart keeps the layout of an earlier
  ChromIQ." with a button "Use the current layout" and an (i); only the button makes it a
  chart of today's rules, never loading it, and nothing on disk changes until Generate.
* Charts of today's rules saved by 4.3.86 to 4.3.88 lay their strip letters, the clip
  border's content and, with the tick on, their margins out by these rules when they are
  generated again.
* Display, every instrument: a disabled entry of a list looks disabled; the preview draws a
  hairline at the paper's edge when it adds a frame round a sheet whose ink reaches its
  edge (the frame made the paper look wider, so the pointer seemed to read -4.4 mm at the
  edge); the Profile run list gives every row the same space under it when any run has a
  description; the Layout frame's fields and checkboxes start at one x; "Line thickness"
  and "Line distance" show "mm"; "Centred" is spelled the app's British way.

## ⏳ Awaiting confirmation: every firmware of the i1iO 2 (2026-12-01)

**Confirmed by:** *nobody yet.*

How the ruling above is built (`workflow/i1io/table/session_table.py::table_firmware`):

* **a1, the model question.** Its five bytes are `00 5D` (the model), the firmware's major and
  minor byte (`01 07` = 1.07 on the recorded table, `01 08` = 1.08 on the second owner's), then
  `02` (the same on both tables). Every answer `005D` + two firmware bytes + `02` is accepted,
  whatever the firmware. Anything else stops the START after that one question, before anything
  that moves is sent (stop `not_an_i1io2_table`; the page names the answer and asks for the app
  log). Until 4.3.81 the answer had to be exactly `005D010702` (stop `not_the_recorded_table`).
* **Nothing sent changes.** Every firmware gets the same recorded lines, the same caps and the
  same checks of every later answer (proved byte for byte on the simulated table).
* **The firmware is logged at every START**, in plain words: the app log line `table firmware`
  (`firmware=`, `recorded=1.07`, a sentence), and in the session log after the model answers.
* **k2 is only logged (2026-12-01, Basti: "could we be less strict on this answer anyway and
  only write it into the log?").** Its meaning is not known; nothing ChromIQ sends or decides
  reads it, and the safety review of that day (a second i1iO 2 answered `0B40000000000C`, the
  recorded one `0B600000000013`) found no sign that it describes the table's travel. Any
  well-formed k2 (status 0, 14 hex digits, a good checksum) is accepted. It is written in plain
  words as soon as it is read, before anything else is checked: the session log line "the table
  describes itself with k2 = ...", saying whether a real i1iO 2 gave it before
  (`session_table.KNOWN_K2`, each with its source), and the app log `table firmware` line
  (`k2=`, `k2_known=`). The firmware is logged right after a1, before k2 is asked. A malformed
  k2 (wrong length, not hex, a status, a bad checksum, no answer) still stops the START before
  anything moves.
* **Not loosened, on purpose:** the USB descriptors (bcdDevice 0x0400 is the second owner's too),
  the memory block's first bytes, the a0 and f4 state answers, the reply lengths, the movement
  time windows and the strip's motion start. 1.08 is said to damp vibration at the scan start;
  the computed moves' windows already allow 35 % plus 0.35 s, and the strip's done answer 0.7 s
  more than recorded, so a short settle fits. A stop there stays a stop, and its log line names
  the time.

Tests: `tests/i1io_table/test_4382_any_firmware_of_the_i1io2.py`.

## ⏳ Awaiting confirmation: Knut's check of 4.3.90, rule version 2 (2026-12-04, for 4.3.91)

**Confirmed by:** *nobody yet.*

*Written 2026-12-04 from Knut's 11 points on 4.3.90 (iMessage, 12:36) and Basti's rulings
Q1 to Q6 of the same day (relayed by the coordinator). What follows is what the app does,
verified by tests and on screen; the rulings quoted are its inputs and do not confirm it. It
replaces the parts of the sections above that say otherwise, for charts of rule version 2.*

> Knut, point 3: "the current hard coded bottom text should be removed, and the normal
> manner of adding bottom text should be made to work. If the user want a logo at top or
> bottom, then the Clip border feature must be used, however, the Clip border content
> settings does not allow Side=Bottom, which it should." Point 9: "I expect thus that the
> minimum instrument margins for the i1iO should be Top=7.0mm Right=4.0mm Bottom=4.0mm and
> Left=7.5mm ... This is relevant only for patch-by-patch measurement mode, when the
> instrument does not need white space to start or end on." Basti, Q1: the bottom Sheet text
> of a new chart is pre-filled with what the fixed line printed; Q3: the clip border goes
> down to 10 mm like every other instrument; Q4: the 5 mm printer edge is a Preferences
> value, a value below it a warning, not a refusal.

### Rule version 2

A chart begun on the i1iO now carries `i1io_rules = 2` (`workflow.i1io.chart.RULES_NOW`;
`MARGIN_RULE_NOW` stays 1, the threshold of the margin rule). A save of rule 0 or 1 builds
exactly as it was built; its one way to rule 2 is "Use the current layout", which is now
offered for a rule-1 save too, writes nothing before Generate Chart, and keeps the save's
rule version in the run while it waits.

### What rule 2 changes

| | rule 1 (up to 4.3.90) | rule 2 |
|---|---|---|
| "Prioritise chart area" on a honeycomb | the largest hexagon holding the patches; Minimum patch width and the calculation method ignored | By patch width: the minimum is a floor that grows to fill, a count it cannot hold on one page takes more pages; By columns/rows: the largest hexagon with at least the strips and patches per strip asked for (`hex_area_size_mm`) |
| the bottom edge | a fixed line: the logo, the chart's name, page N/M, the Sheet text | the standard Sheet text only (`line_plan`), starting as `{logo} {project} {page}` (`I1IO_SHEET_TEXT_DEFAULT`), changed or cleared like any Sheet text; "Stamp layout summary along the bottom" live, printed on that line after the Sheet text; nothing to print is no line and no warning |
| the clip border's side | Top | Top or Bottom (Left and Right greyed with their reason); a Bottom band is the upright page's right band, its content turned to read the right way up, the brackets' clearance reserved on the bottom margin, the Sheet text "B" from the band's inner edge |
| the narrowest clip border | 20 mm | 10 mm, as on every other chart |
| "Logo move" X / Y | across / along the band (on the landscape sheet: down / left) | X to the right, Y down, as the sheet lies on the table |
| the patch numbers with a clip border | at the band's edge, 1 mm from its content | 1 mm from the patches (`raster.ROW_LABELS_HUG_PATCHES`); the content's room still raises the margin when it needs to |

### For every rule version

* **The honeycomb's own Instrument Limits row** ("i1iO 2 + i1Pro 2, hexagonal patches
  (Beta)", stable key `IO2hex|all`): built-in values Top 16, Right 6, Bottom 6, Left 12 mm
  (the honeycomb floor of `table_facts.margins_mm`: no runs, the printer's edge and 1 mm of
  clear paper for the brackets). "Use instrument margins" and the "min" column of a
  honeycomb chart of the margin rule read this row; the square chart's row is unchanged.
* **"Printer's unprinted edge"** (Preferences > Printing, i1iO Beta only, default 5.0 mm):
  a corner bracket or a patch closer to the paper's edge than this is a WARNING that names
  the margin box and how much more it needs (`_I1IO_BRACKET_NEAR_PRINTER_EDGE`), on a
  chart of rule 2. A chart of rule 0 or 1 is refused as 4.3.90 refused it, at the built-in
  5 mm, with the same three texts (it builds as it was built). The default leaves every
  chart as it was.
* **The strip letters are checked on the chart that is built** (`left_layout.furniture_of`
  is given the patch count): "the strip letters are printed over the patches" no longer
  fires with 2 mm of white between them, and letters moved past "Sides" are said.

### Knut's 4 mm (iMessage 2026-12-04 14:20)

> "I think the i1iO does not need the wide margins previously set, and the minimum of 4mm
> on all edges to either text or patch area is most probably sufficient and gives higher
> patch count."

Every margin, both Instrument Limits rows and the text distances may be 4 mm or less; a
honeycomb with 4 mm on every edge is built (its brackets then stand 3 to 5 mm from the
edges and are said against "Printer's unprinted edge"); a chart read in strips keeps the
blank paper its strips are read over (a run end nearer than 2 mm to the edge is refused,
as before). The built-in values stay as they were.

### For the safety review (what the table is sent or where it reads)

1. A honeycomb chart's margins may now be taken down to its own row (Right and Bottom 6 mm
   built in, lower by hand) and, on a chart of rule 2 only, a bracket inside the printer's
   edge no longer refuses the chart (rule 0 and 1 saves are still refused at 5 mm): the aim points 2 and 3 and the corner patches can lie closer to the paper's edge
   than any chart before. Nothing new is sent; the targets stay inside what the person
   aims at (`table/reach.py`), and an unknown front is approached with the careful creep.
2. Rule 2's larger honeycomb patches (point 2) and the Bottom clip band move patches; the
   table reads them by the chart's own side file, as every chart.

Nothing else in this section changes a command, a move or a reading.

## ⏳ Awaiting confirmation: Knut's test of 4.3.91 (2026-12-05, for 4.3.93)

**Confirmed by:** *nobody yet.*

*Written 2026-12-05 from Knut's report on 4.3.91 (iMessage and his six presets), the
analysis of it, and Basti's rulings Q2, Q3, Q5, Q6 and the SpectroScan ruling of the same
day (relayed by the coordinator). What follows is what the app does, verified by tests and
on screen; the rulings quoted are its inputs and do not confirm it. It replaces the parts of
the sections above that say otherwise.*

### Basti's rulings of 2026-12-05 (ruling index)

* **Q2, replacing his ruling of 2026-12-01** (the i1iO judged against its Instrument Limits
  row): with "Use instrument margins" OFF, an i1iO chart is judged like every other
  instrument, only against its own margins, with no instrument-limit warnings. Only the
  table's real hardware rules stay: a strip's blank run plus 2 mm from the edge (12 mm on a
  chart of rectangular patches), and the aiming marks.
* **Q3:** a new i1iO chart starts with an EMPTY Sheet text. Saved charts and presets keep
  theirs. (It replaces Q1 of 2026-12-04 for new charts; "Use the current layout" on an old
  save still carries the line the old chart printed.)
* **Q5:** the two built-in Instrument Limits rows take Knut's values. People who changed
  their rows keep their own edges.
* **Q6:** Knut's three HEXAGON presets become built-ins, shown only while the i1iO Beta is
  on; not his rectangular ones.
* **P7, "untyped boxes follow"** (answered after the review): on a change of patch shape
  with "Use instrument margins" off, a margin box nobody typed into follows the new shape's
  values (a new default A4 honeycomb holds 540 again, as in 4.3.92); a box a person typed
  into is never moved.
* **Q3, page number** (answered after the review): new i1iO charts still start with an
  empty Sheet text, but a chart of two pages or more prints a small page number so the
  sheets can be told apart; Knut's 3700p built-in too. A chart of one page prints nothing.
* **Q4 is not in scope:** the 12 mm rule (10 mm run plus 2 mm) stays, and nothing new is
  sent to the table.

### What the app does now

* **Speed (P1, K6a/K7/K11).** The Sheet text's depth and reach are measured once per text
  style (`chart._sheet_text_half_depth_mm`, `_sheet_text_reach_up_mm`, kept with the logo
  size, the cap height and the font they depend on), and the area-first derivation of an
  i1iO chart is kept like any other chart's (its labels were a dataclass the cache could
  not key, `area_fit._dataclass_value`). Measured on screen on Knut's presets: preset load
  11.7 s to 1.6 s (1470), 26.0 s to 2.9 s (1872), 26.0 s to 3.4 s (3700); one margin step
  2.15 s to 0.18 s; Hex to Rect 4.8 s to 0.5 s; every chart byte-identical (.ti2 without its
  date, TIFF pixels) before and after, with a fixed seed.
* **Two decimals (P2, K9)** for Spacer width, the patch sizes and Minimum patch width on
  the i1iO (0.75 mm round-trips); one decimal for every other instrument, as before.
* **"Landscape" in the suggested name (P3, K5)** of an i1iO chart, in Create Chart and in
  the patch set editor.
* **The margin warning names where its number comes from (P4, K2/K4):** "set for it in
  Preferences, Instrument Limits, row …" (the square or the hexagonal row), or for Left
  "the margin at which the strip letters start exactly at “Sides”". With Q2 this shows
  only with "Use instrument margins" on.
* **The "patches start 26.6 mm" line is information (P5, K10):** no warning sign, not
  counted in "N warnings", shown in plain ink under the verdict.
* **Left or Right below the run plus its edge (P6, K8)** is said on the margin box as it
  is typed (red outline and its reason, `_I1IO_RUN_EDGE_LIVE` in §M-PROPOSED), on a chart
  of rectangular patches. Generate still refuses such a chart, as before. Not in
  "Measured from Preview": that panel describes the chart generated and updates on
  Generate only (Knut's ruling of 2026-09-15, `issue_182_answers.md` §2x).
* **A change of shape (P7, K6b).** "Use instrument margins" off: a change between square
  and hexagonal patches moves only the margin boxes nobody typed into, as in 4.3.92 (a
  honeycomb begun now holds 540 patches on A4 and 525 on Letter); a box a person typed into
  is never moved (Knut's typed Right 6 stays 6 on Hex to Rect). The typed edges are kept
  in the save (`LayoutRecipe.i1io_margins_typed`, written only for an i1iO recipe and only
  when a box was typed into); a save without them follows only where a box still holds
  the previous shape's own value. On: the boxes fill from the new shape's row.
* **The page number (Q3).** An i1iO chart begun from 4.3.93 on (the recipe's
  `i1io_page_number`, written for a new chart, on "Use the current layout" and in the
  three built-ins) with an empty Sheet text and two pages or more prints "page N/M" where
  the Sheet text goes (`chart.sheet_text_on_page`, the Sheet text's own `{page}`), small
  (2 mm, regular Inter, `chart.AUTO_PAGE_STYLE`, placed and judged by its own letters),
  "B" from the bottom edge. It keeps 1.0 mm of paper from the patches
  (`AUTO_PAGE_CLEAR_MM`, the patch numbers' clearance from the clip border's text); where
  it does not at 2 mm it is set smaller, down to 1.2 mm, and below that it is left off
  with its notice like any Sheet text. Knut's 3700p built-in prints "page 1/2" and
  "page 2/2" and "Measured from Preview" says "Margins: OK". One page, a typed Sheet text,
  a chart of an older rule, and **a save of 4.3.91 or 4.3.92** (rule 2 without the key;
  the coordinator's ruling N3 of 2026-12-05: old saves build as they were built): as
  before, byte for byte.
* **The SpectroScan's own "Straight strips" tick (re-review N1).** The SpectroScan
  remembers its own tick: leaving it keeps it, entering it from any instrument shows it
  (off until a person ticks it there). The CR30's tick never reaches it, whatever
  instrument lies between; a loaded SpectroScan save brings its own.
* **Typed marks (re-review N2).** A margin box counts as typed only while it holds what a
  person typed on this chart: a change of instrument, any value the app writes into the
  box and a change of target that loads no recipe clear the mark.
* **The rows (Q5).** Square patches: Top 10 (without a clip border; Knut's rectangular
  presets), Right 12 (the run plus 2 mm, the hardware minimum; Knut asked for 11), Bottom
  7.5, Left 21. Hexagonal patches: Top 8 (25 with his 24 mm clip border, where the band's
  width decides the top), Right 6, Bottom 6, Left 8 (his 1872 preset). Until 4.3.92 the
  rows were the default chart's floors, 16 / 12 / 15 / 21 and 16 / 6 / 6 / 12, and an old
  save's "Use instrument margins" still measures from those (`instrument_margins_mm`).
  Only edges that differ from the built-in value are stored, so an edge a person never
  changed moves to the new value.
* **The built-ins (Q6).** A group "i1iO 2 + i1Pro 2" (token "i1iO") with Knut's A4
  1850p (clip border), 1872p (no clip border, maximised) and 3700p (2 pages, clip border),
  5.5 mm hexagons, area-first, spacer 1.0 mm, with an empty Sheet text, his test clip
  text cleared and the stray `area_first_hides_patch_controls` key left out
  (`assets/charts/knut/rgb/i1io/`). Hidden with the Beta off: the lists, the curated
  choices and the certificates are as in 4.3.92. They are in the shipped "shown"
  list; a choice stored while the Beta is off never hides them.

### For the safety review (what the table is sent or where it reads)

Nothing here changes a command, a move, a reading or a refusal. The new row values let
"Use instrument margins" put patches nearer the edges than before (Bottom 7.5, Top 10 on a
square chart; Left 8, Top 8 on a honeycomb), within what the person could already type; the
run-plus-edge and bracket checks at Generate and the reach of `table/reach.py` are unchanged.
* **Not on the i1iO, but the same day (P8):** "Straight strips" is offered for the
  SpectroScan's honeycombs too, read patch by patch only; recorded with Basti's rulings in
  `issue_182_answers.md` §3.

### ⏳ Awaiting confirmation: the column numbers on zigzag honeycombs (4.3.95, 2026-12-05)

**Confirmed by:** *nobody yet.* (Basti ruled on 2026-12-05 that it is fixed in 4.3.95 for new charts only.)

* On a zigzag honeycomb the printed patch numbers ("1 2 3 ... 53") stood only 1.0 to 1.65 mm
  apart, about twice the gap between the two digits of one number, so "10 11 12 13" ran
  together on the preview. Their automatic size was fitted to the hexagon's width across its
  corners, while they stand at the pitch along the row (0.866 of it).
* A chart begun from 4.3.95 on carries `i1io_number_fit` (as `i1io_page_number`, written for a
  new chart and on "Use the current layout"): its automatic numbers keep the #93 rule (a
  two-character label fills at most 80 % of its pitch) against the pitch they stand at. This
  holds for ANY shape whose numbers would otherwise stand too close (Basti, 2026-12-05): a zigzag
  honeycomb, and a rectangular chart whose patches are shorter along the row than across
  (8 mm across, 6 mm along: 4.96 mm numbers become 4.35 mm). On a zigzag honeycomb it prints them
  the size a Straight strip chart of the same patch prints (2.96 mm at 5.5 mm, 3.23 mm at
  6.0 mm). Measured on the TIFF: 1.52 to 2.16 mm between numbers against at most
  0.76 mm inside one. Never below 2.5 mm; no i1iO chart reaches that, so every column keeps its
  number. A typed size is printed as typed.
* Print only: patch places, the count, the `.ti2` and the side file do not change. A save
  without the marker (4.3.94 or before) builds byte for byte as it did. A chart whose numbers
  already have room prints them as before, marker or not: the default rectangular chart (8 x 10)
  and Straight strip honeycombs at their default sizes. Knut's three built-in i1iO presets carry
  the marker (Basti, 2026-12-05); they are Straight strip charts with a typed size, so they print
  as before.

## ⏳ Awaiting confirmation: an i1iO chart that i1Profiler 3.8.6 can measure too (Preferences > Beta, 2026-12-18)

**Confirmed by:** *nobody yet.* (Basti approved building it on 2026-12-18: "Build it".)

The Preferences > Beta switch "Also write an i1Profiler chart that matches the printed ChromIQ
sheet" covered hand-held charts only (the quarter turn, `workflow/i1profiler_turned.py`). With
i1iO support on it now covers the i1iO table too (`workflow/i1io/i1profiler_grid.py`, the rules;
`workflow/i1io/i1profiler_export.py`, the files). The rules are i1Profiler 3.8.6's own, read off
33 probe charts in `ChromIQ-work/2026-12-18_i1io_txf_study` (every grid predicted).

### What a NEW chart does with the switch on

* **Which charts.** An RGB i1iO chart on an A4 sheet with square patches, Corner brackets and
  "Prioritise patch size, then fit to page", its patches 6 to 20 mm along the row and 7 to 20 mm
  across it (i1Profiler's sliders for the i1iO 2). Every other chart keeps ChromIQ's own layout,
  byte for byte, and gets only the how-to note with the reason, and one line in the Create Chart
  log: A3 and larger (i1Profiler's block plus the table's run before and after every row is longer
  than the reach), other sizes (not compared with i1Profiler), honeycombs, no aiming marks,
  "Prioritise chart area", sizes outside the sliders, CMYK, calibration charts (their ramps start
  rows of their own), a chart so small that the grid would make it one row with its corner
  brackets too close for the table to aim at, and a page on which no side margins give exactly
  the grid's rows (for these two the build tries the grid and falls back to ChromIQ's layout;
  never a failed build). Whatever the reason, a chart the grid was asked for and not used for
  records it in its `.ti2` (`CHROMIQ_I1IO_I1PROFILER_GRID "refused <reason>"`) and its stored
  recipe (`i1io_i1profiler_grid_refused`), so a chart drawn again from its record (Restore Used
  Chart) records it again. With the switch on, the note never says "made with the option off" (a
  chart drawn again is said to keep the layout it was printed with).
* **The grid.** The chart keeps ChromIQ's margins, letters, numbers, Sheet text, clip border and
  run length, and lays its patches out as i1Profiler does: along a row the gap is 7.5 % of the
  patch on a 0.25 mm grid, at least 0.75 mm, drawn black when the darker of its two patches is
  light (sRGB L* above 68.6) and bare paper otherwise; the rows touch; no edge spacers. A
  "Spacers: None" choice is overruled for such a chart (i1Profiler's grid has its gap), and the
  layout panel says so under the spacer settings whenever the grid overrules them.
* **Whole rows on every page.** As few pages as hold the patches, the patches shared evenly over
  them, every page R rows of C patches; the room left is filled with paper white patches (the
  brightest patch of the set), spread evenly over the chart. R and C are what ChromIQ's own
  layout holds; the block is centred by the side margins.
* **Neighbouring rows differ.** After the shuffle, page by page, a row too much like the row
  above it (median difference below 12, the page check's threshold) is replaced by the next row
  that is not, or turned (its patches shifted along it) until it is not, or put between two rows
  it differs from; rows that already differ keep their place. Deterministic. Only a set whose
  colours are all alike keeps such a pair, and the how-to note says so.
* **Counted as built.** Create Chart's estimates (per page, Auto, a typed count), the Guided
  estimate and the patch set editor's count and preview ask for the grid exactly as the build
  does, so the number shown is the number laid out. Create Chart's log says when a chart is laid
  out on the grid because of the switch, or why it is not.
* **The corner marks are i1Profiler's:** an L of 0.25 mm lines at the block's top left, bottom
  left and bottom right (on the table), its outer edges 0.25 mm outside the block, each arm one
  patch plus 0.125 mm long. The aimed point is the middle of the L's corner, 0.125 mm off the
  block both ways. The run of the first and last rows passes the marks' arms, as it does on
  i1Profiler's own chart (the study read such sheets without a refusal).
* **The record.** The `.ti2` carries `CHROMIQ_I1IO_I1PROFILER_GRID "pages rows columns patches"`
  and the stored recipe `i1io_i1profiler_grid: true`. A chart drawn again (Restore Used Chart,
  any rebuild that keeps the chart's date) is drawn as it was made, whatever the switch says
  then; a new chart asks the switch. The patch set editor's Save is a new chart and asks the
  switch as its window's settings hold it (the same answer that decides whether its i1Profiler
  files are written).

### The files (exports/, the names of the hand-held export)

* `<stem>-i1profiler-turned-i1iO2.txf`: device "i1iO 2", the patch size as slider percents, one
  entry per patch named by its location (SampleName), and a page that makes i1Profiler's rule
  lay out exactly ChromIQ's grid: A4 when A4 already does, else a custom page half a patch
  larger than the grid each way. i1Profiler's list is column-major and deals its columns over
  the pages in turn, so entry j is the patch in row j mod R, column j div R of that dealing; the
  entry is worked out from where the side file puts every patch on the sheet.
* `<stem>-i1profiler-turned.json`: the order (`kind` "i1io", version 2: rows, all columns,
  pages, the chart's SHA-256). An i1Profiler measurement with device values is put back on the
  patches by it, as a hand-held turned measurement is. On several pages the grid it records must
  have the order's rows and pages, and its columns counted a page or in all; and every patch must
  carry a Location that is its cell of the dealt grid under ONE way of numbering the Locations:
  Page from 1 with Row and Column on that page (as the `.txf` writes them, and as X-Rite's own
  i1iO measurement shipped with i1Profiler numbers all 2,033 of its patches: an i1iO 3, 4 pages,
  29 x 18), or the Column counted on over the pages, or the Row counted on over the pages. The
  converter counts that for a measurement naming an i1iO on several pages only (`dealt_misplaced`
  and `dealt_scheme` in `CHROMIQ_I1P_GRID`); the file is then filed in its order, which is that
  numbering's order. A file without Locations, one that names no i1iO table (its places are not
  checked), or one with a patch outside its cell under every numbering is refused, each with its
  own reason, never filed on its shape alone.
* `<stem>-i1profiler-turned-how-to.txt`: step by step (print from ChromIQ, load the file, the
  grid to check, aim at ChromIQ's marks, save as .mxf, import); a note when neighbouring rows of
  a page are alike (median difference below 12, the page check's own threshold).

### Off

With the switch off nothing changes: 102 i1iO reference cases (every case of
`scripts/i1io_reference_set.py`, built as the app builds them) and four hand-held charts with
their turned export came out byte for byte as from master 9ecb4de1f (the `.ti2` clock and the
`.txf` creation stamp aside). With it on, the same 102 charts drawn again (they keep their date
and carry no record) and the hand-held exports are byte for byte the same too. Built as NEW
charts with it on, 24 A4 cases are laid out on the grid (each checked against i1Profiler's rule
from its `.txf`); the other 78 (other papers, larger sheets, honeycombs, no aiming marks, the two
calibration charts, CMYK) keep their layout byte for byte and differ from master only by the
reason in their `.ti2` and their stored recipe (second review, 2026-12-19; the switch-off and
redrawn comparisons stay 654 of 654).

### What was compared with i1Profiler 3.8.6

Five of the files, loaded in i1Profiler 3.8.6 (the app's "Load" on the Test chart page; the
chart saved as PDF, never printed): a chart from the app's own Create Chart (A4, 528 patches,
22 rows of 24, custom page), 12 x 10 mm patches (the A4 page itself), 8.9 x 8 mm patches, a
clip border chart, and a two-page chart (2 x 15 rows of 24). Every page: i1Profiler's rows and
columns, every patch's colour and every patch's place (relative to the first) the same as on
ChromIQ's sheet, 2,302 patches, 0 different (place within 0.0001 mm). The bars: 35 of 2,551
gaps differ, every one between two patches whose darker one lies within 1.1 L* of the line
(i1Profiler's own rule is not plain sRGB L*; no simpler rule tried fitted better).

### Not yet known

* One such sheet has been measured on a real i1iO 2 in ChromIQ and in i1Profiler (#129,
  2026-12-20; the chart from ChromIQ 4.3.116): A4, one page, 528 patches (22 rows of 24), both
  M0. All 528 patches were in their place; the two differ by 0.37 ΔE00 on average, 0.89 at the
  95th percentile and 1.37 at most. The real `.mxf` also went through ChromIQ's import steps
  (`assess`, `complete_from_turned_order`; run 2026-12-24, with the order taken from the chart's
  own `.txf`): 528 of 528 patches placed and filed. Not measured on a real table yet: several
  pages, M1 and M2. The import of several pages was run on simulated i1Profiler measurements
  only (two pages under each of the three numberings). The only real i1Profiler measurement of an i1iO chart on several pages seen
  is X-Rite's own sample (an i1iO 3, not an i1iO 2); it numbers its Locations within the page. A
  real i1iO 2 measurement numbered in a way none of the three fits would be refused (not
  misfiled) until it is known; one that names its instrument other than "i1iO" is refused too.
* The bar rule matched 15 334 of the study's 15 364 gaps and 2,516 of these 2,551; the others
  lie within about 1 L* of the line, where either answer leaves an edge.
* The Measure tab reads such a chart on the simulated i1iO 2 table, rows and patch by patch:
  every row placed and checked, every patch saved (the simulated table only).
* The study read i1Profiler's grid with ChromIQ's 10 mm run with a few row ends sent back to
  patch-by-patch reading (2 of 12 rows, against 1 of 13 on ChromIQ's own chart); with an 8 mm run
  none. The run is left at ChromIQ's own 10 mm.

## ⏳ Awaiting confirmation: the aiming points of the last sitting, used again (4.3.118, 2026-12-20)

**Confirmed by:** *nobody yet.* Requested by crismi2 (#129, 2026-12-20), approved to build by
Basti 2026-12-20 ("if it makes sense build it"; his conditions: reuse only if the sheet has not
moved, no extra pop-up, only while the aims are known, never for another sheet of a chart in
several pages, asked again after a restart). The check row is Basti's decision of 2026-12-20
("Extra check row"): one row with no flagged patch, read first as an ordinary strip, never kept.
Since 2026-12-22 there are TWO check rows, one near each end of the page (Basti, 2026-12-22, "fix
the turned sheet check too"): this section describes the two; nobody has confirmed them yet.

A Refine (or any later START) right after a measurement used to ask for the three aiming points
again, because every homing clears them (a cautious choice of the B1 review; no shift of the
frame after a homing was ever recorded: on crismi2's table the aims repeat within 0.2 to 0.7 mm
across homings, whites and a power cycle). `workflow/i1io/table/reuse_aims.py`.

* **What is kept.** When a sitting ends cleanly, the job keeps its last aims in memory (never on
  disk): the table (a hash of its identity, never logged), the run folder, the chart (the sha256
  of its `.ti2`), the page, the aiming way, the three p1 readings, the time it ended. Cleanly
  means: saved, homed at the end with the arm at rest, no fault, no problem reported, no Stop,
  no lost link, no unfinished movement, closed as "the session is over", and the aims never
  voided, given up or refused by a check (the row identity check, the page blend check, the row
  placement check, a dropped row, "the sheet may have moved"). A discard, a crash, a quit of
  ChromIQ or anything else keeps nothing. Every new START takes what is kept (so one START at
  most can use it) and, if it ends cleanly, keeps its own aims in turn.
* **When it is offered.** Only at the FIRST aiming page of a START, and only when the same table,
  run, chart, page and aiming way are on, the table's first status answer (a0) does not say it
  was just switched on (`...1800`), the START continues a complete measurement of the run, it
  has a strip white (a strips sitting always; a patch by patch sitting makes one for the check
  row, below; a dual sitting read patch by patch has none), and the
  page has its two **check rows** (below). A chart of hexagonal patches has no strip white and no check
  row; it has its own check (the next section). Otherwise not offered, with the reason in
  the detailed table log and the app log. Never for another page; never at a second alignment in
  a sitting (the re-aim after a white falls due is unchanged).
* **How it is offered.** No new window: the first aiming page shows a second button, "Sheet not
  moved" ("Piece not moved" on a chart in pieces), beside Aimed, and one
  paragraph (M-I1IO-DRIVE-AIM-REUSE, §M-PROPOSED). Aimed stays first and stays the default; the
  instrument's button always answers Aimed.
* **What it changes on the wire.** Choosing it skips exactly the three p1 exchanges of the aims and
  adds TWO ordinary strip rows, the check rows, before the first Refine patch: the very lines a
  START aimed by hand sends to read those rows as strips (the first position read, the strip
  moves, the reads), with no new line, form or speed. Everything else is sent as after a third aim
  (the fit, `alignment.json`, the page fit, the front zone, the hands-off GO or countdown before
  the first move); the first Refine row then reads its position once, not twice, because after a
  strip the motors hold the arm (after aiming it is free and the row first confirms it was not
  pushed). Not choosing it sends and writes byte for byte what a START without a kept record
  sends and writes (simulated on master and on the branch: 13 sittings, single page, two pages,
  a failed row, strips with the offer shown).
* **Trusted patches.** A refinement re-reads patches because a check flagged them, so their
  earlier readings are the ones in doubt and are not judged: a refinement that corrects a misread
  by any amount keeps it. Trusted are the earlier readings of patches the refinement does not
  re-read for a flag, or that a re-read confirmed in the measurement's own record (#182 K4; since
  4.3.124 only by a re-read on new aims, see "Read again on the same aims" at the end,
  `<stem>.confirmed.json`, "confirmed" entries, valid for that very `.ti3`), never a reading from
  a slipped strip. A patch without an earlier reading is read and not judged. (Before the check
  row, 25 trusted patches read on the page were needed; a Refine_Strips file re-reads only its
  flagged patches, so the aims were almost never offered. The check row replaces that rule.)
* **No other references without a new movement (checked 2026-12-20, round 3).** Two sources
  were looked for and neither holds, so none was built:
  * *Rows scanned whole.* With Strip reading on, a refinement of part of a row does not scan the
    row: the strip plan refuses it (`strip_only_some_patches`) and the flagged patches are read
    one by one, so the other patches of the row are never read (simulated sitting: a row of 29
    with 2 flagged, both read patch by patch, no offer, reason `too_few_trusted_patches`).
  * *In-limit patches of the named strips.* Every Refine_Strips file written since 2026-10-15
    (#211, before the table Beta) lists the patches above the limit as `#P` lines, and every
    named strip has at least one; the table then reads only those. The in-limit patches of a
    named strip are trustworthy but are not read, so there is nothing to compare them with. A
    list without `#P` lines (older, or hand-written) has its whole strips read, but neither it
    nor the Quality Check report names the `.ti3` it was made from, so its in-limit patches
    cannot be found reliably; today's rule stays.
  So the comparison needs a reading made for it: the check row (Basti, 2026-12-20).
* **The check rows.** When the person chooses "Sheet not moved", ChromIQ first reads TWO
  rows of the page as ordinary strips, about 20 seconds (a strip row of 29 patches took 8.4 to
  9.9 s on crismi2's table, 3 Dec): one in the first third of the page's rows, then one in the
  last third. BOTH must pass. The second is not read when the first does not match, each row's
  allowance of lines and movements is given when it is read, and everything below holds for each
  of them: a first row that passed counts for nothing when the second does not. ChromIQ compares
  every patch of the row with its own reading in the run's measurement. The row has no patch the START re-reads and none from a slipped strip, an
  earlier reading for every patch, and is chosen so that a moved sheet shows (below). It is read
  with the strip planner's own checks, the first-visit rule, the cut, the row placement check and
  the row identity check; any refusal of it counts as not passed. Its readings are NEVER kept:
  its files are diagnostics in the block's `aims_check/` folder (never assembled), there is no
  row record, row status or patch event, and the saved measurement, `confirmed.json` and reports
  are byte for byte those of the same Refine aimed by hand (simulated). Passed: the Refine goes
  on with the reused aims. Not passed (one patch more than **2.0** dE00, or any refusal): the aims
  are given up, the failed-row page gives the reason in its own words
  (M-I1IO-DRIVE-REUSE-CHECK-ROW-FAILED, its own page since the release walkthrough of 2026-12-21; M-I1IO-DRIVE-REUSE-CHECK-ROW-UNREAD when the row could not be read) and offers End this step only, and the marks are aimed at
  again, as after the page blend check. The detailed log and the app log name the row, its
  numbers (patches compared, median, worst and which patch, the limit) and the verdict.
  Only a PASSED check row counts as checked (independent review of daf5bf2d9, B1): a check row
  that ends any other way (the first-visit question answered No, Stop before the strip, a
  Stop during either check row, whose strip is read to its end and nothing after it, a
  refused reader or instrument check, a doubt about a move, any error) gives the aims up as a
  failed one does: nothing is read on them, the page is aimed at again, and they are never
  left for a later START. The failed-row page of the check row opens with its own way on
  (M-I1IO-DRIVE-REUSE-CHECK-AIM-AGAIN: End this step and Next step, aim again, the Refine's
  patches are then read on the new aims; the check row is not read again). With the table's
  stored white tile values in use (Preferences > Beta), the check row is scaled per band as the
  measurement's readings are at assembly before it is compared (review S3). On a chart in pieces
  the offer and the two failed-row reasons speak of the piece, as its button does (review S5).
* **Which rows.** For every row with no doubtful patch, its earlier readings predict how many of
  its patches would change by more than 2.0 if the sheet lay 0.25 mm past the patch margin in
  each of the four directions (along the row both ways, across it both ways: the patch mixed with
  that neighbour by the share of the 4.5 mm opening past the margin, 2.19 %; beside the page's
  first and last row and at the rows' ends lies bare paper, the brightest reading not in doubt).
  A row needs at least one such patch in every direction. Of the rows that qualify, the OUTERMOST
  of the first third of the page and the outermost of the last third are read (the next one
  inwards when the strip planner does not take a row as a strip on the alignment of the recorded
  aims): `reuse_aims.check_row_ends`. A sheet turned about a point lies still there and moves most
  far from it, so two rows far apart cannot both miss it; the single row of 4.3.118 could. No
  such row at one of the ends: no offer (`no_check_row_in_the_first_third`,
  `no_check_row_in_the_last_third`, `no_check_row_at_either_end_of_the_page`, and as before
  `no_row_without_refined_patches`, `no_row_shows_a_shift_in_every_direction`,
  `no_check_row_reads_as_a_strip`). So the offer is a little rarer than with one row: with 20
  flagged patches spread over the page 98 % and 73 % of the lists still have both rows on the two
  measured sheets, with 40 flagged patches 42 % and 30 % (one row: 100 % and 95 to 100 %). Lists that long are no longer offered
  the reuse at all (below, "How much may be read on them").
* **The caps.** Each check row gets the allowance of one ordinary row when it is read; what it did
  not use is taken back as soon as it ends, whatever ends it, as for the eight patches of a
  hexagonal chart.
* **Along and across.** The strip is cut by position, so a sheet moved along the row is first
  seen by the row placement check (its bound is 61.2 ms, about 3.7 mm at the strip speed), and in
  the simulation a 2 mm move along 8 mm patches was refused by it
  (`strip_placement_not_confirmed`); a sheet moved across the rows shows in the colours (2 mm on
  8 mm patches: 11 of 29 patches over 2.0, worst 12.0). The placement offset alone cannot see a
  move: on crismi2's freshly aimed sittings it ranges about 1.9 mm either way from row to row.
* **Patch by patch sittings (Basti, "Widen first", 2026-12-20).** A patch by patch (`-p`) START
  that holds a kept record matching its table, run and chart (the table not switched off and on,
  earlier readings present, no dual scan, no hexagons) makes the strip white as well at its
  calibration, on the same tile, before the offer is answered. The strip white sends nothing to
  the table (simulated: no line and no movement; the calibration's lines are those of the same
  START without a record); it only opens the instrument's strip reader once more. If the person
  then aims, the white is simply unused: the lines sent and the files saved are those of a START
  without a record. The check row is then read as a strip, and the Refine's patches one by one
  as before. The detailed table log says when the white was made for this. That white may never
  fail the sitting (review S1): refused (no strip reader, the reader not starting, its
  calibration failing), it is logged, the calibration counts as before and nothing is offered
  (`check_row_white_failed`). A later white of the same sitting is made for it only while the
  check row is still due; otherwise a patch by patch sitting holds no strip white, as before
  4.3.118 (review S2). Declined, the lines sent and the files saved equal master's; the
  instrument's extra strip white (one more opening of its strip reader on the tile, nothing
  moved) cannot be left out without knowing the answer, which comes after the calibration, and
  making it after the answer would need the instrument back on the tile.
* **The dual scan (Basti, "Widen first", 2026-12-20).** In a sitting that reads its rows as dual
  strips, each of the two check rows is an ordinary dual row at the dual scan's recorded speed: read with the
  lamp, then back with the UV light, both passes cut by position and checked as every dual row
  (the timing of both passes, the row placement check, the row identity check on the lamp pass).
  It is compared on M0 (the lamp pass) only, and nothing of it is kept: no M1 or M2 is worked out,
  no row file is written. The offer then says about 40 seconds (M-I1IO-DRIVE-AIM-REUSE-DUAL). A
  dual row needs longer patches than a single strip (`dual_row_patches_too_short`); on a chart
  whose patches are too short for it, no row qualifies and there is no offer. A dual sitting read
  patch by patch has no dual strip white, so no offer (`dual_scan_patch_by_patch`).
* **Later rows on the reused aims.** Every trusted patch of every row read afterwards is still
  compared with its earlier reading (2.0, M-I1IO-DRIVE-REUSE-CHECK-FAILED), as before; the
  patches the Refine re-reads are not judged. A failed one drops the rows read on these aims
  that no passing page blend check vouched for (safety review 81c, F2); rows it vouched for stay,
  and the text says so (review S6). These rows are compared as read: with the stored white tile
  values in use their earlier readings are scaled and they are not, which can only refuse more
  (a false alarm costs aiming again).
* **The check of every row read on them.** Every trusted patch of every row read on reused aims
  is compared (CIEDE2000) with its own reading in the run's measurement before any other check.
  One trusted patch more than **2.0** apart fails them: the row and every row read on these aims are dropped,
  the failed-row page gives the reason in its own words (M-I1IO-DRIVE-REUSE-CHECK-FAILED) and
  offers End this step only, and new aims follow, as after the page blend check. The detailed log
  and the app log carry each row's numbers (patches compared, median, worst and which patch, the
  limit) and the verdict.
* **Why 2.0** (derivation: `ChromIQ-work/2026-12-20_reuse_aims_study/THRESHOLD.txt`): 1,032
  patches re-read on the same sheet in later sittings on crismi2's table never differed by more
  than 0.82; the worst case on record (another table, spot against strip, a fresh print still
  drying) 1.76. A sheet moved just past the patch's margin (2 mm on 8 mm patches with the 4.5 mm
  aperture) puts the worst patch of a row at 4.3 to 8.4 while the row's median stays below 0.6, so
  a per-patch limit separates where a row statistic cannot. A shift within the margin changes no
  reading. A false alarm costs only what happened before: aim again. ONE patch over the limit
  fails the check row: its patches are read on an unmoved sheet within 0.82 of their earlier
  readings, so no "how many must agree" margin is needed.
* **How well two rows see a turned sheet** (`ChromIQ-work/2026-12-21_hex_aim_check/REPORT.md`,
  section 9; the two measured sheets, the real cut and the real row placement check on a modelled
  stream of readings). Sheets turned, or turned and shifted, until the worst patch lies 1 to 3 mm
  past its margin: two rows let at most 1 % pass, one row 2 to 7 %. At 0.5 to 1 mm past it: two
  rows 3 to 17 %, one row 27 to 38 %, and the chance that the check passes AND one of two re-read
  patches is wrong by more than 2.0 falls from 0.5-4.4 % to 0.04-0.25 %. IT IS NOT NIL there, and
  no way of checking that was compared makes it nil: what slips through moves a few patches in
  one corner of the page.
* **How well one row sees a move** (THRESHOLD.txt section 8, the two measured sheets, the opening
  modelled; the outer rows were not looked at then): on crismi2's sheet 20 of 22 rows qualify; the best row sees every direction of a
  2.0, 2.25 and 2.5 mm move that changes any patch of the page by more than 2.0 (12 of 12, 20 of
  20, 20 of 20), the median row 10 of 12, 18 of 20, 20 of 20. On the other sheet (lighter
  colours) 8 rows qualify; the best sees 8 of 10 at 2.0 mm, 16 of 18 at 2.25 mm (the two it
  misses change no patch of the page by more than 3.23) and 20 of 20 at 2.5 mm.
* **How much may be read on them** (coordinator's decision of 2026-12-22;
  `reuse_aims.too_much_to_read`, `MAX_READ_SINGLY`, `TableJob._too_much_to_read`). The reuse is
  offered when at most **10 patches** are read one by one on a chart of squares, at most
  **9 patches** on a chart of hexagons (`HEX_MAX_READ_SINGLY`), or when
  exactly **one whole strip** is read as a strip, in a single pass, and nothing else. Not offered
  for: a whole strip read patch by patch with more patches than that, two or more strips, a strip
  plus single patches, a whole dual strip (not simulated). A row counts as it would be read on the
  recorded aims: a strip the strip planner does not take counts as single patches.
  Only the page the recorded aims belong to counts; every further page is aimed at anew and is
  never offered the reuse. The app log has one line with both counts and the reason
  (`too_many_patches_to_read_one_by_one`, `more_than_one_strip_to_read`,
  `a_strip_and_single_patches_to_read`, `a_whole_dual_strip_to_read`), and a patch by patch START
  that is not offered it for this reason makes no strip white for it.
* **Why.** The check does not get weaker with a longer list, but each reading made on the aims is
  one more that may lie where a move slipped through. The chance that the check passes AND at
  least one reading kept is wrong by more than 2.0, simulated (`REPORT.md` section 12, squares,
  2 x 500 moves a line, aims exact), GIVEN that the sheet did move although the person said it did
  not, at the worst kind of move:

  | read on the reused aims | 638 patches of 8 x 8 mm, 29 a strip | 528 patches of 10 x 8 mm, 24 a strip | offered |
  |---|---|---|---|
  | 10 single patches, spread over the page | 5.4 % | 4.4 % | yes |
  | 1 whole strip, read as a strip | 3.1 % | 2.5 % | yes |
  | 2 whole strips, read as strips | 5.5 % | 4.8 % | no |
  | 1 whole strip, read patch by patch | 10.1 % | 7.6 % | no |

  An earlier, LESS EXACT run (section 11, 200 moves a line; its figures for 10 patches on squares,
  4.0 % and 6.1 %, are replaced by the ones above) shows how it grows with the list, single
  patches only:

  | patches re-read one by one | 2 | 5 | 10 | 20 | 50 |
  |---|---|---|---|---|---|
  | squares, 638 patches of 8 x 8 mm | 1.0 % | 2.3 % | (4.0 %) | 6.5 % | 10.2 % |
  | squares, 528 patches of 10 x 8 mm | 1.5 % | 3.5 % | (6.1 %) | 9.7 % | 15.4 % |
  | hexagons of 5.67 mm, 1960 patches | 0.7 % | 1.8 % | (3.5 %) | 6.4 % | 13.1 % |
  | hexagons of 10 mm, 500 patches | 1.5 % | 3.5 % | (6.5 %) | 11.1 % | 19.3 % |

  **Hexagons, run again more exactly** (section 14, 2 x 500 moves a line, single patches). The
  limit for hexagons is 9, the largest number whose risk is at or below 5.5 % on both charts, as
  the mean of the two runs (at the worst kind of move, a sheet 0 to 0.25 mm past the opening's
  margin; the two runs of the 10 mm chart gave 5.31 % and 5.52 % for 9 patches, 5.80 % and
  6.03 % for 10):

  | patches re-read one by one | 2 | 5 | 8 | 9 | 10 |
  |---|---|---|---|---|---|
  | hexagons of 5.67 mm, 1960 patches | 0.7 % | 1.7 % | 2.7 % | 3.0 % | 3.3 % |
  | hexagons of 10 mm, 500 patches | 1.4 % | 3.2 % | 4.9 % | 5.4 % | 5.9 % |
* **The one strip, refused.** When the strip's readings are refused, the automatic patch try (or
  the person's "Read it patch by patch") reads its 24 to 29 patches one by one on the same reused
  aims; they are the flagged ones, so none is judged against its earlier reading. Simulated with
  that second reading included (section 13, a refusal by the row placement check): at the worst
  kind of move 3.7 % and 2.8 % in all, below the 10 single patches, because a strip is seldom
  refused after a passed check. But GIVEN a sheet that moved and a strip that was refused, about
  one in four of these second readings held a wrong patch at the worst kind of move on the
  638-patch sheet. Other reasons for a refused strip are not modelled.
* **A START that ends before its first aiming page**, having moved and read nothing (no fault,
  no problem report, the table not just switched on, the same table), leaves the kept aims for
  the next START, which judges them again from the start.
* **What it cannot see.** A sheet moved by exactly one whole pitch onto patches of the same
  colours (the row identity and placement checks are still on). A move small enough that no
  patch of the check rows changes by more than 2.0 (on the lighter sheet, some directions of a
  2.0 to 2.25 mm move; a small turn that moves only a corner of the page past the margin). How
  wrong a patch can then be depends on the model. 3.23 is the largest change THRESHOLD.txt
  section 8 found for the moves one check row missed: straight shifts of 2.25 mm on the lighter
  sheet (528 patches of 10 x 8 mm), its best row, the opening modelled, no turns. It is no upper
  bound for other moves or charts: a simpler model without the row placement check, with turns
  and two check rows on 638 squares of 8 mm, gave up to 4.9 after a passed check (independent
  review of 6501d8e6b, S3-2).

## ⏳ Awaiting confirmation: the aiming points used again on hexagonal charts, eight check patches (2026-12-21)

**Confirmed by:** *nobody yet.* Approved to build by Basti "if it is safe" (2026-12-21), after a
study (`ChromIQ-work/2026-12-21_hex_aim_check/REPORT.md`). Everything of the section above holds
here as well (what is kept, when it is offered, who may answer, what a failed check does, the
later rows) except the check row: a row of hexagons cannot be read as a strip.
`reuse_aims.hex_check_patches`, `TableJob._find_check_patches`, `_check_patches_read`,
`_check_patches_attempt`.

* **What is read.** Eight single patches spread over the page, before the first patch of the START,
  in one run of the reading program, each moved to and read as every patch of a patch-by-patch row
  is: the same two table lines (m0, p0), the same target from the same alignment, the same area,
  first-visit, time and arrival checks, the same pace. No new command and no new reach. New is
  only the combination: the patches of one reader run lie in different rows.
* **Which patches.** One in each of eight zones: the four corners of the page, its centre, and the
  middles of the first row, the last row and the rows' start; a zone reaches a sixth of the page
  each way round its anchor. In each zone the patch that would show a moved sheet best: the
  change predicted 0.25 mm past the patch margin (2.19 % of the neighbour's colour mixed in) in
  each of the six directions, each counted up to 6 dE00, on average the largest; beyond the page
  lies bare paper (the brightest earlier reading). Only patches this START does not re-read, from
  no slipped strip and with an earlier reading; the reading of a patch that is itself in doubt or
  missing is never used as a neighbour's colour either.
* **Passed or not.** Every one of the eight is compared with its earlier reading (CIEDE2000), as the
  measurement holds readings (from the reader's own file; with the table's stored white in use,
  scaled per band as at assembly). ONE patch more than **2.0** apart, or one that could not be read
  for any reason, fails the check.
* **The log** (2026-12-23) names every check patch with its dE00 and how far beside its target the arm
  arrived (mm, table x and y), and the verdict with its reason; the app log has both as `each` and
  `reason`. For the logs only: nothing more is sent, read or decided.
* **After it.** Exactly as after a check row: only a passed check counts. A failed one, and every
  other way out (Stop, also during the last of the eight, a declined first-visit question, a refused reader or instrument, a lost
  link, a cap reached, any error), gives the aims up: nothing is read on them, they are never left
  for a later START, and the page is aimed at again. The failed page offers End this step only
  (M-I1IO-DRIVE-REUSE-CHECK-PATCHES-FAILED, or -UNREAD, with -AIM-AGAIN first; `-PIECE` on a chart
  in pieces). Nothing of the eight patches is kept: their files are diagnostics in `aims_check/`,
  there is no row record, row status or row event.
* **The caps.** The session's caps get the allowance of one patch-by-patch row of eight patches
  (42 lines, 10 movements) for this reading only; what it did not use is taken back as soon as it
  ends, whatever ends it.
* **When it is not offered,** besides the reasons above (each named in the detailed log and the app
  log): the dual scan is on (`hexagons_dual_scan`); a zone holds no trusted patch
  (`hexagons_no_trusted_patch_in_a_zone`, with the zone); one of the six directions would show on
  fewer than 3 of the 8 patches (`hexagons_a_direction_would_not_show`, with the numbers); a corner
  patch would show fewer than 3 directions (`hexagons_a_corner_would_not_show`); the recorded aims
  do not fit (`recorded_aims_do_not_fit`); a check patch lies where the arm is not sent
  (`hexagons_a_check_patch_is_out_of_reach`); the page is no honeycomb
  (`hexagons_not_a_honeycomb`). So a chart in sorted colour order, or one of which only a part has
  been read, is usually aimed at as before. The log used to give `patch_by_patch_mode` or
  `dual_scan_patch_by_patch` for every hexagonal chart, because the hexagons were asked about last.
* **How long.** About 26 seconds, worked out from the times of crismi2's own patch-by-patch rows;
  the offer says about 30. Aiming took 35 to 78 seconds on the same table. Not yet timed on a real
  table.
* **How well it sees a move** (simulated on the real colours of a 1960-patch chart, hexagons of
  5.67 mm, 300 moves a line): every shift, turn or both that goes 0.5 mm or more past the patch
  margin is caught; 0.25 to 0.5 mm past it, 0 % of the harmful shifts, 7 % of the turns and 2 % of
  both are missed. Below that few patches of the page change at all, but the check misses more
  (up to 44 % of the harmful turns). On the one real sitting whose sheet or aims were off (about
  1.1 mm at one corner) the rule failed 97 to 100 % of the possible choices of patches when the
  earlier readings were good ones, and 93 % of the offered ones (91 % of all) when the earlier
  readings were the sitting that was off. That is ONE real event.
* **False alarms.** On the same aims inside one sitting, 139 re-reads differed by 0.18 at most. When
  the earlier readings were made on OTHER aims than the ones used again, 17 to 29 % of the checks
  failed in the simulation on hexagons of 5.5 to 5.7 mm (none at 10 mm): their margin is as small
  as an aiming error. A false alarm costs what happened before: aim again.
  Seen on a real table (issue 129, 2026-12-22): on an owner's sheet of 2,000 hexagons of 5.66 mm that
  had not moved, four of five checks failed. So the failed page says that with small patches this can
  also happen when nothing has moved.
* **What it cannot say.** A re-read on reused aims repeats the same aiming error. For a small
  hexagon at the edge of the page it is NO independent proof that the earlier reading was right,
  whatever the check says; only new aims are. The corner that is never aimed at (the first row's
  end) is the least certain place of the page.

## ⏳ Awaiting confirmation: where a Stop is looked at (2026-12-22)

**Confirmed by:** *nobody yet.* From the independent review of 6501d8e6b (S2-1);
`tests/i1io_table/test_4419_a_stop_is_looked_at_before_every_move.py` holds one test for each place;
from the independent review of 85d954bd3, `test_4419_a_stop_leaves_the_row_to_be_read.py`.
A Stop never cuts the movement on its way, and nothing is sent for the check. A Stop is looked at
before every movement except the few under "Not cut". A reported problem is looked at in the same
places; after it only the homing is possible.

* **The check of the aiming points used again:** a Stop during any check patch or check row, the
  last one included, ends the step there. The Refine's first patch is not moved to and the aims
  are given up, whatever the check itself found.
* **Honoured now, not before** (these are older than the check patches): before the FIRST patch of
  a row read patch by patch, pressed while the reading program opens; before a row is read once
  more by itself after a failed reading; after each of the two careful moves to a strip row's ends
  on ground the table is not known to reach; between the homing and the way out to the place where
  the marks are aimed (the arm stays at rest); between the way to the front edge and the first
  5 mm step.
* **A strip (also a check row, and either pass of a dual scan):** before the move to the row's
  start, and again AT the row's start, once the arm's position there is read and before the
  instrument is armed. There the arm is held at rest, every question to the table is answered and
  nothing is pending, so the row ends there and the scan movement is not started. The reading
  program is closed as after any strip that ended before its scan.
* **As before:** between two patches, before a strip starts and after it has ended, between the
  lamp and the UV pass, between two 5 mm steps, before the automatic patch try, at every question,
  and between two rows or pages (the next movement asks for the hands-off answer first).
* **Not cut:** a strip from the arming of its instrument on (about a tenth of a second before the
  scan movement: an armed instrument waits for that movement, so the strip is read to its end and
  the Stop is looked at then); the recorded way out to the aiming place (three or four short moves
  that belong together; the next thing is a question, with the arm free); and the homing, which is
  the way back a Stop leads to.
* **The row stays to be read.** A Stop or a reported problem never sets a row aside, also not while
  the row is read once more by itself, in the automatic patch try, or after "Read it again" or "Read
  it patch by patch". "Next step" goes on with that row. Only "Skip it" and "End this step" at the
  failed row's page set it aside.
* **A Stop while a row is read that then cannot be read** (walkthrough of 4.3.119, fault 2): the row's
  own question ("Read it again", "Read it patch by patch", "Skip it") is not asked, because the
  arm would not move after its answers. The page "Stopped" is shown and the row stays to be read.
  When the readings said that the sheet lies elsewhere, the aims are given up as without the Stop.
  Stop pressed while that question is already open, then "Read it patch by patch": the step ends as
  stopped, and "Next step" reads that row patch by patch. "Back" at the hands-away question after
  "Read it again" or "Read it patch by patch", and a white that falls due while the question is
  open, leave the row to be read too.
* **An answer nothing moves for is never lost to a Stop** (second review of 4.3.119, S2-A). "End this
  step" and "Skip it" at a failed row, "End measurement" there, the end of the question about the
  sheet, an arm that does not move freely, and leaving the start-up to i1Profiler do the same
  whether Stop was pressed before them or not: after "End this step" the aims are given up, and the
  rows read on them that no check has judged are read again and never saved. The Stop is used up.
  One difference is kept: Stop, then "Skip it", at a row whose colours say that the sheet lies
  elsewhere, gives the aims and those unjudged rows up too, because whoever presses Stop there may
  reach for the sheet. The row stays skipped.
* **"Report a problem" at a refused row** (third review of 4.3.119, S2-B; 4.3.120: for every reason that
  may say where the sheet lies, see the next section), on its open page or while it was still being
  read: the rows on these aims that no check has judged are dropped as "End this step" drops them, so
  they cannot be saved. Rows a check has judged stay and can be saved; only the homing is possible, as
  after every problem report.
* **The check of the aiming points and a Stop.** The check keeps its own answer: "does not match" is
  said also when Stop was pressed.
* **How it is shown.** A step the Stop button ended shows the page "Stopped" (M-I1IO-DRIVE-STOPPED-BY-YOU),
  never a fault. While each step is confirmed, the text about the step names the row; after a Stop
  in the check of the aiming points it says that the check was not finished; after a Stop in the
  homing before the aiming it says that the arm made its homing; after an aiming that was ended
  early it says that the aiming was not finished.

## ⏳ Awaiting confirmation: a refused row that was not read again (2026-12-22)

**Confirmed by:** *nobody yet.* From the third review of 4.3.119 (S3);
`tests/i1io_table/test_4420_every_way_a_row_is_refused.py` drives every way a row can be refused with
every answer and every interruption; `tests/i1io_table/test_4420_unconfirmed_rows_are_said.py` drives
what the person reads; `tests/i1io_table/test_4420_a_refusal_counts_until_the_row_fits.py` two
refusals of one row, every reason, and the way to keep the rows;
`tests/i1io_table/test_4420_every_refusal_is_decided.py` that no reason is left undecided.

* **Only "Skip it" and "End this step" set a row aside.** Whatever else ends a refused row leaves it to
  be read: a Stop, "Back", a white that falls due, a problem report, a lost connection, and an
  instrument or reading program that cannot be started for the second try (after "Read it again",
  "Read it patch by patch", or when the row is read once more by itself).
* **"Is the right sheet on the table?", then "End measurement":** nothing of that row is kept, and the row
  stays to be read ("Keep measuring", or the next START). The rows before it that no check has judged
  stay and the ending names them, as its text says: nothing is deleted without the person.
* **One table decides every reason** a row can be refused for (`workflow/i1io/table/refusals.py`, with
  why). "Place" (the edges or colours are not where they should be, a reading no printed patch can
  give, the page check): the rows before it are doubted, as below. "Other" (the arm, the instrument,
  its reading program, the disk): nothing is doubted. "Doubt" (a pass of the dual scan that lay 0.7
  or 1.2 mm off, two passes that do not match, a free arm that moved, a failure without a name): as in
  4.3.119, the rows stay after a Stop and Save and go at "End this step". A reason nobody decided
  makes a test fail and counts as "doubt".
* **A refusal for its place counts until that row has been read, or has passed a check of its colours or
  of the page**, whatever its later tries end with. The page of a later try, the notes and the
  ending go by it.
* **On hexagonal charts, until 4.3.121:** no page check existed there (it does now, see the end of
  this document; what follows holds for rows it could not judge), so a place refusal late on a page
  doubts every row before it, also those that passed their own colour check. Simulated with three real
  printers' readings (2026-12-22): a complete row on a sheet lying a whole patch off never passes that
  check, on a sheet lying about half a patch off it mostly does. "Skip it" is the way to keep the rows.
* **A dual row that kept only its lamp pass (M0)** counts as a row read in part: after a refusal for its
  place, its own or a later row's, its M0 goes with the others and is named.
* **The rows before a refused row.** When the refusal may say where the sheet lies ("place"), the
  rows on the same aims that no check has judged are kept only while the refused row can still be
  read on these aims: "Next step", and "Keep measuring" at the ending, read it again and keep them, as
  "Read it again" does. Save, the homing (also the one new aims need) and leaving the window drop
  them, as "End this step" does. Skipping the row by
  "Skip it" keeps them, as before, and every text that announces the loss names that way while it is
  still open: from the page "Stopped" and from the ending the refused row is read again ("Next step",
  "Keep measuring"), and its page offers "Skip it" if it does not fit again. A Stop pressed at that page
  before "Skip it", or right after it, changes nothing about the rows: they stay, and the Stop is
  honoured before anything moves (when the colours lay beside the row's place, new aims come before
  anything more is read). Only a Stop pressed while such a row is being read, whose colours then lie
  beside its place, leaves no way to keep them: its page is not shown, and "Stopped" says so. A later row that is
  refused for its place puts them in doubt once more. Readings no check has judged at an ordinary end, with no refused
  row, are saved as before.
* **What was read of the refused row itself, patch by patch.** A row read patch by patch keeps the
  patches before the one it was refused at. After a refusal that may say where the sheet lies they are
  as doubtful as the rows before it and go the same way: kept while the row can be read again, named
  with those rows, not saved at the ending, taken off the preview (the cross of the row stays), noted
  for the next START; also when it is the first row of all. After a failure of the arm or the
  instrument they stay, after "Skip it" too, and so do patches the page check has judged. The run's
  earlier readings of these patches (a Refine, a Continue) are never touched: they count again.
* **The question at the ending** says how many of the readings Save writes. While the rows can still be
  kept, "Keep measuring" is the filled answer that Return presses; otherwise "Save and stop" is.
  Closing the window or Esc saves, discards and moves nothing, as before.
* **The refused row is read first**, at "Keep measuring" and at "Next step", also when an earlier row was
  skipped, because it decides about the others.
* **"Your readings so far are kept"** is never said without the exception: Report a problem, a lost
  connection, "stopped" and "switch the table off" name the rows that are not kept, and say that none
  of the readings from this session can be kept when there are no others.
* **"Row 3 could not be read"** is said of one row: when rows were dropped with two refused rows, each
  has its own sentence.
* **"Keep measuring"** at the ending offers the refused and skipped rows again in a Refine too, where the
  run's earlier readings of them exist and they are not counted as missing.
* **No row is dropped without a word.** Before it can happen, the page that is open names the rows:
  the refused row's own page (M-I1IO-DRIVE-ROWS-UNSURE-FAILED, and M-I1IO-DRIVE-ROW-FAILED-UNSURE
  without the words that the rows before it are kept), every page that leads to the ending or the
  way home (M-I1IO-DRIVE-ROWS-UNSURE, M-I1IO-DRIVE-ROWS-UNSURE-HOME before the way home, or M-I1IO-DRIVE-ROWS-UNSURE-LOST when the refused row can no
  longer be read on these aims), the question before the way home, and the question at the ending
  (M-I1IO-DRIVE-ROWS-UNSURE-END). Quitting ChromIQ and closing the window lead to that question; no
  window is added. Afterwards the question at the ending, the way home and the last page name the rows
  that were not kept (M-I1IO-DRIVE-ROWS-NOT-KEPT), in place of "Nothing was measured"; a row read
  again since is not named. After "Discard and stop" nothing is named.
* **The preview** takes the measured colours and the mark of a read row off a row that is dropped. It
  shows no cross: that row did not fail (the refused row itself keeps its own).
* **ChromIQ ended by force while such a page is open.** The rows are noted in the sitting's folder
  (`rows_not_confirmed.json`) as long as they are unconfirmed. The next START treats them as the
  ending would have: they are emptied, the page that offers the interrupted measurement names them,
  and when nothing else is left of it one page says so before the table is opened, until "Continue" was
  pressed there. Rows of another chart or another verification are not named. A note that cannot be
  read is said on the page that offers the measurement: "Discard it" reads everything again. On a
  chart of several pages every text names the page of the rows.
* **A failure of the arm or the instrument is different, on purpose.** Such a refusal says nothing about
  where the sheet lies. After a Stop or a problem report the rows before it stay as they are, also
  through the ending. "End this step" does drop them on a chart of squares (on hexagons those whose
  colours were judged right stay), and so does a new white that falls due at the row's page: these two
  give the aims up, and the page check that could still have judged those rows never comes. The page
  names the rows here too.
* **A row ended early (Stop, a lost connection) whose colours look wrong counts as refused.** The colours
  are judged from 12 patches on, never below. Simulated with 29 patches a row from three real
  measurements (2,772 patches, two printers), noise 0.25 Lab, a Stop after every number of patches: no
  correct row of 67,658 judged was called wrong; with 15 % of the neighbouring patch in every reading 3
  of 33,815 (0.01 %).
* No movement and no command is added.

## ⏳ Awaiting confirmation: the movement a step's question announces (2026-12-22)

**Confirmed by:** *nobody yet.* From the walkthrough of 4.3.119 (fault 3);
`tests/i1io_table/test_4419_the_next_movement_is_announced.py` drives whole simulated sittings and
compares every announcement with the next movement the table receives.

* While each step is confirmed, the question "Did the table and the arm do what you expected?" names
  the movement that follows "As described, my hands are away": the next row that has a patch to
  read in this sitting (a Refine, a Continue and "Only these strips" pass over the others), the
  way home, the careful steps to the front, or the check of the aiming points used again.
* Where ChromIQ asks another question before it moves (after the aims, before a new white, at the
  next page, at the end), the page says that nothing moves before that question.

## ⏳ Awaiting confirmation: the small aiming window (issue #129, 2026-12-22)

**Confirmed by:** *nobody yet.* Requested by crismi2 (#129: "please keep the dialog for aiming
smaller and with a visual indication of the aiming, the explanation can appear at the beginning
not every time because it often covers the preview window"), approved to build by Basti
2026-12-22. `ui/i1io_aim_picture.py`, `ui/i1io_table_window.py` (`_aim_form_for`, `_dress_popup`,
`_place_aim_popup`). Tests: `tests/i1io_table/test_4419_small_aim_window.py`.

* **Display only.** The table job, the questions, their answers, the default button, the keys and
  the instrument's button are unchanged: the lines sent to the simulated table are the same.
* **The first page of its kind.** While ChromIQ runs (never stored), the first aiming page for a
  kind of target (corner bracket, patch centre, outer patch corner) is the full page as before,
  with a picture above its text. Another kind of target shows its own full page once.
* **Every later one** (the second and third point, later STARTs, after a white in between) is a
  small window: the picture, one line that names the target (the title bar says the same), the
  safety line
  (M-I1IO-DRIVE-AIM-SMALL), the status line, the same buttons. The (i) opens the full page's text.
  The same question shown again keeps its form. When the status line of an open page grows (Stop
  pressed, a note saved), the window grows with it; the text above the buttons keeps its room.
* **The offer of the last aiming points** stands in the small window in four short sentences
  (M-I1IO-DRIVE-AIM-REUSE-SMALL, or its piece form): when it may be pressed, that ChromIQ
  first reads part of the sheet (about 20 seconds for strips, 40 with the dual scan, 30 for
  hexagons, as the full offer says) and asks for new aims when the colours do not match the earlier
  readings, and to aim as usual when in doubt. No text promises that the sheet lies where it lay:
  the check compares colours, and a small move can go unnoticed (review of 2026-12-22, S2-1). The full offer stands on the first page of
  its kind and behind the (i). Its answer, "Sheet not moved", stands at the left of
  the answers' row, on the full page as on the small one (Basti, 2026-12-22); "Aimed" and "End
  this step" stand at the right, where every aiming page has them, and "Aimed" stays the default. The window
  is 540 px wide or as wide as the row needs, at most as wide as the tab's left column; where the row would
  need more, the third answer has a row of its own above the other two. The label was "The sheet
  was not moved" in 4.3.118 and is the shorter one everywhere since 4.3.119.
* **No footer on an aiming page.** Every aiming page (the full first one, the small ones, the one
  with the offer) shows only its own answers: "End measurement" and "Report a problem" are left
  out, on Basti's word of 2026-12-22 (they were for the early betas). This differs from "Every
  pop-up of an open table offers End measurement" above for these pages only. Why it is safe:
  nothing moves while an aiming page is open; its X and its Esc end the measurement exactly as
  that button did; and "End this step" leads to a page that offers End measurement. The full
  text (the full page, and behind the (i)) says so: closing the window ends the measurement, and
  ChromIQ first asks what to do with the readings it holds by then (M-I1IO-DRIVE-AIM-CLOSE; rows the page check had not yet vouched for are dropped, as always). The footer is
  back on every other page, the pages after a stop, a fault or a refused aim among them.
* **What is never shortened away.** The instrument's button has
  its status line as before (getting ready, ready, cannot be used); when it is not listening for
  this aim, M-I1IO-DRIVE-AIM-SMALL-NOT-NOW says so. "Switch the table off now" still comes first
  on every page while it applies. A refused set of aims has its own page, unchanged.
* **The picture** is drawn from the chart's side file: the sheet as it lies on the table and as
  the preview shows it, its patches (hexagons as hexagons), the target ringed, and a round
  close-up of the real place with the sight's cross hairs on it. Shapes, not colours, say which
  target it is. Its paper is light in every appearance, as the preview's is. Its accessible name
  names the target.
* **Where it opens.** On the screen the main window is on, at the place that, in this order:
  leaves the ringed target free, covers the least of the sheet in the preview, covers the least of
  the tab's switch-off line and its Stop, and is nearest to the target. So a target on the left has
  it beside the ring, over the left column; a target on the right has it to the right of the main
  window where there is room, else over the left column. Never off the screen. An aiming window
  the person dragged stays there for the rest of this ChromIQ. This is a change for
  the aiming pages only to "It opens over the tab's left column" (quiet round, condition 1);
  every other pop-up opens where it did.
* **The (i)'s window** closes when its question is answered by the instrument's button, so nothing
  stands open while the table works (condition 2).
* **The panel presentation** (`QUIET_POPUPS` off, a developer's switch) keeps the full page.

## ⏳ Awaiting confirmation: the page place check of a honeycomb (4.3.121, 2026-12-22)

**Confirmed by:** *nobody yet.*

* **Why.** On a chart of 10 mm hexagons a sheet that slipped 5 mm ALONG the rows during the reading
  was not noticed, and the measurement was saved as complete (walkthrough of 4.3.120, the same in
  4.3.119). 5 mm is half a patch there: every reading is half its own patch and half the next one,
  about 15 dE00 off in the median. The row identity check compares ranks and scored the row 0.64 at
  its own place and 0.64 one patch along; it refuses only when the other place wins by 0.25. The page
  blend check knows square rows only. The arrival checks concern the arm, not the sheet. The eight
  check patches of "Sheet not moved" are read before the first row. A slip across the rows, and one of
  4 mm on 8 mm patches, went the same way.
* **What.** `workflow/i1io/table/hex_place.py`, after every row of a honeycomb, in the place of the
  page blend check. A printer makes similar colours from similar device values, so the XYZ of a page
  follow a smooth function of the chart's RGB (a polynomial of degree 3), and a reading made beside
  its patch is the average of that function over the patches the round opening then sees. The check
  asks whether the rows from some row on are explained better at one common other place (up to a patch
  away, at least 9 mm, in every direction; the last rows also turned a little) than at their own.
  It needs no expected colours and no profile, so it judges a new paper too.
* **Which charts are judged.** Only a page whose DESIGN can carry the judgement (`hex_place.unfit`,
  worked out from the chart's RGB and places, never from the run type's name). On ramps, greys, a chart
  in order or one of few or similar colours, the next patch is like this one, and a printer's own tone
  curve then looks like a sheet one patch off: unmoved calibration charts were refused on 4 of 72
  simulated sittings, again after every new aim. Judged are pages with at least 40 different colours, at
  least half of them mixed (neither a single ink's ramp nor a grey), a spread of at least 0.10 in every
  direction of the RGB cube, neighbours at least 0.45 apart in the median in each of the three
  directions, and at most 0.25 of the neighbour's colour told by the patch's own. Shuffled pages of
  six real charts have 0.80, 0.16, 0.57 and 0.16 or better; the ramps, greys, few and similar colours miss at
  least one limit by far. **Not judged is exactly 4.3.120's behaviour**: nothing refused, nothing
  confirmed, and the log says why.
* **Nothing is sent for it and nothing is asked.** It is a calculation on the readings that are there:
  no line, no movement, no extra time at the table.
* **Refused** when all hold: at least 40 readings on these aims, 12 of them in the rows that seem to
  have moved, evidence of at least 40 (readings x the log of how much smaller the squared misfit
  gets), a squared misfit of those rows at least 1.6 times smaller at the other place, and readings
  that are really explained there: at most 0.4 of the page's colour differences may stay unexplained over
  the whole page (`MOST_LEFT`) and at most 0.6 in the rows that seem to have moved (`MOST_LEFT_ROWS`: a
  sheet that turned as well does not lie at one place). The number is the mean squared misfit by the
  page's variance, as if each reading had been told from the others, which a few dozen readings need. Then
  (`page_not_where_aimed`) "End this step" is the one answer, the arm goes home, the marks are aimed at
  again and the dropped rows are read again. The page says it in M-I1IO-DRIVE-PAGE-BESIDE-HEX, which
  also names a fault in the print as a possible reason.
* **Colours that fit no place.** Less badly than here is not enough. Readings that have nothing to do
  with the chart fit one of the many places tried much less badly than their own by chance (evidence up to
  50, ratio 2), and a simulated sheet with random colours was refused at its third row. When all other
  limits are met and one of these two is not, the page is not judged, exactly as in 4.3.120, and the log
  says "the readings fit no place on this page" with both numbers. Measured on 1,020 slipped pages (slips
  of a third of a patch to a whole one, turned sheets, noise of up to 3 dE, bandings, stains,
  misprints), 1,184 pages of unrelated colours and 600 good pages with rows of unrelated colours, each
  checked while it was read:

  | readings | unexplained at the best other place: page; those rows | refused |
  |---|---|---|
  | slipped, sound print (306 pages past the other limits) | median 0.04; 0.05. 95 % below 0.18; 0.27 | 303 |
  | slipped, faulty print other than printed over (519) | median 0.05; 0.08. 95 % below 0.31; 0.38 | 506 |
  | slipped, rows printed over with other colours (64) | median 0.23; 0.24, up to 0.8; 1.2 | 45 |
  | unrelated: random, shuffled, pale, in the wrong order (977 pages, 282 of them with 40 to 80 readings) | page never below 0.73 | 0 |
  | good page, its last rows of unrelated colours (600; 79 past the other limits) | rows never below 0.74 | 0 |
  | unrelated: a smooth colour gradient or waves over the page (207) | page now and then 0.16 to 0.6 | 2 |

  The two were slow gradients of which two rows (48 and 50 readings) had been read: so few readings
  of so smooth a picture do follow the chart's colours at some place. The 3 slips on sound prints that
  these limits leave unnoticed were on invented printers. On real printers' colours the 36 kinds of slip
  under "Measured" came out the same with and without them; of sheets turned by 12 mm at the far end 3 of
  240 pages are no longer found (of those turned by 3 to 8 mm as many as before).
* **Which rows a refusal keeps.** The check works out before which row the slip may have begun
  (every row where the evidence is within 20 of its best counts as possible), gives up two more
  rows for safety, and keeps those before it that are clearly in their place (as "Confirmed" below, by the
  colours of the rows before the slip and the slipped rows taken at their other place). They count as
  confirmed and are not read again. All other rows of the page read on these aims go.
* **A page is refused once.** Aimed at again and refused again in the same sitting, a slip is not the
  likely reason. The page is not refused a second time: its rows are kept as 4.3.120 kept them,
  unconfirmed, the check judges this page no further in this sitting, and the question at the ending
  names the row it began at in M-I1IO-DRIVE-ROWS-BESIDE-TWICE (what was noticed, that it may be the
  print, that they are saved, what to look at). A sheet that really slips a second time is therefore not refused
  but only named there, with the advice to measure again when the print looks clean. A new START
  counts from the beginning.
  The row is named by the label printed beside it ("row D", "page 2, row D"), or by its number and
  what that counts on a chart that does not print both its row labels and its patch numbers (the side
  file says no more than that: `labels_printed`). The Measure tab's log says it at once
  (M-I1IO-DRIVE-ROWS-BESIDE-LOG). Where the measurement file already has readings of these rows, the
  ending also says that "Discard and stop" keeps them (M-I1IO-DRIVE-ROWS-BESIDE-EARLIER), and no
  button is highlighted, so Return does not save. "Save what was read and end", after a refused white
  reference, asks this question too while a page is in doubt.
* **Confirmed** (vouched for, the page blend check's own rule) is a row that fits its own place better
  than every place more than 1 mm past the opening's margin, of which no third fits such a place
  better, and whose readings lie at least nine tenths of the way towards its own colours from the mix
  seen at any place from 0.3 mm past that margin on that would show (`CLEAR` 0.8). On sheets that lie
  still and were aimed at well, 95 % of the rows of 5.5 mm and 89 % of 8 mm patches are confirmed so;
  with aiming errors of 0.16 to 0.25 mm at each mark and an uneven sheet it was 43 % (5.5 mm), 42 %
  (8 mm, 640 patches) and 90 % (8 mm, 96 patches). A row not confirmed is kept all the same and named
  at the ending, as 4.3.120 names every row of such a chart. A confirmed row stays when a LATER row is
  refused for its place, as on a square chart. Rows
  the check could not judge go by the rules above for unconfirmed rows (4.3.95, 4.3.120).
* **Not judged:** fewer than 40 readings on the same aims (the first row of a small chart, a list of a
  few patches to refine), neighbours too alike, a chart whose device values are not RGB.
* **Measured** through the built code, with the opening, the arm's scatter, aiming errors and reading
  noise added to the readings of real printers' charts and to invented printers. The pages on which a
  slip was found, by the row it began at (first or second / middle / last row of the page), with how
  far off the readings were in the median (dE00):

  | patches | slip | found | readings off |
  |---|---|---|---|
  | 10 mm | 3 mm | 0 / 0 / 0 % | 0.2 |
  | 10 mm | 3.5 mm | 45 / 53 / 18 % | 2 |
  | 10 mm | 4 mm | 93 / 93 / 85 % | 5 |
  | 10 mm | 4.5, 5 and 8 mm | 100 % | 10, 14, 35 |
  | 8 mm | 2 mm | 0 / 0 / 0 % | 0.3 |
  | 8 mm | 2.5 mm | 48 / 70 / 38 % | 2.4 |
  | 8 mm | 3 and 3.5 mm | 98 to 100 % | 6, 11 |
  | 8 mm | 4 mm and more | 100 % | 15 and more |
  | 5.5 mm | 1 mm | 23 / 30 / 23 % | 1.6 |
  | 5.5 mm | 1.5 mm | 100 / 100 / 97 % | 6 |
  | 5.5 mm | 2 mm and more | 100 % | 10 and more |

  Mostly in the first row read after the slip, else in the second or third. **So a slip of 3.5 mm on
  10 mm patches, which puts readings about 2 dE00 off, is missed about every second time, and one of
  4 mm (about 5 dE00) on about one page in ten, most often in the page's last row.** A row off by more
  than 2 dE00 in the median was called confirmed on 5 % of the pages at 3.5 mm on 10 mm patches (15 %
  when the slip began at the second row, none at the middle or last), and on none at 4 mm and more.
  Counting also rows of which only every fifth reading is off by more than 2 dE00, it was 48 % at
  3.5 mm in the first two rows, 8 % at the middle, 1 % in the last row, and 2 to 5 % at 4 mm in the
  first two rows, none after. Of the rows kept before a slip none was a wrong one: 3,054 of 5,317
  rows read rightly were kept, over 36 kinds of slip (10 mm: 3, 3.5, 4, 5, 8 mm; 8 mm: 3, 3.5, 4, 5,
  8 mm; 5.5 mm: 1 and 3 mm; first, middle and last row).

  A sheet turned about a point: with its far end up to 3 mm off on 10 mm patches nothing is found and
  hardly any reading is harmed; 5 mm off 63 to 95 %, 8 and 12 mm off 100 % of the pages.

  Unmoved sheets: no false alarm on 5,149 pages of the review's sets (greys 1,179, single-ink ramps
  1,236, few colours 1,203, similar colours 1,188, full colour 343) and on 72 whole sittings on
  calibration charts. On six further sets of full-colour charts, with larger aiming errors, 1 page
  of 3,870 was refused (5.5 mm patches, of 250 such pages).
* **What it still does not see:** the small slips of the table above; a slip in a Refine or on a page
  with fewer than 40 readings on the same aims (a list of 45 patches: found on 63 % at 4 mm; from 60 on
  88 %; a short list has nothing to judge by, and its new readings replace the earlier ones as in
  4.3.120); any slip on a chart that is not judged, a calibration chart above all; a slip in the middle
  of the very last row when only its last few patches are off; a second real slip of the same page,
  which is named at the ending and not refused.
* **A misprint can still be taken for a slip.** Rows printed over with other colours were on 4 of
  about 60 such pages. The message says so, and the page is refused once only.

Tests: `tests/i1io_table/test_4421_a_slipped_honeycomb_is_found.py`.

## ⏳ Awaiting confirmation: a row is named as the sheet prints it, everywhere (4.3.122, 2026-12-22)

**Confirmed by:** *nobody yet.*

* Every page of the table measurement, its state line, its countdown, the Measure tab's log and the
  notice area name a row by the label printed beside it ("Row D", on a chart whose rows are numbered
  "Row 4"), with the page's or the piece's number as before. Until 4.3.121 they said the row's number,
  while most sheets print letters there and the numbers beside the columns.
* Where the chart prints no labels (or not both kinds) the number is said with what it counts: "Row 4
  (counted from the first row of the page)".
* Several rows: "A–C and E", "A and B". One row has its own words ("this row"), never "these rows: B".
* "Row 3 of 8" in the state line and the log stays where no label is printed; with labels it is "Reading
  row C on page 1 of 2...".
* The app log and the detailed table log keep the numbers; "table row names" in the app log says once
  per page which labels the first and the last row have.

Tests: `tests/i1io_table/test_4422_rows_by_their_printed_name.py`.

## ⏳ Awaiting confirmation: the place of a pop-up, and an ending with nothing to go on with (4.3.122, 2026-12-22)

**Confirmed by:** *nobody yet.*

* **Only a drag is remembered.** macOS moves a window that becomes modal to the middle of the screen and
  Qt moves it back, 6 to 100 ms later. A pop-up closed in between (the countdown before the arm moves) had
  that middle remembered as if the person had dragged it there, and every later pop-up opened over the chart
  preview. A move the system makes in the first second is no longer taken for a drag, and a pop-up that is
  still where the system put it goes back to its own place. The setting has a new name
  (`i1io_table_popup_place`): a wrong place stored before cannot be told from a real one, so a place chosen
  in an earlier version has to be chosen once more.
* **"Keep measuring" is offered only where the measurement can go on.** After a lost USB connection, "Send
  nothing more" or a move that may still wait, the question at the ending has "Save and stop" and "Discard
  and stop", and says why. The same after a reported problem and after a careful step towards the front
  that did not arrive: from then on only the way home is taken, and the question says that the arm still
  goes home (M-I1IO-DRIVE-END-ONLY-HOME). It stays where the sitting can go on: after a refused row, while
  ChromIQ may bring the arm home itself after a stop or at the start, and with the instrument out of the
  arm (a calibration on its own tile that failed is made again, then the instrument goes back).
* **Closing the question leaves everything as it is.** Where the sitting cannot go on, the page then no
  longer says "You can carry on": it says that the readings are still there and that "End measurement"
  asks again.
* **Several refused rows at once are named in the plural.** That happens when two rows were given up with
  Stop, each at its own page.

Tests: `tests/i1io_table/test_4422_the_popups_place_and_the_ending.py`.

## ⏳ Awaiting confirmation: an i1Pro of the first generation in the arm (4.3.122, 2026-12-23)

**Confirmed by:** *nobody yet.* Built from ArgyllCMS's source and the recordings of an i1Pro 2.
First measurement on a real table: crismi2, 2026-12-23 (#129), 4.3.123, a Rev A, 528 patches, the first row patch
by patch and 21 whole rows, none read twice. Against an i1Pro 2 on the same sheet, as saved: median 0.21,
largest 0.49 dE00. Open: the file says GMDI, but its values fit the i1Pro 2's better without a conversion.

* **Which instruments.** The i1Pro 2 and the first i1Pro (Rev A to D), by the exact names ArgyllCMS gives
  them. Any other model, or none, is refused as before, with the arm at rest. The first reader of a sitting
  (the calibration's) decides; another instrument later in the same sitting is refused.
* **How it reads.** M0 only; the dual scan is switched off for the sitting. Patch by patch the table gets
  exactly the lines of a patch by patch sitting with an i1Pro 2. A notice after the first calibration says
  how this sitting is read (M-I1IO-DRIVE-FIRST-I1PRO), once per sitting, and the pages of that sitting say
  "i1Pro" instead of "i1Pro 2".
* **Whole rows are on trial.** Nobody has recorded one with this instrument. The table's scan move waits for
  the instrument's lamp; whether this lamp starts it, and when the arm then sets off, is not known. So, when
  whole rows were chosen:
  1. The first row is read patch by patch: it shows that the arm meets the patches.
  2. Then ONE whole row, the one nearest the middle of the page, at the slowest recorded speed (54 mm/s)
     that leaves every patch enough readings. The moves and lines are the recorded ones of an i1Pro 2.
  3. The row counts only when the row placement check confirms it AND the table's own end of the move agrees
     with where the readings say the row lies. The table's end of the move tells two places apart only when
     they are at least 0.18 s apart (about 9.7 mm at 54 mm/s); on narrower patches only the chart's colours
     can confirm a row. A row whose colours clearly fit half a patch or more away is never placed by timing.
     Where the chart's colours are known they show the start of the
     movement by themselves; it is then used instead of the i1Pro 2's (0.372 s), when both agree. On a chart
     without known colours (a calibration chart) only the i1Pro 2's start can be confirmed.
  4. Confirmed: the other rows are read the same way, each with the same checks. Not confirmed: the row is
     read again patch by patch by itself; after two such rows in a row the rest is read patch by patch.
     The next START tries again. A row whose dark reading was missing or doubtful is not used either.
  5. The scan move does not end, or ends otherwise than recorded: the sitting ends as with every instrument,
     with the page that says to switch the table off, and nothing is sent any more. What the next START does
     depends on why:
     * The instrument reported its lamp as lit, the table had taken the move and kept answering, and the arm
       did not set off: remembered on this computer. The next START reads patch by patch, and the page after
       the calibration has the answer "Try whole rows again" (the white for whole rows is made at that
       calibration for it; when it cannot be made, the answer is not there).
     * Anything else (a lost connection, a reading program that ended, a lamp that was not lit, an end outside
       what was recorded): the next START tries whole rows again, one step at a time, and says so before
       anything is aimed. The same after ChromIQ or the computer stopped in the middle: that a move is about
       to be sent is written down before it is sent.
     * The second such end since the last confirmed row: remembered as after the lamp, with the same answer
       "Try whole rows again". The text then says that ChromIQ cannot tell whether the reason was the
       connection, the table or the instrument. A whole row that was read but not confirmed neither counts
       nor resets; a confirmed row sets the count back to none. After "Try whole rows again" one more such
       end is enough to stop trying.
     What is remembered stays until a scan move is about to be sent, also after "Try whole rows again" was
     pressed. When the calibration is skipped (-N, still valid) there is no white for whole rows, and the
     answer is not there.
     The page to switch the table off says which of these it was, and that no whole row has worked on this
     computer yet, as long as that is true. "Patch-by-patch mode (-p)" ends the trying at any time.
  Whole rows are read only when the instrument reports one of the two reading times ArgyllCMS knows for it
  (4.716 or 8.84 ms); otherwise patch by patch.
* **The log of a whole row.** Each one leaves its complete report in the session's log and in the app log
  (`row_report.py`): times, speed, the arm's places, the checks' numbers and the readings as Lab, enough to
  cut it again from the log alone. No serial number.
* **The colour standard.** A Rev A to D measures in GMDI, an i1Pro 2 in XRGA (ArgyllCMS, `i1pro_imp.c`,
  `native_calstd`); the option -A asks ArgyllCMS for another one. The file declares what the reading program
  says (`DEVCALSTD`), as by hand. The white tile values stored in the table are XRGA. They are applied as a
  factor per band, stored / tile as just read, so for this instrument the stored values are first brought
  into the readings' standard with ArgyllCMS's own equations (`xrga.c`); the readings are not converted
  again. When the reading program names no standard, the stored values are not used, and the page about the
  instrument's own white says why. For an i1Pro 2 nothing changed.
* **Never mixed.** Continue, Refine, Only these strips and an interrupted sitting go on only with the
  instrument the earlier readings were made with, when one of the two is a first i1Pro (a file that names no
  instrument counts as another one). Refused at the calibration, before anything moves; once more when the
  file is made; and an average that contains a table measurement is not made of both.
* **Merging a refinement with its pre-conditioning data** has always been possible by hand with readings of
  two instruments, and stays possible. Before it is done, ChromIQ asks (M-MERGE-NOT-ALIKE-ASK) when the two
  files name different instruments or declare different colour standards; the same before Tools > Merge
  measurements. Nothing is converted. What a file does not record starts no question.
* **Continued in another colour standard** (the option -A given one time and not the other): allowed as before,
  the file then names no standard, and a page says so before anything is aimed
  (M-I1IO-DRIVE-ANOTHER-STANDARD), with either instrument.
* **The aiming points of the last sitting** are not offered again when the other instrument read it: nobody
  has measured whether the two openings stand at the same place in the arm's holder.
* **Time.** The lamp wait of the first i1Pro is 1.5 s (its own setting in Preferences > Beta). A row is
  begun before the next calibration only when 3 s per patch still fit.

Tests: `tests/i1io_table/test_4422_first_i1pro.py`, `tests/i1io_table/test_4422_first_i1pro_rows.py`.

## ⏳ Awaiting confirmation: where the arm stood over a page, in the app log (4.3.124)

**Confirmed by:** *nobody yet.*

`workflow/i1io/table/arm_place.py`. For the log only: nothing is moved, read again, refused or said to the
person because of it, and nothing in the job reads it.

* **Why.** The place of the back right corner is calculated from the three aimed marks, so three aiming errors
  add up there. On hexagons of 5.5 to 6 mm the round opening (4.5 mm) has 0.5 to 0.75 mm of room in a patch.
* **What is written.** Tag `table arm place`, in English like the rest of the log. One line about the page,
  then one each for back left, front left, front right, back right (calculated) and the middle: the
  displacement in mm in the table's X and Y with its uncertainty, on how many patches it rests, how much of
  the misfit there it explains; or "none seen" with the displacement from which on it would show; or "cannot
  tell". A page that cannot tell gets one line with the reason: read in whole rows, large patches, fewer than
  250 readings on these aims, something printed between the patches, a chart of ramps or in order, a chart
  without RGB values, or a sheet the page check found elsewhere.
* **From what.** The page's own readings and the chart's RGB values, with a smooth function of RGB fitted to
  them. The expected colours are not used, so a print far from them makes no difference. A print that does not
  follow its RGB values smoothly (a clogged nozzle, stains) makes the result less certain.
* **When.** After the page: when the next page is chosen, and when the table has been let go of. In a thread of
  its own (up to a second), never while anything is read or moves. An error in it is one line. When ChromIQ is
  quit within that second, the block is missing.
* **How far to trust it.** To about 0.2 mm where it says "seen". Simulated pages, two printers' colours,
  0 / 0.3 / 0.6 / 0.8 / 1.0 mm planted at the back right corner or over the whole page:

  | patches | one corner is seen from | the whole page is seen from | falsely seen |
  |---|---|---|---|
  | hexagons 5.5 mm | about 0.8 to 1.0 mm | about 0.6 to 1.0 mm | never |
  | hexagons 5.66 mm | about 1.0 mm | about 0.6 to 1.0 mm | never |
  | hexagons 6 mm | more than 1.0 mm | about 1.0 mm | never |
  | squares 6 mm | more than 1.0 mm | about 1.0 mm, to 0.4 mm only | never |
  | 8 mm, both shapes | nothing is worked out (1.7 mm of room) | | |

  Less than that is "none seen" with its limit. Of the real pages (5.66 mm), the one with the fault gave
  1.3 mm at the back right corner, where a longer study found 1.1 to 1.2 mm, and nothing elsewhere; the three
  good ones gave nothing.

Tests: `tests/i1io_table/test_4424_arm_place.py`.

## Confirmed behaviour: read again on the same aims (4.3.124)

**Confirmed by:** Sebastian, 2026-12-23.

This narrows #182 K4 for the i1iO table only.

* A flagged patch that is read again on the SAME aims confirms nothing: within the sitting, or in a new START
  with "Sheet not moved". If the arm stood beside the patch, it stands there again and reads the same wrong
  colour. The patch stays red, it is not written into `<name>.confirmed.json` as confirmed, and so the
  "Sheet not moved" check does not trust it.
* After new aims everything is as before: the same colour again turns the patch yellow.
* Every run type, rows and patch by patch, squares and hexagons, single and dual scan.
* What was confirmed before stays confirmed, also when the patch is read again on the same aims with the same
  colour.
* Everything else of the outlines is unchanged: green when a re-read fits, yellow by similar patches or by a
  learned colour range. Measuring by hand and every other instrument are unchanged.

How: the job keeps the patches read on the present aims (`TableJob._read_on_aims`), hands them on with the aims
kept for a later START (`reuse_aims.record`), and marks a reading of such a patch (`same_aims` in the event
`patch_read`); `FlagJudge.judge` then takes no confirmation from it. Nothing sent to the table changes.
The red card says why the patch stays red (M-PATCH-SAME-AIMS, a proposed text).

Tests: `tests/i1io_table/test_4424_same_aims.py`.

## ⏳ Awaiting confirmation: a patch confirmed in a table sitting stays confirmed (4.3.124)

**Confirmed by:** *nobody yet.*

The rule itself is #182 K4 (confirmed by Knut, 5959352118): a patch that a re-read confirmed is remembered with
its measurement. Until 4.3.124 the table did not follow it: the yellow was gone when the sitting was over.
What waits for confirmation is how it is carried over to the table:

* When the table's Save has written the measurement, the confirmed patches are written to
  `<name>.confirmed.json` beside it, by the routine a measurement by hand uses (`_save_confirmed_memory`):
  valid only for the `.ti3` whose hash it holds, in `cal/` for a calibration, filed with the dated file for a
  verification. With the dual scan it belongs to the main (M0) file, as by hand.
* A sitting that completes or refines a measurement starts from what that measurement's record holds; a
  measurement that replaces another one starts with nothing.
* Only readings the saved file holds count. What a reading decided is taken back when the reading was not kept
  (a row dropped by one of the table's checks, for example); the patch then has what the record said of it at START.
* Discard, a Save that failed and a sitting that read nothing write nothing.
* A re-read on the same aims confirms nothing (the section above), so it is not written either.
* "Sheet not moved": which rows or patches are read for the check does NOT change by it, because a patch this START
  re-reads is never one of them, confirmed or not. A confirmed patch that is re-read is now compared with its
  earlier reading as every trusted patch is (limit 2.0). Nothing sent to the table changes.

Tests: `tests/i1io_table/test_4424_yellow_is_kept.py`.

## ⏳ Awaiting confirmation: "-A" and the table's stored white with an i1Pro 2 (4.3.124)

**Confirmed by:** *nobody yet.*

With "-A" G or X the reading program gives an i1Pro 2's readings in GMDI or XRDI (patch by patch only; "-A" is
refused for strip rows). The table's stored white tile values are XRGA. As for a first i1Pro, they are brought into
the readings' standard before the factor per band is formed. Without "-A", and with "-A" A, nothing changes.

## ⏳ Awaiting confirmation: the answer to c4 no longer stops a row (4.3.124)

**Confirmed by:** *nobody yet.*

On 23 December 2026 a real table (4.3.123) answered c4 with C7 before its second row. That is one past the
range B0..C6 that ChromIQ accepted since 4.3.67, so the row and the sitting ended, although nothing was wrong:
started again 20 minutes later the same table read the whole page. The range was our own guess, made from the
answers seen until then, and it was too narrow for the second time.

* 160 answers are counted now: B1 1, B2 9, B3 9, B4 2, B7 1, B8 16, B9 40, BA 20, BB 15, BC 35, BD 8, BE 2,
  C6 1, C7 1. They change slowly within a sitting and jump between sittings (C6 and C7; then BB to BD; then, with
  a first i1Pro, B1 to B4, all on one day). What the answer means is still not known, and nothing is worked out
  from it.
* An answer of the right form, length and check sum lets the pass go on, whatever its value (`scan._check_c4`).
* 00 and FF could mean "no value": they still stop the pass cleanly, before anything moves in it. An answer of
  another form or length, or with a wrong check sum, still ends the sending, as before.
* A value outside B0..C6 is written to the session log and the app log in plain words, once per session and value.
* The commands, their order, limits and timing are unchanged. Single scan, both passes of the dual scan and the
  first i1Pro follow the same rule.

## ⏳ Awaiting confirmation: the table's window leaves Stop free; a complete measurement is not continued (4.3.141)

**Confirmed by:** *nobody yet.*

* **The place of the table's windows.** Each one ends above the line "To stop the arm at once, switch the table off at
  its power switch.", so this line, Report a problem and the tab's Stop stay in view. A short page opens in the left
  column's corner, as before; a longer one opens higher, over the locked bar and tabs. Size, texts, answers and the
  order of the pages are unchanged. Two places stay as they were: where the person moved the window, and an aiming
  window beside its target. To give the room, the log shows three lines while the table is open.
* **A complete measurement.** When the table has read the last missing patch, "Refine / resume existing measurement
  (-r)" is unticked and the button says Start Measurement, as after a chart read in one sitting. Start asks before it
  replaces the readings. A partial measurement and a refinement keep the tick.
