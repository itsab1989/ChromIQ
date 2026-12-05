# Adding a built-in (non-deletable) Create Chart preset

ChromIQ ships a handful of **built-in presets** in the Create Chart → Manual
**Presets** dropdown that the user can't delete. This guide explains how the
mechanism works end-to-end and how to add, rename, or re-file one.

> **History.** Earlier builds had three kinds of built-in (a *ti1-based* preset
> that ran `printtarg` on a bundled `.ti1`, *targen-based* parameter presets,
> and *prebuilt-files*). Those were all replaced by the four prebuilt-files
> charts below; the ti1-based / targen-based machinery was removed (see the
> "remove dead TC9.18/ColorMunki preset code" commit). If you need to revive a
> run-`printtarg`-at-selection preset, recover the old `_apply_tc918_preset` /
> `_generate_from_ti1` wiring from git history — `_generate_from_ti1` itself is
> still present (it backs the *user* preset "attach a .ti1" feature).

Built-ins now come in **three kinds**:

1. **prebuilt-files** (the four "by Pharmacist" page-image charts) — a complete, ready-made
   target is bundled and just copied into the run; **no targen/printtarg**.
2. **ti1 → printtarg** (the 17 "TC9.18+Spyderprint Grays" charts, see the
   dedicated section below) — one shared `.ti1` is bundled and **printtarg is run
   at selection** with a fixed per-preset layout. **targen is greyed** (the patch
   set is fixed) but **printtarg stays editable** so you can re-layout it; only one
   small `.ti1` ships instead of 17 sets of page TIFFs. An "Edit patch recipe"
   override checkbox can unlock targen (→ a fresh, different patch set).
