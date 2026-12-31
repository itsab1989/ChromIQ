# Per-target settings — specification

Issue #130. Source posts, in the order Knut listed them:

- [#issuecomment-5206901110](https://github.com/itsab1989/ChromIQ/issues/130#issuecomment-5206901110) — the consequence analysis
- [#issuecomment-5207570325](https://github.com/itsab1989/ChromIQ/issues/130#issuecomment-5207570325) — Knut's rulings on it (beta.157)

> **These specifications are binding.** Knut, 2026-08-06: *"These must always be
> consulted on changing code so that behaviour defined is not violated. And if
> faults are found that do not match with the specification [it] must be
> reviewed and approved."* So: read the relevant document before changing code
> in the area it covers, and if you find behaviour that contradicts it, **report
> it and get the change approved** rather than quietly correcting one side to
> match the other.

**Status: specification COMPLETE and IMPLEMENTED for every tab in scope.**

> ⚠ **This line was stale for fifty betas, and a stale status line is worse than
> none.** It said Measure, Build Profile and Calibration & Profiling were *"not
> yet"* implemented long after they had been built and tested before 4.0.0, and
> on 2026-08-14 it was quoted back at Knut as the reason his Measure settings
> did not stick. His answer: *"you are again not comparing later versions of the
> software with the specification and looking at momentary snapshots at a time
> when that was true … Re-assess again to the 4.0.0 release for this specific
> feature, which then has been implemented and tested."* He was right — the
> store is `workflow/per_target_settings.py`, and the Measure tab's
> `save_target_settings` / `load_target_settings` have been wired since well
> before 4.0.0. **Check the code, not this line.** What was genuinely missing
> was one event, W8 (see §3), not the feature.

Everything
below is either Knut's ruling quoted, or a consequence of one. The last two
open questions were answered on 2026-08-06 (§9); the next step is the test plan
in §8, then the build.

---

## 0. The problem, in his words

> *"It is important that all parameters that are not global … are stored when
> creating a chart. If some settings are saved and other not, then it is very
> confusing for a user when settings he never set for a run … suddenly change,
> and when the user wants to reproduce a chart or a profile build, he will not
> get the same result … having fields change randomly because some other
> run-specification changed something is similar to a global parameter in a
> programming code where several actors can change that parameter, but not know
> when or where."*

That last sentence is the specification. A per-target setting must have exactly
one writer — the target it belongs to — and it must never be written by the act
of looking at a different target.

**One third of it already exists.** A chart writes its own settings into
`<stem>.channels.json` and reads them back; that is what Restore Used Chart and
a re-opened project rely on. What is missing is that the tab does not consult it
when the *selection* changes — it keeps whatever is on screen. So the mechanism
is built. What changes is **when it is read and written**, and **which fields it
covers**. Build Profile, Calibration & Profiling and Measure have no such store
at all, and that is new work.

---

## 1. Global or per target — the dividing line

Knut's rule: *"everything that describes this chart or this measurement becomes
per run; everything that describes your setup stays global"* — with his
correction that it must be **all** of them, not a selection.

### 1.1 Stays global

| Setting | Why |
|---|---|
| Printer profile project name | it names the project, not one run |
| the preset selector itself | it is a way of *loading* settings, not a setting |
| ArgyllCMS binary path, language, appearance, sounds | your installation |
| Preferences → everything | your setup |
| the instrument and paper **defaults** in Preferences | the seed for a new target, not the target's own value |


#### ⏳ Awaiting confirmation: M0, M1 and M2 from one scan is global; "Build from" is the run's own (2026-11-15)

**Confirmed by:** *nobody yet.*

*Changed 2026-12-29 (4.3.138): no Beta option any more, see `i1pro2_dual_scan.md` section 32.*

Preferences ▸ Measurement ▸ "Save M0, M1 and M2" ▸ "X-Rite i1Pro 3:"
(`i1pro3_conditions_beta`, "Always" where nothing is stored) describes your equipment, like the
ruler check, so it is global and read at every Start. Build Profile's "Build
from" describes the measurement, so it is the run's own:
`meta.profile_settings["build_from_condition"]` ("" = as measured), written
only while "Build from" is there to be seen (the measurement has readings in
another condition, or M1 / M2 is chosen) and carried back unchanged otherwise, so no
target's `meta.json` changes because the setting exists.

#### ⏳ Awaiting confirmation: "Build from" in presets and Save as Defaults (M0/M1/M2 Beta, 2026-11-15)

**Confirmed by:** *nobody yet.* The rule itself is Basti's (Basti, 2026-11-15, relayed by the coordinator); what awaits his confirmation is the behaviour as built and described here.

Basti: "Build from" is part of presets and Save as Defaults, and is ignored
when the Beta is off.

*Changed 2026-12-29 (4.3.138): "Beta on" below reads "the row is shown" (the measurement has
readings in another condition, or M1 / M2 is chosen), "Beta off" reads "it is not shown". No
setting is asked, so nobody who measures with another instrument gets the key.*

* **Beta on.** A Manual preset stores it (`build_from_condition`, "" = as
  measured) and applying the preset sets it; a preset without the key leaves
  the choice as it is. Save as Defaults, in Guided or Manual, stores it as
  `colprof_build_from_condition`: one value, as the row is one row for both.
  A target that has no stored value, and "none" in the preset list, take
  that default.
* **Beta off.** Never written into a preset or a default, never applied from
  one; a value left from a day the Beta was on stays where it is, unread.
  Off is exactly today's behaviour.
* **A value with no readings for this run** (a default of M1 on a run measured
  without the Beta, or with another instrument) is not replaced silently: it
  is shown chosen and greyed with its reason, and Build is refused until
  another condition is chosen.
* Tests: `tests/test_i1pro3_conditions_owner_rulings.py`.

#### ⏳ Awaiting confirmation: what the round button under a chart preview hides is global (2026-12-29, 4.3.135)

**Confirmed by:** *nobody yet.*

On Create Chart the round button in the lower right corner of the preview
hides "Measured from Preview" and "Chart layout information"
(`preview_details_collapsed`, since 4.3.36). On Measure it hides the strip
reading times and nothing else (`measure_strip_times_hidden`, the owner,
2026-12-30). Both are a view choice of the window: open by default, remembered
in the app's settings, the same for every module and run type, never part of a
target, a preset or Save as Defaults.

On Measure:

* the box on the left, the settings line, "Live preview", the log, the page
  row with the auto-save note and every warning stay in view either way;
* one choice for the upright and the turned chart. The chevron points where the
  times go: down and up while they stand under the chart, right and left while
  they stand beside the turned one;
* the button is there while it has something to hide: from the moment the
  first strip is asked for where strips are read by hand (the bars have their
  room from then, so the chart does not move with the first strip), and as long as bars stand on the page.
  Never before that, patch by patch, for the instruments without bars, in
  Import without bars, or with the reading speed switched off in Preferences;
* where the two round buttons stand: the confirmed section below;
* no badge: the verdict on the last strip stands in the box;
* a click sends nothing to the instrument and leaves the keyboard where it is;
* up to 4.3.140 the button also hid the verdict and the auto-save note
  (`measure_details_collapsed`). That value is no longer read, so nothing stays
  hidden from then.

Create Chart's badge has the app's accents: green ("Margins: OK") and magenta
(the number of warnings); the grey badge for notes stays grey. Neutral has no hues and says it with the glyph.

Tests: `tests/test_4435_measure_fold.py`, `tests/test_preview_details_fold.py`.

#### ⏳ Awaiting confirmation: the chart shown turned is a view choice (2026-12-30)

**Confirmed by:** *nobody yet.*

A second round button in the corner of the preview, on Measure and on Create
Chart, shows the chart turned by a quarter turn, and back. The choice is kept
in the app's settings, four values, all off by default (upright, as before):
`measure_chart_turned_portrait`, `measure_chart_turned_landscape`,
`create_chart_turned_portrait`, `create_chart_turned_landscape`. The page's
format decides which one applies. Like the round button that hides the
details, it is never part of a target, a preset or Save as Defaults. What the
turned view shows: `chart_load_and_generate_paths.md`.

Tests: `tests/test_the_turned_view_of_a_chart.py`.

#### ✅ Confirmed behaviour: where the strip reading times stand, and their words (2026-12-30, 2026-12-31)

**Confirmed by:** Sebastian, 2026-12-30; the places of the words and the gap
beside the sheet: Sebastian, 2026-12-31.

The bars stand inside the preview, without a frame: under the upright sheet,
beside the turned one. Beside them, or in a line of their own where the sheet
is too wide, stand short words: "Reading times"; in a dual scan which pass the
bars show ("Pass 2 (UV light)") and what the small 1 means ("1 = pass 1
(lamp)"). How many patches a strip has is in the hint.

* Under the upright sheet the newest time has 6 pt of air below the sheet, and
  the lowest sign (the small 1, the ✕) stays 3 pt above the preview's lower
  line. The chart gives up nothing for it.
* The shortest good time ("min 4.4 s") stands right of its thin line. Where a
  wide sheet leaves no room for it or for the title, both stand in the line of
  their own under the bars ("Reading times · min 4.4 s"): it is never left out.
* Beside the turned sheet the words, the shortest good time and the bars start
  at one left edge; a line that is too long starts further left. The times end
  at one right edge, so that their decimal points stand in a column; the " s"
  of the bold one stands outside it.
* The sheet keeps the same small gap (10 pt) left and right in every state,
  with and without bars, upright and turned. The same gap stands on Create
  Chart and Print Chart (`TiffPreview.GAP`, the one place; Sebastian,
  2026-12-31): only the picture on screen, never the file or the print. The
  turned sheet on Create Chart keeps its larger room for the names of the
  edges; a picture to zoom into (soft proof) uses the whole area.

* The round buttons stand in the lower right corner of the preview, as far
  from both edges as the button at the top right from its own, on Measure and
  on Create Chart, in both views, with the times shown, hidden or not there:
  they never move. The button that turns the chart is the outer one, the one
  that hides something stands left of it, a badge left of both (Sebastian,
  2026-12-31). Nothing lies under them: on a wide sheet the bars stand above
  them and the line of words beside them, for which the sheet gives up a
  little of its height.

#### ✅ Confirmed behaviour: when the place for the reading times comes, and which bars stay (2026-12-31)

**Confirmed by:** Sebastian, 2026-12-31.

* The place comes when the first strip is asked for, together with "Read strip"
  in the box, not at START: connecting and calibrating do not move the chart. It
  stays until the bars go. Until a strip of the page is read it shows what it is
  for: the empty grey band, its thin line and the shortest good time if the
  number of patches in a strip is known, and the words; in a dual scan those of
  the pass that is being read. No time is made up, and the hint says "No strip
  read yet". With the bars hidden no place is kept.
* When a chart read in part is continued, with the strips that are left or patch
  by patch, the bars of the strips read before stay, from START on; a dual scan
  keeps both passes. This changes the older rule (Knut, #131: every start of a
  measurement clears the reading times) for continued measurements only. START
  over, and a chart read in full, also when it is refined, still begin without
  bars.
* Never a bar that is not this measurement's: the times are kept in memory only,
  so after a restart of ChromIQ there are none; another chart, run, run type or
  dated verification clears them; the times of a session that ended with
  "Discard and stop" are gone when the chart is continued.
* The pace summary at the end counts the strips of its own session only.

Tests: `tests/test_4435_bars_by_hand_only.py`.

#### ⏳ Awaiting confirmation: the strip reading times are bars (2026-12-29, 4.3.135)

**Confirmed by:** *nobody yet.*

Under the preview every strip read in this session has one bar, under the
strip it belongs to:

* its height is its reading time against the shortest good time of that strip
  (twice that time is the full height); a thin line across all strips marks
  the shortest good time. The time is written beside the line where all
  strips of the page have the same; without a limit the bars are grey and
  there is no line;
* its colour is the colour the verdict line had for that strip: green (good),
  amber (close to the limit, or failed for a reason other than speed) or
  magenta (too fast). In Light the line's green and amber are darkened, as
  text; bars, ✕ and badge keep the plain accents. The verdict and the limit
  are kept when the strip is
  read and never worked out a second time;
* Neutral has no hues: dark bars for the newest strip and for one that was
  too fast or failed, quiet ones for the rest, and the hint names no colours;
* an ✕ under a bar, and nothing else, says that reading the strip failed. A
  strip that was too fast but kept is a hollow bar, under the upright and
  beside the turned chart (up to 4.3.140 it was filled where the bars were
  narrower than 7 px; now only below 4 px, where an outline has no inside);
* where the bars stand and what is written beside them: the confirmed section
  above. Every word and number round the bars has one size (12 px) and one
  quiet ink with at least 4.5:1; only the newest time is bold. A long word
  group breaks before its bracket, never inside it
  (`tests/test_the_words_beside_the_strip_times.py`);
* the newest strip's time stands above its bar, always; the others' too where
  all of them have room. The hint lists the time of every strip;
* the panel always has the same height, so nothing in it can change the size
  of the chart;
* only strips read by hand have bars (`workflow/hand_strips.py`, the one place
  that decides). Never the i1iO table, the SpectroScan, the i1iSis, the
  Barbieri, the CR30 or the FD-9, nor patch by patch. Which bars stay when a
  measurement goes on: the confirmed section above. Where there is no bar to
  hide, there is no round button;
* the dual scan: `i1pro2_dual_scan.md` 31.10.
* a strip and its bar highlight each other (4.3.138). Pointer over a strip in
  the chart, or anywhere in a bar's column: that bar is in full colour with its
  time in bold, also where there was no room for it (the newest's time gives
  way if they would touch); the other bars step back; the strip has a fine
  outline, dark with a light edge, in every appearance. Never a tint and no
  accent: the patches' colours stay true, and green, amber and magenta mean a
  verdict. While a strip can be clicked, the pointer over it shows the click's
  own frame, as before, and no second one. A strip without a time is only
  outlined. It ends as the pointer leaves, with the page, and with the bars.
  Nothing moves, there is no click on a bar, and nothing is sent to the
  instrument.

Tests: `tests/test_strip_times_panel.py`, `tests/test_4435_strip_time_bars.py`,
`tests/test_4435_bars_by_hand_only.py`,
`tests/test_4438_strip_and_bar_together.py`.

#### ⏳ Awaiting confirmation: the ruler check is global (2026-11-14)

**Confirmed by:** *nobody yet.*

Preferences ▸ Beta ▸ "X-Rite i1Pro 2 and i1Pro 3: check each strip with the
ruler (beta)" (`ruler_check_beta`, off by default) describes your equipment
(an instrument with its striped ruler), like the instrument lights, so it is
global by this section and read at every Start. No target's `meta.json`
changes with it.

#### ⏳ Awaiting confirmation: the margin tolerance is global (2026-11-16)

**Confirmed by:** *nobody yet.*

Preferences ▸ Beta ▸ "X-Rite i1Pro 2: keep a strip refused only because of
the paper margin (beta)" (`margin_tolerance_beta`, off by default) works with
the ruler check and describes the same equipment, so it is global by this
section and read at every Start. No target's `meta.json` changes with it.

### 1.2 Becomes per target

| Group | Where it lives today |
|---|---|
| every targen control (`-f`, `-B`, `-g`, `-s`, `-m`, …) | partly in `.channels.json` |
| every printtarg control (`-i`, `-p`, `-h`, `-P`, `-L`, …) | partly in `.channels.json` |
| the ChromIQ engine on/off, and its whole layout recipe | in `.channels.json` |
| **sheet text, its inserts, the clip border and its text** | in the recipe — Knut's own example |
| bit depth, compression, PDF export, stamp checkbox | partly |
| Auto patch count on/off, page count | partly |
| Build Profile: quality, algorithm, gamut settings, `-D`, manufacturer/model/copyright | **nowhere** |
| Calibration & Profiling: the printcal and applycal panels | **nowhere** |
| **Measure: patch-by-patch, `-T`, resume, skip calibration, and the rest of the Measure panel** | **nowhere** |

That last row is Knut's ruling on §4 below: *"measure tab must be included."*

### 1.2a ⏳ Awaiting confirmation: target information is the run's own (4.3.94)

**Confirmed by:** *nobody yet.* Built 2026-12-05 (forum post 150610; way D stage 1, chosen by the owner).

| What | Where it lives | Load / write |
|---|---|---|
| Printer, Inks used, Paper brand / type, Media / resolution | the target's `create_chart_ui["target_info"]` (a run, a verification, the calibration), written only when any field is filled | the §2 / §3 events of `create_chart_ui`; a record without it opens EMPTY (§4, never the previous run's values); a New run and a duplicate carry it with `create_chart_ui` |
| the same, as the chart was made | the chart's `.channels.json` → `target_info`, written at Generate only when any field is filled | §2.2: the chart wins; a chart that has it replaces the fields, a chart without it (every chart before 4.3.94) leaves them (the Chart Notes rule, T4.1 / T4.2) |
| user presets | the preset's `target_info`, saved only when any field is filled | loaded only when the preset has the key, so a preset saved with the fields empty never empties a run's |
| Save as Defaults, Restore Factory Defaults | **not** saved as a default; Restore Factory Defaults empties the four fields on screen and never touches a run | like the Chart Notes |
| the entries typed before | global, AppSettings `target_info_history` (15 per field, newest first) | §1.1, "your setup"; forgetting one (× or Delete in the open list) edits only that list, never a run, chart or preset |
| a run with nothing typed | the four fields open EMPTY; nothing is filled in automatically and nothing is written to `meta.json` until the person types or picks a value | **no link to Print Chart** (Basti, 2026-12-05): nothing reads the Print Chart tab or a run's `print_settings` (§5a); the Media list offers the driver media of the printer chosen in this group's own Printer field |
| Guided | the fields are not shown and a Guided chart does not carry them | the group is Manual only (Basti, 2026-12-05) |

### 1.3 ⏳ Awaiting confirmation: one setting belongs to the PROJECT (4.3.5 beta 2)

**Confirmed by:** *nobody yet.*

Basti, 2026-10-13: how a PostScript printer gets the chart through the macOS
print dialog ("Print like": "Photoshop (Photoshop Manages Colors)" or "Preview
and most other apps") belongs to the **project**, not only to a run, because
the calibration is the first step and the profiling runs follow it. It is the
first setting with this scope, between §1.1 (your setup) and §1.2 (one
target), and it is not a per-target setting in the sense of §2 and §3: no tab
loads or writes it on activation.

| | Rule, as built | Where |
|---|---|---|
| stored | `project.json`, `print_settings["postscript"]` (`device` / `macos`) | `ProjectManifest.print_settings`, `Project.print_setting` / `set_print_setting` |
| written | once, by the answer to M-PRINT-PS-ASK: after the macOS print dialog closes with Print on a PostScript printer, at the first print where no choice applies yet, whatever the chart (calibration, profiling, verification). Nothing else writes it | `tab_print._ask_ps_form`, `_store_ps_project_form` |
| read by the calibration | always (the calibration has no choice of its own and no row) | `tab_print._ps_form_stored` |
| read by a run | when the run has no choice of its own and no parent run with one | `tab_print._ps_form_stored` |
| a run's own choice | the row on the Print Chart tab, written to the run's `meta.json` (`print_settings["postscript"]`) like the tab's other print choices (§3); it overrides the project's for that run and its verification charts, and leaves the project's alone | `tab_print._store_ps_form` |
| a refined run | its parent's own choice, up the chain, before the project's | `tab_print._ps_run_own_form` |

§2.0's rule (one target live at a time, nothing written to a target the user
is not looking at) is kept: the project-level write happens only on the answer
to the question, for the project that is open. Open point for confirmation:
there is no control that changes the project's choice later (only a run's own,
by its row).

**S1.1** The list of per-target widgets is generated from `_manual_widgets` and
the equivalent registry on each in-scope tab, never hand-written, so a parameter
added to `parameters.yaml` cannot be forgotten.

### 1.4 ⏳ Awaiting confirmation: the FD-9's two Measure settings (Beta, PR #213)

**Confirmed by:** *nobody yet.*

The Konica Minolta FD-9 (written and contributed by lessbones; Preferences >
Beta, off by default) adds two Measure controls: the measurement condition
(M0 / M1 / M2) and Resume. They are stored per target, as `fd9_condition` and
`fd9_resume` in the target's `meta.json`, **only for an FD-9 chart and only
while FD-9 support is on** (`workflow/measure_settings.py` `FD9_CONTROLS`).
For every other chart, and for every chart with FD-9 support off, the record
is exactly what 4.3.21 wrote, so no target's `meta.json` changes because of
the FD-9. A record that carries the keys is read back when the FD-9 controls
exist and is otherwise left as it is, never reported as unknown. Restore
Defaults puts the condition back to M1 and unticks Resume.

Global, not per target (AppSettings): the FD-9 network address (`fd9_host`,
"FD-9 setup…"). Width, height and the two gaps now use the ordinary layout
recipe and Chart Layout presets. Earlier equal-gap recipes are still read; a
shared-control recipe records explicit zeros and distinct gaps. Save as
Defaults with the FD-9 chosen still writes `chart_fd9_patch_mm`,
`chart_fd9_patch_h_mm` and `chart_fd9_gap_mm`, and since 4.3.24 also
`chart_fd9_strip_gap_mm`. When they are stored (also from 4.3.22 or 4.3.23),
they are Guided's FD-9 sizes, ahead of the FD-9's Chart Layout preset,
because what a person saved comes first; the Beta (i) says so. With none
stored, Guided uses the preset.
Pages uses the existing per-target page setting, without an FD-9 override.

---

### 1.5 ⏳ Awaiting confirmation: an i1iO target with the Beta off (2026-11-13)

**Confirmed by:** *nobody yet.*

The i1iO table Beta adds no per-target key. A target whose Guided block names
the i1iO (`IO2`) and is opened with i1iO support off keeps that block as
stored: the tab cannot show the i1iO, so it neither puts the instrument nor
its sheet on screen, and the carry rules shared with the FD-9
(`workflow/beta_chart_carry.py`) put the stored values back when the target is
written, so an untouched target's `meta.json` stays byte-identical. A value
the user changes is the user's and is written; a Generate makes the target
the chart that is really there. Guided's Save as Defaults naming the i1iO is
read as none (instrument and sheet) while the option is off
(`tests/test_i1io_off_stale_project.py`, `tests/test_i1io_off_changes_nothing.py`).

### 1.6 ⏳ Awaiting confirmation: an i1iSis target with the Beta off (2026-11-14)

**Confirmed by:** *nobody yet.*

The i1iSis chart Beta (`isis_chart_support.md`) adds no per-target key of
its own beyond the Guided row's `isis_model` and `isis_notes_band` (written
only for an i1iSis row) and the recipe's `isis_*` fields (written only for an
"XRISIS" recipe that differs from the default). A target made with the Beta
on and opened with it off follows §1.5's carry rules for the i1iO exactly
(`workflow.isis.support.off_snapshot`, `workflow.beta_chart_carry`): its
`meta.json` stays byte-identical until the user changes something, a change
the user makes is kept, and a chart generated into it leaves no i1iSis trace
(`tests/test_isis_off_stale_project.py`). A stored `isis` (the removed
printtarg entry) reads as no instrument (i1Pro, A4) and is written back only
when the person saves (`tests/test_a_removed_instrument_reads_as_none.py`).

