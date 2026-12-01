# Row-label geometry — where the row indicators sit on the paper

*Knut 2026-12-01: the text distance box "Clip" is renamed "Sides" (the left and right page edges); the stored key `text_edge_clip_mm` is unchanged. Quotations keep the name they were written with.*

**STATUS: DRAFT — the rules are Knut's; the behaviour awaits his confirmation.**

Covers the band of labels printed down the left-hand edge of a chart, one per
row of patches, and how it interacts with the margins, the clip border and the
label text size.

**Corrected on 2026-09-01**, after Knut tested beta 6 and reported the feature
as *"not implemented"* and a verification pass proved him right. Four statements
in this document were wrong; they are listed in §R5 and fixed in place, because
a specification that misquotes the person whose rules it records is worse than
no specification at all.

---

## Why this document exists

There was no specification for this. The band was a **fixed 7.5 mm**
(`instruments.ROW_LABEL_BAND_MM`) that did not follow the label size, was
subtracted from the patch area in one layout mode and pushed outside the margin
box in the other, and — with a clip border on the same edge, printed underneath
that border and disappeared.

Knut set out the rules in his beta-5 report (#159, 2026-08-30). They are quoted
verbatim below. Basti ruled on 2026-09-01 that they are to be built as stated.

Beta 6 built the **limit** half of those rules and not the **position** half.
Knut, on beta 6:

> *"Row numbers are still glued to the left edge of the patch area, and are not
> placed according to the 'Clip' parameter under 'Text distance from edge', so
> not implemented."*

Measured on beta 6, in the real app, on his own four presets: sweeping Clip from
0 to 25 mm with the left margin pinned above its automatic minimum moved the
labels **0.00 mm**. The position half was built in beta 7 and is described in
§R2.

---

## §R1 · Knut's rules, as written

**On the position** (he wrote this three times, in three reports):

> *"I think it is important that the row label's position are **movable and
> definable using currently defined parameters, just like the strip labels**,
> and not fixed."*

> *"the row indicator labels should have maybe 1 millimetre space to the left of
> the letters… the left margin is no longer respected when 'Show row numbers' is
> set to ON, which is wrong. The whole patch area shall always follow the margins
> as law, especially when 'Prioritise chart area…'."*

**On the limit:**

> *"As for the strip labels, which are not allowed to go closer to the page edge
> than the T limit… the row labels should not be allowed to go closer to the
> page edge than the 'Clip' limit in 'Text distance to edge'."*

**On the default:**

> *"If clip border is set to ON and 'Show row indicators' is ON, then 'Text
> distance to edge' and 'Clip' setting can be set to clip border width + 1 mm as
> default, so that the labels land to the right of the clip border. The left
> margin must then also be set about 8 mm (or depending on the row label text
> width plus 1 mm before and after) more than the clip border width…  **User can
> then change the 'Clip' setting as desired.**"*

Restated as rules:

1. **R1.1** Row labels are drawn **outside the patch area**, down the left-hand
   side, with about 1 mm of air between the text and the patches.
2. **R1.2** Their **position** is set by the **Clip** value in **"Text distance
   from edge"**, measured **from the page edge** — the mirror of the way **T**
   sets the strip labels' position at the top. It is **not a fixed 7.5 mm**,
   because the label text size varies, and it is **not** the patch block's
   left edge, because that is not a setting anybody can move.
3. **R1.3** Row labels may never come closer to the page edge than the **Clip**
   limit, mirroring the rule that strip labels may not pass **T**. ~~Where a clip
   border is drawn on the same edge they must clear the border as well, or the
   border is simply printed on top of them.~~ **Amended 2026-10-25 (§R1.3a,
   confirmed by Basti):** where a clip border is drawn on the same edge they
   may use the part of it that the border's own content leaves free, keeping
   at least 1 mm clear of that content.
4. **R1.4** The whole patch area shall **always follow the margins as law**,
   especially under "Prioritise chart area".
5. **R1.5** With clip border ON *and* row indicators ON, the labels land to the
   right of the border, and the left margin may be raised automatically to
   *floor + label width + 1 mm* either side, so the labels do not collide with
   the patch area. **The user may still change the Clip setting afterwards, and
   that change must be visible on the paper.**

---

## §R2 · How the rules resolve into one calculation

R1.3 and R1.4 pull against each other: the patches must start at the margin,
and the labels must not leave the page. They are reconciled by R1.5 — the
margin moves, not the patches. R1.2 then decides where in that margin the band
sits. So there is one derivation, in this order:

```
  band       = width of the widest row label at the chosen text size  +  1 mm gap
  floor      = max( Clip, i.e. "Text distance from edge" → Clip
                  , where the clip border's CONTENT ends, when a border is
                    drawn on this edge (§R1.3a; its whole width when the
                    content cannot be measured)
                  , the ruler helper markers down this side
                  , the instrument's own left furniture, when no border is
                    drawn on this edge )
  needed     = floor + band + 1 mm
  margin_l   = max(margin_l asked for, needed)        ← R1.5, raised, never lowered
  patches    start at margin_l                        ← R1.4, in BOTH layout modes

  band right = min(floor + band, patch x0 − 1 mm)     ← R1.2, THE POSITION
  label x    = max(floor, band right − label width)   ← R1.3, THE LIMIT
```

The last two lines are the mirror image of what `geometry.py` already does for
the strip labels, and that is the point of them:

| | strip labels (top) | row labels (left) |
|---|---|---|
| anchored at | `text_edge_top_mm` (**T**) from the page edge | `row_label_floor` (**Clip**, raised to clear a border) from the page edge |
| clamped by | the patch block: `margin_t − label height` | the patch block: `patch x0 − 1 mm` |
| in code | `geometry.placement`, `_leader_top` | `raster.render_pages`, `_band_right` |

Consequences, stated so they are not discovered later:

* **The band is inside the margin, not subtracted from the usable width.** That
  is what makes R1.4 true in both modes. Patch-first stops silently adding
  7.45 mm to the left margin; area-first stops pushing the labels out of the
  margin box.
* **The margin the user asked for can be raised, and never lowered.** It is
  raised only when the labels would otherwise break R1.3, **and when it happens
  it is disclosed on the ⓘ of the "Measured from Preview" panel**, above that
  panel's standing help — naming the margin asked for, the margin used, where
  the labels start and how much their text needs. The notice's opening line is
  also put into that ⓘ's hover tooltip, so an icon carrying one says so without
  being clicked. (Before beta 7 this happened in silence: a typed 26 mm
  resolved to 33.03 mm, a typed 10 mm to 33.64 mm, and nothing on screen
  mentioned it. See §R6 for why the disclosure is on the ⓘ rather than printed
  under the preview, and who approved that.)
* **A wider left margin than the labels need is spent between the labels and
  the patches, not on the labels.** They stay where Clip put them. This is the
  behaviour change of beta 7, and it is what makes Clip a control rather than a
  floor nothing ever reaches.
* **Below the width of a clip border, Clip has no visible effect**, because the
  floor holds the labels clear of the border. This is R1.3 doing its job, and
  it is the reason Knut's own default rule sets Clip to *border width + 1 mm*
  on such a chart. Above the border's width, Clip moves the labels one for one.
* **A bigger text size takes more paper, not more risk.** The band grows with
  the label; it no longer stays 7.5 mm while 16 pt labels walk toward the edge.
* **The number of digits counts.** A chart with 120 rows has a wider widest
  label than one with 9, and the band follows the widest label actually drawn.
* **Nothing moves the patches or the clip-border content out of the labels'
  way.** If the three settings are not lined up, the labels can be printed
  underneath the clip border's content, or pushed up against the patch block.
  The help text for "Show row indicators" says so, with worked examples.

---

## §R1.3a · The labels may use the free part of the clip border — CONFIRMED

**Confirmed by:** Basti, 2026-10-25.

Knut reported it on the forum (post 149832, 2026-10-24) with his
"i1Pro-100x150mm-600p-5pages-Portrait-TEST" preset: an 11 mm clip border
carrying two lines of branding at 6 pt, row labels at 6 pt and "Sides" at
2 mm. The branding ended 7.9 mm in from the page edge, the labels were held
past the whole border at 11 mm, 4.3 mm of white stood between the two, and
the left margin was widened from 11.0 to 15.5 mm. Basti approved the change
on 2026-10-25:

> *Row labels may sit in the free part of the clip border: at least 1 mm
> clear of the clip content's inner edge, and never closer to the edge than
> "Clip".*

**The rule, as built (`raster.apply_row_label_geometry`):**

* With a clip border on the labels' edge, the floor's border term is where
  the border's content ends (`raster.clip_content_reach_mm`, measured off the
  strip exactly as the renderer draws it, at up to 300 dpi), never more than
  the border's whole width. The row-label band already begins with 1 mm of air
  before the widest label (§R1.1), which is the 1 mm clearance.