3. **ti1 → layout engine** (the two "Scanner" charts by Knut, #100) — the same
   `_Ti1Preset` machinery as kind 2, but the row sets `layout_recipe`
   (a full `LayoutRecipe.to_dict()`): selecting it turns the ChromIQ layout
   engine **on** (`_on_preset_selected` flips the engine checkbox to match the
   preset kind before dispatching), `_seed_knut_preset` seeds the Manual layout
   panel from the recipe instead of the printtarg widgets, and the bundled
   `.ti1` builds through the engine (`_generate_from_ti1` routes there while
   the engine setting is on). `group="Scanner"` files the row under its own
   dropdown/overlay header instead of an instrument group (`display_group`).
   targen is greyed like kind 2; the engine layout panel stays editable.
   Assets live under `assets/charts/knut/rgb/scanner/<paper>/chart.ti1`, each
   with a `recipe.json` sidecar (the full New-chart design, #107) so the
   presets appear in "Load setup from preset" and seed the editor's New Patch
   Set window. Tests: `tests/test_scanner_builtin_presets.py`.

All kinds grey one or both parameter panels while active, with override
checkboxes to unlock them — see **Panel locks + override checkboxes** below.

The prebuilt-files kind is described first.

A complete,
pre-generated target (`.ti1` + `.ti2` + page `.tif`s) is bundled in `assets/`.
Selecting one prompts for a name, copies the bundled files into a fresh
`~/ChromIQ/<name>/runs/<current>/` folder under the canonical `chart` stem, and
loads the TIFFs — **no `targen` or `printtarg` runs**, so the parameter panels
are greyed out while the preset is active.

**Scanner geometry.** Because nothing runs at selection, these bundles used to
carry no `channels.json` layout block, so the copied runs couldn't be turned
into scanner targets (Knut). Each bundle now ships a `<stem>.channels.json`
whose exact patch grid was **derived from the bundled render itself**,
colour-verified patch by patch against the bundle's own `.ti2`
(`workflow.layout_from_render`, `engine: "derived"` — same schema as an engine
chart's exact geometry). Regenerate it with
`python scripts/derive_prebuilt_geometry.py` after adding or replacing a bundle;
`_create_prebuilt_target` already copies the sidecar into the run.
A bundle whose render disagrees with its own `.ti2` fails derivation and ships
**without** geometry — correct-or-absent, never guessed — and the underlying
bundle should be regenerated. That happened once: the i1Pro/A4 `tc924` set,
whose patch V16 rendered white where the `.ti2` said grey. It was parked, and
then removed outright in #164 rather than regenerated.

**None ships since 4.3.1.** The last four (below) were withdrawn by Knut
(#182 5875467209) for five more "by Pharmacist" charts with a page layout,
imported the same way as the nine of beta 47 (next paragraph). The mechanism is
all still here, and its tests build from the four bundles moved to
`tests/fixtures/charts/prebuilt/` and registered per test by the
`prebuilt_bundles` fixture (`tests/_prebuilt_fixture.py`), so a chart that
can only come as page images still has somewhere to go.

The four that shipped until 4.3.0 (all RGB). Labels follow the same
`Instrument · Paper-NNNNp-Mpages Name by Pharmacist` convention as the
ti1→printtarg presets below (patch width / orientation omitted — not stored for
these pre-rendered charts):

| Label (in the dropdown)                                       | Instrument | Asset leaf |
|---------------------------------------------------------------|------------|------------|
| ★ i1Pro · 10x15cm-600p-4pages by Pharmacist                   | i1Pro      | `i1pro/100x150/photocard600` |
| ★ i1Pro · 13x18cm-648p-3pages by Pharmacist                   | i1Pro      | `i1pro/130x180/photocard648` |
| ★ ColorMunki · A4-702p-2pages ABW-optimized by Pharmacist     | ColorMunki | `colormunki/a4/abw702` |
| ★ ColorMunki · A3-924p-1page TC9.24 by Pharmacist             | ColorMunki | `colormunki/a3/tc924` |

**Seven more were withdrawn by Knut in beta 47** (#182 5860041950): the i1Pro
A4 1110 ABW, the three TC9.18 extended greys (i1Pro A4, i1Pro Letter,
ColorMunki A3+), the ColorMunki A4 TC3.00 and the two i1Pro 1944 extended
targets. They were replaced by nine "by Pharmacist" charts WITH a page layout,
which are not prebuilt-files presets at all but `_Ti1Preset` rows (kind 3,
ti1 → layout engine): `_pharmacist_preset` in `ui/tabs/tab_chart.py`, one
folder each under `assets/charts/pharmacist/rgb/fulllayout/<slug>/` holding
`chart.ti1`, `layout.json` (the export's `layout_recipe`) and, for a "Full
layout setup", `recipe.json` (its `editor_recipe`). The one without a
`recipe.json` (the ColorMunki A4 TC3.00 Target) carries the marker
`KNUT_LAYOUT_ONLY_SUFFIX`, " · Layout, but no editor setup". Re-import with
`python scripts/import_pharmacist_presets.py <export-folder> --write`, which
clears the sender's clip-image path and drops `seed_fixed`, and nothing else
but re-point the editor design at the chart's own instrument and paper. It
imports the stems the folder holds, so a batch (4.3.1 sent five) needs no
other file. Knut's 4.3.1 batch: ColorMunki A3+ 924, A4 624 and A3 725
"Ergonomical target", i1Pro 4x6" 600 and 5x7" 702 "Real World Target", all
five a Full layout setup.

**The two photo-card charts (Nelson Lau, 2026-09-08) are the first whose paper
folder is a size rather than a name**, and that is a mechanism, not a one-off. A
folder called `<W>x<H>` (millimetres) is already a valid printtarg `-p` custom
size, so `_prebuilt_paper_code` returns it verbatim and
`ParameterWidget.set_value` routes it to the layout panel's "Custom (enter
dimensions)" row with the W and H boxes filled. Nothing has to be added to
`data.patch_db.PAPER_SIZES` for a new sheet size, which matters: that list feeds
seven other hand-maintained tables (the `-p` choices in `parameters.yaml`, the
`labels` overlay in thirteen translations, the layout engine's papers, the
`.ti2` reverse map, the Patch Set Editor's own order, `EXCLUDED_PAPERS` and
`ENGINE_EXCLUDED_PAPERS`) plus sixteen measured capacity tables. Adding a size
to the dropdown WITHOUT its capacity rows makes the app report a five-fold
over-estimate: measured, `_binary_search` answers **443** for a 100x150 sheet
whose true i1 capacity is **90**.

`_prebuilt_paper` gives such a folder a readable label, and
`_PREBUILT_PAPER_LABELS` names one better where the paper is sold under a name
("10 × 15 cm (100 × 150 mm)" rather than "100 × 150 mm").

These two also carry a `PREBUILT_PRESET_NOTES` entry, an extra tooltip
paragraph for a chart that needs something said about it. Theirs is that the
sheet is printed almost edge to edge: ink reaches within about 1 mm of the paper
on the 13 x 18, where every other bundled chart keeps 12 mm or more top and
bottom.

---

## File / function map (`ui/tabs/tab_chart.py`)

**Constants (module level)**

- `TC924_PRESET_KEY` / `TC924_PRESET_LABEL`, `ABW1110_*`, `TC300_*`, `ABW702_*`
  — one sentinel `userData` key + one display label per preset. The combo entry
  is matched by its **key**, never its text.
- `PREBUILT_PRESETS: dict[key -> (asset_stem, default_name)]` — the registry.
  `asset_stem` is the path *without* extension under `assets/`; it locates
  `<stem>.ti1`, `<stem>.ti2` and the `<stem>_NN.tif` pages in that leaf folder.
- `DISABLED_BUILTIN_PRESET_KEYS` — keys shown greyed-out and non-selectable
  (park a preset here pending a fix instead of deleting it). Currently empty.
- `BUILTIN_PRESET_KEYS = frozenset(PREBUILT_PRESETS)` and
  `BUILTIN_PRESET_LABELS` — protect built-ins from the delete button and stop a
  user `.json` from shadowing one.
- `BUILTIN_PRESET_GROUPS` — the single source of truth for *which* built-ins
  exist and *how they group by instrument*, as
  `[(instrument, [(combo_label, overlay_label, key), …]), …]`. Both the dropdown
  and the overlay read it, so they can't drift apart.

**Combo population**

- `_populate_preset_combo` — adds "none", then the user presets, then the
  built-ins grouped by instrument with separators (built from
  `BUILTIN_PRESET_GROUPS`, sorted by instrument name, curated order preserved
  within a group via stable sort). There is no Guided-mode filter — every
  built-in is listed in both modes. (This paragraph used to claim Guided showed
  only "the recommended starter (i1Pro TC9.24)". It never did, and that preset
  no longer exists.)
- `_add_builtin_preset_item` — appends a bold, tooltipped, pinned entry;
  `disabled=True` greys it out and blocks selection.
- `_prebuilt_tooltip(paper)` — the tooltip body for a prebuilt preset.
- `_builtin_default_name(key)` — the name suggested in the prompt
  (`PREBUILT_PRESETS[key][1]`, else `"chart"`).

**Built-in presets overlay** (`ui/builtin_preset_popup.py`)

- A star button (`BuiltinPresetButton`) sits at the right edge of the
  GUIDED / MANUAL switch row. Clicking it opens `BuiltinPresetPopup` — a
  speech-bubble (same look as the masthead Tools popup) listing the built-ins
  under instrument headers, built from `BUILTIN_PRESET_GROUPS`.
- `_open_builtin_preset_overlay` shows it; `_activate_builtin_preset(key)` wires
  a pick back through the dropdown: switch to Manual, then select the matching
  combo entry (or re-call `_on_preset_selected` if it's already current). So the
  overlay and the dropdown share the *exact* same name-prompt + generate flow.

**Selection → creation**

- `_on_preset_selected` — for any `BUILTIN_PRESET_KEYS` entry: guard against a
  running process, prompt for a target name (Cancel reverts the dropdown), then
  route straight to `_apply_prebuilt_preset(key, name)`.
- `_apply_prebuilt_preset` — sets `_prebuilt_active`, seeds the instrument and
  paper the bundle was made for (`_prebuilt_instrument` / `_prebuilt_paper_code`,
  both parsed from the asset path), snapshots the targen + printtarg signatures
  as the change-detection baseline, greys both panels (locked), then calls
  `_create_prebuilt_target`.
- `_create_prebuilt_target` — copies `<stem>.ti1`/`.ti2` and the `<stem>_NN.tif`
  pages into the run as `chart.ti1` / `chart.ti2` / `chart_NN.tif`, clears
  `_last_params`, and hands the TIFF list to `_on_generate_finished` (same path
  a generated chart takes). `resource_path()` resolves the asset in both dev and
  frozen builds.
- `_leave_prebuilt` — clears the prebuilt state, unticks the override boxes, and
  re-enables the panels (run when the user picks Default / a user preset / loads
  a different patch set).

**Panel locks + override checkboxes** (shared by both kinds)

Selecting a preset that supplies a fixed patch set or layout greys the matching
panel; an override checkbox above each panel (built once per tool in
`_make_manual_panel`, hidden by default) lets the user unlock it.

- `_update_preset_locks` — the single authority. A **ti1 preset**
  (`_ti1_preset_active()`: TC9.18, Knut, or a user preset with an attached `.ti1`)
  greys only **targen**; a **prebuilt** preset greys **both**. Each panel's inner
  content (`_manual_targen_content` / `_manual_printtarg_content` = its basic +
  expert sub-groups) is disabled, never the outer group — so the override row,
  which sits outside that content, stays clickable. Called from every apply /
  leave path and after every Default/user-preset selection.
- `_reset_override_checks` — unticks both boxes (signals blocked, no pop-up) on
  every selection so a freshly picked preset starts locked.
- `_on_override_clicked` — fires only on a real user click (not programmatic
  `setChecked`); shows the warning `InfoDialog` when the box is ticked on.
- **Generate-time routing** keys off the snapshots: for a prebuilt preset,
  `_on_generate` compares the live targen / printtarg signatures against the
  baselines — targen changed → fresh `targen→printtarg`; else printtarg changed →
  re-lay-out the bundled `.ti1` via `_generate_from_ti1` (same patches, new
  layout); else copy the bundled files. User-`.ti1` presets gate the same way on
  `_preset_ti1_targen_sig`.

---

## Asset layout

Charts are filed by **creator / colorspace / instrument / paper / target**:

```
assets/charts/<creator>/<colorspace>/<instrument>/<paper>/<target>/
    <stem>.ti1
    <stem>.ti2
    <stem>_01.tif
    <stem>_02.tif      # only multi-page charts
```

e.g. `assets/charts/pharmacist/rgb/i1pro/a4/abw1110/abw1110.{ti1,ti2}` +
`abw1110_01.tif` / `abw1110_02.tif`. The stem inside the leaf folder is the
`asset_stem`'s last path component; `PREBUILT_PRESETS` stores the stem path
without extension, so `_create_prebuilt_target` can find every file by globbing
`<stem>_*.tif` next to `<stem>.ti1`.

---

## Recipe: add another prebuilt-files preset

1. **Bundle the files.** Drop `<stem>.ti1`, `<stem>.ti2` and the page TIFFs
   (`<stem>_01.tif`, …) into
   `assets/charts/<creator>/<colorspace>/<instrument>/<paper>/<target>/`. Name
   the TIFFs `<stem>_NN.tif` (zero-padded, 1-based) — a single-page chart still
   uses `<stem>_01.tif`.
2. **Add the constants.** Define `FOO_PRESET_KEY = "__chromiq_foo_builtin__"`
   (unique sentinel) and `FOO_PRESET_LABEL = "★  <name> by <author>  ·  built-in"`.
3. **Register it.** Add `FOO_PRESET_KEY: ("assets/charts/.../<stem>", "<default-name>")`
   to `PREBUILT_PRESETS`. `BUILTIN_PRESET_KEYS` derives from the dict
   automatically; add the label to `BUILTIN_PRESET_LABELS`.
4. **Show it.** Add `(FOO_PRESET_LABEL, "<short overlay label>", FOO_PRESET_KEY)`
   to the right instrument group in `BUILTIN_PRESET_GROUPS` (add a new
   `(instrument, [...])` group if the instrument is new). This single registry
   feeds **both** the Manual presets dropdown (`_populate_preset_combo` derives
   its `builtins` list from it) **and** the Built-in presets overlay
   (`BuiltinPresetPopup`) — no other UI edit is needed. The overlay groups by
   instrument, so the short label should omit the instrument (e.g. just
   `"TC9.24 by Pharmacist"`).
5. **Verify** (see snippet below): the asset files resolve, the key is in the
   registry, and the suite passes.

---

## The ti1 → printtarg kind

> **Note (#89):** the 17 "TC9.18+Spyderprint Grays" presets that shared one
> bundled `.ti1` were **removed**; only the **Full layout setup** family (each
> with its own `.ti1` + `recipe.json`) and the "by Pharmacist" built-ins remain.
> The description below documents the now-retired shared-`.ti1` mechanism for
> reference — the dataclass defaults (`KNUT_TI1_ASSET`, `KNUT_SUFFIX`, …) are
> kept but no preset uses them.

These presets (`_Ti1Preset` dataclass + `KNUT_PRESETS` registry in
`ui/tabs/tab_chart.py`) all shared **one** bundled `.ti1`
(1168 patches) and differed only in their printtarg layout (instrument, page
size, `-a`, margin, `-A` spacer scale, `-R` seed). Selecting one:

- `_apply_knut_preset(key, name)` → `_seed_knut_preset(key)` seeds every
  printtarg control the recipe touches (and **resets** the optional `-A`/`-R`
  rows when the preset doesn't use them, so values can't leak between presets),
  sets `_knut_active=True`, snapshots the targen controls into `_knut_targen_sig`
  (via the shared `_targen_signature()`), then calls `_generate_from_ti1`.
- **ti1 reuse, signature-gated** (same as the TC9.18 built-in): on later
  **Generate** clicks, `_on_generate` re-lays-out the bundled `.ti1` with
  printtarg only **as long as the targen settings are untouched** (`_knut_active`
  and `_targen_signature() == _knut_targen_sig`). Change a *targen* setting and it
  falls through to a fresh targen run (the OFPS patch set can't be recreated by
  re-running targen, so this is opt-in). The Manual info box says which mode it's
  in. Changing only *printtarg* settings keeps the `.ti1` and just re-lays it out.
- **targen is greyed** (printtarg stays editable). To change the patch set the
  user ticks the "Edit patch recipe" override box — which, once a targen value is
  changed, drops `_knut_active` and falls through to a fresh targen run as above.
  Leaving a preset reverts its forced printtarg flags (`_reset_knut_overrides`),
  unticks the override box, and clears the flags.

### Full-layout-setup family (#63) — per-preset `.ti1` + recipe

**16** `_Ti1Preset` rows (slugs `fls_*`, label suffix
`KNUT_FLS_SUFFIX = " · Full layout setup"`) are Knut's exported Create-Chart
charts. The name highlights what sets them apart: each ships the **complete**
Create-Chart setup (colour-set recipe + layout), so they're meant as a basis for
new charts. (This family replaced the earlier "Wide-gamut" set — the label was a
misnomer.) They use the **same** ti1→printtarg machinery but each carries its
**own** bundled `.ti1` (varied patch sets: 480 … 2016) under
`assets/charts/knut/rgb/fulllayout/<slug>/chart.ti1`. The `_Ti1Preset` dataclass
grew optional fields whose **defaults reproduce the shared TC9.18 presets
byte-for-byte**, so only this family sets them: `ti1_asset` (per-preset `.ti1`),
`patches`/`white`/`black` (descriptive targen display), `no_strip_limit` (`-P`),
`suppress_left_clip` (`-L`), `tiff_16bit` (8- vs 16-bit `-T`/`-t`),
`triple_density` (the i1Pro-layout + ColorMunki-tag trick — set on the manual TD
checkbox in `_seed_knut_preset` **before** `-a`/`-m` so the recipe's own
scale/margin win over the TD `-a1.3/-m5` preset), and `suffix` (so
`default_target_name` strips the right tail). `_seed_knut_preset` reads those
fields instead of the old hard-coded constants, and `_apply_knut_preset` resolves
`p.ti1_asset`. To add another, append a row — no other wiring changes.
`test_knut_spyderprint_presets.py` is field-driven, so it pins both families.

The rows + bundled assets are generated from Knut's JSON+`.ti1` exports: the
build step normalises each preset's stored recipe (Set B) to the chart actually
built (Set A) — layout copied from `data.printtarg_*`, `fill_to` set to the
`.ti1` patch count — then writes `chart.ti1` + `recipe.json` under each slug.

**"Load setup from preset" (New chart):** every chart carries its recipe in a
per-folder `recipe.json` **sidecar** beside its `chart.ti1` (the general
built-in convention — `builtin_preset_recipe` reads the sidecar first; the old
shared `widegamut/recipes.json` store is gone). The recipe is keyed for display
as `"<instrument> <name>"`, e.g. `"i1Pro A4-924p-2pages-Portrait"`, since i1Pro
and ColorMunki variants can share a chart name.
`_NewChartDialog._available_preset_recipes` lists those with a ★.

`_Ti1Preset.key` is `__chromiq_knut_<slug>__`; the **slug**, not the display
name, is the stable identity — renaming a `name` must not change a slug.
`KNUT_PRESET_KEYS` folds into `BUILTIN_PRESET_KEYS`, the combo labels into
`BUILTIN_PRESET_LABELS`, and the entries merge into `BUILTIN_PRESET_GROUPS`
(by instrument), so the dropdown + overlay pick them up with no extra wiring.
`_builtin_tooltip(key)` routes these to `_knut_tooltip` (which shows the
printtarg line) instead of `_prebuilt_tooltip`.

> **3-decimal `-a`.** Several recipes are tuned to 3 places (0.929, 1.125, …) to
> land on an exact page count. The printtarg `-a` param carries `decimals: 3` in
> `parameters.yaml` (read by `ParameterWidget`), and `_build_printtarg_args`
> keeps a 3rd decimal only when the value needs it (`-a1.30`/`-a0.95` are
> unchanged). To add another such preset, append a `_Ti1Preset(...)` row — no
> other code change is needed. `tests/test_knut_spyderprint_presets.py` pins the
> seeded command against each recipe.

> **ChromIQ vs. Knut's literal flags.** Knut's commands use a lone `-M8`; ChromIQ
> emits `-m8 -M8` together, which is *functionally identical* (printtarg's `-m`
> and `-M` write the same margin; `-M` only also includes it in the TIFF). The
> i1 charts keep the left clip border (no `-L`, seeded off) to match Knut.

### ColorMunki family (Knut, 2026-08-16) — 45 charts, one shared recipe

Knut re-made the whole ColorMunki line-up from scratch and measured it on paper.
It **replaced** his ten `fls_colormunki_*` Full-layout-setup charts; the four
"by Pharmacist" ColorMunki prebuilts and the Red River ColorMunki variants were
deliberately left alone (Basti). Three of the retired `.ti1` files moved to
`tests/fixtures/charts/` — five margin-inspector tests are pinned against those
exact sheets.

What the family is for: margins and a clip border chosen so a ruler can be laid
across the sheet, so the **first and last** strip are both readable, and so the
knobs under the instrument can't catch on the page edge at the start of a read.
Every chart is engine-built with the helper markers **on** — at ~10 mm patch
width the ruler goes four markers below the strip being read, which is the whole
point of the 10 mm sizing. Most sizes come in a **Fast** and a **Slow Reading
Speed** cut (the ColorMunki's reading speed follows the patch count per strip),
plus three big-patch **Hand Held** charts.

Structurally it is the kind-3 (ti1 → layout engine) mechanism, with one
difference worth copying: **the recipe is shared.** `_CM_BASE` in
`ui/tabs/tab_chart.py` holds every setting the 45 charts agree on, and
`_cm_preset()` builds a row from the five that actually differ — paper,
`area_cols`, `area_rows`, `margin_left` and `clip_text`. So a row reads:

```python
_cm_preset("cm_a4_204p_1page_portrait_w10_0mm_fast_reading_speed",
           "A4-204p-1page-Portrait-w10.0mm-Fast Reading Speed",
           "A4", 17, 12, 204, 1, 1, 1),
```

Assets live at `assets/charts/knut/rgb/colormunki/<slug>/chart.ti1` with the
usual `recipe.json` sidecar. **Adding or replacing charts is scripted:**

```bash
python scripts/import_knut_presets.py cm <folder-of-exports> --write
```

It reads Knut's `<name>.ti1` + `<name>.json` export pairs, stages the assets and
prints the rows. Two things it does that matter:

1. **It rejects an export that diverges.** Every recipe must equal `_CM_BASE`
   outside the five per-chart fields. Silently folding a stray setting into the
   base would change all 45 charts at once — so a divergence is reported and the
   import fails instead. `tests/test_colormunki_builtin_presets.py` re-checks
   the same invariant against the shipped rows.
2. **It re-points the colour-set recipe (Set B) at the chart it built (Set A).**
   Knut designs a colour set once and lays it out on several sheets, so his
   export keeps whatever instrument and paper were on screen when the *colours*
   were designed — that was wrong for 33 of the 45. Left alone, "Load setup from
   preset" for a ColorMunki A3 chart would seed an i1Pro on A4. Only the chart's
   identity is corrected (instrument, paper, page size, density/dpi/bit depth);
   the printtarg-style scale and margin knobs are carried forward untouched,
   because an engine chart's four per-side margins have no honest single-margin
   equivalent. Same normalisation the Full-layout-setup family already went
   through.

`tests/test_colormunki_builtin_presets.py` also builds a five-chart sample in
the everyday tier and **all 45** under `--runslow`, checking each lands on the
page count its name promises. A count that doesn't fill the last strip is padded
out with white by the engine (e.g. 1623 → 1632 across 8 sheets) — ordinary
behaviour, so the test asserts a range, not equality.

### The i1Pro 3 Plus family (Knut, 2026-08-18) — 24 charts

His i1Pro 3 Plus line-up, added the same way the ColorMunki one was and worth
reading beside it: one colour set per size, from a single sheet of 84 big
patches up to 2,016 patches across six A3 sheets, on A4, US Letter and A3.

**It is deliberately its own group.** The dropdown and the ★ overlay show
"i1Pro 3 Plus", the name the layout panel uses for the instrument — these
layouts are cut for that device, and offering them to an i1Pro 1/2 owner under
"i1Pro" would hand them a chart their instrument cannot read comfortably.

What the family is for, in the numbers Knut measured: a **40 mm** top margin so
the instrument body clears the first patch at the start of a strip, **20 mm** at
the bottom so there is white paper to finish a read on, and a **28 mm** clip
band down the **left** — the run-up the instrument needs before it reaches the
first patch. The band carries the automatic **notes** box (chart details printed
for you), not an authored note, which is the visible difference from the
ColorMunki family's clip text. Patches are **16 mm** wide, except the two
84-patch quick charts at **25 mm**.

Structurally it is kind 3 (ti1 → layout engine) with the shared-recipe pattern:
`_P3_BASE` holds everything the 24 charts agree on and `_p3_preset()` builds a
row from the three fields that differ — paper, `area_cols`, `area_rows`. It is
**tighter than the ColorMunki family**, which also lets a chart own its
`margin_left` and `clip_text`; here nothing else may move, so a row carries no
keyword arguments at all:

```python
_p3_preset("p3_a4_154p_1page_portrait_w16_0mm",
           "A4-154p-1page-Portrait-w16.0mm",
           "A4", 11, 14, 154, 1, 1, 1),
```

Assets live at `assets/charts/knut/rgb/i1pro3/<slug>/chart.ti1` with the usual
`recipe.json` sidecar, staged by the same script with the family named first:

```bash
python scripts/import_knut_presets.py p3 <folder-of-exports> --write
```

The importer is family-driven (`FAMILIES` at the top of the script): a family is
a table entry giving the name prefix, the asset folder, the instrument code and
the set of fields one chart may own. Adding a third line-up is an entry, not a
new script. All 24 of Knut's exports needed their Set B re-pointed — every one
carried `instr: "CM"` from the ColorMunki work, and one pointed at a 483×329
sheet.

`tests/test_i1pro3_builtin_presets.py` builds **every one of the 24** in the
everyday tier (five seconds for the family, so no `--runslow` split is needed)
and checks each lands on the page count its name promises, holds its patch set
with **no white padding**, and prints patches within 0.5 mm of the width in its
name.

### The CR30 family (2026-09-06) — 20 charts, and the first with two shapes

Knut's line-up for the ChnSpec CR30, curated to twenty by Basti: ten on A4 and
ten on US Letter, portrait, one to three sheets, patches 11 mm to 24 mm wide.
Kind 3 again (`_CR30_BASE` + `_cr30_preset()`, assets at
`assets/charts/knut/rgb/cr30/<slug>/chart.ti1` with the usual `recipe.json`),
imported by the same script:

```bash
python scripts/import_knut_presets.py cr30 <folder-of-exports> --write
```

**It could not have been any other kind.** Argyll has no layout for the CR30, so
`chart_creator._should_use_engine` forces the ChromIQ engine on for that
instrument and printtarg never sees one of these charts. The kind-3 route is
therefore the only route, not a preference.

**What the sheet is cut for.** The CR30 is a ROUND hand-held colorimeter set
down on one patch at a time, so this is a sheet for a hand and a ruler rather
than for a strip reader's jig: **no spacers at all** (nothing is rolled along a
row, so a spacer would cost sheet area and buy nothing), helper marks every
**third** patch top and bottom so a ruler lines up with the row being read, and
a **26 mm clip band down the right** carrying the automatic notes box, flipped
180° because the sheet is turned to read it. That last point is why the family
gets a branch in `_knut_tooltip`: the shared engine tooltip calls a wide band
"the run-up your instrument needs before the first patch", and a CR30 has no
run-up.

**THE FIRST FAMILY WITH TWO CUTS, AND THE MECHANISM IT ADDED.** Half the
line-up is hexagonal, which packs more round patches per sheet at the same
width. Eight charts carry `hflag` and every one of them moves the same four
other fields with it (`margin_left` 13, `margin_top`/`margin_bottom` 13,
`text_edge_top_mm` 4, against the rectangular 15/17/12/8). Spelling five keyword
arguments out on eight rows would bury the two fields a chart really owns, so
the shape has a NAME: `_CR30_HEX` says what the cut is, once, and a row says
`hexagonal=True`. Three Letter hex charts pull their top and bottom margins in
further and still spell those out, so nothing hides inside the flag.

The importer learned the same idea as `Family.overlay` (an `Overlay(keyword,
discriminator, delta)`): a chart matching the discriminator is diffed against
`base | delta` rather than against `base`, so it emits the flag plus only what
it really owns. A family with one shape passes `overlay=None` and behaves
exactly as before.

Fields a single chart may own here are wider than in the i1Pro 3 Plus family:
the sheet and the grid, plus `margin_top`, `margin_bottom` and
`area_min_patch_mm` (four of Knut's exports carry a patch-size floor of 10.5,
16.5 or 17.5 mm; it is carried through rather than flattened). All twenty
exports needed their Set B re-pointed — every one said `instr: "CM"` or `"i1"`
from earlier work.

The group heading is `INSTRUMENT_LABELS["CR30"]` ("CR30"; "CR30 (ChnSpec)" before 4.3.24) and the
group sits **before Scanner** in `BUILTIN_PRESET_GROUPS` (Basti: *"i want them
listed for the cr30 in both preset dropdowns / speechbubble overlay before the
scanner section"*). That one list orders the Presets dropdown, the ★ overlay,
the #66 "Compare with profile" list and, through `builtin_recipe_choices`, the
New-chart "Load setup from preset" list — five places, no extra wiring.

`tests/test_cr30_builtin_presets.py` builds **every one of the twenty** in the
everyday tier (four seconds) and checks each lands on the paper, patch count,
page count and patch SHAPE its name promises.
`scripts/drive_cr30_builtin_presets.py` drives the real window over the same
twenty from the real dropdown and photographs both boundaries.

> **Two names round differently, and they are Knut's.**
> `Letter-150p-1page-Portrait-w17.0mm` prints 17.53 mm patches and
> `Letter-170p-1page-Portrait-w16.0mm-Hexagonal` prints 16.64 mm. Both are wider
> than the name says, both come from recipes that are byte-for-byte his export,
> and both are pinned at what they measure rather than waved through. Whether
> the name or the layout is the one to correct is his call.

### The i1Pro photo-card family (Knut, 2026-09-09) — two charts, a third i1Pro base

The 10 x 15 cm and 13 x 18 cm cards, re-cut for a strip reader. His words:
*"I had to adjust the margins a bit to assure space for starting and ending a
strip reading. Thus the measurements are very slightly different from the
original pharmacist presets."* Kind 3 (`_I1_PHOTO_BASE` + `_i1_photo_preset()`,
assets at `assets/charts/knut/rgb/i1prophoto/<slug>/chart.ti1` with the usual
`recipe.json`), imported by the same script:

```bash
python scripts/import_knut_presets.py i1photo <folder-of-exports> --write
```

They sit **beside** the two "by Pharmacist" photo cards under the existing
i1Pro heading and replace neither: those are prebuilt-file bundles copied into
the run, these are engine-built with his wider margins. Ordering puts them at
the head of the Knut block, because `_paper_sort_key` is area-based and a photo
card is a quarter of an A4.

**A THIRD i1Pro BASE, FOR THE SAME REASON THERE WAS A SECOND.** Measured against
the shipped `_I1_BASE`, both cards move eleven fields — `area_min_patch_mm` 17.5,
`border` 10.0, `clip_text` (his note), `edge_spacers` False,
`helper_marker_edge_mm` 2.0, `indicator_size_mm` 0.0, `nolimit` False, `pscale`
0.95, `sscale` 0.6, `text_edge_top_mm` 4.0, and `margin_top`. **Ten of the
eleven are identical between the two cards**, and not one of them is in any
i1Pro `varying` set, so folding this batch into `_I1_BASE` or `_I1_75_BASE`
would have silently re-cut the nineteen 8 mm charts and the nineteen 7.5 mm
ones. Ten shared fields is a design, so it gets a base — exactly the call the
`i175` family was added for.

**THE BASE CARRIES NO MARGIN, AND THAT IS THE MECHANISM IT ADDED.** A photo card
is a quarter of an A4 and the two cards are not the same shape, so every
sheet-scaled number is the card's own: all four margins plus the clip band's
width (19 mm on the 10 x 15, 26 on the 13 x 18). `_I1_PHOTO_PER_SHEET` names
those five, `_I1_PHOTO_BASE` strips them out of what it inherits, and
`_i1_photo_preset` takes them as **required keyword arguments** — so a row
cannot quietly inherit an A4 jig's 38 mm top margin onto a photo card.

The importer learned the matching idea, `Family.always`: fields every row spells
out even where it agrees with the batch base. Without it the first file of a
two-chart batch defines the base by being first, emits nothing, and the reviewer
is told the two differ in five fields when in truth neither inherits any of
them.

`_NAME_TAIL` also grew a `<W>x<H>mm` sheet token. Such a token says the sheet
outright (unlike a named one — the i1Pro A3 charts store `420x297` and call
themselves "A3"), so `check()` holds the name and the layout to each other.

> **One name is short of a token, and it is his.**
> `130x180mm-648p-3pages-w8.0mm` carries no orientation where every other chart
> spells one out. The sheet and the layout are portrait all the same, so nothing
> is wrong on paper; it is pinned as it is rather than re-spelled. Flagged for
> Knut.

`tests/test_i1pro_photocard_builtin_presets.py` pins the base against
`_I1_BASE` **and** `_I1_75_BASE` in each of the ten fields, so this family
cannot have been folded into either, and builds every chart against the sheet,
patch count, page count and patch width their names promise.

#### Thirteen more, and the family's second CUT (Knut, 2026-09-17, #182)

He sent the whole photo-card line-up again, grown from two charts to **fifteen**:
eleven new patch counts on the same two cards (720 … 1512), and with them a
second shape. Seven are named **"Maximised - No Clip-border"** and are exactly
that: the clip band off and both side margins pulled in to 5 mm, which buys two
more columns on the 10 x 15 card (10 → 12) and four on the 13 x 18 (12 → 16) at
the same patch width. The family base did not move: these are the same ten
shared fields, the same per-card margins, bigger colour sets.

`_I1_PHOTO_MAXIMISED` is what `maximised=True` stands for, and it stands for
**two fields only** — `clip_border` False and `clip_content_mode` "off". The
wider side margins those cards gain are NOT in it, deliberately: they are two of
the five sheet-scaled numbers every row of this family already spells out, and
folding them into a family flag is the thing `_I1_PHOTO_PER_SHEET` exists to
prevent.

**The importer learned to pick a cut out by a field being FALSE.** `Overlay`
selects a cut by the truth of a `discriminator`, which is right for a cut named
by a flag (`hflag`) and useless for one named by a band being switched OFF. So
`Overlay` grew `when`: state the value the discriminator must have, and a cut
can be `clip_border is False`. Leave `when` unset and the original truthy test
is what runs, so every other family behaves exactly as before. The emitter also
diffs against the **shipped** base now rather than the batch's first file — this
batch's first file alphabetically is a maximised one, and without that change
every ordinary chart would have spelled out fields it actually inherits.

Staged the same way:

```bash
python scripts/import_knut_presets.py i1photo <folder-of-exports> --write
```

Two of the fifteen exports are re-sends of charts that already ship. One is
byte-identical apart from its `CREATED` stamp; the other,
`130x180mm-648p-3pages-w8.0mm`, carried a **different colour set** under the
same name, and Knut ruled on 2026-09-18: *"replace with the following one, do
not keep the old"*. It was replaced in place — the bundled `.ti1` is now his
set, and **the slug did not move**, because the slug is the identity every
stored selection resolves through. Only the display NAME gained the "Portrait"
token his own files carry.

#### Four more, and three settings on every card (Knut, 2026-09-18)

Four single-sheet charts (150p / 180p on the 10 x 15, 216p / 288p on the
13 x 18) take the family to **nineteen**, and with them came an instruction for
all of them: a Chart Notes line per card size, the "Sheet text" Size at 6.0, and
the "Clip" distance under "Text distance from edge" at 2.0 mm.

**TWO OF THE THREE LIVE IN THE RECIPE AND ONE DOES NOT.** `chart_text_size_mm`
and `text_edge_clip_mm` went into `_I1_PHOTO_BASE`, because he asked for them
family-wide. The note did not: the Chart Notes box is a Create Chart field of
its own, saved with the run and stamped down the right edge of the sheet, so
`_Ti1Preset` grew `chart_notes` and `_seed_knut_preset` fills the box from it.
`_I1_PHOTO_NOTE` holds one sentence per card size, looked up by paper, so
nineteen charts share two sentences and neither can drift.

**THE EMPTY CASE IS NOT A NO-OP.** A preset with no note CLEARS one another
built-in left in the box, because a note that says "10x15cm / 4x6" photo card"
would otherwise be printed on the next chart's paper. It is matched against
`BUILTIN_CHART_NOTES` — text this app wrote — so a note a person typed is never
touched.

**"6,0mm" IS 6.0 POINTS.** The Size box under "Sheet text" is in points
(`layout_options_panel` converts at the boundary) and the recipe stores
millimetres, so his 6.0 lands as 2.12 — which is exactly what his four exports
carry. Measure the file rather than the sentence; the same slip is on record for
the CR30 strip labels.

**AND A FOURTH FIELD, MEASURED RATHER THAN ASKED FOR.** Every one of his twenty
exports carries "Stamp settings down the right edge" OFF; the app's default is
ON and a built-in carried no answer. With his note in the box and the stamp on,
the right edge of a 150 mm card is not tall enough for both and the note was
truncated: driven on screen, **19 of 19 warned with the stamp on, 0 of 19 with
it off**. `_Ti1Preset.stamp_settings` carries it; `None` on every other family
means "leave the checkbox alone".

**ONE HOLE THIS OPENED AND CLOSED.** `_seed_new_project_text` is what gives the
Run description and the Chart Notes a home in a project that did not exist when
they were written, and only `_on_generate` called it. A built-in preset builds
through `_generate_from_ti1`, so text on screen when one was picked reached the
printed sheet and never reached the run's `meta.json`. Both functions now carry
the same branch, and `test_a_builtin_preset_gives_its_text_a_home_in_the_project_it_creates`
holds them to each other.

`scripts/drive_i1pro_photocard_presets.py` drives the real window over all
nineteen, photographs the listing and the panel each one fills in, and reports
the layout notices with the stamp both on and off.

#### The 300-patch card (Knut, forum post 149787, 2026-10-22)

`100x150mm-300p-2pages-Portrait-w7.5mm-TC3.00 Equivalent Target (ChromIQ Editor)`
fills the gap between the one-sheet 150/180-patch cards and the 600-patch
card: two sheets of the standard cut (10 x 15 per sheet, clip band on). Its
colour set is Knut's TC3.00 equivalent from the Patch Set Editor, which is
what the tail of the name says. Imported exactly like the others
(`import_knut_presets.py i1photo <folder> --write`); it validated against
`_I1_PHOTO_BASE` with nothing of its own but the five sheet-scaled numbers.
Its geometry is pinned in `tests/data/b8_1590_geometry_4310.json`, and its
certificate answers the nine-sheet-area evenness and the grey balance like
the 150p and 600p cards (16 metrics Manual, 18 laid out from profile gamut).
It lands under the group's arrow until `data/preset_defaults.json` ticks it.

### The 7.5 mm i1Pro "Maximised - No Clip-border" cut (Knut, 2026-09-22) — eight charts

*"I have created yet more presets for the i1Pro, to be added as built-in like
the others."* (#182, beta-34 batch K1.) Four on A4 (837, 1674, 2511, 3348
patches) and four on US Letter (783, 1566, 2349, 3132), one to four sheets,
portrait. Kind 3 (`_I1_75_MAX_BASE` + `_i1_75_max_preset()`, assets at
`assets/charts/knut/rgb/i1pro75max/<slug>/chart.ti1` with the usual
`recipe.json`, slug prefix `i1_w75max_`), imported by the same script:

```bash
python scripts/import_knut_presets.py i175max <folder-of-exports> --write
```

**A FOURTH i1Pro BASE, NOT AN OVERLAY ON THE 7.5 mm ONE.** The photo cards'
"Maximised" cut is an overlay (`_I1_PHOTO_MAXIMISED`) because it moves two
fields and every other difference is already a per-card field. Here, measured
against `_I1_75_BASE`, all eight charts move the same **eight** fields on both
papers: `clip_border` False, `clip_content_mode` "off", `margin_left` 5,
`margin_right` 5, `margin_bottom` 9, `text_edge_top_mm` 4,
`helper_marker_len_mm` 4 and `helper_marker_per_patch` 2. None is in the
`i175` `varying` set, and the importer's drift guard refuses a batch that
moves a non-varying field, so an overlay would have meant loosening the 7.5 mm
family's `varying` set for nineteen charts that never move them. Eight shared
fields is a design, so it gets a base, and a row carries only its sheet and
its grid (27 x 31 on A4, 27 x 29 on Letter). The slug prefix is distinct from
`i1_w75_` because `tests/test_i1pro75_family.py` counts that family by prefix
and pins its 24-column grid.

**THE STAMP IS OFF, MEASURED ON SCREEN.** All eight exports carry "Stamp
settings down the right edge" OFF; the app's default is ON. Driven in the real
window with it on, the A4-837p chart came up with *"The settings stamp down the
right edge runs over the patches"*: the right margin is 5 mm. So the rows carry
`stamp_settings=False`, the field the photo cards added for the same reason.
Since beta 12 every built-in states it OFF (the field's default is False, #182);
`test_every_builtin_preset_states_the_stamp_off` keeps it that way.

They sit under the existing i1Pro heading and sort by the i1Pro rule (paper,
then patch width, then patch count), so on each paper they interleave with the
standard 7.5 mm charts by count.

> **What his files say that the names do not**, carried as exported and
> flagged for Knut rather than corrected: the ruler marks are 2 per patch and
> 4 mm long where #164 set 5 per patch for the i1Pro families; the A4 patch
> block runs 248 mm from the first patch to the last (38 mm top, 9 mm bottom)
> where the standard A4 cut keeps to 240 mm for the i1Pro ruler; and the
> Letter charts print **7.62 mm** patches under a name that says 7.5 (the
> Letter sheet is 5.9 mm wider than A4 and the grid is the same 27 columns).
> The A4 charts print 7.49 mm. His exports also carried `pages: 3` and
> `targen -f 1944` on all eight, and five Set B recipes pointed at a
> ColorMunki, an A3 sheet or A4 beside a Letter chart; the importer re-points
> Set B as for every family, and the rows carry the page count of the name.

`tests/test_i1pro75_maximised_builtin_presets.py` pins the base against
`_I1_75_BASE` in each of the eight fields, checks every name against its patch
set, sheet, grid and page count, builds all eight on the engine (widths pinned
at what they measure), and checks the eight are offered in "Which presets can
be used for verification".

### Knut's i1Pro review (4.3.5-beta.2, #182 6126438230)

His table (`presets_changes.xlsx`) changed whole families at once, so the
changes live in the BASES, not on rows: `_I1_BASE` now says top 39 / bottom
18 mm and 7 ruler marks per patch (both the 8 mm and 7.5 mm families inherit
it); the Letter rows state `marker_edge_mm=2.0` (the helpers' keyword for
`helper_marker_edge_mm`, spelt so because a source test reads every line of
`tab_chart.py` naming that field as a read of the marker box, and the
importer maps it, `_KWARG`), the A3 w9.0 rows `helper_marker_per_patch=2`.
Because two other bases derive from `_I1_BASE` and his table said "No
change" for them, `_I1_75_MAX_BASE` now states `margin_top=38.0` and
`_I1_PHOTO_BASE` `helper_marker_per_patch=5`. `_P3_BASE` carries the i1Pro 3
Plus marks (2 per patch, 2 mm, sides off), two of which used to be the app's
defaults rather than fields. The six "Real World Target" i1Pro charts have
the same edits in their `layout.json`.

The two `fls_*` i1Pro charts are no longer laid out from printtarg fields
(`engine=True`, `fls_engine_recipe`): `_knut_fls_preset` reads Knut's
exported `layout_recipe` from `layout.json` beside `chart.ti1`, so the
`engine` branch has no shipping subject now. Their `.ti1` and `recipe.json`
were already byte-identical to his exports. The geometry of all 48 presets the
change moved is pinned in `tests/data/b8_1590_geometry_435_beta2.json`.

### Rename or re-file an existing preset

- **Rename (label only):** change `*_PRESET_LABEL` and update
  `BUILTIN_PRESET_LABELS`. The `*_PRESET_KEY` is the stable identity — leave it
  alone so saved selections still resolve.
- **Re-file (move assets):** move the leaf folder and update the `asset_stem` in
  `PREBUILT_PRESETS`. Nothing else references the path.
- **Park temporarily:** add the key to `DISABLED_BUILTIN_PRESET_KEYS` — it stays
  visible but greyed-out and unselectable; remove it to re-enable.
- **Remove for good:** nothing on disk points at a built-in — no setting, no
  `meta.json`, no `channels.json`, no run file (a prebuilt preset COPIES its
  bundle into the run; an engine preset writes the realised recipe). So a
  project built from a preset survives the preset's removal, and "Restore Used
  Chart" and a per-target restore both keep working. Delete the `*_PRESET_KEY`
  / `*_PRESET_LABEL`, its `PREBUILT_PRESETS` (or `KNUT_PRESETS`) row, its entry
  in `BUILTIN_PRESET_LABELS` and `BUILTIN_PRESET_GROUPS`, any
  `DISABLED_BUILTIN_PRESET_KEYS` membership, and `git rm` the asset leaf — then
  fix the counts in `tests/test_knut_spyderprint_presets.py` and
  `tests/test_editor_recipe_persistence.py`, which are deliberately exact so a
  removal cannot pass unnoticed.

### Gotchas

- The **key**, not the label, is the identity. Renaming a label must never
  change the key, or existing projects/selections lose their preset.
- TIFFs **must** be `<stem>_NN.tif`. `_create_prebuilt_target` globs
  `<stem>_*.tif`; a bare `<stem>.tif` is not picked up.
- The preset's instrument is pinned to i1Pro layout routing (`-i i1`) for the
  downstream hand-off; the *actual* instrument the chart was laid out for is
  read from the bundled `.ti2` (`TARGET_INSTRUMENT`) during measurement.
- The bundled `.ti2` should be **randomised** (carry `RANDOM_START`). A
  fixed-order chart (`CHART_ID`) can make chartread misrecognise strips — see
  the `analyze_randomisation` gate.
- Don't let a user `.json` preset share a built-in's key or label;
  `_populate_preset_combo` already filters those out, but keep new keys unique.
- **Device Type follows the bundled patch set (beta 7).** Every apply path calls
  `_sync_device_type_to_bound_set(ti1)` right before its `*_targen_sig`
  snapshot: it sets targen `-d` from the `.ti1`'s `COLOR_REP` (table generated
  by `scripts/make_targen_device_types.py`, i.e. `-d 2` for every bundled iRGB
  set) and clears the `-D` colorant rows. A new apply path must do the same;
  `tests/test_device_type_follows_the_patch_set.py` checks every snapshot
  site. A preset whose patch set does not fit the printer calibration is
  refused BEFORE it is built (`_refuse_cal_inks_for_patch_set`,
  M-PATCHSET-CAL-INKS) and stays applied, so "Edit patch recipe (override
  preset)" is there to tick.
- **A built-in needs a certificate, and a Beta-gated one too (4.3.94).**
  `python scripts/make_preset_certificates.py` writes
  `data/preset_certificates.json` (keyed by `preset_hash(chart, recipe)`, one
  `code_version` for the file). It certifies every built-in listed with every
  Beta off, then each group in `ui.tabs.tab_chart.beta_gated_preset_groups()`
  (today the i1iO hexagon family) with THAT Beta on for that group only, so
  nothing else in the file changes. A new group that `_BuiltinGroups` hides
  behind a Beta goes into `beta_gated_preset_groups()` as well, or it ships
  with no certificate. `tests/test_k45_presets_are_certified_from_profile_gamut.py`
  checks both states; `--check` (the release gate's slowest test) covers them.

---

## Which built-ins the lists show directly (#182 5818659478, beta 42)

Every built-in is still in the Presets dropdown and the overlay, but only the
**ticked** ones are listed directly; the rest of each group wait under an arrow
row ("▸  N more presets") after the group's last ticked preset. Spec:
`docs/design/curated_presets.md`.

- **Shipped ticks:** `data/preset_defaults.json`, written by
  `python scripts/make_preset_defaults.py` from the beta rule
  (`core.curated_presets.beta_selection`, fed by
  `ui.tabs.tab_chart.builtin_preset_facts`). `--table out.csv` writes the list
  for Knut's users; `--from-table filled.csv` writes their answers back.
  `tests/test_curated_builtin_presets.py` holds the file to the rule while its
  `source` says "beta rule".
- **Adding a built-in:** it is not ticked until the file says so, so it lands
  under its group's arrow. Re-run the script (and commit the file) if it should
  be listed directly.
- **A person's choice:** the setting `builtin_presets_shown`, only their own
  differences (`core.curated_presets.store_choices`), so a new release's
  defaults never overwrite what they chose.
- **The arrow row** is a combo entry whose userData starts with
  `core.curated_presets.MORE_ROW_PREFIX`. It is enabled only while the list is
  open (`_CappedComboBox.POPUP_ONLY_ROLE`), and `_on_preset_selected` refuses
  it; code walking the combo's items must skip it (`is_more_row`).

---

## Verify snippet

```python
# QT_QPA_PLATFORM=offscreen python - <<'PY'
from ui.tabs.tab_chart import (
    PREBUILT_PRESETS, KNUT_PRESET_KEYS, BUILTIN_PRESET_KEYS, BUILTIN_PRESET_LABELS,
)
from core.resource_path import resource_path

# Built-ins = prebuilt-files + ti1→printtarg presets.
assert set(PREBUILT_PRESETS) | KNUT_PRESET_KEYS == BUILTIN_PRESET_KEYS
for key, (stem, default) in PREBUILT_PRESETS.items():
    ti1 = resource_path(f"{stem}.ti1")
    ti2 = resource_path(f"{stem}.ti2")
    tiffs = sorted(ti1.parent.glob(f"{ti1.stem}_*.tif"))
    assert ti1.is_file() and ti2.is_file() and tiffs, f"{key}: missing assets"
    print(f"OK  {key}  ({len(tiffs)} page[s], default name {default!r})")
print("labels:", len(BUILTIN_PRESET_LABELS))
# PY
```

Run the full suite (`QT_QPA_PLATFORM=offscreen pytest`) after any change here.
`tests/test_knut_spyderprint_presets.py` pins the registry's shape and every
bundled asset; the per-family files
(`tests/test_colormunki_builtin_presets.py`, `test_i1pro3_builtin_presets.py`,
`test_i1pro_w8_builtin_presets.py`, `test_i1pro75_family.py`,
`test_i1pro_photocard_builtin_presets.py`,
`test_i1pro75_maximised_builtin_presets.py`) check each family's shared recipe, its
names against its patch sets, its Set B sidecars, and actually build every
chart; `tests/test_chart_tab.py` covers the copy-into-run flow.