### 1.7 ⏳ Awaiting confirmation: the page-output Beta (2026-11-16, #215)

**Confirmed by:** *nobody yet.*

Preferences ▸ Beta ▸ "Custom page size in inches or pixels, and high
resolution" (`page_output_beta`, off by default, restart to apply) is global:
it says what the panel offers. What a chart is made with is the target's own,
inside the layout recipe it already stores: the paper code (fractions kept),
`page_size` and `tiff_res_unit`, each written only when used. Preferences
writes the switch's key only when it differs from the store, so closing
Preferences with OK leaves no new key for anyone who never ticks it. A target
made with the Beta and opened without it keeps its stored values: the panel
holds them (`ui/dialogs/page_output_panel.py`) until the person changes the
paper, the size or the resolution, so `meta.json` stays byte-identical
through the open (driven on screen).

### 1.8 ⏳ Awaiting confirmation: the page-output Beta's "Units" choice (2026-11-17)

**Confirmed by:** *nobody yet.*

With the Beta on, Create Chart > Manual has one "Units" combobox under Paper
(millimetres, inches, pixels for the page size only). It is a PERSONAL
preference, global like the switch itself: AppSettings `page_output_units`
("mm" by default), written when the person changes the combobox and read
when the panel is built. It is not part of a target, a preset, a chart or
`meta.json`: every length is stored in millimetres whatever unit is shown,
and the page size keeps the stored form of 4.3.43 (paper code, `page_size`,
`tiff_res_unit`). A preset saved with inches chosen is the preset saved with
millimetres chosen, byte for byte, and a length typed in inches (0.25 in,
6.35 mm) is kept exactly by the preset, the target and Save as Defaults
whichever unit is shown when it is loaded again (`tests/test_units_choice.py`).
Opening a chart whose page is stored in pixels (or inches) SHOWS that unit
for that chart without writing `page_output_units`. The patch set editor's
hidden copy of the panel has no Units choice.

### 1.9 ⏳ Awaiting confirmation: the i1iO table's own "-p" default (4.3.45, Beta on)

**Confirmed by:** *nobody yet.*

The owner, 2026-11-18: *"patch by patch being default is ok but the user should be able to
disable the patch by patch option to try strip reading and if it works save it as default for
the device"*. "Patch-by-patch mode (-p)" stays a per-target Measure setting (§1.2); the table
gets a saved default of its OWN, beside the hand instruments' (`measure_patch_by_patch`,
`manual2_chartread_pbp`) and the CR30's lock, so none overwrites another.

| rank | where "-p" comes from when a table chart is loaded | |
|---|---|---|
| 1 | the target's own stored value (§4 S1-S3: a target with settings opens on its own) | per target |
| 2 | the table's saved default (`i1io_table_patch_by_patch`): Save as Defaults with a table chart loaded, the offer after a clean strip measurement, or Preferences > Beta | per computer |
| 3 | ticked (patch by patch) | factory |

* The table's default fills only what §4 lets a saved default fill (S4, S5, S8, and a target
  whose stored settings carry no "-p"); it never overrides a target's own value (§4c D-2).
* Save as Defaults with a table chart loaded writes the table's default; the hand instruments'
  "-p" defaults keep the person's own value, which is held aside while a table chart is loaded
  (and comes back with the next hand chart). A CR30 chart keeps its lock and its own value.