* The floor is never below "Sides" or the ruler helper markers' reserve.
* A border that prints nothing leaves the labels at "Sides".
* Content that cannot be measured keeps the old rule: the labels clear the
  whole border.
* Where the labels sit inside the band, the clip strip is pasted ink-only from
  the labels' floor inward, so its white background cannot erase them.
* Measured on Knut's preset (`tests/test_row_labels_use_the_free_part_of_the_
  clip_border.py`): branding ink ends at 7.49 mm, label ink begins at 8.76 mm,
  the margin is raised to 12.0 mm instead of 15.5 mm.
* No built-in preset has row labels beside a left clip border, so no built-in
  layout moves: all 191 were rendered before and after and are pixel-identical
  (agent44, 2026-10-25).

**The strip letters take the same rule (confirmed the same day).**

**Confirmed by:** Basti, 2026-10-25.

> *The strip letters get the same rule as the row labels. They may use the
> free part of the clip border, staying at least 1 mm clear of the clip
> content and never closer to the edge than "Clip".*

Built in `raster._strip_label_side_bounds_mm`: on the clip border's side the
letters' ink is held at the larger of the side text distance and 1 mm past
where the border's content ends (`Geom.clip_content_reach_mm`), never further
in than the whole border; unknown content keeps the whole border. It only
ever acts on letters moved by "Label offset" X (at 0 nothing moves), so no
built-in preset changes. On Knut's preset X = -4.0 mm is printed as asked
(-3.94 mm at 200 dpi) instead of being held at -3.7 mm.

**Freed space may only help (Basti, 2026-10-25).** Where the free part of the
border would make an area-first layout fit fewer patches on a page than the
old rule, the old rule is kept (`area_fit.derive_area_patch_size`). Over every
default recipe, instrument and paper (1,596 rows) no count is lower than in
v4.3.13; 75 are higher.

**Also confirmed the same day (Basti, 2026-10-25):** the clip-border width is
measured from the page edge, so 10 mm means 10 mm. A width at the chart's base
margin (10.0 mm on the photo-card recipes, the box's minimum) used to leave a
band 0 mm wide, with its content not printed and the labels not held clear of
it; it is now a band of that width (`instruments.CLIP_BAND_MIN_MM`).

**§R1.3a applies to recipes saved from 4.3.14 on (Basti, 2026-10-25).**

**Confirmed by:** Basti, 2026-10-25.

> *Leave the current presets as they are. He can give new ones if he wants
> to.*

Everything saved before 4.3.14 lays out exactly as in 4.3.13: patch size,
position and count, the row labels and the strip letters. That covers user
presets, Save as Defaults, a project's stored chart settings, the layout
recipes the relayout window reads and the `.channels.json` sidecars. Built
as `LayoutRecipe.clip_border_free_space`: a stored recipe without it is an
old one (`from_dict` reads a missing key as False), and for an old recipe the
build kwargs carry `clip_border_free_space: False`, which
`instruments.old_clip_border_rule` turns into 4.3.13's rules (the labels and
letters clear the whole clip border, and a width at or below the base margin
is a 0 mm band, with its note under the width box as before). A recipe made
in code, or from the factory defaults, is a new one. Built-in presets carry
no flag and keep their geometry (they were unchanged anyway).

Measured (review of 4.3.14, 2026-10-25): Knut's "i1Pro-100x150mm-600p-5pages-
Portrait-TEST" preset, loaded from his file, renders byte-identical to
v4.3.13 on every page and in the `.ti2` (left margin 15.5 mm, labels at
13.3 mm), and so do all 20 stored charts of the demo projects and his
preset's recipe read from an old `.channels.json`; the same settings as a new
recipe give 12.0 mm. All 191 built-ins stay byte-identical. Read as
pre-4.3.14 recipes, all 1,596 default recipe rows count exactly as in
v4.3.13; as new recipes, none counts fewer and 75 count more.

### ⏳ Awaiting confirmation: which saved recipe counts as new

**Confirmed by:** *nobody yet.*

As built: a recipe keeps the rule it was loaded with through every edit, a
re-save under its own name and Save as Defaults, so an old preset saved again
unchanged lays out as before. Saving it as a preset under a NEW name makes a
new recipe, which takes the 4.3.14 rule; that is the way an older layout is
given the new one, and the tooltips of "Row indicators", "Label offset" and
"Clip border width" say so (`layout_options_panel.CLIP_RULE_SINCE_4314`).

---

## §R1.3b · The clip-border content is centred across the band — CONFIRMED

**Confirmed by:** Basti, 2026-10-25.

Knut (forum post 149832, 2026-10-25), at a 13 mm clip border on his
"i1Pro-100x150mm-600p-5pages-Portrait-TEST" preset: *"Should the text not
also be aligned to the centre, like the logo, so they follow each other?"*
It replaces his ruling of 2026-09-12 that the clip-border text starts at
"Sides" and grows inward (`issue_182_answers.md`, the clip text section,
point 4), for every preset, old and new, built-ins included.

**The rule, as built (`raster.render_clip_strip`, `_vtext`, `_vwordmark`):**

* The lines (branding, plain clip text, an imported image's caption) are
  centred across the band, half way between "Sides" (or the ruler helper
  markers' reserve, whichever reaches further in) and the band's inner edge.
* The ChromIQ wordmark is centred on its ink, not on its font's em box, so
  the lines and the wordmark share one centre line. Before, the wordmark's
  ink sat 0.2 to 0.5 mm off the band's centre. The lines are centred on
  their ink as well (review of 4.3.15, on the coordinator's request): centred
  on their line boxes, four lines at 9 pt in a 20 mm band sat 0.3 mm off the
  wordmark's line. The move is across the band only, inside it and inside
  the reach the labels keep 1 mm from; all 382 built-in rows render
  pixel-identical with it.
* Lines too thick for the band keep the 2026-09-12 rule: the first line stays
  at "Sides" and the block runs inward, with its warning.
* **Only the content moves.** The row labels, the strip letters, the left
  margin and the patch count are laid out against where the content reached
  before it was centred (`raster.clip_content_reach_mm` measures the
  uncentred placement), so they stay exactly where they were under both
  clip-border rules. On a recipe that uses the free part of the border
  (§R1.3a), the centred ink is never taken past that reach, so the labels
  keep their 1 mm from it; where the content already reaches the reach
  (for example four lines in a 13 mm band), it cannot be centred further.
* Measured: Knut's 13 mm band, two and four lines, 100 % and 150 %: lines
  and wordmark centred within 0.1 mm of the band's centre
  (`tests/test_clip_border_content_is_centred_across_the_band.py`). All 382
  built-in preset rows were rendered before and after: no page changed and
  no layout value changed (none of them prints branding lines, and their
  clip text is sized in "auto", which already fills the band).

## §R3 · What each rule replaces

| Rule | Before | After |
|---|---|---|
| R1.2 (band) | `rlwi = ROW_LABEL_BAND_MM = 7.5`, a constant. `T` = 2 mm and `T` = 15 mm produced bit-identical positions. | The band is measured from the label at its actual size, and the floor comes from `text_edge_clip_mm` or the clip width. |
| R1.2 (position) | `_tx = max(floor, x0 − 1 mm − text width)`: the **patch block** placed the label and Clip was only a floor. Clip 0 → 25 mm with the margin pinned moved the labels 0.00 mm on all four of Knut's presets. | `_band_right = min(floor + band, x0 − 1 mm)`: the **page edge** places the label and the patch block clamps it. Clip moves the labels one for one above the floor. |
| R1.3 | Labels sat 0.51 mm from the paper edge with the Clip limit set to 15 mm. | The labels can never be closer to the edge than the floor; the margin is raised instead. |
| R1.4 | Patch-first: patches started at 13.46 mm when 6 mm was asked for. Area-first: patches started at the margin but the labels were clamped at the page edge. | Patches start at the (possibly raised) margin in both modes; the labels sit inside that margin. |
| R1.5 (raise) | Nothing adjusted anything; with a clip border on the same edge, the labels were printed under it and vanished. | The margin is raised so the labels land clear of the border. |
| R1.5 (said out loud) | The raise was silent, and the only message that did fire said *"the patches will cover part of each one"* on charts where the labels printed perfectly. | The raise is disclosed with both numbers on the "Measured from Preview" ⓘ (§R6); the stale warning no longer fires on a chart whose margin was raised. |

---

## §R4 · What an existing chart does after the beta-7 change

A chart re-prints **identically** whenever its left margin sits at or below the
automatic minimum (`floor + band + 1 mm`), because there `floor + band` *is*
`patch x0 − 1 mm` and the two formulas give the same number. Every one of
Knut's four presets is in that state, and three of the four are bit-identical
on a rendered page.

The exceptions, both deliberate:

* The **ColorMunki A4-84p** preset moves **0.13 mm** (one pixel at 200 dpi) to
  the left, because its patch block sits 0.05 mm right of the margin from the
  area-first horizontal slack, and the labels used to follow the block rather
  than the margin.
* A chart whose left margin is **wider** than the labels need re-prints with
  its labels at the Clip distance instead of hard against the patches. That is
  the fix, not a side effect: it is the case Knut reported.

---

## §R5 · The four corrections made on 2026-09-01

1. **§R1.1 claimed the labels are drawn *"exactly as strip labels are drawn
   above it"*.** They were not: the strip labels hang from the page edge and
   the row labels hung off the patch block. The sentence read as though the
   mirror rule had been implemented and hid the fault for a whole beta. R1.1
   now states only what it can state, and R1.2 carries the mirror rule
   explicitly.
2. **§R1.2 said the position "follows Text distance to edge and the Clip
   setting" while §R2 derived a position of `patch block − 1 mm`.** Those are
   two different rules and the document asserted both. §R2 now has one
   derivation in which Clip is the anchor and the patch block is the clamp.
3. **§R2 claimed "The panel says so" about the raised left margin.** No panel
   said anything. Measured: a typed 26 mm resolved to 33.03, 10 → 33.64,
   6 → 14.38, 4 → 8.95, in silence. The message now exists, so the sentence is
   true; it names where it appears and what it contains. **It has since moved,
   and this document moved with it in the same commit** — see §R6. That is the
   whole point of this correction: the fault was a document asserting a
   disclosure that no code made, and the way to not repeat it is to never let
   the two drift apart, not to keep the disclosure in one particular widget.
4. **Open point 1 framed the choice as "always raise" versus "warn and leave
   alone".** Knut's §R1.5 is neither: the raise is a *default* and *"User can
   then change the 'Clip' setting as desired."* On beta 6 there was nothing to
   change afterwards, because Clip was inert above the automatic minimum. The
   open point is rewritten below to ask the question that is actually open.

---

## §R6 · Where the raise is disclosed — APPROVED BY BASTI, 2026-09-04

**Approved by:** Basti, 2026-09-04 — *"a tooltip will be enough"*.

R1.5's raise has to be **said out loud**; §R5 correction 3 exists because this
document once claimed a panel said so while nothing did. What §R2 did not
settle is *which surface* says it, and on 2026-09-04 that changed.

Basti, on the Create Chart tab as a whole:

> *"regarding the info text in create chart tab that is directly inside the
> sections (even that that you made collapsible) - i want that gone. You can
> fit it inside of a tooltip where it fits but not directly inside a section"*

The collapsible box he names is the one built the day before to carry exactly
this notice (`docs/beta8_open_items.md` B8-38). Because §R2 promised the
disclosure "under the preview", removing that box would have contradicted this
specification — so it was **put to him as a specification question before it
was built**, with the cost of each option stated: a notice printed under the
preview is SEEN; a notice on an ⓘ is only READ IF ASKED FOR. He ruled:

> *"a tooltip will be enough"*

**So the rule is now:**

* **R6.1** The automatic left-margin raise **must be disclosed**, with the
  margin asked for, the margin used, where the labels start and how much their
  text needs. This has not been weakened and is not optional.
* **R6.2** It is disclosed on the **ⓘ of the "Measured from Preview" panel**
  (`ui/margin_inspector_panel.py`, `MarginInspectorPanel._show_text_notes` →
  `TooltipButton.set_live_note`), ahead of that panel's standing help. The same
  ⓘ carries every other text/label notice for the chart on screen.
* **R6.3** The notice's opening line also goes into that ⓘ's **hover tooltip**,
  so an icon that is carrying one says so before it is clicked. Without this
  the disclosure would depend on a click nobody has a reason to make.
* **R6.4** Nothing about the raise is printed inside a Create Chart section.

**What this costs, stated plainly, because a future reader should not have to
re-derive it:** the raise used to be visible on the panel the moment a chart
was generated, expanded, in warning red. It is now one hover or one click away.
That is a real reduction in how likely a user is to learn that their typed
margin was overruled, and it is a reduction Basti chose knowingly.

> **SUPERSEDED IN PART on 2026-09-11 by Knut. R6.2 is no longer the whole
> answer: the notice is now ALSO printed in red on the panel's own surface.
> R6.1, R6.3 and R6.4 are untouched. See §R7 below for his words and for what
> changed in the code. The paragraph above is kept exactly as written, because
> it is the cost Basti was told about and accepted, and it is the cost Knut
> then hit.**

**How a check can still verify it**, which is the other half of R6.1:
`MarginInspectorPanel.text_notes()` returns what the panel is currently
disclosing. `tests/test_the_margin_advice_is_true_of_this_chart.py::
test_a_live_notice_reaches_the_panels_own_icon` asks for the words, in the
dialog body and in the hover tooltip; `tests/test_the_notes_left_the_sections_
for_the_tooltips.py` proves nothing prints them inside a section any more, and
that the sentence is still readable where it now lives.

---

## §R7 · The raise is ALSO printed in red under the margin numbers — KNUT'S RULING, 2026-09-11

**This reverses Basti's approved answer of 2026-09-04 recorded in §R6.** The
specification is what changed; the code follows it. Basti should see that his
earlier answer has been overruled, which is why it is written here in these
words rather than quietly amended.

Knut was asked, in the words §R6 uses about itself:

> *The row indicators widening the left margin is explained, but only on the
> information icon, which is where Basti's ruling of 4 September put it. You
> have now hit the cost that ruling names out loud. Should that sentence also
> be printed in red under the margin numbers?*

He ruled:

> *"Yes, add also a warning in red text, telling if the left margin is below
> what is used when the row indicator is ON (with its font size), so that a
> user is made aware and may modify margins or font size, or 'Text distance
> from edge' Clip-parameter to get the right balance without showing
> warnings."*

**So the rule is now:**

* **R7.1** The disclosure §R6.1 requires is unchanged and is not optional. It
  still carries the margin asked for, the margin used, where the labels start
  and how much their text needs.
* **R7.2** It is **also printed on the "Measured from Preview" panel's own
  message field, in red**, in the same place and the same ink as the four-sided
  text/patch overlap notices that Knut's ruling of 2026-09-10 put there. It is
  not a second sentence: it is the same notice, in both places.
* **R7.3** The condition Knut names is the one the code already computes: the
  left margin asked for is **below what the row indicators need at the label
  size now in force**. That is exactly `_raised_l` in
  `TabChart._engine_text_notes` — the geometry resolved a wider margin than the
  recipe asked for, because `raster.apply_row_label_geometry` raised it.
* **R7.4** The notice **names the label size in points**, because Knut's ruling
  names it ("with its font size") and because the band is as wide as the widest
  number AT that size. The size is the renderer's own answer
  (`raster.effective_row_label_size_mm`), so it includes the row-pitch cap that
  applies when Size is left on auto.
* **R7.5** It **names all three levers he lists**: the margin, the label size,
  and "Sides" under "Text distance from edge (mm)". Switching the indicators off
  is offered as a fourth, last, because it removes the feature rather than
  balancing it.
* **R7.6** …with the one exception §R2 already derives: **on a chart whose clip
  border is wider than Clip, lowering Clip moves nothing**, so the second
  wording says so and does not offer it. A remedy the user can measure and find
  wrong is worse than no remedy (beta 8, B8-14).
* **R7.7** §R6.4 stands. Nothing about the raise is printed inside a Create
  Chart section. The "Measured from Preview" panel is not one of those sections
  and is where Knut asked for it.

**How it is done, in one line**, because the mechanism is what keeps R6.1 and
R7.2 from drifting apart: `_engine_text_notes` returns
`(every notice, the overlap notices)`, and `_update_margin_inspector` hands the
first list to the panel's ⓘ and the second to its red message field. Moving the
raise notice from the first list into the second puts it in **both** places at
once, because the first is built as `warns + over`. There is no second copy of
the sentence to keep in step.

**A side effect worth recording, because it answers a separate question of
Knut's.** He also asked why some charts show no green "Margins: OK" at all.
`MarginInspectorPanel._update_status` hides its message field entirely while a
notice is live on the ⓘ, so a chart carrying only the raise notice printed
nothing: no green, no red, nothing. Measured by loading all 154 built-in presets
in the real window on 2026-09-11: **23 of them printed nothing**, 8 because of
this notice and 15 because of the strip-length-over-ruler one. Moving this
notice onto the surface turns those 8 from silent into red. The other 15 are
unchanged and are still silent; that is an open point below.

---

## ⏳ Awaiting confirmation

**Confirmed by:** *nobody yet.*

Everything in §R2 describes behaviour built to Knut's rules and verified by
rendered pages, measured in millimetres against an indicators-off control. It
has not been confirmed by a human as *correct*. It is promoted to confirmed
behaviour only when Knut or Basti says so.

Open points that a reviewer should rule on:

1. **The raise is still unconditional.** R1.5 says the margin "may" be raised;
   it is built as *always raised when needed*, because the alternative is a
   chart that silently drops its labels. What has changed is that it is no
   longer silent. If it should instead refuse to raise and leave the labels
   short of room, say so.
2. **The floor when there is no clip border.** Built as the Clip value, which
   is the distance-from-edge setting the panel offers for that side.
3. **Whether the raised margin should be written back into the recipe** (so it
   is visible in the panel's own spin box and stored) or stay a render-time
   adjustment. Built as render-time, so the number the user typed is still the
   number they see, with the resolved number disclosed on the "Measured from
   Preview" ⓘ (§R6).
4. **Whether Clip should also be *defaulted* to "clip border width + 1 mm"** on
   a chart that has both a border and row indicators, as R1.5 offers. Not
   built: Clip is one setting shared with the clip-border and notes text, so
   changing its default would move that text too, and the floor already
   delivers the outcome Knut asked the default for (the labels land clear of
   the border). If he wants the number in the box to change as well, that is a
   settings migration and his call.
5. **§R7 itself.** It is built to Knut's words of 2026-09-11 and has been seen
   working in the real window, and he has not confirmed that what it does is
   what he meant. It reverses an answer Basti gave and Basti has not been asked
   about the reversal.
6. **The panel is still silent on a chart whose only notice is the
   strip-length one.** §R7 moves the raise notice onto the surface, which is
   what Knut ruled; it says nothing about the other notice that can suppress
   the verdict. Measured over the 154 built-in presets: 15 of them print
   nothing at all because their strip is longer than the instrument's ruler.
   The same argument plainly applies, but extending a ruling is not applying
   it, so this waits for Knut.

---

## ⏳ Awaiting confirmation · §R8 · "Size = auto" lowers the size rather than raising the margin

**Confirmed by:** *nobody yet.*

**RULED AND BUILT.** This section was a proposal until 2026-09-16, with the
code deliberately unchanged; B8-265 carries the measurement that held it.
Knut ruled on "Size = auto" that day:

> *"It is more important that the feature is correct, so make the fix for the
> 'Size = auto' choosing a label size that fits with the margins used."*

So the automatic size is chosen against the margin now, in
`raster.apply_row_label_geometry`, and B8-265 is FIXED. What is still awaiting
confirmation is not the rule, which is his, but that the built behaviour is
what he meant: he has not yet seen a beta carrying it.

§R2 derives the band from the chosen text size and then raises the left margin
to hold it (R1.5, *raised, never lowered*). For an **automatic** size that is
now reversed where the margin is short. Beta 19, loading
`CR30-A4-420p-1page-Portrait-w11.0mm-Hexagonal`:

> *"If the auto-sizing of the strip and row indicators had worked (Size = auto)
> then the font size should have found a text size where the space left of the
> left margin would not have needed to be widened from 13.0mm to 14.0mm, as the
> warning says. ... Since size is set to auto, I would expect the label text
> size to be found where there is no warning (as long as size does not go below
> 7pt, as usual)."*

So the derivation in §R2 gains one step, and only for an automatic size:

```
  IF the size is AUTO and floor + band + 1 mm > margin_l asked for:
      walk the size down in 0.5 pt steps to AUTO_SHRINK_FLOOR_PT (7 pt)
      take the FIRST size for which floor + band + 1 mm <= margin_l asked for
      if none of them fits, change nothing          <- R1.5 then raises, as before
  band     = width of the widest row label at the size that came out of that
  ... the rest of §R2 unchanged