* The offer ("Reading rows as strips worked for this chart. Make it the default for the
  table?", M-I1IO-DRIVE-STRIP-DEFAULT-OFFER, proposed) comes only after a complete table
  measurement read as strips with no failed, skipped or re-read row, no row read patch by patch
  instead, no Stop and no problem report, while the table's default is still patch by patch;
  "Not now" is remembered and it is not offered again.
* Beta off: none of this is read or written.

### 1.10 ⏳ Awaiting confirmation: the frame for camera photos (2026-12-11, #223)

**Confirmed by:** *nobody yet.*

Preferences ▸ Beta ▸ "Frame for camera photos (beta)" (`camera_frame_beta`,
off by default, restart to apply) (since 4.3.108 part of the one switch Preferences ▸ Beta ▸ "Camera profiles (beta)", `camera_profiles_beta`, `workflow.camera_beta`; Basti, 2026-12-14) is global: it says whether Create Chart ▸
Manual offers the choice. The choice itself, "Frame for camera photos" (Off,
Measured edge patches, white and black, Measured edge patches with greys), is
part of the target's layout recipe like every layout option: `edge_frame`
(`measured`, `greys`), written only when it is not Off, so every recipe without a frame is stored exactly as
before. "Centre cross of white and black patches" (added the same day) is
stored the same way: `centre_cross`, written only when ticked. It is kept by Save as Defaults, in presets, in the target's stored
Create Chart state and in the chart's own `.channels.json`. With the Beta
off the panel shows nothing, a stored frame is kept untouched, and Generate
refuses to draw a chart that has one, or a centre cross
(M-EDGE-FRAME-PARTS), rather than draw it without them. The patch set editor
never adds a second frame or cross: a chart loaded there has them in its grid
already
(`tests/test_camera_frame_beta.py`).

*Changed 2026-12-13 for 4.3.106, Basti's ruling: "the guide says that choosing
a frame automatically chooses the layout engine. i would rather not have it
offered in printtarg at all". It replaces his ruling of 2026-12-11 ("the frame
should work with only our layout engine anyway"), under which choosing a frame
or the cross ticked "Use the ChromIQ layout engine instead of printtarg" and
held it ticked.* Now the group "Camera and scanner targets" is shown only while
that box is ticked, or for an instrument only the engine lays out (the CR30,
FD-9, i1iO, i1iSis, Barbieri); choosing a frame never ticks the box. A person
unticking the box while a frame or the cross is chosen sets both to Off, with
a log line (M-EDGE-FRAME-PARTS). A frame or cross stored with the box unticked
(a target's stored Create Chart state, a preset, Save as Defaults) loads as
Off once the load is over, with a log line, and the box keeps the stored value;
a printtarg-only instrument (the DTP strip readers) never offers them; a frame stored
with the box ticked loads as before (`tests/test_4406_frame_only_with_the_engine.py`).

### 1.11 ⏳ Awaiting confirmation: a printer profile measured with a camera (Beta, 4.3.107)

**Confirmed by:** *nobody yet.*

* **Global**, like every scanner window setting: the switch
  `camera_printer_beta` (Preferences > Beta, latched at start-up) (since 4.3.108 part of the one switch Preferences ▸ Beta ▸ "Camera profiles (beta)", `camera_profiles_beta`, `workflow.camera_beta`; Basti, 2026-12-14) and
  "Light on the chart" (`camera_printer_light`, saved when it is chosen).
* **The two camera entries use the window's two existing buckets**: step 1
  the scanner bucket that entries 1 and 2 share (set up with entry 2's
  measuring-instrument settings), step 2 the printer bucket of entry 3. The
  entry last chosen is remembered in its bucket; with the Beta off a
  remembered camera entry reads as the Custom state (nothing chosen).
* **Per target, nothing new.** What belongs to a run is written into the run
  (its `camera/` folder, its `.ti3`, `<name>.camera.json`), never into a
  per-target setting.

### 1.12 ⏳ Awaiting confirmation: how long the strips of an i1Pro 3 Plus chart may be (4.3.131)

**Confirmed by:** *nobody yet.*

Sebastian approved the plan on 2026-12-26 (*"yes to both, usual workflow, but
already in 131"*: longer strips for new charts, and the warning at the matching
length). That approves building it. What was built has not been confirmed, and no
strip of this length has been read with a real i1Pro 3 Plus for it.

* **The number.** The long ruler takes a scan of 515 mm (Knut, 2026-09-17;
  `instruments.P3_XL_RULER_MM`, unchanged). The instrument needs 20 mm before the
  first and 20 mm after the last patch (printtarg.c), so patches and spacers may
  take 475 mm (`P3_STRIP_MAX_MM`). It is the reckoning that gives the i1Pro its
  240 mm (260 - 10 - 10).
* **The warning.** "Strip length limit" (Preferences, Instrument Limits) is
  compared with the strip without its run-up, for every instrument. The built-in
  value for the i1Pro 3 Plus is therefore 475 mm, no longer 515. A value a person
  stored stays. It is global, and it lays nothing out.
* **The layout is the target's own.** What "auto" at "Max strip length" stands for
  on an i1Pro 3 Plus chart is part of its layout recipe: `auto_strip_mm`, written
  only for that instrument. A chart begun from 4.3.131 on carries 475. **Absent
  means before: 220 mm**, so a chart, run, preset or saved default of an earlier
  version is laid out as it was, also after an edit and a new save, and a new run
  seeded from an old one (§4a) keeps its 220 too.
* **One answer for every way Manual comes to the instrument.** A record may hold
  the Guided row, the recipe, the parameter rows, or only some of them, and
  Manual's layout may have stood on another instrument. Where the panel or Guided
  has no value of its own (it follows the other mode or -i, opens on saved
  defaults, or the layout engine is ticked on), it takes the target's
  (`_strip_of_target`), absent = 220, never the defaults' and never "a chart begun
  now". The same for a chart drawn by printtarg in a target with nothing stored.
* **20 mm of bare paper after a longer strip.** "auto" on such a chart is
  max(220, min(475, paper height - where the strip begins - 20)) mm
  (`geometry._longest_strip`), with "Prioritise patch size" and in Guided. It
  limits only what a strip gains over 4.3.130: no sheet holds fewer patches than
  before, no margin changes and nothing is moved. A strip that keeps its 220 mm ends
  where it did (14 mm above the edge on A4 landscape). A patch area aligned to the
  middle or the bottom, or a chart offset, is the person's own choice and can put
  the strip lower. The paper before the strip comes from the top margin (§1.13).
* **ChromIQ does not warn about its own default.** Guided puts a strip on the middle
  of the page, so a longer one begins higher. In a layout whose margins nobody chose
  (Guided's: centred, at the base margin) a strip that becomes longer than 220 mm
  therefore begins no higher than the "Top" of its sheet's row in Instrument Limits,
  and its length is max(220, min(475, paper height - that Top - 20)) mm
  (`geometry._long_strip_top`). A sheet where nothing is gained that way is the sheet
  of 4.3.130, place included. The SHIPPED row counts, not one the person changed:
  Guided does not read Preferences (§1.13), and a chart must not come out differently
  because the number for a message was changed. If the person's own row is higher,
  the message comes, as before; it is their number.
* **Guided** has no control for it and stores it in its row
  (`guided.auto_strip_mm`), Save as Defaults in `chart_auto_strip_mm`; both absent
  in an older store, which means 220 there as well.
* **Nothing else listens to it.** A typed length, "Don't cap strip length" and
  "Prioritise chart area" decide as before; printtarg's own layout keeps
  ArgyllCMS's 220 mm unless its "-P" is ticked; imported pages are drawn again
  with the whole 515 mm, as before.
* **The way out of an old 220:** in Manual, type the length at "Max strip length":
  paper height - top margin - 20 mm, never more than 475. Only "auto" keeps the 20 mm
  after the strip by itself. On A3 portrait: untick and tick "Use instrument margins"
  (Top 33), type 367: 16 patches a strip instead of 9, 33 mm free after it. Typing 475
  there leaves 11 mm (13 mm with the old Top of 9, where the letters stay on the patches). For
  new charts, from defaults saved before 4.3.131: choose another instrument, Save
  as Defaults, start ChromIQ again, choose the i1Pro 3 Plus, Save as Defaults.

(`tests/test_the_i1pro3plus_strips_use_the_long_ruler.py`)

### 1.13 ⏳ Awaiting confirmation: the top margin of i1Pro and i1Pro 3 Plus charts on larger sheets (4.3.131)

**Confirmed by:** *nobody yet.*

Sebastian chose the way on 2026-12-26: the default margins table, not a rule in
the layout engine, because the point of the margins is that a person can choose
another solution, for example smaller letters moved out of the way and a small top
margin. The same day he agreed to these margins and to the patches they cost (*"yes,
losing two rows on those five sheets is fine"*): one row a page on most of these
sheets, two on A2 landscape and Tabloid portrait (i1Pro) and on A3+ portrait, A3+
landscape and Legal portrait (i1Pro 3 Plus), with "Prioritise chart area". The rest
of this section waits for confirmation.
Those counts are with the clip border. Without it three more sheets lose two rows:
A3+ landscape (1972 -> 1856) and Legal portrait (864 -> 816) on the i1Pro and A2
landscape (792 -> 720) on the i1Pro 3 Plus. He agreed to these too, on 2026-12-27.

* **The rows.** Preferences > Instrument Limits, i1Pro and i1Pro 3+, every sheet but
  A4, Letter, A3 landscape and Tabloid landscape: Top 22 mm (i1Pro) and 33 mm
  (i1Pro 3+) instead of 9. Left, Right and Bottom stay 9, and the four sheets named
  keep the margins of the scanning ruler. One place: `core.settings._I1_LETTERS_TOP`,
  with the derivation (lowest ink of a strip letter + the clear paper printtarg.c
  keeps before a strip, 10 and 20 mm).
* **A stored table** is brought along once (schema 40), and only in rows that are
  still 9 / 9 / 9 / 9 and hold no "ruler" of their own. A changed row stays.
* **Saved charts keep their numbers** (§2 and IM-3): opened, edited, generated again,
  or taken as the start of a new run, with "Use instrument margins" ticked too. The
  row is copied into the boxes only when the person ticks the box, takes another
  instrument or sheet, changes Preferences, or when saved defaults are loaded with
  the tick. "Measured from Preview" compares every ticked chart with today's row, so
  such an older chart is now said to lie below the minimum.
* **The person's own numbers win.** With the tick off, or with a changed row, the
  chart is built with exactly the top margin given; nothing pushes a strip down. The
  red notice comes when the letters lie on the patches and not otherwise.
* **Guided does not read the stored table**; of the shipped one it uses only the "Top"
  that a longer i1Pro 3 Plus strip may not pass (§1.12). Sheets without a row (8x10,
  5x7, 4x6, typed sizes) are unchanged as well.
* **A chart of an instrument this ChromIQ does not know** (a Beta switched off) is
  judged against the i1Pro's row for want of its own, and there against 9 mm as
  before: the letters' room is not its business.

(`tests/test_i1pro_margins_leave_room_for_the_letters.py`)

### 1.14 ⏳ Awaiting confirmation: which minimums a chart made in Guided is judged against (4.3.132)

**Confirmed by:** *nobody yet.*

Sebastian saw the red lines and agreed on 2026-12-27 to a second review and to what it
recommends. What was built has not been confirmed.

* **The fault.** Guided has no margin boxes and does not lay out from Preferences >
  Instrument Limits (§1.13), but its charts were judged against those rows. ChromIQ
  marked its own charts red: all of the CR30 and the SpectroScan, 6 of 9 sheets of the
  i1Pro 3 Plus and 3 of 9 of the i1Pro (clip border on).
* **The rule.** Where a row still holds the shipped number and the instrument needs
  less, "min" is what the instrument needs:

  | | Left | Right | Top | Bottom |
  |---|---|---|---|---|
  | i1Pro | row | row | 22 | row |
  | i1Pro 3 Plus | 26 on the sheets of the ruler, else 6 | 6 | 33 | row |
  | CR30 | 13 | 5 | row | 5 |
  | SpectroScan | 11 | row | row | row |

  Every other instrument keeps its row. No minimum is raised, and none is taken from
  the chart itself. One place: `core.settings.minimums_of_a_guided_chart`, with the
  derivation of each number.
* **A number a person changed counts**, edge by edge, larger or smaller, as §1.12 and
  §1.13 say. A person who types exactly the shipped number cannot be told from one who
  typed nothing.
* **What stays red**, because it is a real problem: the clip border switched off on a
  sheet of the ruler board; the i1Pro with the layout "-m 6" of Preferences and less
  than 9 mm at the right; an i1Pro strip longer than the ruler (Bottom of A4 portrait
  and A3 landscape); the triple density of the ColorMunki (33 mm at the top, two knobs
  under the instrument catch the edge of the sheet).
* **Said to the reader:** the tooltip of such a "min", the ⓘ of "Measured from Preview"
  and the ⓘ of Instrument Limits.
* **Nothing else changes:** no chart, no row of the table, no chart made in MANUAL or
  from a preset, no chart without the record that Guided made it.

(`tests/test_a_guided_chart_is_judged_by_what_the_instrument_needs.py`)

## 2. When settings are loaded

Knut asked for this to be pinned down and checked:

> *"Exact definition of when stored parameter settings are loaded, such as Open
> Project, open Chart file (ti2)?, activating any tab loads that tabs setup,
> changing 'Preset run' an 'Run Type' and 'Verification' fields etc… Verify what
> is correct to do."*

and gave the general rule:

> *"Load settings when activating tab, Save / write settings when leaving tab,
> and when main button for tab is pressed."*

Every load event below is that rule applied to one situation. The right-hand
column is the "verify what is correct to do" answer, with the reason.

| # | Event | What loads | Why this is correct |
|---|---|---|---|
| **L1** | **A tab is activated** | that tab's settings for the currently selected target | the general rule. It is also the only moment at which the tab is about to be *seen*, so it is the last moment the values can be made true |
| **L2** | **Open Project** | nothing immediately; every tab is marked stale, and the **visible** tab loads at once | a project change replaces the target. The visible tab is already "activated", so L1 applies to it now; the others apply theirs when the user gets to them |
| **L3** | **Profile run changes** (the bar) | as L2 | same reason — the target changed |
| **L4** | **Run type changes** (the bar) | as L2 | same reason |
| **L5** | **A chart file is opened / Restore Used Chart** | Create Chart loads the settings recorded in that chart's sidecar | the chart carries the recipe that produced it; restoring the sheet without its recipe is the bug this whole feature exists to remove |
| **L6** | **A preset is loaded** | the preset's values into the panels | unchanged behaviour. The preset is a *loader*, not a target |
| **L7** | **A `.ti1` or `.ti2` is loaded** | whatever that file carries | unchanged behaviour |
| **L8** | **App start** | the restored project's selection, then L2 | app start is Open Project with a remembered name |

**The Verification field is not a separate event.** Verification is a value of
Run type, so it is L4. Listing it separately would invite a second code path,
and a second code path is how the two sets of Chart Notes came to overwrite each
other in beta.150.

> **⏳ Awaiting confirmation: Create Chart opened by the earlier-profile window (#182, UMM §6f).**
>
> **Confirmed by:** *nobody yet.*
>
> When the window that opens on choosing Verification after the profile was
> replaced is answered with its main button, ChromIQ switches to Create Chart.
> That is an ordinary tab activation: W6 writes the tab being left, L1 loads
> the run's stored verification settings (`verifications/meta.json`, which the
> archive never moves). For text A and C the module is then set to FROM
> PROFILE GAMUT one turn of the event loop later, after that load, and it is
> not recorded as a choice by hand; nothing is generated. The module the user
> then leaves Create Chart on is written by W6, as for any visit.

> **⏳ Awaiting confirmation: the presets list picked again, and "none" (2026-11-14).**
>
> **Confirmed by:** *nobody yet.*
>
> L6 as built for two picks that used to do nothing or too much:
>
> * **A saved preset picked again** while it is already showing in the list
>   loads again when the screen differs from it in anything it stores (the
>   Manual rows and their tick boxes, the layout recipe compared as the
>   preset bar compares one, the chart notes, the stamp): its margins, paper
>   and the rest come back. When nothing differs the pick changes nothing,
>   and "none" picked again changes nothing, as before
>   (`TabChart._on_preset_activated`, `_screen_differs_from_saved_preset`).
>   Picked again, it only LOADS: it never rebuilds the chart, even when the
>   preset was saved with "Generate the chart immediately when this preset
>   is selected"; the log then says "Preset loaded again. The chart was not
>   rebuilt: press Generate Chart when you want it." A first pick of a
>   preset behaves as before, its immediate build included. Built-in
>   presets re-apply on every pick, as since #175.
> * **"none"** takes the preset away and leaves the instrument alone: the
>   printtarg instrument row is no longer put back to the saved default or
>   the i1Pro, so Guided (linked to that row) and the layout panel keep the
>   instrument that was chosen. Every other row still returns to the saved
>   defaults or the factory values, as before.
>
> Tests: `tests/test_preset_repick_and_none.py`.

### 2.0 The scope of every load and every write

Knut, tightening the general rule (edit of 2026-08-06):

> *"Loading or saving parameters only applies for the run type and profile run
> selected."*

**One target is live at a time, and it is the one the bar names.** Every event
in §2 and §3 reads from, or writes to, that target and no other. There is no
event that touches a target the user is not looking at — not a sweep on Open
Project, not a flush on quit, not a fan-out that "keeps the other runs in step".

This is what makes the store safe. A per-target setting has exactly one writer,
and that writer only runs while its target is selected, so the failure Knut named
at the top — *"several actors can change that parameter, but not know when or
where"* — has nowhere to happen.

It also decides §2.1: the write that precedes a target change belongs to the
**outgoing** target, because that is the one still selected at the moment the
write is made. The load that follows belongs to the incoming one, because by
then it is.

### 2.1 The hazard the load rule creates

**A target change must write the outgoing target before it loads the incoming
one.** If it does not, the on-screen values still belong to the old target when
the user later leaves the tab — and §3's write-on-leave would then record the
old target's edits **onto the new target**. That is exactly the "several actors
can change that parameter" failure Knut described, reintroduced by the fix for
it.

So L2/L3/L4 are each a write (W6) followed by a load, in that order, in one
guarded step — the write against the outgoing target, the load against the
incoming one, each while it is the selected one (§2.0).

---

## 2.2 The chart wins on a run change, and the user must be told

**✅ Confirmed.** **Confirmed by:** Knut Larsson and Sebastian, 2026-09-10.

Selecting a run paints that run's chart over the Create Chart panel. So a
setting the user changes and does not build survives only until they leave the
run. Knut, 2026-09-10, answering the question directly:

> I guess it is correct that the chart wins, which means if a setting is changed,
> that setting can only survive if Generate Chart is pressed before changing the
> run.

Sebastian agreed the same day. So this is the rule, not a fault, and the earlier
reports of "settings transferred between runs" are the rule being invisible
rather than the rule being wrong. Nothing on disk was ever lost: the store held
the user's value throughout; the panel showed the chart's.

**But an invisible rule that silently discards typing is not acceptable**, and
he asked for two things:

1. **A warning on screen** when the panel differs from the chart the run holds,
   telling the user to press Generate Chart to apply it, and that a change not
   applied is lost when the run is changed or the project closed.
2. **The same fact in the Create Chart help**, so it can be read before it bites
   rather than after.

The warning describes what the app does. It does not change what the app does,
and it must never block a build or a run change.

**The seed tick used to collide with this, and Knut settled it himself on
2026-09-10 at 20:21.** He asked in July that the seed survive a restore so a
manual Generate reproduces the sheet, and in September that selecting a run must
not tick "Use a fixed seed". They were the same piece of state, which is why one
could not be had without losing the other. His ruling makes them two:

> *"I think when a chart is generated, the seed used should be stored, but also
> a tag should be stored that records what the checkbox status was (ON or
> OFF)."*

and then separates two operations that had been treated as one, **loading a
chart as it was made** against **generating one from the current settings**:

| operation | the Seed box | the "Use a fixed seed" tick |
|---|---|---|
| loading (a run change, a tab change, any pure load of the chart as it was created) | the stored seed, **even when the tick is OFF**, because that number is what reproduces the sheet | the stored TAG, not anything derived from the seed |
| generating with the tick ON and randomisation ON | the stored seed is used, so the layout stays as it was | unchanged |
| generating with the tick OFF and randomisation ON | a NEW seed every time, stored with the chart | unchanged |

His own words for the last row: *"as I think is the normal operation today (you
make sure this works correctly). Test this properly."*

**What he did not address, and nobody should invent:** what the tick means, and
what the tag should say, when "Randomise patch order" is OFF and there is no
order to fix.

### ⏳ Awaiting confirmation: the tag, as built

**Confirmed by:** *nobody yet.*

The rule above is Knut's. That the code now obeys it is verified on screen but
not confirmed by a person, so it stays here until it is.

`LayoutRecipe.seed_fixed` carries the tag. It is tri-state: `None` means "this
recipe predates the tag", and for those the panel still reads the tick off
`seed is not None`, so every chart, preset and per-target block written before
the change behaves exactly as it did. A preset drops the tag along with the
seed, because a stored ON with no number beside it would tick the box over
whatever the Seed box happened to be holding. With randomisation OFF the tag
records the checkbox literally, which commits to nothing while his answer to the
question above is outstanding.

### ⏳ Awaiting confirmation: opening the project that is already open (4.3.23)

**Confirmed by:** *nobody yet.* (The fix was approved by Basti on 2026-11-03;
that approves building it, not this text as confirmed behaviour.)

Open Project on the project that is already open, when the bar already names
that project's current run and Run type is not Verification, is still L2: the
bar does not move, so no target change follows, and the open itself now takes
the steps §2.1 and this section take for one. In order: what is on screen is
written to the selected target (W6, against the target that is still
selected); that target's stored settings are loaded; the run's chart is
painted over the panel; and the values the chart moved are noted, so the next
write files the run's own values and not the chart's.

* The screen is what it was before 4.3.23: the panel shows the chart's own
  recipe ("the chart wins").
* What is stored is not touched by the reopen. Before, the first tab change
  after it filed the chart's recipe (paper, margins, layout mode, "layout
  chosen explicitly", the layout-engine tick) as the run's own, which replaced
  a layout the user had saved but not generated. Measured on screen with the
  drift driver: A4, 38/26 mm, area first became Letter, 6/6 mm, patch first.
* A value the user changes by hand after the reopen is theirs and is written,
  and only that value.
* A different project, a bar on another run, or Run type Verification each
  moves the bar, and the bar move is the target change that protects the
  incoming target: see "What the screen shows after an open" below. What
  those opens did to the target being LEFT is the next block.

Code: `TabChart._open_leaves_the_bar_where_it_is` and
`_reshow_the_selected_targets_chart` (`ui/tabs/tab_chart.py`); tests:
`tests/test_reopening_the_open_project_keeps_the_runs_settings.py`.

**Every Open Project writes the target it leaves once, first, and never
again (4.3.23).** Found while checking the fix above; present since 4.1.x.
Open Project paints the incoming chart and only then moves the bar, and each
bar setter fires the §2.1 write of the outgoing target before it changes the
selection. That write therefore filed the incoming chart's recipe into the
target being left, against §2.0 ("never written by the act of looking at a
different target"):

* Run type Verification and Open Project on the same project: the profiling
  chart's recipe (paper, margins, layout mode, "layout chosen explicitly",
  the layout-engine tick) landed in `verifications/meta.json`;
* the bar on another run of the same project: that run got the current
  run's chart recipe;
* the bar on run 1 of one project and another project opened: the OTHER
  project's run 1, which nobody selected, got its current run's chart recipe
  (and, with the Measure tab on screen, the Measure settings of the project
  left), because the file manager had switched while the bar still said
  "run 1".

As built: the open now makes the §2.1 write before it begins, through the
same trigger a pulldown uses, so whichever tab is on screen (Create Chart
from the masthead, Measure from an import) files its values against the
target that is still selected, with that target's own screen still up. From
then until the bar has been moved, no tab writes anything except the target
the open ends on (the opened project's current run on Profiling, or its
calibration on Calibration). Everything the open loads, paints and shields
for the incoming target is unchanged, and so is the reopen above.

* A value the user changed on the outgoing target and had not yet saved
  (no tab change since) is in that target's store after the open, and in no
  other.
* What the screen shows after the open is the next block.

Code: `TabChart._write_the_target_the_open_leaves`, `_the_open_ends_on` and
the `_opening_project` guard in `save_target_settings` (`ui/tabs/tab_chart.py`)
and in `MainWindow._save_settings_of_visible_tab`; tests:
`tests/test_opening_a_project_never_writes_the_target_it_leaves.py` (both
ways in: the masthead, and the open the Measure tab's import performs).

**What the screen shows after an open (4.3.23).** §2.2 for a run change,
applied to Open Project (ruled by Basti on 2026-11-03, delegated to him):
an open that ends on a run with a chart ends as a run change does. The run's
stored settings are loaded, the chart is painted over the Create Chart
panel, and the values the chart moved are noted (the §2.2 shield), so the
panel matches the preview, Generate Chart rebuilds the chart on screen, and
the next write files the run's own stored values, not the chart's.

| the open | the bar | what the panel shows after it, before 4.3.23 | after |
|---|---|---|---|
| the project and run already open | does not move | the chart's recipe (the next tab change filed it as the run's own) | the chart's recipe, shield armed (block above) |
| nothing open before ("cold") | moves to the current run | the run's stored settings, no shield | the chart's recipe, shield armed |
| the same project, the bar on another run | moves | the stored settings, no shield | the chart's recipe, shield armed |
| the same project, Run type Verification | moves to Profiling | the stored settings, no shield | the chart's recipe, shield armed |
| another project, the bar on a run that is not its current one | moves | 4.3.22: the chart's recipe, only because the bar's pre-change write had just filed it into the run; 4.3.23 before this: the stored settings | the chart's recipe, shield armed |
| another project, the bar already on its current run's number | does not move | the chart's recipe, shield armed (the project change is a target change of its own) | unchanged |

The same holds with the Measure tab on screen (the import's open): the
panel behind it is painted the same way. The log says "Switched to this
run's profiling chart." and then that the chart's own layout settings were
restored, which is now what the panel shows. When the user then leaves
Create Chart and comes back, the tab reloads the run's stored settings
(§2 L1) and the §2.2 warning says they differ from the chart, exactly as
after a run change.

As built: an open that will move the bar (`_open_moves_the_bar`) does not
paint the chart itself; the bar move's `_on_target_changed` paints it, the
same handler a run change uses, and if no move came after all the open
paints it the old way (`_paint_what_the_bar_move_did_not`). The open that
leaves Verification lets go of the dated verification before it selects
Profiling, so Profiling is selected once, not twice (the second selection
reloaded the stored settings over the chart).

**An open under Run type Calibration (4.3.23, review r3 B1).** An open
resets only Verification, so with Run type Calibration it ends on the
opened project's calibration, and the chart it shows, and hands to Print
Chart and Measure, is the calibration chart, whether the bar moves or not
(none when the calibration has no chart: the preview is cleared and Print
and Measure are emptied). Before: with the bar on another run, the bar
move painted the calibration chart and the open's fallback then painted
the current run's profiling chart over it (95828edc2); with the bar
already on the current run, the open showed the profiling chart (4.3.22
too). The fallback now paints only the chart the bar's target resolves to
(`_resolve_target_chart`). Code: `TabChart._chart_the_open_ends_on`,
`_paint_what_the_bar_move_did_not`; tests: `tests/test_4323_review_r3.py`
(same project and another project, bar moving and not; Profiling and
Verification opens unchanged).

**A run looked at for the first time (4.3.129).** The three blocks around this
one speak of a run that has stored settings. One that has none (made before
settings were stored, or by a demo or an import) opens on the defaults and its
chart is painted over them, so the panel shows the chart's settings. Selecting
it now files nothing (§4 S9: it records its own the first time it is used, and
being selected is not use; §4c D-4: a default is not an answer). Leaving Create
Chart, or any other write of §3, is the first use and files what is on screen,
the chart's settings with whatever the person changed. Coming back loads that,
so nothing moves and the §2.2 warning stays away unless something was changed.
When the run was selected on another tab and nothing is stored yet, entering
Create Chart keeps the chart's settings instead of the defaults, and so does a
change that leaves the target the same one (Calibration options switched on).

Before: the main window's loader ran first and pointed the tab at the incoming
run, and the tab's own handler then wrote it as "the outgoing target". So the
defaults were filed before the chart was shown, the shield defended them as the
run's own, and going to Print Chart and back put them on screen: "Number of
pages" went from 4 to 1, with the §2.2 warning, although nobody had touched
anything. A run that already holds such defaults keeps them (they cannot be
told from a choice) until its chart is generated or restored, or the value is
changed by hand.

Code: `TabChart._only_the_defaults_are_on_screen`, `_its_chart_is_on_screen`;
tests: `tests/test_4429_a_first_visit_files_no_defaults.py`.

**The chart's paper after a run change (4.3.23, fix_final).** Found while
testing the opens, and the run change's own, older fault (4.3.22 had it):
after any run change, a plain one included, a write of Create Chart (a
second tab change, or entering Create Chart from Measure and leaving it;
sometimes already the first) filed the chart's paper into the run's stored
`printtarg -p` (Letter became A4), while the Manual layout stayed the run's
own. No one had changed the paper, so this broke §2.2.

Why the shield did not cover it: loading the run's stored Manual layout
sets the layout panel's instrument before its paper, and that instrument
change copied the panel's PREVIOUS paper (the chart's) into `-p` before
the stored paper arrived. So the snapshot of the run's own values already
held the chart's paper, nothing seemed to move, and every later visit to
the tab put the chart's paper back on `-p`.

As built: the copy into `-p` waits until the panel holds the whole stored
layout, so after a load `-p` is the run's own. When the chart is then
painted, `-p` takes the chart's paper with the panel, and the §2.2 shield
records it like the layout's own fields: the next writes file the run's
own paper, and a paper the user then chooses is saved as theirs. Two tab
changes after a run change leave `meta.json` byte-identical, on Create
Chart and from Measure, and after every open above.

With the layout engine off (and an instrument printtarg lays out), the
hidden panel's recipe is not copied into `-p` or `-i` while a target's
stored settings load (review r3 M1): printtarg's row holds the run's own
stored values, and the hidden panel's last recipe (A3, say) no longer
replaced a hand-set Letter after a run change. With the engine on, or the
CR30, `-p` follows the stored recipe as above
(`TabChart._recipe_load_leaves_printtarg_alone`;
`tests/test_4323_review_r3.py`).

Code: `TabChart._set_engine_recipe` and `_sync_manual_selection_from_panel`
(`_panel_recipe_depth`, `_panel_mirror_pending`); tests:
`tests/test_4323_run_change_keeps_the_paper.py`, and the open tests below
(the Measure and import routes were an expected failure until then).

**Confirmed by:** *nobody yet.*

Code: `TabChart._open_moves_the_bar`, `_paint_what_the_bar_move_did_not`,
`_reset_run_type_for_loaded_project`; tests: the `OPEN_ROUTES` tests in
`tests/test_opening_a_project_never_writes_the_target_it_leaves.py` and
`test_a_fresh_open_shows_the_chart_and_files_nothing_of_it` in
`tests/test_reopening_the_open_project_keeps_the_runs_settings.py`.

### ⏳ Awaiting confirmation: a run made in Guided comes back as its chart (4.3.132)

**Confirmed by:** *nobody yet.*

Built to §2.2 (the chart wins; the warning only when somebody changed
something) and §4c D-4 (a default is not an answer). No rule is changed.

* **What is stored.** Guided has no layout panel. While Manual has not been
  opened since Guided's build, Manual's panel holds something nobody chose for
  this target (often another instrument's layout). A write of §3 files the
  layout of the target's own chart instead, with its shuffle, in the form the
  panel itself writes. Before, the leftover was filed as the run's own, the
  shield defended it, and the next return to Create Chart put it on screen with
  the warning. Behind MANUAL now stands the run's own chart.
  "Not opened" means nothing in that panel has moved since the build: a value
  typed in FROM PROFILE GAMUT, which shows the same panel, is a choice.
* **The principle.** A false warning is a nuisance; a lost value or another
  chart is a fault. Where the two conflict, the value is kept.
* **The mark.** The stored record says whose Manual's panel is
  (`create_chart_ui["manual_panel"]`): `of` is "chart" (nobody touched it, the
  chart's layout is stored) or "person". For a record with the mark nothing is
  ever guessed: what is stored is shown. 4.3.131 and older ignore the key and
  write the record anew without it, so a run they saved carries no mark, never
  an old one.
* **Manual opened once.** Opening Manual takes the Guided chart's values into
  some rows (page scale, margin, `-L`, `-P`, the refinement profile `-c`),
  while the chart's record holds what those rows said before, and it leaves
  the seed open. The mark notes these rows, value and tick, and the open seed.
  When the chart is painted, a row the target still holds exactly as noted
  stays; every other row was changed by hand and raises the warning. The open
  seed counts as the seed Guided drew only until a person moves the "Use a
  fixed seed" box: clearing it raises the warning.
* **Runs stored by 4.3.131 and older (no mark).** On loading, the chart's
  layout replaces the stored one only if all of this holds: the chart's record
  says Guided made it; Guided was the mode in use and still shows the chart's
  instrument; the stored layout is for ANOTHER instrument (both modes always
  show one); and it is exactly what the panel opens on by itself (factory,
  stored preset or "Save as Defaults"), without a mark that a person set
  anything, or exactly the layout of another chart of the project. On the
  chart's own instrument nothing is guessed, because one typed number can make
  two layouts equal.
* **What is therefore kept as stored,** with the warning, until the run is
  generated: an old leftover on the chart's own instrument; an old run whose
  Manual was opened once; a leftover from a preset, another project, a chart
  generated again since, or defaults changed since.
* **What cannot be told apart (accepted, rare).** On such an old run, a layout
  that a person set in Manual for another instrument, without generating it, and
  that equals another chart of the project in every value, looks exactly like the
  leftover and is replaced by the run's own chart, once. The same values are
  still in that other chart. From this version on the mark prevents it.
* **A panel that moves by itself.** After a build in Guided, "Save as Defaults"
  in Guided or a changed row of Preferences > Instrument Limits moves Manual's
  panel although nobody opened it. If nothing in the panel had moved since the
  build, it still counts as untouched afterwards: the mark stays "chart" and no
  warning comes. If a person had changed it before, or a change of Guided's own
  controls was waiting to be generated, it is a person's, as before.
* **A change in Guided.** While Guided is open on a chart it made, its own
  controls (pages, paper, refinement profile and so on) raise the warning too,
  and it goes when the value is put back. Before, only the instrument did,
  through Manual's panel; pages and paper showed it only by the fault above.
* **"Auto" patch count after a calibration.** On the way from a calibration to
  a run the main window loads the run while the calibration still holds the
  Auto boxes off. The tab's handler then no longer writes that into the run.
  A run that already stores Auto off keeps it (it may have been a choice).

Code: `workflow/guided_panel.py`, `TabChart._manual_waits_for_guideds_chart`,
`_with_the_guided_charts_layout`, `_note_whose_the_panel_is`,
`_keep_rows_manual_took`, `_on_seed_box_toggled`,
`_calibration_holds_a_runs_boxes`, `_the_panel_moves_by_itself`; tests:
`tests/test_a_guided_run_comes_back_as_its_chart.py`.

## 3. When settings are written

Knut's general rule, in full:

> *"Load settings when activating tab, Save / write settings when leaving tab,
> and when main button for tab is pressed (Build Profile for Build Profile Tab
> and Calibration and Profiling tab; Start Measurement / Continue Measurement
> for Measure tab, Generate Chart for Create Chart Tab)"*

| # | Event | Writes |
|---|---|---|
| W1 | **Generate Chart** | Create Chart's settings for that target |
| W2 | a preset is loaded | same — the preset has just decided them |
| W3 | a `.ti1` is loaded | same |
| W4 | a `.ti2` is loaded | same |
| W5 | auto-update preview redraws | same (the same code path as W1) |
| W6 | **leaving a tab** — including a target change (§2.1) and app quit | that tab's settings for the target being left |
| W7 | **Build Profile** pressed | tab 4's settings — the Build Profile module and the Calibration & Profiling module alike |
| W8 | **Start Measurement / Continue Measurement** pressed | the Measure tab's settings |

**W8 was the one event never wired, and it is what Knut reported on #156.** W6
(leaving a tab, changing target) and W1 (Generate Chart) were both connected;
Start Measurement was not, so the Measure tab was the only place where pressing
the tab's own main button did not record what it was pressed with. Tick "Skip
initial calibration", press Start, measure, stop — and the next load put back the
last value that *had* been stored, which was the old one. *"No matter if I start
measurement in patch-by-patch or strip mode, when I stop the measurement, the
checkmark is unticked. this also applies to other settings."* It was never one
control; it was every control on the panel. Wired in `TabMeasure._on_start`,
before the reader launches, so what is stored is what the measurement actually
ran with.

**Not on every keystroke.** W6 is the widest of these and it is still an event,
not a timer: what is stored is the state of the tab at a moment the user
finished with it, never what someone was in the middle of typing.

### 3a. How a write is triggered, and what it costs

Knut's queue design (2026-08-06), and the ordering is the substance of it:

> *"Writing queue request trigger could be when pulldown list of 'Profile run'
> or 'Run type' is clicked to see the pulldown menu, and reading queue request
> trigger could be when an option in the pulldown list is clicked/selected."*

| # | Rule |
|---|---|
| **Q-1** | The **write** fires when a target-changing pulldown **opens**. At that moment the outgoing target is still selected, so the values on screen are filed against the target they belong to. `currentIndexChanged` is already too late — the selection has moved |
| **Q-2** | The **read** fires when an option is **selected** |
| **Q-3** | A read never overtakes its write: the write is complete before the selection changes, because opening the list precedes choosing from it |
| **Q-4** | *"A write trigger should also have a check if any settings have changed since last write, preventing multiple writes in a row if user is going back and forth."* The last snapshot written is remembered per target, so a repeated trigger costs nothing — not even a read of `meta.json` |
| **Q-5** | Every write is **atomic**: written to a temporary file in the same directory, `fsync`-ed, then renamed over the original. A crash mid-write cannot truncate it, and a failed write leaves the previous contents intact |

**Threads.** Knut suggested `ThreadPoolExecutor` and OS file locking. Neither is
used, and the reasoning is recorded here because it is a deliberate departure:
every read ends in touching widgets, which Qt permits only on the GUI thread, so
a worker would have to hand back anyway; the write is a small JSON file well
under a millisecond; and this project has twice lost a full test run to
`QThread` lifetime bugs. Locking guards against a second **process**, which does
not exist while ChromIQ owns one project. Ordering, serialisation and atomicity
are what make this safe, and none of the three needs a thread.

**App quit counts as leaving the visible tab.** Qt does not raise a tab-change
for it, so it is wired explicitly; otherwise the last tab the user worked in is
the one tab that never records anything. It writes **that tab, for the selected
target** — §2.0 — never a sweep across the other tabs or the other runs.

---

## 4. What a target with nothing stored opens on

Knut's ruling: **factory settings, or the saved defaults if the user has any** —
never the last run's.

| # | Case | Opens on |
|---|---|---|
| S1 | run N, Profiling, settings stored | **its own** |
| S2 | run N, **Verification**, settings stored | **its own** |
| S3 | **Calibration**, settings stored | **its own** |
| S4 | run N, Profiling, **nothing stored** | saved defaults, else factory |
| S5 | run N, **Verification**, nothing stored | saved defaults, else factory |
| S6 | New run, Profiling | **seeded from the loaded run** — see §4a |
| S7 | New run, Verification | **seeded from the loaded run** — see §4a |
| S8 | Calibration, nothing stored | saved defaults, else factory |
| S9 | a run made before this feature | saved defaults, else factory, and it records its own the first time it is used |
| S10 | a target a **preset** has just created | **the preset** — see §4b |
| S11 | a **NEW project** started while another project is open | saved defaults, else factory; see §4e |

S2–S5 are the rows Knut added: *"Missing cases (some cases can occur if user
deletes a file)."* His parenthesis is the important part — **a target with a
store is not the same as a target whose store is readable.** A deleted or
truncated `meta.json` must land on S4/S5/S8, not on an error and not on the
previous target's values.

**This reverses §5 T5.1 of the description spec**, which said a New run inherits
what is on screen. His reason overrules that one: *"the situation is chaotic and
unrecognisable for a user if settings change arbitrarily for a run, seen from
his view point."* Save as Defaults is the answer to the case the old rule was
protecting.

### 4a. "New run" is seeded from the run you were on

Knut, 2026-08-06:

> *"When profile run = New run, I suggest the currenly loaded run … is copied at
> the same time to a temporary set of settings … Then, if a user happens to
> select 'New run' that block of settings is read on selection, displayed on
> screen (no visible change for the user), which then can be modified by user to
> what is desired for the new run. Then when Generate Chart is pressed, all
> these settings are copied into the new runs parameter slot."*

This sharpens S6/S7 rather than overturning them. His earlier reason for
defaults — *"the situation is chaotic … if settings change arbitrarily for a
run"* — was about an **existing** run changing behind the user. That stays
impossible. A New run is not a run; it is the specification for one, and
seeding it from what is already on screen is continuity, not arbitrariness.
Making a new run is nearly always *"like the last one, with one change"*.

| # | Rule | Why |
|---|---|---|
| **N-1** | The block is written from the run that is active **every time** "New run" is chosen from it (until 4.3.90: only when it was empty) | Knut, 2026-12-04 (ruling, on his check of 4.3.90, point 10): *"Whenever 'New run' is selected, the settings available and set at that time for the currently active run, should be used as basis. This was the intention when we designed this feature I think."* A block written once kept an FD-9 setup after the run had become an i1iO chart, and "New run" + Generate made an FD-9 chart. (The earlier reason, not to overwrite a New-run setup made on screen, is given up by this ruling: the basis is the active run.) |
| **N-2** | The six rows in `_CAL_VALUES` are **stripped** from the seed | Seeding while Run type = Calibration would copy a calibration sheet's patch set into a profiling run |
| **N-3** | **Generate Chart** copies it into the new run and **clears** it | Otherwise the run after next inherits a stale copy instead of the run actually loaded |
| **N-4** | It lives in **`<target>/cache/new_run.json`** | Knut, 2026-08-07: *"always … in the cache/ folder for the runN/ runN/verifications/ or cal/ folders"*. The layout already documents `cache/` as "always safe to delete", which is exactly this file's nature — an orphaned block after a restart costs nothing, because the New run simply seeds fresh |
| **N-5** | A New run under Run type = **Verification** seeds from the **verification** | Knut, 2026-08-07: *"Answer: Yes"* |
| **N-6** | **A calibration never seeds the block at all** — no `new_run.json` is written into `cal/` | Knut, 2026-08-08: the seeding *"should only work for profiling and verification runs"*. N-2 alone did not achieve this: stripping the six `_CAL_VALUES` rows still left **34** others, among them paper, instrument and printtarg's own layout knobs (patch scale, spacer scale, margin), which a later New run would have started from. (This clause used to end "the whole layout recipe", which is wrong and was corrected on 2026-09-10 after being measured: `seed_for_new_run` filters `snapshot()`, which is **parameter rows only**, so the engine's layout recipe has never been in the block. It lives in `create_chart_ui` and travels by another road. The rule is unaffected; only the reason given for it was.) **The rule is Knut's; that the code now obeys it is ⏳ awaiting confirmation — see below** |

**Status:** built and wired (v3.14.8-beta.204); ⏳ awaiting confirmation that the
behaviour is right. N-1 as ruled on 2026-12-04 is built for 4.3.91; its behaviour is
described, awaiting confirmation, in "⏳ Awaiting confirmation: point 10 of Knut's check
of 4.3.90" below.

#### ⏳ Awaiting confirmation: one exception, the refinement's patch set (4.3.138)

**Confirmed by:** *nobody yet.*

A New run copies the binding to a patch set from the run it is made from. The
New run that "Use as pre-conditioning profile" selects does not: its patches
are new (`chart_load_and_generate_paths.md`, the block of the same date).
The same holds for "Make new patches in a new run", the answer Generate offers
when the pre-conditioning box was ticked by hand (4.3.139, M-GUIDED-SET-PRECOND).

### ⏳ Awaiting confirmation — observed on screen 2026-08-08, not yet confirmed by a human

**Confirmed by:** *nobody yet.* This section is a **candidate** for the
specification and must not be read as settled.

Knut asked for correct behaviour to be written into the specification — and then
qualified it the same day, which is why this section is marked the way it is:

> *"Be careful though, only the behavior that you confirm as correct, after bugs
> are confirmed fixed, should be written into the design specification.
> Otherwise the specification looses its value with lots of trash Claude thinks
> is correct behavior."*
>
> *"This means you have to respond to say if a bug is fixed and behavior is now
> correct."*

So the gate is **a human's confirmation, not the assistant's own verification**.
An on-screen run proves what the app *does*; only Knut or Sebastian can say that
what it does is what it *should* do. This section was first written as "✅
Confirmed behaviour" on the assistant's own authority, which is exactly the
failure mode Knut names, and was demoted on the same day.

**Promotion rule:** when Knut or Sebastian replies that the behaviour is right,
this section is renamed to `## Confirmed behaviour`, gains a
`**Confirmed by:** <name>, <date>` line, and only then becomes binding.
`tests/test_design_specs_are_binding.py` fails on a confirmed section that names
nobody.

Driven through the real app against the Argyll-built `Demo-Full-RGB`
(`scripts/drive_new_run_seeding.py`, 11 checks):

| Observed | Result |
|---|---|
| Select a run, then **New run** | The New run opens on that run's settings — the "copy a chart without saving a preset" route Knut describes. **Works.** |
| Select run A, then run B, then **New run** | It follows **B**, the last selected run — not A, and not the project's `current_run`. **Works.** |
| Visit Run type = **Calibration**, then **New run** | No block is written into `cal/`, so the New run keeps the last *run's* settings. **N-6.** |

**Two traps this cost, both worth keeping written down.**

*Comparing a value proves nothing here.* The block is written once and then left
alone (N-1), so whether a calibration value leaked depended on **when** the
block happened to be written, not on whether calibration was excluded. A
value-comparison check reported a false pass. The question that means something
is structural: *is a block written into `cal/` at all?*

*The guard must come from the store, not the selection.* Seeding runs for the
**outgoing** target while the bar already points at the incoming one, so
`_target_ctl.target.is_calibration()` answers about the wrong target. The first
version of the guard did exactly that, passed its unit test, and still wrote the
file on screen. `isinstance(store, Calibration)` is the reliable question —
the same lesson as beta.165 and the three per-target-settings faults before it.

---

### ⏳ Awaiting confirmation: the module on screen is the module built (2026-12-29, for 4.3.136)

**Confirmed by:** *nobody yet.*

N-3 also covers the module. When **Generate Chart** makes the new run and the
bar moves to it, the chart is built from the module and the settings that were
on screen at the press, and these are stored for the new run. With the
calibration options on, GUIDED is not offered (2026-08-11), but "Use as
pre-conditioning profile" opens it. The rule that leads out of GUIDED now waits
until a person selects another target: before, it switched to MANUAL while the
new run was made, and a chart from a loaded patch set was then built with
MANUAL's settings and MANUAL's printer calibration.
`tests/test_4436_generate_builds_what_is_on_screen.py`

---

### ⏳ Awaiting confirmation: S4 to S7 for the black-generation and engine-only Build Profile rows (2026-11-10)

**Confirmed by:** *nobody yet.*

What the app does since 2026-11-10, measured by test and not yet confirmed by
a human. It applies the S4 to S7 rule above to controls that were added to
Build Profile's Manual panel after that rule was written, and it changes no
rule.

* **The leak (B-18).** When a target with nothing stored was selected, every
  Manual control of Build Profile fell back to the saved defaults (or the
  factory setting), except eleven: the black-generation rule, its
  "Proportional" box and its five curve values, and the four rows that are
  only shown while the new profile engine is switched on (Spectral physics
  model, ICC profile version, Measurement noise handling, Out-of-gamut
  rendering). Those kept the PREVIOUS target's values, and the next write
  stored them in the new target's `meta.json` (`profile_settings`) as if they
  had been chosen there.
* **Now.** `TabProfile._restore_defaults` sets those eleven from the saved
  defaults too (`manual2_colprof_kgen_*`, `manual2_colprof_spectral`,
  `manual2_colprof_iccver`, `manual2_colprof_noise`,
  `manual2_colprof_render`), with the factory values "default black", not
  proportional, 0 / 0.1 / 0.9 / 1 / 1, off, Version 2, off, Argyll-matched.
  Test: `tests/test_the_new_profile_engine_is_one_switch.py::
  test_restore_defaults_resets_the_engine_and_black_generation_rows`.
* **What stays global.** The new profile engine's switch lives in
  Preferences (Beta tab) and is global, as §1.1 says of everything in
  Preferences. It is not stored per target. Its "Darkest black" option stood
  beside it until 2026-11-12 and is a Build Profile row now, per target (see
  the "Darkest black" block below). Which builder made a run's profile, and
  with which black option, is recorded in that run's `meta.json`
  (`profile_build`) as a record for diagnosis; nothing loads it back into a
  control.

### ⏳ Awaiting confirmation: "Keep the original hue" and the comparison option (2026-11-11)

**Confirmed by:** *nobody yet.*

Two options Basti asked for on 2026-11-11, built and tested, not yet
confirmed by a human. They apply the rules above; no rule is changed.

* **"Keep the original hue" (Build Profile, Manual).** A tick box among the
  rows that are only shown while the new profile engine is switched on
  (`TabProfile._m_hue_cb`; the build setting `BuildSettings.hue_rendering`,
  "argyll" = off, the factory setting, or "kept"). Basti: it *"has to be
  savable as default and as part of a preset (if engine is on)"*.
  * **Per target** like the four engine rows above it: written into the
    run's `meta.json` (`profile_settings["hue_rendering"]`) with the tab's
    other settings, whatever the engine switch says, and loaded back with
    them. A target stored before the option existed has no value and opens
    with it off. So switching the engine off and on again never loses a
    choice made for a target.
  * **Saved default** `manual2_colprof_hue`: written by Save as default ONLY
    while the engine is on. With the engine off, Save as default leaves the
    saved hue default as it was. Restore defaults and the "Default settings"
    preset entry read it (factory: off), so S4 to S7 cover it.
  * **Preset:** a preset carries `hue_rendering` ONLY when it was saved with
    the engine on. With the engine off the box is hidden, so a value written
    then would be one nobody could see, and it would quietly apply the day
    the engine is switched on. A preset without the key (saved with the
    engine off, or before the option existed) loads the box as off.
  * **The build** uses it only while the engine is on; a colprof build, and
    colprof's comparison profile, never see it.
  * Tests: `tests/test_engine_comparison_and_hue_options.py`.
* **"Also build a colprof profile for comparison" (Preferences, Beta tab).**
  Directly under the engine switch, greyed out while the switch is off, on by
  default (`profile_engine_colprof_comparison`). It is in Preferences, so it
  is global (§1.1), like the switch. Off: no second
  colprof run and no `colprof-comparison.icc` for that build; a comparison
  file of an earlier build of the same run is moved into `old/<date>/` (with
  its profile at the start of the build, or on its own after the build when
  no profile was left beside it), so it is never taken for a comparison of
  the new profile. The run's `meta.json` (`profile_build`) records
  `colprof_comparison` true or false.

### ⏳ Awaiting confirmation: "Darkest black" moves into Build Profile (2026-11-12)

**Confirmed by:** *nobody yet.*

Basti's ruling of 2026-11-12, built and tested, not yet confirmed by a human:
"Darkest black" was placed in Preferences > Beta as one global setting in
4.3.31, and it *"should have been in build profile tab manual module"*, and
*"savable as default and as part of a preset"*, exactly like "Keep the
original hue". It applies the rules of the "Keep the original hue" block
above; no rule is changed.

* **Darkest black (Build Profile, Manual).** A choice "Darkest black:",
  Neutral (recommended) or Deepest, among the rows that are only shown while
  the new profile engine is switched on, directly under "Keep the original
  hue" (`TabProfile._m_black_combo`; the build setting
  `BuildSettings.black_depth`, "neutral" = the factory setting, or
  "deepest"). Preferences > Beta no longer has it; the engine switch and the
  comparison option stay there.
  * **Per target**: written into the run's `meta.json`
    (`profile_settings["black_depth"]`) with the tab's other settings,
    whatever the engine switch says, and loaded back with them.
  * **Saved default** `manual2_colprof_black_depth`: written by Save as
    default (Manual) ONLY while the engine is on. Restore defaults and the
    "Default settings" preset entry read it (factory: Neutral), so S4 to S7
    cover it.
  * **Preset:** carries `black_depth` ONLY when saved with the engine on. A
    preset without it (saved with the engine off, or from before this
    version, when the value was global) loads Neutral.
  * **The build** uses it only while the engine is on (`ProfileParams.
    black_depth`); a colprof build and colprof's comparison profile never
    see it. The run's `profile_build` record names the black used.
  * **Guided** has no engine rows. A Guided build uses the factory value of
    every engine row (spectral off, Version 2, noise off, Argyll-matched,
    hue not kept), so it builds with Neutral, whatever Manual, the target or
    the saved default say. The tooltip says so.
* **The migration (settings schema 33).** The old global preference
  `profile_engine_black_depth` is removed from the settings in every case.
  If it said Deepest (any case or spacing), whatever the engine switch said
  (the value was kept with the engine off and applied the day it went on):
  the saved default `manual2_colprof_black_depth` becomes Deepest (unless one
  was already stored), so a new target starts with Deepest, and
  `manual2_colprof_black_depth_older_targets` is set to Deepest, which a
  target stored before this version (its settings carry no `black_depth`)
  reads until the user changes it there. Neutral, any other value or nothing
  stored: nothing is written, and every target reads Neutral. Presets never
  held the value, so they load Neutral either way.
* Tests: `tests/test_darkest_black_is_a_build_profile_option.py`.

### 4b. A preset creating a target

For a fraction of a second, "nothing stored" is literally true of a target a
preset has just made: building the preset creates the run and lands the
Profile-run bar on it, and that is a target change, so the settings are loaded
back while the new run's `meta.json` is still empty. Read as S4, the app then
throws the preset's own recipe away and opens the target on the saved defaults
— paper, margins, minimum patch size and layout mode — while the chart on disk
stays the preset's. The disagreement is invisible until the *second* Generate,
which lays the same patches out differently.

Basti's ruling, 2026-09-02:

> *"When a preset creates a target, the preset is that target's stored settings
> from the moment it lands — the 'nothing stored' rule does not apply to it."*

This is §3 W2 (*"a preset is loaded → writes Create Chart's settings for that
target"*) read forwards: the write W2 describes has already happened, in intent
if not yet on disk, so the target is an S1 and never an S4. S4 still governs
every target whose settings really are nobody's.

#### ✅ Confirmed behaviour — a preset creating a target

**Confirmed by:** Basti, 2026-09-02

| # | Rule | Why |
|---|---|---|
| **P-1** | A target created by a preset opens on **the preset**, not on saved defaults or factory | The preset is the person's answer; it was chosen by name |
| **P-2** | It is an **S1** (settings stored), never an S4 | The store is empty only because the write has not landed yet, not because nobody has decided |
| **P-3** | The preset's answer survives a later change of **instrument** | An instrument default may set a value nobody has chosen and may not overwrite one they have — see §4c |

### 4c. An instrument default is not an override

Basti, 2026-09-02, on Knut's 4.1.5-beta.5 report (*"Loaded a colormunki preset,
84 patches. Then changed instrument to CR30. The Create Layout parameter then
changed … Generate Chart then changed appearance (much smaller patches)"*):

> *"The default exists to help somebody BUILDING a CR30 chart from scratch,
> where a sensible starting point saves work. Somebody who has just loaded a
> preset has already said what they want, by name, two clicks ago — overriding
> that is the app arguing with a decision the person made deliberately."*

Create Chart applies several defaults when the instrument changes: a CR30 gets
"prioritise patch size" and no spacers (a hand-aimed patch size must not float),
a SpectroScan gets "prioritise patch size" by columns/rows (a flatbed reads a
fixed grid), every strip reader gets its spacers back (it finds each patch edge
BY the spacer), an i1Pro gets a notes band rather than an empty clip border, and
the row-number box follows the instrument.

#### ✅ Confirmed behaviour — an instrument default is not an override

**Confirmed by:** Basti, 2026-09-02

| # | Rule | Why |
|---|---|---|
| **D-1** | An instrument default **may** set a value the person has not chosen | It is what makes a chart built from scratch sensible without work |
| **D-2** | It **may not** overwrite a value they have chosen — by hand, or by loading a preset | The app must not argue with a decision somebody made deliberately |
| **D-3** | A default's **own** write is not an answer | Otherwise the spacers a CR30 turned off could never be turned back on for the strip reader that follows |
| **D-4** | The app's own starting point — factory settings, `default_recipe`, saved defaults — is **not** an answer | Or D-2 would silence every default in the app |

### 4c-1. ⏳ Awaiting confirmation: "Use instrument margins" keeps a loaded chart's numbers (2026-12-04)

**Confirmed by:** *nobody yet.* The change itself is Basti's ruling of
2026-12-04 (lessons audit, F4: "approved for all instruments"); what awaits his
confirmation is the behaviour as built and described here.

It changes #93's old behaviour ("They refill automatically", 4.3.57 item 38:
a ticked chart was built from today's Preferences row whatever its boxes said).
For every instrument, as for the i1iO since 4.3.89:

| # | Rule |
|---|---|
| **IM-1** | Ticked, the four margin boxes are a copy of the Preferences > Instrument Limits row of this instrument and paper, or of the instrument's built-in values when no row is stored (`instruments.builtin_instrument_margins`; Preferences shows those values for an empty row, F3). |
| **IM-2** | They are filled only by a person's action: the tick, choosing the instrument (also switching back to it), choosing another paper, or a changed row when Preferences closes (F2; an unchanged row, Cancel included, leaves them alone). |
| **IM-3** | Loading a chart (its own record, Restore Used Chart), a preset picked by name, a target's settings or a patch-set editor carry-back keeps the numbers it was saved with, whatever they are; no load refills the boxes by itself, and none guesses from the numbers (review S3). The chart is built from exactly the numbers in the boxes. |
| **IM-4** | A load that starts a new chart is filled from the row, said by its caller (`_set_engine_recipe(..., fill_instrument_margins=True)`): the layout preset of Preferences > Chart Layout, Reset, the saved defaults ("Save as Defaults", at start-up, ticking the engine on, a new target), a person switching back to an instrument, and a recipe the engine-on conversion moves onto another instrument or paper. This is §4c D-4: saved defaults are the app's own starting point, not an answer, so they copy the row of the instrument and paper they open on, the same one or another (review M1: an i1Pro / A4 recipe opened on a ColorMunki / A4 builds the ColorMunki row). |
| **IM-5** | Not the FD-9: its greyed margins are its own. |
| **IM-6** | The greyed boxes say what they are: "Filled from your Instrument Limits row" when they are the row, "Saved with this chart ... Untick and tick again to copy the row" when a loaded chart holds other numbers (review S4). A preset's "modified" state counts ticked margins (review S5). |

What builds differently than in 4.3.89 (only a ticked chart, never a default one):
a ticked chart, preset or target saved while the row held other numbers than
today (the row was changed after the save), and a ticked recipe whose numbers
never were the row (a chart laid out in the patch set editor, whose panel has no
row, carried back to Manual). Both now build with their saved numbers, where
4.3.89 built today's row. Saved defaults build as in 4.3.89 (IM-4). A ticked save whose numbers are the row builds byte for byte as
before (`tests/test_lessons_4390_margins_are_the_boxes.py`).

### 4d. The stamp is off on a new target

Knut, 2026-10-07, #182 [6045500910](https://github.com/itsab1989/ChromIQ/issues/182#issuecomment-6045500910), answer 3 to question 3 of [6044584365](https://github.com/itsab1989/ChromIQ/issues/182#issuecomment-6044584365):

> *"Yes, stamp default OFF, and all stored built-in presets shall default have stamp OFF."*

#### ✅ Confirmed behaviour — the stamp's factory setting

**Confirmed by:** Knut, 2026-10-07, 6045500910

| # | Rule | Why |
|---|---|---|
| **ST-1** | The factory setting of "Stamp settings down the right edge" is **OFF**: a target with nothing stored (S4, S5, S8, S9) and no saved defaults opens with the stamp off | Knut's ruling; the charts are designed without it |
| **ST-2** | Every built-in preset sets the stamp **off** | Knut's ruling (built in beta 12, `chart_load_and_generate_paths.md`) |
| **ST-3** | A target that has the stamp in its own record keeps it, on or off | S1 to S3: its own settings |

#### ⏳ Awaiting confirmation — how 4d is built

**Confirmed by:** *nobody yet.*

* **Saved defaults still win** (§4: "factory settings, or the saved defaults if the user has any"). Someone who pressed Save as Defaults with the stamp ticked gets it ticked on a new target; nothing stored is migrated, because a saved value cannot be told apart from a choice.
* **A record without the stamp key** (written before the key existed) is a target with nothing stored for this control and opens on the saved default, else off.
* The checkbox itself starts unticked when the window is built, and Create Chart's "Restore defaults" unticks it.
* **ST-4, a Guided chart is printed without the stamp** (beta 15, k42). Knut, #182 [6059912998](https://github.com/itsab1989/ChromIQ/issues/182#issuecomment-6059912998), answer 3: *"I suggest, Guided should not show the stamp if there is no stamp control. Ask Sebastian to confirm this, as this was his design."* Confirmed by Sebastian for beta 15. Guided has no "Stamp settings down the right edge" control; until beta 14 every Guided chart was stamped (`ChartParams.stamp_commands` defaults on and Guided never set it). Now `_collect_guided` sets it off, whatever Manual's checkbox or the saved defaults say, so the layout keeps no strip clear for it either. Save as Defaults pressed in Guided leaves Manual's stored stamp choice (`chart_stamp_commands`) as it was: it is Manual's control, and a Guided save used to write Guided's value into it (review of beta 15). Test: `tests/test_k42_guided_charts_carry_no_stamp.py`.

### 4e. A new project started while another project is open

Until 4.3.105 a new project took the OPEN project's values off the screen: its
paper, instrument, patch count, Measure and Build Profile choices, and its
mistakes, carried over in silence and were filed into the new project at its
first Generate. §4 was silent on the case (the 4.3.102 plan asked it as an
open question).

#### ✅ Confirmed behaviour: a new project opens on the saved defaults

**Confirmed by:** Sebastian, 2026-12-13 (*"saved defaults, go ahead"*, to the
proposal: the same rule everywhere; inheriting from whatever is open carries
its paper, instrument, patch count and mistakes over silently; Save as
Defaults and the presets exist for carrying settings over)

| # | Rule | As built |
|---|---|---|
| **NP-1** | A NEW project started while another project is open opens on the saved defaults, else factory, in every tab, exactly like a run with nothing stored (S4/S5/S8). Its run description and chart notes start empty and no patch set stays bound. | The project name typed anew in Create Chart (Manual or Guided) and the chooser answered "Keep" or "Delete": `TabChart._maybe_rename_on_edit` -> `_open_new_project_on_saved_defaults` (Create Chart through `_open_this_target_on_its_defaults`, the S4 path), then `new_project_started` -> `MainWindow._open_other_tabs_on_saved_defaults` (Measure, Print, Build Profile: each tab's `open_on_saved_defaults`, the same code as its own nothing-stored branch) |
| **NP-2** | The OUTGOING project is written first (§2.1), with what was on screen, and nothing the new project shows can reach it afterwards. The tab written is the one on screen, Create Chart; the other tabs wrote it when they were left (§2.0, W6) | `save_target_settings()` before the chooser; the tab then lets go of the outgoing store (`forget_target_store`) |
| **NP-3** | Unchanged: "Rename" (the open project moved, not a new one) keeps its values; opening an existing project loads its own (S1 to S3, or S4 when it has nothing stored); a project made by an import or a copy opens through the ordinary open and so already lands on S4; a build route (Generate, including a new name typed and Generate pressed without leaving the name box; a preset; a loaded patch set) builds the new project with what Generate was pressed on (S10, §4b), and the other tabs then open the new run on S4 at their next visit | `_open_new_project_on_saved_defaults` stands down while a build owns the layout |

Test: `tests/test_a_new_project_opens_on_the_saved_defaults.py`.

#### ⏳ Awaiting confirmation: what follows from NP-1 where §4 is silent (2026-12-13)

**Confirmed by:** *nobody yet.* Built as faults of §2.0/§2.1 and of NP-1
(coordinator's list after the 4.3.106 review); the behaviour below is what the
app now does, not yet confirmed by a human.

| # | Rule | Follows from | As built |
|---|---|---|---|
| **NP-4** | After "Keep" or "Delete" the bar shows the NEW project: Run type Profiling (a Calibration selected in the project left is stepped out of, so its pre-calibration values never come back), Profile run "New run", "Location being edited" naming `<new name>/runs/run1/`. Nothing is written to the project left afterwards, whatever the person does next | §2.0 (a setting's owner is the selected target), §2.1 | `MeasurementTargetController.start_new_project` |
| **NP-5** | No route holds Create Chart's store (or its New-run seed folder) across a change of project: the moment the FileManager names another project (Generate with a newly typed name, a preset or patch set building a new project, a session restore, an import opening its project), a store outside it is let go of. Outside a build the screen is still the project left's and is written there first (§2.1); inside a build it is the new project's and nothing is written to the project left. A build that puts the old project back ("No", a failed archive) takes its store back | §2.1 (the write that precedes a target change belongs to the outgoing target; nothing after it) | `TabChart._on_open_project_changed` (a FileManager named-state listener) |
| **NP-6** | Close Project (and Delete the whole project) puts every tab on the saved defaults, else factory, after the close has written the project: the next project started opens on them, as at launch | NP-1, and Close's own promise "back to the state a fresh start has" | `MainWindow._reset_after_project_gone` -> `TabChart._open_on_saved_defaults_as_a_fresh_start`, `_open_other_tabs_on_saved_defaults` |
| **NP-7** | A control shown in Guided and in Manual as ONE linked value (Measure's `_LINKED_PAIRS` and the chartread rows linked by key; Build Profile's manufacturer, model and copyright with their switches) is ONE saved default: Save as Defaults writes both keys, so it comes back as saved in both modules. Until 4.3.105 a default saved in Guided came back as Manual's older or factory value | §4 "saved defaults, else factory" | `TabMeasure._save_the_twin_defaults`, `TabProfile._on_save_defaults` |
| **NP-8** | A new name typed and **Generate Chart** clicked with the mouse: the press leaves the name box, so the chooser opens first. After "Rename" the click goes on and makes the chart with the settings on screen. After "Keep" or "Delete" the new project is on the saved defaults (NP-1) and no chart is made until Generate Chart is clicked again: nobody has seen those settings yet. No button stays pressed (4.3.136) | NP-1, NP-3 | `TabChart._finish_the_click` |

## 5. Scope

**In scope: Create Chart, Measure, Build Profile, Calibration & Profiling.**
Print Chart and Check & Refine *"can be kept as is for now"*.
(Print Chart: in scope since 2026-10-20 on Knut's report, see §5a, confirmed
by Basti, 2026-10-20.)

Measure was out of scope in the analysis and Knut put it in — *"Add measure tab
too"*, and, on the §1 list, *"Looks ok, but measure tab must be included."* The
analysis had already flagged it as the next candidate, because two of his own
reports came from exactly this: the `-N` that survived from an earlier session,
and the resume tick that disagreed with itself.

| Tab | In scope | Store |
|---|---|---|
| 1. Create Chart | ✅ | `<stem>.channels.json` (extended) |
| 2. Print Chart | ✅ since 4.3.8, see §5a (Knut's rule of 2026-10-20, confirmed by Basti, 2026-10-20) | `runs/runN/meta.json` / `runs/runN/verifications/meta.json` / `cal/meta.json`, key `print_settings` |
| 3. Measure | ✅ | `runs/runN/meta.json` / `cal/meta.json` |
| 4. Build Profile / Calibration & Profiling | ✅ | `runs/runN/meta.json` / `cal/meta.json` |
| 5. Check & Refine | ❌ for now | — |

### 5a. ✅ Confirmed behaviour: every Print Chart setting is the run's own (4.3.8)

**Confirmed by:** Basti, 2026-10-20

Knut, by email, 2026-10-20 ("Print Chart settings bug"):

> *"When printing a chart in run1, where I define printer settings in Print
> Chart tab, and then define another run (run2), with another paper and chart,
> then define print settings in Print chart tab, and then go back to run 1, the
> print settings on run1 changed to what I selected in run2… All the print
> settings should be 100% individual per run and should never change on a run
> based on settings made on a different run, while moving back and forth
> between runs…"*

This is §0's rule (*"several actors can change that parameter"*) applied to the
tab §5 left out. Knut has stepped back; Basti approved the rule and the rules
PS-1 to PS-8 below, as built, on 2026-10-20.

**What was wrong (4.3.7, measured on screen).** The printer and every option row
(paper size, media type, paper source, quality, every row the driver offers)
were kept only on screen and in Save as Defaults (`last_printer`,
`print_opts_<queue>` in the preferences). No run change and no tab change
reloaded them, so the run looked at last decided what every run showed and
printed with, and a restart put every run back on the saved defaults. The
Colour / Rendering intent / Route rows (feature A, §11 Q5) and the PostScript
form row (§1.3) were already per target.

| # | Rule, as built | Where |
|---|---|---|
| PS-1 | The printer and every option row belong to the target, beside the rows that already did: `print_settings["printer"]` and `print_settings["printer_options"] = {queue: {option: value}}` ("" is "Printer Default"), in the store §10 F1 names (run, the run's verifications, the calibration). Options are kept per queue, so choosing another printer for a run and going back to the first keeps both | `TabPrint.save_target_settings`, `_printer_snapshot` |
| PS-2 | Loaded at §2's events (L1 tab shown, L3/L4 target change of the visible tab), written at §3's (W6 tab left, Q-1 pulldown opened, app quit, Close Project) | `TabPrint.load_target_settings`, `_apply_target_printer`, MainWindow as for every storing tab |
| PS-3 | A write goes only to the target whose values are on screen (the tab remembers which store it last loaded). Close Project asks every tab to save; the Print tab, last loaded for run 1 and hidden while the bar moved to run 2, writes nothing (§2.0) | `_print_loaded_for` |
| PS-4 | Nothing stored (§4 S4/S5/S8/S9, every run made before 4.3.8): the saved defaults, else the first printer at "Printer Default". The printer and options are written only after the USER changed the printer or an option row since the load (or the target was seeded, PS-6): what the app sets by itself, the first listing of printers, the paper size preselected for the chart and the quality row's preselection, is not a change. So a target that is only looked at keeps nothing stored and goes on following the saved defaults. No migration | `_wanted_printer`, `_saved_options_for`, `_printer_dirty` (`_on_printer_picked`, `_on_option_changed`) |
| PS-5 | A verification with nothing of its own prints with its run's printer and options (the sheet must print as the run's did). Changing them on the verification gives it its own (F1); the run's are not touched | `_printer_settings_to_load` |
| PS-6 | A run made in this session starts on the printer settings STORED by the run it was made from, as the bar saw it, from its very first load (also with the Print tab on screen, where the origin is noted before the load): the run selected when "New run" was chosen (Generate on New run, a preset), the run selected before a run made directly (Add as a new run), a refined run's parent (`parent_run`); a verification source gives its own, else its run's. They are written into the new run when the tab is next left (a seed counts as a choice). The source is noted at every change of the bar, not taken from what this tab showed last; held in memory, so a new run first opened here after a restart is PS-4. A source with nothing stored gives nothing. A duplicated run carries exactly its source's `print_settings` (`DUPLICATE_META_CARRY`), "nothing stored" included, and is never seeded. The calibration never seeds (N-6) and is never seeded | `_note_target_change`, `_printer_settings_to_load`, `_printer_settings_of_source` |
| PS-7 | The calibration keeps its own printer and options in `cal/meta.json` (`CalibrationMeta.print_settings`, new; an older ChromIQ carries the key unread). The same write also records the Rendering intent and Route there (the calibration has no Colour row; nothing reads them for it). Its PostScript form stays the project's (§1.3) | `core/file_manager.py`, `save_target_settings` |
| PS-8 | A printer that is no longer installed: the target opens on the saved default printer (else the first listed), and its stored printer and options stay as they are until the user changes the printer or an option row; then the new printer is stored and the missing queue's options are kept under its name | `_apply_target_printer` |

**Stays global, and why:** Save as Defaults (`last_printer`,
`print_opts_<queue>`) is the seed for a target with nothing stored (§1.1 "the
defaults in Preferences"); "Use default macOS printer dialog", "Confirm before
printing" and the PDF fallback are Preferences (§1.1); the quality row's
preselection from the macOS dialog's history (`printer_memory`) is a starting
point per printer and paper, not a choice, and a stored quality wins over it.

**Not covered, said plainly:** on the macOS dialog route the printer, paper and
driver options are chosen in macOS's own print dialog, which ChromIQ opens and
does not fill from the run; macOS keeps what was last used there. That is not a
control of this tab, and making it per run would mean storing and restoring the
dialog's print settings, which needs its own measurement on screen first.

Tests: `tests/test_438_b_print_settings_belong_to_their_run.py` (Knut's steps,
printer per run, restart, verification, calibration, new run, the hidden-tab
write, MainWindow's own events).

---

## 6. What this touches

| # | Feature | Impact |
|---|---|---|
| 1 | `.channels.json` | gains the fields it does not yet carry. Old charts load with what they have; the rest come from defaults |
| 2 | Restore Used Chart | **improves** — restoring a chart restores the settings that made it |
| 3 | Duplicate run | the copy takes the source's settings, since it takes the source's chart |
| 4 | Delete + renumber | settings follow their run, like `meta.json` |
| 5 | Presets | unchanged. A preset still loads into the panels; W2 then records it for the target |
| 6 | Save as Defaults | unchanged, and more useful: it is now the answer to "start every new run like this" |
| 7 | Restore Factory Defaults | unchanged; resets the defaults, never a target's stored settings |
| 8 | Build Profile | needs a store of its own — `runs/runN/meta.json` |
| 9 | Calibration & Profiling | the same, in `cal/meta.json` |
| 10 | Measure | the same store as 8/9, a separate key |
| 11 | project.json | untouched |

---

## 7. The two risks, stated plainly

**A. A stored setting that no longer exists.** A chart made today, opened after
a parameter is renamed or removed. The loader ignores what it does not
recognise rather than failing — the rule `RunMeta.from_dict` already follows.
Knut's *"some cases can occur if user deletes a file"* is the same risk from the
other end, and gets the same answer: fall through to S4/S5/S8.

**B. Loading settings must not trigger a rebuild.** Filling twenty widgets fires
twenty `changed` signals, and with auto-update on that would redraw the chart —
possibly over a measured one. This is the one that would actually hurt, so it
gets its own test.

> ⏳ **Awaiting confirmation** — the *mechanism* below, not the rule above.
> The rule stands as written and is not in question.
>
> **Confirmed by:** *nobody yet.*
>
> This paragraph used to say the fill "is guarded the way
> `_set_target_text_fields` already guards the two text fields" — a flag raised
> for the duration of the fill. **That shape cannot do the job here, and the
> code that implemented it shipped the very bug B forbids.** Driven on screen,
> 2026-08-26: selecting a different run in the bar re-laid out that run's chart
> and rewrote it to disk — no Generate, no knob, no mode switch.
>
> A flag fails because `_on_target_changed` fills the panel **twice** — once
> through `load_target_settings`, and again through `_display_run_chart` →
> `_restore_chart_settings` — and the second fill runs after the flag is down.
> Guarding the first only moves which line arms the rebuild. Adding a third
> filler later would defeat a flag again.
>
> **The episode is the unit, not the flag.** At the END of the whole operation,
> on every exit path including the ones that raise, cancel any queued redraw and
> re-baseline the layout fingerprint to what is now on screen — ChromIQ does
> this in `TabChart._settle_live_preview`, called from `_on_target_changed`,
> `_switch_mode`'s post-generate transfer, preset load, Manual's Reset and
> `reflect_loaded_chart`. An edit the user makes AFTER the operation still
> triggers a redraw normally.
>
> The flag (`_loading_target_settings`) still exists and still does its own job
> — stopping a load from re-entering the writer (§7 C). It is simply not what
> keeps B true.

**C. (added by §2.1) A load that runs before its write.** Covered by making the
target change one guarded write-then-load step. This is the job the
`_loading_target_settings` flag really does, and the one it can do: it is a
re-entrancy guard over a single call, not a rebuild guard over a whole operation
(see the note under B).

---

## 8. The test requirement

Knut's, verbatim, and it is stricter than a normal feature's:

> *"The testing of the implementation must verify by on-screen control of app
> that changing every parameter (non-global) in every tab included in this
> specification is recorded in the log correctly (with set value) in reference
> to set value on-screen and that each parameter has the correct stored tag and
> value in the relevant json file. Both empty/disabled and filled/enabled values
> shall be tested. The test plan and actual tests shall also verify updating of
> every single parameter before and after writing to json file, and that loading
> of settings file happen at the exact correct events and times, such as on
> enabling any of the tabs etc."*
>
> *"Expand demo project package with tests to verify loading and saving of
> parameters from all input sources / activation events."*

Read as requirements:

| # | Requirement |
|---|---|
| **R1** | **On-screen**, driving the real window — not a fixture. Every non-global parameter on every in-scope tab. |
| **R2** | For each parameter: the **on-screen value**, the **logged value**, and the **JSON tag and value** must agree. Three-way, not two. |
| **R3** | Each parameter tested **empty/disabled and filled/enabled**. A control that stores nothing when it is off must be shown to store nothing, and to come back off. |
| **R4** | Each parameter checked **before and after** the write, so a value that only appears to be stored is caught. |
| **R5** | Loading is verified to happen **at exactly the events in §2 and at no others** — including that activating a tab loads, and that typing does not. |
| **R6** | The demo project package gains steps that exercise **every input source and activation event** in §2 and §3. |

**R1 is the reason this is not a unit-test task.** The parameter list is
generated (S1.1), so the test is generated from the same list: every widget the
registry yields is driven, and a parameter added later is tested automatically
or the test fails for not knowing what to do with it.

**R3 has a trap worth naming now.** "Empty" and "absent" are different in JSON,
and `-D ""` is not the same as no `-D`. The store records which of the two it
is, and R3 checks both directions.

---

## 9. What is settled and what is not

**Settled** (Knut, beta.157):

1. §1 list is right, **with Measure added**.
2. Write on **leaving a tab** and on the tab's **main button** — Generate Chart,
   Build Profile, Start/Continue Measurement.
3. Measure is **in** scope.
4. The four missing rows in §4 (S2–S5).

**Answered 2026-08-06 — nothing is open:**

| # | Question | Knut's answer |
|---|---|---|
| **Q1** | Are **page count** and **instrument/paper** per target, or per project? | *"yes, per target"* — §1.2 stands as written |
| **Q2** | On **app quit** (§3, W6): write silently? | *"yes, write silently"* — no prompt, no notice |

**The specification is therefore complete and the next step is the test plan**
(§8, R1–R6), then the implementation, in that order — Knut's own sequencing.

---

## 10. The 2026-08-11 rulings — run-type store split, visible-tab reload, sidecar precedence

The on-screen switching drive (`scripts/drive_per_target_settings.py`, the
driver §8/R1 called for) found two faults on 2026-08-11; both were reported
and Knut ruled on them the same day. **His rulings are binding design.**

**F1 — a verification's settings are its own.** Knut:

> *"I think the verification chart shall have its own settings, separate from
> the profile run's settings, and when a verification chart is stored in the
> verifications/<date_time>/chart/ folder when a measurement starts, the
> settings are also backed up with the chart, thus can be restored."*

So the §5 store column reads, per run type: Profiling → `runs/runN/meta.json`;
**Verification → `runs/runN/verifications/meta.json`** (one set per run's
verification tree, shared by its dated checks the same way the chart is);
Calibration → `cal/meta.json`. The two description/notes TEXT fields are not
part of this ruling — they stay on the per-run description design (§9 Q4).

**F1a — a verification starts on its profile's measurement mode.**

**Confirmed by:** Knut, 2026-11-30.

When a verification is measured, the Measure tab pre-selects the measurement
mode its profile run was built from. This does not break F1: the value is
stored in the verification's own store, and the setting stays fully available
to change. When the person sets a mode that differs from the profile's, a
warning window says so.

#### ⏳ Awaiting confirmation: F1a as built (2026-11-30)

**Confirmed by:** *nobody yet.*

The rules are `workflow/verify_mode.py`, the Measure tab's part
`ui/verify_mode_ui.py`; the texts are M-VERIFY-MODE-* in §M-PROPOSED of
`unified_measurement_management.md`.

- **The profile's mode** is read from the build's own record,
  `profile_build["measurement_mode"]` (`workflow/measurement_mode.py`, written
  by every build since 4.3.76, the Beta on or off), never from the Beta's
  `measurement_condition`. It counts only while the record names the run's
  profile as it is now (file name, size and SHA-256, as
  `check_colorimetry.built_colorimetry` checks): a profile put back, copied in
  or built before 4.3.76 is "not recorded", and then nothing is set and
  nothing is checked. "Mixed" (a merge of readings in several modes) and M3
  are shown in the line only.
- **Which control.** An i1Pro family chart by hand: the MANUAL "Spectral filter
  type (-F)" row (M0 = the row off, the instrument's normal mode; M1 = on, D50;
  M2 = on, UV cut). With the i1Pro 2 dual scan on, the same row is the
  condition choice. The i1iO table: the same row, which feeds the table's dual
  plan. An FD-9 chart (FD-9 support on): its own "Measurement condition" list;
  the FD-9's module is not changed. Any other instrument, and the IMPORT
  module: nothing is set. Guided has no mode control; the module is never
  switched.
- **"Cannot be set here"**: M1 or M2 with the dual scan set to "Off" (until
  4.3.134: without the dual scan Beta) when the
  instrument known before START (its own report in this app run, the USB
  list, the model it reported last time) is an X-Rite i1Pro 2, or, when no
  instrument is known, when the profile's readings came from an i1Pro 2 (a
  dual scan, or an import naming it); an i1Pro 3 known before START can be
  set whatever read the profile, and the i1iO table while the dual scan is off or the reading program
  cannot do it on the table. Nothing is set; the line and START say so.
- **The record** `measure_settings["profile_mode"]` = `{"profile", "set",
  "by": "app" | "person", "accepted"}` lives only in the verification store
  (`runs/runN/verifications/meta.json`), decided by the store, and travels
  with the chart's side files like the rest. `by` is worked out from the
  values when the settings are written (the control still holds what the app
  set = app). `accepted` is cleared when the profile's mode changes.
- **When it is set**: at the end of every load of a verification target,
  only when its store is empty (§4 S5) or its record says `by: app` (then a
  rebuilt profile moves the value with it). An old store (settings written
  before F1a, no record) and a record `by: person` are left exactly as they
  are; START covers them. A dated verification whose measurement holds
  readings is not re-evaluated (S-A1 governs a continued measurement).
- **On the way out** of a verification, a mode the app set and nobody changed
  goes back to the saved defaults, so a New run (seeded from the screen, §4a)
  and every other target never opens on it.
- **A starting value in the sense of §4c D-1 to D-4**: the pre-selection sets
  only what the person has not chosen, and its own write is not an answer.
  **Save as Defaults** therefore leaves the -F row's defaults as they were
  while the row holds the app's value (D-3); the FD-9's list is not part of
  Save as Defaults either way. A value the app set that can no longer be set
  (a Beta switched off, another instrument, a profile whose mode is no longer
  known) goes back to the saved defaults at the next load.
- **The windows.** On the person's own change of the control (a click on the
  row's tick, a choice in its list, the FD-9 list): M-VERIFY-MODE-DIFFERS,
  "Use {profile}" (the default; Return, Esc and the close box) or "Keep
  {chosen}" (noted as accepted). At START, at the very top, before the FD-9
  and the i1iO table hand-offs, for a difference nobody was asked about:
  M-VERIFY-MODE-DIFFERS-START with "Measure in {profile}" (the default; sets
  the control and carries on), "Measure in {chosen}" (noted as accepted) and
  Cancel (Esc; nothing started, nothing changed); in GUIDED and the
  "cannot" cases only "Measure in {chosen}" and Cancel. It only asks: no
  table or instrument command is sent from it (it reads the settings, the
  operating system's USB list and, only while the dual scan is not "Off", the
  reading program's list of what it can do). A continued measurement (Refine
  / resume, an engine autosave to continue, the FD-9's Resume) is not asked
  about. No sound.
- **Not asked** when the read keeps the profile's mode anyway (an i1Pro 3 with
  "X-Rite i1Pro 3: keep M0, M1 and M2 from every scan" on, or an i1Pro 2 dual
  scan, which needs no other option since 2026-12-28) and the profile's build recorded that mode for the
  reports: §62.1 of `measurement_report_limits.md` then judges in the
  profile's mode. When the instrument is not known before START, the window
  asks and adds a paragraph that is true either way (M-VERIFY-MODE-MAYBE-KEPT).
- **The line**, verification targets only, under the chart file, with an (i):
  the profile's mode, "This verification starts in the same mode." while the
  app's value is on screen, and for an imported dated verification whose file
  names another mode, a sentence saying so (no window).
- **Nothing else changes**: Profiling, Calibration and New run measurements,
  their stores and command lines, and every report are byte for byte what
  they were (`tests/test_verify_mode_changes_nothing_else.py`).

**F2 — every tab saves and reloads the same way.** Knut:

> *"All tabs must save-on-change-from/reload-on-change-to a tab, and each tab
> must also save and reload in the same manner that Create Chart does, using
> same method and trigger mechanism (click on any of the profile run or run
> type input boxes is saving settings of current tab open and visible, and
> selecting an actual value in the pull down lists loads the settings of the
> tab selected to be loaded.) Same principle, same method."*

This is §2 L3/L4's "the visible tab loads at once", now wired centrally in
MainWindow (`changed` → `_load_settings_of_visible_tab`) beside the existing
write trigger (Q-1). Before the fix, Measure and Build Profile kept the OLD
target's values while visible and then filed them onto the new target — the
§2.1 corruption from the load side.

**Sidecar precedence (the L5/L4 question).** Knut:

> *"The charts sidecar is the correct value to use. When a chart is restored,
> the chart sidecar will overrule the settings for the chart for that
> specific run type."*

**F3 — the six calibration-owned rows follow the selected target.** Found by
the same drive after F1/F2 were fixed: the first run visited after the
Calibration target inherited the calibration's six rows (`targen
-f/-e/-B/-s/-G`, `printtarg -r`) into its own store — the load-side skip that
protects the calibration's values left them on screen, and the next write
filed them. Sebastian ruled (2026-08-11): go ahead with the recommendation —
**ownership follows the selected target**. The calibration owns the six rows
while it is selected; a run owns all of its rows while it is selected.

**Sidecar note (from the same drive):** on a target whose chart carries a
recipe, the chart sidecar rewrites the patch count on selection (L5) over the
stored value — correct per the sidecar-precedence ruling above; the drive
excludes `targen -f` from cross-target verdicts for that reason.

### ⏳ Awaiting confirmation — implemented 2026-08-11, not yet confirmed by a human

**Confirmed by:** *nobody yet.*

- F3: `_apply_calibration_knobs` now runs BEFORE the load in
  `_on_target_changed` (the incoming target's values always have the last
  word), and the nothing-stored reset skips the six rows only while the
  calibration is the selected target. The switching drive is fully green
  (74/74) with this in.

- The store split is implemented in `workflow.per_target_settings
  .store_for_target`; the settings file at the root of `verifications/` is a
  chart **side file** (`CHART_SIDE_FILES`), so the measurement-start snapshot
  backs it up into `<date_time>/chart/` and Restore Used Chart restores it,
  archiving the replaced live file into `old/` first. A snapshot from before
  this feature (no settings backup) leaves the live settings untouched. A
  verification chart Replace archives the chart and keeps the settings live.
  A settings edit never makes a dated check look like "a different chart".
- The visible-tab reload is central and covers every storing tab; verified on
  screen by standing on Build Profile through run1→run2→run1→run2.
- Existing projects: settings written before the split (under either run
  type) stay in `runs/runN/meta.json` and now belong to Profiling; a
  verification target starts on defaults (§4 S5) and records its own from
  first use. No files are moved by migration.

#### ⏳ Awaiting confirmation: an i1iO sheet in pieces is kept as a paper (2026-11-25)

**Confirmed by:** *nobody yet.* A sheet larger than the i1iO table is stored with a target like any
paper (Guided's paper and number of sheets, Manual's recipe). How it is cut is not a setting of the
target: it is worked out at Generate and stored with the chart. Tests:
`tests/test_i1io_pieces_persist.py`.

#### ⏳ Awaiting confirmation: "Also use measurement data from the pre-conditioning profile" never carries over (2026-12-28, for 4.3.133)

**Confirmed by:** *nobody yet.*

The tick belongs to the run (`merge_preconditioning` in its `meta.json`, fault
F1 of 2026-12-09). A refined run that never made the choice shows the default,
not ticked. Before, the box kept what the run shown before it had, and a build
then stored that for the new run. Showing the default writes nothing. A tick
made on a run that has no `meta.json` stays while that run is shown.

## 10a. Related documents

- [`per_run_description.md`](per_run_description.md) — the description field; §5 T5.1 of it is reversed by §4 here
- [`measurement_exit_strategy.md`](measurement_exit_strategy.md) — every window that can end a measurement
- [`unified_measurement_management.md`](unified_measurement_management.md) — the model these all sit inside
- [`per_target_settings_test_plan.md`](per_target_settings_test_plan.md) — **the test plan for this document** (R1–R6 worked out)
- [`dev_folder_layout.md`](../dev_folder_layout.md) — where `meta.json` and the chart sidecars live


## ⏳ Awaiting confirmation: point 10 of Knut's check of 4.3.90 (2026-12-04, for 4.3.91)

**Confirmed by:** *nobody yet.*

*Written 2026-12-04 from Knut's point 10 ("Having selected the above run 10, if I select
Profile run = New run, and then Generate Chart, I get a chart for FD9, not the currently
loaded setup I had. This is wrong.") and his ruling on N-1 quoted in §4a. What follows is
what the app does, verified by tests and on screen with his own run folder; it is not
confirmed by the ruling.*

* **The block follows the active run.** Leaving a profiling or verification run writes
  its settings into `<run>/cache/new_run.json` every time (`TabChart._seed_new_run_block`),
  so a block an earlier version wrote and kept (his run 10 held an FD-9 block from
  00:24 after the run had become an i1iO chart at 12:55) is replaced the next time the run
  is left.
* **The screen never shows one instrument while another is built.** The block holds the
  parameter rows only, so choosing "New run" used to move the instrument row and leave the
  ChromIQ layout panel on the run's instrument. The panel is now put on the block's
  instrument as soon as the block is on screen (`_align_panel_to_row_instrument`).
* **A disagreement is never built silently.** If the visible layout panel still shows
  another instrument than an instrument only the layout engine lays out (the FD-9, the
  CR30, the i1iO, the i1iSis, the Barbieri), Generate Chart puts the panel on that
  instrument first and the log says so in words: "The layout settings showed …, but the
  instrument chosen is …" (`_refuse_two_instruments`, which never refuses: the build
  followed -i before too, B8-1360, only without a word). A built-in preset's own sheet is
  not checked by it.


## ⏳ Awaiting confirmation: Duplicate copies every profile of the run (2026-12-28, for 4.3.134)

**Confirmed by:** *nobody yet.*

Decision: Duplicate copies all profiles of the run (Sebastian, 2026-12-28). The details are ours.

* **Which files.** Every `.icc` and `.icm` in the run's own folder, whatever it is called: the
  profile, its ICC version 4 twin, `merged.icc`, `calibrated.icc`, the comparison profile, renamed
  profiles, scanner profiles. `preconditioning.icc` is listed and copied with the refinement files.
  The `old` folder stays with the original run. Names in capitals count the same.
* **An extra profile that cannot be read** (any that ChromIQ itself does not work with. That includes
  the ICC version 4 twin, although ChromIQ made it for the run) is left out, and a window names it after
  the copy is made. A file ChromIQ works with that cannot be read, or a disk that is full, still ends the
  whole Duplicate, and nothing is left behind.
* **The same answer in the copy.** The record of how the profile was built (`profile_build`: which
  file, M0, M1 or M2, colorimetry, measuring mode) goes along when the profile it describes does.
  Check & Refine, Build Profile, the report and the live colour check therefore use the same
  profile and condition as in the original run. Without that profile there is no record.