```

The size it settles on is recorded on `Geom.row_label_size_mm` and read back by
`raster.effective_row_label_size_mm`, which is the one function every reader of
the size comes through. That is what keeps the renderer, the band reservation
and the panel's ⓘ from describing different sheets.

Four things about it are deliberate.

1. **A typed size is never touched.** The margin rises for it exactly as §R2
   says. Capping a number somebody chose would be the app arguing with them,
   which is already this document's rule for the pitch cap.
2. **Nothing is committed unless it clears.** On a sheet where no size down to
   7 pt fits, a 12 mm clip border puts the floor at 12 mm on its own, so the
   margin must rise whatever the type does, and the size stays where it was.
   The first implementation did not do this: measured on a 12 mm band at a
   12 mm left margin, it walked 19.8 pt down to 7.0 pt while `margin_l` went to
   16.95 mm either way, so the reader lost legibility and kept the warning.
3. **The starting size is re-derived, never read back.** Any size settled on
   earlier is dropped from the geometry before anything is measured. Leaving it
   on made a second application measure the band at the SETTLED size, find that
   it already fitted, walk nothing, and return a geometry with the band still
   reserved for 16 pt and the size back at "auto", so the renderer would have
   drawn 19 pt into a 16 pt band. Caught by
   `tests/test_size_auto_fits_the_margin_it_was_given.py`, not by a driver.
4. **It narrows a stated consequence of §R2, in one range.** That section says
   *"A wider left margin than the labels need is spent between the labels and
   the patches, not on the labels. They stay where Clip put them."* That is
   still true of a margin WIDER than the labels need, and it is no longer true
   in the band where the margin is short and a smaller size clears it: there the
   label size, and so the label ink's position, depends on the left margin.
   `tests/test_the_clip_text_meets_the_row_labels.py` pins both halves.

**WHAT IT DOES ON HIS OWN CHART.** On
`CR30-A4-420p-1page-Portrait-w11.0mm-Hexagonal` at the 13.0 mm left margin the
preset asked for, "auto" settles at **16.0 pt**, the very size he said would
clear the warning, and `margin_l` stays at 13.0. Driven on screen and measured
off the rendered sheet: the patch block's left edge moves from 13.97 mm to
13.08 mm and the left-margin notice goes.

**AND THE COST IT USED TO CARRY IS GONE, BY HIS OWN INSTRUCTION.** Releasing
the left margin gives area-first a wider box to fill, so the patches grow in
both axes, and three Letter hexagonal presets then needed one sheet more than
their name promises (390 patches on two pages, 780 on three, 1170 on four;
measured, and reproduced again before this was written). That is why the fix
was held for eleven days. In the same comment that ruled on it he specified the
preset changes that remove the cost rather than accepting it, and with those in
place every one of the eight upright hexagonal CR30 charts prints the patch
count and page count its own name states. See `docs/beta8_open_items.md`
B8-265 for the ruling and B8-280 for the presets.

---

## §R9 · The stamp down the right edge is furniture too — ⏳ AWAITING CONFIRMATION

**Confirmed by:** *nobody yet.*

**The left margin is widened for its text and the right one never was.** §R1.5
raises `margin_l` to hold the row indicators. The settings stamp down the right
edge is the same kind of thing, text the app puts in a margin, but it is not
laid out by the engine at all: `workflow/tiff_metadata.py::_stamp_one` paints
it onto the finished raster, so it can move nothing, and when the paper is too
thin it is printed ACROSS the patches rather than dropped. That last part is
Knut's ruling of 2026-09-10 and it is right: *"the text must still be visible,
even if the patch area overlaps … the user must be given the chance to see that
something is wrong, and then adjust the margins"*.

Manual mode does give the user that chance, in red, with four levers. **Guided
has no margin boxes, no levers and no warning**, and shipped the overlapping
sheet in silence. Sebastian, 2026-09-20, on a Guided CR30 / A4 / hexagon chart:

> *"if i create the same thing in manual mode the warning gives hints how to
> solve this. but guided module should just work for the user without causing
> issues for the user"*

and, proposing the remedy himself:

> *"another thought would be to reduce the size of the font for the row label
> very slightly"* … *"the text size reductions, if you choose them as solution,
> should only be as much as really needed to avoid overlap, not more"*

with one condition on it:

> *"if the guided modes chart would fit fewer patches because of this
> (especially on A4 paper) i would consider it a regression"*

### §R9.1 · The rule

**When something will be stamped down the right edge, and the patch block would
be laid under it, and the row labels are drawn at an AUTOMATIC size, that size
walks down the same half-point grid §R8 uses until the block clears the stamp,
and no further.**

The reserve is one derivation, `text_edge_fit.side_stamp_reserve_mm`: the
page-edge distance ("Sides", pushed further in by the ruler helper markers, or a
clip band on that edge when it reaches further), plus the line's own width at
its floor, plus the guard the stamper keeps off the patches.
`chart_note_overlap` — the function that draws Manual's red warning — is
written in terms of it, so the layout's question and the panel's question
cannot be answered differently.

Four properties, three of them §R8's and for §R8's reasons:

1. **A typed size is never touched.** A Manual user who typed one keeps their
   size and keeps the red warning naming their own levers.
2. **Nothing is committed unless it clears.** Where no rung down to the 7 pt
   floor clears the stamp, the size stays where it was: losing legibility AND
   keeping the overlap is worse than keeping the overlap.
3. **Nothing is committed that moves the patch count**, in either direction.
   Fewer is Sebastian's regression; more would put the Guided capacity estimate
   (`ui/tabs/tab_chart.py::_engine_capacity`, which assembles its own kwargs and
   does not know whether a chart is stamped) out of step with the build.
4. **Area-first is excluded, because there the lever does nothing.** Under
   "Prioritise chart area, then fit patches to it" the margins are the law and
   the block fills the box exactly, so width freed on the left makes the
   PATCHES wider and hands the right edge nothing. Measured over the whole
   half-point grid on the reported chart: the right gap stayed between 5.01 and
   5.18 mm at every size from 20.0 pt to 7.0 pt, against a 7.06 mm reserve.

### §R9.2 · What it costs, measured

Over all **120 Guided instrument × paper × hexagon combinations**:

| | before | after |
|---|---|---|
| combinations whose stamp runs over the patches | **12** | **0** |
| combinations whose patch count changes | — | **0** |
| combinations whose row-label size changes | — | **12** |

The reported chart, CR30 / A4 / hexagon: **396 patches before and 396 after**,
row labels 17.79 pt to 15.50 pt. The reductions across the twelve run from
**0.84 pt (4.2 %)** to **3.29 pt (18.5 %)**, each one the first rung on the
half-point grid at which the app's own overlap check goes quiet. Of 164
built-in preset recipes, 188 geometry builds reached the walk and **none was
changed**: every eligible built-in already had room.

On the rendered sheet at 300 dpi, the stamp applied to a copy of the very same
raster and the two differenced — CR30 / A4 / hexagon:

| | before | after |
|---|---|---|
| stamp pixels laid on patch ink | **206** | **22** |
| paper the stamper finds for its line | **28 px** | **39 px** |
| what a line at the 7 pt floor needs | 32 px | 32 px |

The walk costs **+0.17 ms** on the geometry build it walks furthest on, and
nothing at all on a chart it does not touch.

### §R9.3 · What it does NOT fix

A flat-top honeycomb's points reach past the block's own rectangle, and
`tiff_metadata._detect_writable_band` finds its band by column DENSITY, so the
sparse apex columns are not counted as patch area. The stamp is therefore
placed a few pixels inside the outermost points on every honeycomb sheet,
whether or not it had room. Measured on the reported chart at every half-point
size from 17.5 pt down to 12.5 pt, the residue never falls below about 16
pixels and never rises above about 113 — it is a graze on the apexes, it does
not follow the label size, and no amount of walking removes it. It is a
separate, much smaller thing than the fault this section is about and it is
recorded rather than fixed.

### §R9.4 · The freed paper is spent as WHITE, not as type — ⏳ AWAITING CONFIRMATION

**Confirmed by:** *nobody yet.*

Sebastian judged the first before/after picture on 2026-09-21 and asked for one
change:

> *"it looks better now but i think could be even better. the comparison looks
> like the row labels size is a little smaller which is good but although it is
> not overlapping anymore the stamps font size became a tad bigger. I'd rather
> have the stamp size the same as before (so little smaller than now) but with
> a tiny gap to the patches."*

**He had read it correctly, and the mechanism is the one he guessed.** The note
is auto-sized from the paper beside it: `tiff_metadata.fit_rotated_line` starts
at `strip_w - the patch-side gap` and shrinks from there. So every pixel §R9
frees is taken by the TYPE, and the clearance stays where it was. Measured on
the reported chart, the stamper's own answer captured as it was called:

| | as shipped | §R9.1 alone | §R9.1 + §R9.4 |
|---|---|---|---|
| stamp size | **7.20 pt** | **8.88 pt** | **7.20 pt** |
| white between the patch ink and the stamp's ink | **-0.68 mm** | **-0.34 mm** | **+0.25 mm** |
| stamp pixels laid on patch ink | 206 | 22 | **0** |
| patches | 396 | 396 | 396 |

A negative figure means the stamp is printed over the patches. Note the middle
column: §R9.1 alone did not reach clear paper at all, because what it bought
went into the line's thickness.

**The rule.** `Geom.side_stamp_freed_mm` records what the walk gave up on the
left; `chart_creator._stamp_tiff_metadata` hands it to the stamper as a minimum
patch-side gap, which comes out of the line's own thickness rather than out of
the page-edge reserve. Two bounds, both load-bearing:

* **it can never take the line below `note_min_strip_px`**, the narrowest strip
  that still renders a legible line. A gap bought with an unreadable note is
  not the trade he asked for, and an uncapped gap does not merely shrink the
  line, it draws it outside its own canvas and the note vanishes.
* **it is 0.0 on every chart the walk did not touch**, so a chart whose right
  margin the USER chose is stamped exactly as it was. That bound is what keeps
  this to twelve charts instead of all of them: measured on a roomy sheet the
  note prints at **9.12 pt**, and holding every chart to the floor to give this
  one its gap would have cost 1.9 pt of type across the whole app.

**The gap is not a number anybody chose: it is the whole of what the paper
had.** 3 px, 0.254 mm, on the reported chart; 4 px, 0.339 mm, on the others.
The obvious precedent is the clearance the row-label band keeps on the other
side of the same sheet, and it was measured rather than quoted: 8 px, 0.677 mm
on this honeycomb (12 px, 1.016 mm on a rectangular CR30 chart, where the
apexes do not eat into it). **It is not matched, and it cannot be by this
lever**: walking the labels further down does not help, because
`tiff_metadata._stamp_one` caps the note's strip at 40 px whatever the margin,
so the patch-side anchor saturates 8 px above the legibility floor. Measured
rung by rung from 17.5 pt to 12.0 pt, the gap stops growing at 4 px and the
patch count is 396 throughout.

This also removes the residue §R9.3 recorded as unfixable on the reported
chart: at 0.25 mm of clearance the line no longer touches the apex points at
all, and the stamp's ink on patch ink goes from 206 pixels to **none**. §R9.3
still stands as a description of the mechanism, and a honeycomb the walk never
touches still carries it.

---

## §R10 · The row labels' own rotation

**The request is confirmed.**

**Confirmed by:** Basti, 2026-10-25.

Create Chart ▸ Manual ▸ Expert options gains a "Row indicators only" section
directly below "Strip indicators only", with a Rotation box offering the same
four choices as the strip letters' Rotation: 0°, 90°, 180° and 270°. It is
saved with Save as Defaults, in presets, in each run's and run type's stored
chart settings, in relayout recipes and in the chart sidecar
(`LayoutRecipe.row_indicator_rotation`), and its starting value for a new
chart is in Preferences ▸ Chart Layout ("Row label rotation", settings key
`row_indicator_rotation`). A recipe, preset or default without the key is 0°
and prints exactly what it printed before: the field is left out of
`to_dict` and of the build kwargs at 0, and the upright drawing code is
untouched.

### ⏳ Awaiting confirmation: how a turned row label is laid out

**Confirmed by:** *nobody yet.*

As built (`raster.row_label_band_mm`, `raster.effective_row_label_size_mm`,
`raster.render_pages`, `Geom.row_label_rotation`):

* **The band.** 0° and 180°: the widest label's text width, as before. 90°
  and 270°: the widest turned label's INK across the band (the text's
  height), measured off the very tiles the renderer pastes; plus §R1.2's 1 mm
  of air either way. On a CR30 A4 default the band is 9.47 mm upright and
  6.08 mm turned; on Knut's 100 x 150 mm preset 3.54 and 2.65 mm.
* **The floor, the margin and its warning** are §R1.3 / §R1.3a / §R1.5 /
  §R6 / §R7 / §R8 unchanged, fed with that band: the labels never come
  closer to the paper edge than the floor (Clip, the clip border's content
  under the 4.3.14 rule or the whole border under the old one, the helper
  markers), the margin is raised to hold the band, and the red warning
  quotes the band at its size.
* **The placement.** Every label is centred on its row; its ink ends at the
  same patch-side line as an upright label (1 mm before the patches, past a
  honeycomb's apex) and never starts before the floor.
* **The automatic size.** A turned label runs along its row, so "auto" caps
  its LENGTH (the widest two-character label) at 85 % of the row pitch,
  where upright it caps the height. A typed size is never capped; when it
  makes a turned label longer than its row, a red notice under "Measured
  from Preview" says so and names the three remedies.
* **No Left / Centered / Right.** For the strip letters the choice decides
  which end of a turned two-letter label stays on a fixed line at the
  patches. A row label's fixed line is the patch side ACROSS the band, and
  every turned label is the same width across it, so a choice there would
  change nothing. ALONG the row, top or bottom alignment would only move a
  label towards the boundary it shares with the next row, which makes it
  less clear which row it names; centred is the one position that belongs
  to its row unambiguously. So the choice is not offered (reasoned for Basti,
  who guessed it was not needed).
* **The preview and the print** are the same page image; the vector PDF
  carries the turned labels as rotated text runs at the same anchor.
* **Never fewer patches.** Every default recipe is 0°, so every count is
  unchanged (all 1,596 rows checked). A turned band is usually the narrower
  one, since it measures a label's height and not the two characters of its
  width, but with a tall, narrow face it need not be; turning is the user's
  own choice, and the margin warning reports whatever it costs.
