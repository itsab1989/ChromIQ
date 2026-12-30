# Verifying a profile: printing it properly, and testing it against its own gamut

> **These specifications are binding.** They must be consulted before changing
> code in the area they cover, and a fault that contradicts one is reported and
> approved before it is implemented — the specification may be the part that
> needs to change.

## Confirmed on hardware — 2026-08-10

The load-bearing behaviours below were confirmed by Sebastian on 2026-08-10.
Everything OUTSIDE this section remains draft and sits under the
awaiting-confirmation heading that follows it.

**Both features are BUILT and hardware-tested.** Phases A0–A3 shipped in
beta.208, feature B in beta.209, and on 2026-08-10 Sebastian ran the full
proof on a real printer with a ColorMunki, guided step by step.

#### ✅ Confirmed on hardware — by Sebastian, 2026-08-10

| What | His words / the evidence |
|---|---|
| **§3.1a** — a gamut chart forces "Raw — already converted", Through disabled | *"so far everything was as expected"* (Print tab, gamut chart on screen); print record `colour: raw`, no conversion cache created |
| **§3.1b** disabled-option styling | confirmed 2026-08-08 (unchanged) |
| **Q3 default** — a free chart with verification history defaults to Raw | *"step 10 seems true, it defaults to raw - no profile"* **Superseded 4.3.5 by Knut's ruling k81 (§3.8, #182 6102031563): a regular verification chart defaults to "through the profile" whatever its history; agreed by Sebastian, 2026-10-11. A choice the user made for the target is still kept.** |
| **§5 funnel, the two-sheet proof** | same chart printed Raw and Through (relative): sheets measure **9.50 ΔE00 apart** (98/105 patches > 2), THROUGH better on every statistic (mean 10.77 vs 11.76, max 20.73 vs 26.32) — the conversion demonstrably reached the paper |
| **Feature B end to end** | gamut chart printed raw, measured: report judges vs the colorimetric reference, **mean 2.80 / p95 5.71 / max 6.50 ΔE00** over 97 test colours, corners excluded and reported separately, patch identity verified 105/105 |
| **IMPORT module** (§I of the unified model) | *"import worked and the messages were good"* |
| **Gamut module defaults** — margin "Stay safely inside" (1.5 ΔE76), absolute colorimetric intent | kept on Sebastian's delegation (*"for this one I would trust you"* / *"what do you think?"*), with the reasoning recorded in §11; the full-range margin remains untested on hardware |

#### Session findings (all fixed the same day)

The session also caught six faults — the §4 archive gap on verify-chart
replacement (charts were deleted, not archived; only the per-date snapshots
preserved them), the W5 window's outdated snapshot claims, the Duplicate
note's jargon, the report window opening too short, the report not gathering
a run's unsaved verification history, and a print-record read that preferred
the live record over the date's snapshot. Each is listed in the CHANGELOG of
the beta that fixed it.

## ⏳ Awaiting confirmation — everything below this line

**Confirmed by:** *nobody yet.*

The plan the features were built from — argue with it section by section.
Still open: §11's remaining questions (master-set freeze, margin threshold
numbers as final values), and the M-VERIFY-SAVED window text awaiting
Sebastian's explicit greenlight.
*(The historical status rows that stood here are superseded by the confirmed-on-hardware section above: the identity verdict now lives in the report's "how this was produced" block, and the §2b/§11 notes are in their sections.)*

### Sections added after the plan was first written

Read these before building — each changes what gets built, and two of them
closed holes in the tables:

| § | What it settles |
|---|---|
| **2a** | The device type is **never chosen** — it is inherited from the run's profiling chart. Also: ChromIQ *can* build CMY+N profiles (the beta engine), and the real obstacle is that it has **three `.ti3` readers** and the narrowest one owns the report |
| **3.1a** | 🔴 A #133 chart is **already converted**, so the Print tab must force Raw and **disable** the other option. A hole in §3.1, which keyed only on run type |
| **3.1b** | The mirror case is **deliberately not symmetric** — raw on a regular chart is a legitimate drift check, not an error. Contains the one **confirmed** decision |

### The quickest way to start: a ready-made kick-off prompt

**`docs/design/START-verification-feature-A.txt`** is a prompt to paste into a
fresh session. It **pre-answers every question in §11** so the session never has
to stop and ask, states what "done" means as a checklist, and names what it must
*not* touch. Edit the DECISIONS block if any answer is wrong — that is what it is
there for.

A copy also sits on the Desktop as
`ChromIQ-START-verification-feature-A.txt`.

### If you would rather start by hand, do this first

1. Read **§0** (plain words) and **§11** (what is undecided).
2. Answer §11 **Q1** and **Q2** — build A? and A+B together? Nothing else is
   blocking, and the recommendation is *yes* and *A first*.
3. Start at **Phase A0** (§5). It is three small changes, none user-visible.
4. Re-run the two checkers before trusting any number in here:
   `scripts/check_issue_133_numbers.py` and
   `scripts/audit_tool_file_placement.py`.
5. **Do not freeze the master colour set.** Ship it marked provisional — see
   §0a's warning above; it is the only irreversible decision in either feature.

---

**Cross-reference (2026-11-30):** measuring a verification now starts on the measurement mode
its profile was built from (`per_target_settings.md` F1a, Knut's ruling). Nothing in this
document changes.

## 0. In plain words — read this part if you read nothing else

*This section is for someone who owns the app but does not want to become a
colour scientist to decide about it. No jargon; the technical sections start at
§1.*

### What problem are we solving?

You build a profile so your printer produces the colours you ask for. The
obvious follow-up question is **"did it work?"** — and ChromIQ cannot answer it
properly today.

It has a "verification run", but the sheet it prints is not connected to your
profile at all. It prints the chart's raw numbers, measures them, and compares
them against what those numbers would look like on a normal screen. That tells
you whether your *printer* has changed since last month. It cannot tell you
whether your *profile* is any good.

### The two features, and how they differ

**Feature A — print the verification chart through your profile.**
ChromIQ works out, for every patch, the exact colour values your profile says will
produce that colour, and prints those. The sheet is your profile's own promise,
made real. Measuring it tells you how close the promise came. **This makes the
verification you already have actually mean something.**

**Feature B — choose the test colours from your profile's own gamut (issue
#133).** Instead of reprinting the same colours as your profiling chart, pick
colours spread across everything your profile claims your printer can do, and
test exactly those. **This makes the check sharper**, and it is the one a
customer might pay for.

A is the foundation. B stands on it. B without A would be measuring against the
wrong reference.

### What will I see?

One new row on the **Print Chart** tab, which only appears when you have a
verification selected, with two choices — print through the profile, or print
raw — and a rendering intent. Everything else stays where it is. §8 has pictures
of every screen it touches.

### What does it cost, and what could go wrong?

**Feature A is small.** Everything it needs already exists in ChromIQ: the tool
that applies a profile to an image (`cctiff`) already ships as
*"Apply a device-link to an image"*, and the raw printing path does not change
at all. Seven small pieces, listed in §5.

**Feature B is larger** — a new panel in Create Chart, and a published list of
test colours that has to be designed, agreed and then never changed again. It
also still has open questions of its own that nobody has answered. It may need
*less* than first thought on the Check & Refine tab: the check that tab already
runs turns out to work for this too, so what is missing there may be wording
rather than a new panel.

**The honest risk in A**: turning it on changes what an existing verification
measures. A project with months of history would show a step change in its
trend, because the question being asked has changed. §10 says how to handle
that, and it is why §11 Q3 asks whether it should be off by default for
projects that already have history.

**The honest risk in B**: the published colour list is a promise. Once people
have reports based on it, it cannot be edited, only extended.

### What do I actually have to decide?

Five things, all in §11. Two of them matter most:

1. **Should A be built at all?** My recommendation is yes, and soon, because
   the verification feature currently in the app does not measure what its own
   messages say it measures.
2. **Should A and B be built together?** My recommendation is **no** — do A
   first. They share the *idea* but almost no code, and B is blocked on
   questions A is not.

If you want to stop after A, that is a complete, coherent product. B is an
addition, not a completion.

### What if I would rather not decide?

Then the default I would choose, and defend, is: **build A, ship it off by
default for existing projects and on for new ones, and leave B parked until
someone is actually paying for it.** That gets the app honest without spending
much, and keeps B's design questions open until there is a reason to answer
them.

---

## 0a. Picking this up in a later session — start here

*Written so this can be resumed cold, months later, by someone who has forgotten
all of it — including the assistant.*

### Nothing here needs a printer until the very last step

This is worth knowing before deciding when to start, because it is the opposite
of what one would assume for a printing feature:

| Step | Printer needed? |
|---|---|
| A0 — correct the §M text, generalise `convert_args`, lift the profile resolver | **no** |
| A1 — the conversion engine, `cctiff` through the profile | **no** — it converts files; a stub runner tests it |
| A2 — the Print-tab row, the record, the report block | **no** — the app runs and the option can be exercised offscreen or on screen |
| B — the master set, the gamut filter, the reference file | **no** — `targen` and `xicclu` are file tools |
| **Final proof** — does a printed sheet actually measure as predicted | **yes**, and only here |

So the whole build can be done and reviewed without hardware. What waits for a
printer is the one thing that would confirm the premise: **one chart printed
both ways, measured, and compared.**

**And that costs two sheets of plain paper — it does not need good stock or a
good profile.** Measured on the existing `printer-test` project (90 patches,
plain paper, a modest profile) by pushing its colours through its own profile
with `xicclu`:

| | mean ΔE00 | max |
|---|---|---|
| Raw print vs the intended colours | 14.15 | 30.87 |
| Through the profile vs the same | 10.89 | 28.88 |

**Separation 3.26 ΔE00 mean; 62 of 90 patches differ by >2 ΔE00, 22 by >5.** An
instrument repeats to ~0.1–0.3 ΔE00, so the signal is 10–30× the noise: if the
two sheets measure alike, the conversion did not happen.

Plain paper *helps* here — its small gamut gives the conversion more to do, so
the routes separate further. What it cannot show is whether the numbers are
*good* (through-the-profile still sits at 10.89 ΔE00 because so much clips), and
that is fine: this test proves the mechanism, not the profile.

Until it is run, §12's evidence rating stays where it is and the feature should
be described as untested end to end.

### The order that keeps it safe

1. **A0 → A1 → A2**, each ending somewhere shippable (§5).
2. **B's engine** — set generation, gamut filter, reference file — which is
   testable entirely offline.
3. **B's UI last**, and **all translations last of all**. The catalogue key is
   the exact English string, so every word changed during review discards that
   string in twelve languages. Wording first, translation once (§7).
4. **The master set ships marked provisional, not frozen** — see below.

### The one thing that must not be got wrong

§5.4 of #133 says a published set is never edited, only extended. That is a real
constraint, but it **only binds once somebody's reports cite it**. While no one
depends on it, the set can be re-cut freely.

> **So publish the first set as provisional and say so in the file header.**
> Freeze it — and give it a version number that means something — at the moment
> the first person outside this project relies on a report that names it.

Getting this wrong is the only decision in either feature that cannot be undone
later, and it costs nothing to defer.

### What is decided, and what is not

Everything in §11 is still open. Two recommendations have hardened since this
was written, both because evidence turned up rather than because the argument
improved — see §11 for the detail and the sources.

## 1. Status, and what is already settled

| Question | Answer | Where it was settled |
|---|---|---|
| What does "printed through the profile" mean? | ChromIQ applies the profile with Argyll's own CMM and sends the printer a finished sheet, which prints raw | Researched from ArgyllCMS's shipped documentation — [#130 comment 5227083342](https://github.com/itsab1989/ChromIQ/issues/130#issuecomment-5227083342). ⏳ awaiting confirmation |
| Is the §M phrase *"with colour management on"* an approved design ruling? | **No.** It was written by the assistant on 2026-07-22 and rode along inside a message Knut approved for a different purpose | [#130 comment 5226966519](https://github.com/itsab1989/ChromIQ/issues/130#issuecomment-5226966519) |
| Does ChromIQ colour-manage at print time? | **No, deliberately, on every path** — and the native macOS path verifies after submission that the driver did not override the lock | `postscript_generator.py:302`, `cups_printer.py:45/75/86/97/114`, `workflow/native_print_macos.py` |

### What ArgyllCMS's own documentation says, verbatim

The three quotations this whole plan rests on. Each can be checked in the file
named, which ships with Argyll at `/Applications/Argyll/doc/`.

> *"colverify provides a way of verifying how well a **color transformation**
> (such a proofing) performs."* — `colverify.html`

> *"For systems using two device profiles or **a device link to convert between
> the target space printing files and the proofing device space** … the **device
> link used to print proofer test charts** … Use the `target_proofer_fix1.icm`
> **to print out the test chart again**, and read it in"* — `refine.html`

> *"The **-U** flag suppresses the CUPS `%cupsJobTicket: cups-disable-cmm` …
> **By default this ensures that the resulting files doesn't have color
> management applied to it.** If you are creating a test chart that should be
> color managed (perhaps because you want to use it to **verify the overall
> operation of the printing system**), then you can use the -U flag"*
> — `printtarg.html`

**What they establish:** Argyll's own verification loop converts the chart file
through the profile and prints the converted file. Colour-managed printing is
documented as a *different* job — verifying the printing system, not the
profile.

**What they do not establish, stated plainly:** Argyll's worked examples are the
*proofing* case. There is no example headed "verify a printer profile". The
mechanism transfers directly, but that application is an inference, not a quote.
No ICC or ISO standards were consulted, and nothing has been tested on hardware.

---

## 2. The two features, bounded against each other

| | **A — colour-managed verification printing** | **B — profile-tailored target (#133)** |
|---|---|---|
| Question answered | Did the printer produce what the profile promised, for the colours in this chart? | …across the whole range the profile claims it can reach? |
| Where the profile is applied | at **print** time | at **chart-build** time |
| Argyll tool | `cctiff` | `xicclu` |
| Direction | sRGB → printer device | Lab → printer device |
| Colours come from | the existing chart | a published master set, filtered through the profile's gamut |
| Reference for ΔE | the chart's design values as sRGB → Lab | the stored colorimetric Lab targets |
| New UI | one row on Print Chart | a Create Chart module — **and possibly nothing in Check & Refine**: `profcheck` turns out to be a valid check for this chart, so what is missing there may be framing rather than a module (§2b) |
| Depends on | nothing new | A, for the print step |

**They share the idea and almost none of the code.** That is the central fact
for planning: building them together saves nothing.

---

## 2a. Device type — RGB, CMY, CMYK, CMY+N?

Asked 2026-08-08: should the verification let the user pick a device type, the
way `targen` and ChromIQ's own generator do?

**No — and that is the design working, not a limitation.**

#133's master set is a list of **Lab targets**, not device values. It is
device-independent by construction: the profile being verified performs
Lab → device, so the device space is **whatever that profile is**. A device-type
picker would let someone generate a CMYK verification set for an RGB profile,
which is a category error — you would be asking a profile to reproduce colours
expressed in a space it does not have.

So the answer to "which device type?" is always: **the one the profile under
test uses.** Nothing to choose, and nothing to get wrong.

### What actually bounds it, in two layers

**Layer 1 — what can be profiled at all.** From `targen.html`:

> *"targen is used to generate the device channel test point values for
> grayscale, RGB, CMY, CMYK or N-color output or display devices. **[ Note
> though that colprof will only create RGB, CMY or CMYK profiles. ]**"*

A verification verifies a profile, so it can only ever apply to **RGB, CMY or
CMYK**. N-channel targets can be generated but not turned into an ICC profile,
so there is nothing to verify.

### The rule that makes all of this simple

Sebastian, 2026-08-08: *"a verification chart should probably use the same
colorspace settings as the chart that was used for profiling."*

**Not "probably" — necessarily, and it settles the whole question.**

A verification verifies a profile. That profile was built from a profiling
chart, and it carries that chart's device space and ink set. A verification
chart in a different space could not be printed through the profile at all —
the profile has no table for it.

So the device space is **inherited, twice over**: the profiling chart fixes the
profile's space, and the profile fixes the verification chart's. There is no
point in the chain where a user should be asked, and a picker would only create
the opportunity to answer wrongly.

**🔴 Requirement: a verification chart takes its colour space and ink set from
the profiling chart of the run it belongs to — not from the Create Chart
controls, and not from the last chart the user happened to make.**

Everything needed to do that already exists:

| What is needed | Where it already is |
|---|---|
| The ink set of the chart a profile was built from | `<stem>.channels.json` → `"ink_channels"` (e.g. `["r","g","b"]`), written for every chart |
| The device type and the extra-ink cascade as settings | the per-target store — `targen -d` and the repeatable `targen -D` are `ParameterWidget` rows, and the registry is generated from `per_target_widgets()`, never a written list |
| Which run a verification belongs to | the Profile-run selection in the bar |

So this is a **read, not a new mechanism**: take the run's profiling chart's
`ink_channels`, apply them, and do not offer the choice. It also gives a free
consistency check — if a verification chart's `ink_channels` ever disagree with
its run's profiling chart, something is wrong and the app can say so before a
sheet is printed rather than after it is measured.

**This also disposes of the N-ink question below for the normal case.** If the
profile came from ChromIQ it is RGB, CMY or CMYK, because that is all `colprof`
builds — so an inherited space is always one the rest of the app can handle. The
N-ink discussion only ever concerned profiles brought in from elsewhere.

### Extra colorants — the part I first left out

ChromIQ does not only expose `targen -d`. It has a first-class **add/remove
extra ink** feature (#72): fifteen of them — Orange, Red, Green, Blue, Violet,
White, Light and Medium C/M/Y/K, and Light-light black — offered in the patch
set editor (`ti2_relayout_dialog._extra_ink_labels`), carried as the repeatable
`targen -D` cascade, and recorded per chart in `<stem>.channels.json`.

**So charts can have 5, 6, 7+ inks. Can those be verified?**

**Argyll cannot build a profile for them** — confirmed from `colprof.html`'s own
summary rather than inferred:

> *"Create an RGB, CMY or CMYK ICC profile from the .ti3 test chart patch
> values. **[ Note that currently, Monochrome and N-Color profiles are not
> supported. ]**"*

⚠️ **But ChromIQ is not limited to Argyll here, and I missed that.** Sebastian
pointed it out: the **ChromIQ profile engine (beta)** — Settings ▸ *"ChromIQ
profile engine (beta)"* — exists for precisely this. Its own module docstring
(`workflow/profile_engine/__init__.py`):

> *"An **optional alternative to Argyll's colprof, never the default**. colprof
> remains the engine for everything it covers; this package's unique value is
> **what colprof structurally cannot do: CMYK+N output profiles** (colprof
> handles Gray/RGB/CMY/CMYK only)."*

It accepts **1–15 device channels** (`builder.py:341`), rejecting only what
falls outside the ICC range — and grayscale, because shipping `colprof` rejects
that too.

**So N-ink profiles can come from ChromIQ itself**, and the N-ink verification
question is **live rather than hypothetical**. The chain does not stop; it
reaches the report and stops there.

**But ChromIQ already checks N-ink profiles that come from somewhere else.**
`workflow/profcheck_nchannel.py` reproduces `profcheck` for **any** channel
count in Python, driving `icclu -ff` (icclib handles 2–15 channels), because
Argyll's own `profcheck` refuses more than 4 inks. So a 6-ink profile from a RIP
or from i1Publish *is* checkable in Check & Refine today.

That means the boundary is **not** "RGB only" as a principle. It is:

| Profile | Where it comes from | Can #133 verify it? |
|---|---|---|
| RGB / CMY / CMYK | ChromIQ's own `colprof` | **yes** — the target case |
| N-ink (CMYK+OG, etc.) | **the ChromIQ profile engine (beta)**, or elsewhere — a RIP, i1Publish | **in principle yes**: the master set is Lab, and `xicclu` / `icclu` handle 2–15 channels. Blocked only by the report path below |
| Monochrome | nothing builds it | no |

### ⚠️ ChromIQ has two `.ti3` readers, with different limits

This is worth recording on its own, because it is the actual obstacle and it is
not where anyone would look for it:

**Three of them**, not two:

| Reader | Accepts | Used by |
|---|---|---|
| `ti3_analysis.parse_ti3` | **RGB only** — raises *"No device RGB columns — only RGB charts are supported"* (`:158`) | the measurement report, the cube corners, the patch-identity check |
| `profcheck_nchannel._read_ti3` (`:40`) | **any** channel count, device fields read generically as `<REP>_<letter>` | Check & Refine for >4 inks |
| `profile_engine.ti3_data.read_ti3` | **any** — `iRGB`, `CMYK`, `CMYKOG`, light-ink reps like `CMYKcm` | the ChromIQ profile engine |

The split is not accidental — `ti3_data`'s own docstring names it: *"Unlike
`workflow.ti3_analysis` (RGB-only, feeds the measurement inspector), this reader
accepts any device colour representation Argyll's chartread can produce."*

So the same application reads the same file format three ways, with different
limits, and **the narrowest one is the one the report depends on.** ChromIQ can
already build a 6-ink profile and check it in Check & Refine, but cannot produce
a measurement report for it. **That, rather than any colour
science, is what would have to be settled before a verification could cover more
than RGB.**

**Layer 2 — what ChromIQ's own measurement path accepts, which is narrower.**
`workflow/ti3_analysis.py:158` refuses anything else outright:

```
raise Ti3ParseError("No device RGB columns — only RGB charts are supported.")
```

`parse_ti3` is what the measurement report, the cube corners and the
patch-identity check all read through. **So today the whole verification and
reporting path is RGB-only by an explicit decision, not by accident.**

### ⚠️ A latent inconsistency this exposes, worth checking separately

Create Chart offers `targen -d` with **choices 0–15** — grey, RGB, CMY, CMYK and
the N-colour combinations (`data/parameters.yaml`, wired at
`ui/tabs/tab_chart.py:2736` as `_manual_devtype_pw`). It is not restricted to
RGB.

So a user can pick CMYK, generate a chart and print it — and the measurement
report cannot read the result. **That gap exists today, independently of either
feature here.** It belongs in the tool-availability work
(`tool_availability.md`), because it is exactly the shape that document is for:
an option offered in one place that the rest of the app cannot honour.

**Established 2026-09-04: the wall is at REPORTING only.** `chartread` accepts a
CMYK chart. It reads the chart's declared `COLOR_REP`, turns it into an ink mask
with `icx_char2inkmask` and loops over `icx_noofinks(nmask)` device channels,
naming each field from the mask. There is no RGB branch in it
(`spectro/chartread.c:3052-3082`, Argyll 3.5.0 source, through
`xicc/xcolorants.c`). `colprof`, `profcheck` and `colverify` were run live on a
CMYK measurement built from a real FOGRA51 dataset and all three worked.

So the gap is `parse_ti3` and what is shaped around RGB device values, exactly
as the section below describes, and nothing in the measuring path.

*Worked out in `ChromIQ-research/issue-182/07-cmyk-verification/AB-FINDINGS.md`
§5 and reported on issue #182 on 2026-09-04 (comment 5545838349); the Argyll
source was re-read on 2026-09-11 before this paragraph was written.*
**Confirmed by:** *nobody yet.* The `chartread` half has never been run against
an instrument.

### If CMYK verification were ever wanted

It is not a change to either feature — both are already device-agnostic. It is a
change to `parse_ti3` and everything shaped around RGB device values: the cube
corners (`CUBE_CORNERS` is eight *RGB* corners), the `device` reference
fallback, and the patch-identity check. That is a separate piece of work with
its own design, and nothing in this plan blocks it or presumes it.

## 2b. `profcheck` already answers half of this — which shrinks feature B

Established 2026-08-09, and it corrects a claim #133 §10 had carried since it
was written: that the existing Check & Refine modules were *"a self-consistency
check, meaningless for a verification measurement."*

**That is not what `profcheck` does.** From `profcheck.html`:

> *"profcheck provides a way of checking how well an ICC profile conforms to the
> test sample data that was used to create it **(or other test samples that are
> from the same device)**."*
>
> *"The **absolute forward table** in the profile is used to create PCS values
> from the sample points, and the profile's PCS value then compared to the PCS
> values of the measured sample points."*

Other samples from the same device is exactly what a verification measurement
is. So the existing modules **are** appropriate for a verification run.

### The two checks test different halves of one profile

| | Tests | Answers | Chart printed |
|---|---|---|---|
| **`profcheck`** — Check & Refine's Guided / Manual | the **forward (A2B)** table | *"does the profile describe what this printer does?"* | **raw** |
| **Feature B's module** | the **backward (B2A)** table | *"if I ask the profile for a colour, do I get it?"* | converted |

The second is the question that matters when someone prints a photograph, so B
still has a reason to exist. But it is a *second* check, not a replacement for a
meaningless one.

### The condition that decides when `profcheck` is valid

`profcheck` pushes the `.ti3`'s **device values** forward through the profile, so
those values must be what was actually sent to the printer. Verified against real
files: `chartread` copies the chart's device values into the `.ti3` verbatim and
only *adds* the measurements — **15 of 15 identical** when paired by
`SAMPLE_ID`.

| Chart | `profcheck` valid? | Why |
|---|---|---|
| Verification chart printed **raw** | ✅ | the `.ti3`'s device values are what was printed |
| **Feature A's** chart — converted at **print** time | ❌ | the `.ti2` still holds the *unconverted* values |
| **Feature B's** chart — converted at **build** time by `xicclu` | ✅ | the `.ti2` holds the final device values |

⚠️ **The middle row is a trap worth pinning with a test.** After feature A ships,
running Check & Refine on a converted print would produce confident, meaningless
numbers — the same failure shape as every other double-conversion hazard in this
plan.

### What this changes

**Feature B's Check & Refine module may be unnecessary.** That tab is already
file-driven — it runs on whatever `.ti3` and `.icc` are loaded
(`tab_check_refine.py:1676`, `:1695`), with intent defaulting to absolute,
matching `profcheck`. What is missing is not the check but the **framing**:
nothing tells the user which of the two questions they are asking, and nothing
points the modules at the verification's own measurement automatically.

That is wording and wiring rather than a new panel, and it is a much smaller
piece of work. **Open**, and it should be settled before B's UI is designed.

## 3. Condition → action tables, mapped to code

Knut's method, applied:

> *"the only way to get the implementation right is to force claude to build
> complete tables with all combinations of responses and input conditions for
> all features, and then also force mapping in the tables the code lines where
> input conditions are implemented and where all options of output events /
> actions are implemented in code. This forces implementation, so it is not
> skipped silently."*

So every row below names **where the condition is read** and **where the action
happens**. A cell reading `NEW → file::function` is work that does not exist
yet; it is the implementation checklist, and a row with no code reference is a
row that has been skipped.

### 3.1 Feature A — when is the option shown, and what does it do?

Input conditions: **Run type** (`measurement_target_bar.py:767`, read via
`target.is_verification()` / `is_calibration()`), **profile present**
(`Run.built_profile_icc().exists()`), **the user's choice**, **print mode**
(`use_native_print_dialog`, read at `tab_print.py:883`).

| # | Run type | Profile in run | Row shown? | Default | Action on Print | Condition read at | Action implemented at |
|---|---|---|---|---|---|---|---|
| A1 | Profiling | any | **no** | — | print raw, as today | `tab_print` NEW::`_update_colour_row_visible` | unchanged: `tab_print.py:890` `_print_pages` |
| A2 | Calibration | any | **no** | — | print raw, as today | same | unchanged |
| A3 | Verification | **yes** | **yes** | through the profile | convert, then print raw | same | NEW → `tab_print`::`_convert_pages_through_profile` |
| A4 | Verification | **no** | **yes**, "through" disabled | raw | print raw + notice S7 | `Run.built_profile_icc().exists()` | NEW → same, plus the notice |
| A5 | Verification, "raw" chosen | any | yes | — | print raw, record the choice | the radio | unchanged path; NEW record |
| A6 | Verification, no chart generated | n/a | row hidden with the tab's existing empty state | — | nothing to print | `tab_chart._resolve_target_chart()` (`tab_chart.py:10359`) | unchanged |

### 🔴 3.1a — a chart from #133's module has ALREADY been converted

Raised by Sebastian, 2026-08-08, and it is a hole in the table above: **§3.1
keys only on the run type and whether a profile exists, not on which module
built the chart.** So a chart made by #133's FROM PROFILE GAMUT module would
land on §3.1 row A3 and default to *"through this run's profile"* — converting a
second time.

That is precisely the double conversion §7.D warns about, and the worst kind:
the sheet prints, measures cleanly, and produces a confident report describing
nothing. Nothing downstream can detect it.

**The two verification charts want opposite settings on the same row:**

| Chart | Colours in the file | Correct setting | Why |
|---|---|---|---|
| Guided / Manual verification | source colours, read as sRGB | **through the profile** | the profile has not been applied yet |
| **#133 FROM PROFILE GAMUT** | **final device values** from `xicclu` at build time | **raw** | the profile was applied when the chart was made |

🔴 **Requirement: when the loaded chart carries stored colorimetric targets, the
"Colour" row is forced to Raw and "Through this run's profile" is disabled —
not merely deselected.**

**Disabled, not defaulted, and the distinction matters.** For this chart
"through the profile" is not a preference someone might reasonably hold — it is
an error with no legitimate use, whose damage is invisible afterwards. A default
can be changed by one stray click; a disabled control cannot. The app already
has this exact pattern and Knut chose it: Build Profile is **greyed with a
tooltip** during a verification run (beta.157, `main_window.py:934`) rather than
left enabled with a warning.

### What tells the app which kind of chart it is

**Nothing new needs recording.** §11 step 5 already has this module write the
reference `.ti3` of colorimetric targets beside the chart. **Its presence is the
marker** — a chart with stored colorimetric targets is, by definition, one whose
colours were already converted through the profile.

That is worth preferring over a flag in `meta.json` or `channels.json`
(`ink_channels`, `layout`, `chart_notes`, `stamp_commands` — no provenance field
today) for one reason: **the same file that tells the report to use the
`colorimetric` reference (row B4) tells the Print tab the sheet is already
converted.** One fact, one file, and the two cannot drift into disagreeing.

| # | Condition | Action | Where |
|---|---|---|---|
| A3a | Loaded chart **has** a colorimetric reference beside it | force Raw; disable "through the profile"; show the notice below | NEW → `tab_print`::`_update_colour_row_visible`, reading `Run`/`Verification` for the reference file |
| A3b | Loaded chart has **no** such reference | §3.1 applies unchanged | — |
| A3c | The reference file is missing but the chart claims to be one | **treat as A3a and say so** — refusing to convert is always the safe direction | NEW |

### The wording

Friendly, and explaining the outcome rather than the mechanism. Shown in place
of the choice, not behind an ⓘ, because it is a **state** and not an option:

> **This chart already has your profile applied, so it prints exactly as it is.**
>
> When you created it, ChromIQ asked your profile which colour values would produce each of the colours being tested, and stored the answer in the chart itself. The sheet is your profile’s prediction already: there is nothing left to convert.
>
> That is why “Through the profile” is switched off here. Applying the profile a second time would print different colours from the ones being tested, your measurement would faithfully describe those different colours, and nothing afterwards could tell that it had happened.
>
> You do not need to convert anything. On a Mac, leave the colour settings in the print dialog as they are: ChromIQ sets them itself. On Linux there is nothing to set. If a Windows print dialog opens, switch the printer’s own colour adjustment off in the printer’s Properties window. If you print from another application, make sure it does not convert the colours either.

**Test T11** (added to §9): a chart with a colorimetric reference disables the
option, and the disabled control cannot be re-enabled by switching run type
back and forth.

#### ✅ A disabled option must *look* disabled — CONFIRMED

**Confirmed by:** Sebastian, 2026-08-08 — *"what i saw last on github looked
right"*, *"it is ok as it is"*, after seeing the corrected render and the four
alternatives side by side.

This is the one part of this document that is settled. It was shipped in
v3.14.8-beta.207, checked on screen by a human, and the alternatives were
explicitly declined. The promotion rule from the top of this file has been
followed: verified, then shown, then confirmed by name and date.

The rest of the document remains a draft.

Reviewing the §3.1a mockup, Sebastian noticed the notice said the option was
unavailable while the option looked perfectly clickable. That was **not the
mockup**.

Measured on the dark theme, rendered pixels rather than read from the
stylesheet:

| Control | Enabled | Disabled |
|---|---|---|
| `QCheckBox` | `#e6e6e6` | `#6a6a6a` ✅ |
| `QRadioButton` | `#e6e6e6` | **`#e6e6e6`** ❌ — identical |

`ui/styles.py` carried `QCheckBox:disabled` and `QCheckBox::indicator:disabled`
but never the radio equivalents; only radios with `objectName="param_label"`
were covered, and the plan's rows use plain ones.

**This is a dependency of §3.1a, not a cosmetic aside.** That row requires an
option to be *disabled rather than merely deselected*, because choosing it would
convert a chart twice — an error nothing downstream can detect. A disabled
control that looks live cannot carry that design: the user would click it,
nothing would happen, and the only explanation would be a paragraph they had
already skipped.

**Fixed ahead of the feature** (it is a defect in its own right, and 26 plain
radios exist across seven files): `QRadioButton:disabled`,
`::indicator:disabled` and `::indicator:checked:disabled` now mirror the
checkbox rules. The last one is needed for the same reason it is on checkboxes —
the accent fill otherwise outranks Qt's disabled greying and a switched-off
option keeps a bright dot.

`tests/test_disabled_controls_look_disabled.py` **measures rendered pixels**
rather than reading the stylesheet, because the stylesheet said the right thing
about checkboxes for years while radios went uncovered and no test noticed.
Proved by removing the rules again: four tests fail.

**The general rule, worth applying beyond this feature:** when a design relies
on a control being visibly unavailable, that visibility is part of the design
and needs testing like any other behaviour. "Disabled" is a claim about what the
user can see, not only about what the widget will accept.

**Two things declined, recorded so they are not re-proposed as new ideas.**
Four treatments were rendered at 2× and compared (`cm_8_disabled_variants.png`):
`#6a6a6a` as shipped, `#505050` to match the app's disabled buttons, `#4a4a4a`,
and `#505050` with the reason written into the label. Sebastian chose to keep
what shipped. My own preference had been the last of those; it was not taken,
and that is the answer.

⚠️ **One inconsistency was found on the way and is left as it is:** disabled
*button* text is `#505050` while disabled tick boxes and radios are `#6a6a6a`.
The radios now match the tick boxes, which is self-consistent for controls of
that kind. Worth knowing before anyone "tidies" one of the two to match the
other — that would be a visual change across the whole app, not a fix.

**A process note that cost a round trip:** the corrected mockup looked unchanged
on GitHub because the embedded copy was cached from before the re-render. When a
mockup is corrected, link it by **commit SHA** (`/raw/<sha>/…`) rather than by
branch, or the reviewer is asked to judge the old picture.

### 🔴 3.1b — and the mirror case: should "raw" be greyed for a regular chart?

Asked immediately after §3.1a, and the honest answer is **no — the asymmetry is
real, not an oversight.** It is worth writing down precisely, because "be
consistent" is the obvious instinct and it would remove something useful here.

| Combination | What it is | Verdict |
|---|---|---|
| #133 chart + "through the profile" | the profile applied **twice** — different colours printed, measured faithfully, undetectable afterwards | **an error**, with no legitimate use → **disable** (§3.1a) |
| Regular chart + "raw" | the chart's own numbers printed untouched | **a different question**, and a useful one → **allow, and say what it measures** |

**Why "raw" is legitimate for a Guided or Manual verification chart.** Printed
raw and measured, the sheet answers *"is my printer still behaving the way it
did last month?"* — a genuine drift check, and one that needs no profile at all.
#133's own §3 table already names this as what a verification run does today:
*"Has anything drifted since last time, against the chart's own design
colours."* Every verification history in an existing project was made this way.

**So the two are not the same shape.** One combination cannot produce a
meaningful number at all; the other produces a perfectly good number to a
different question. Greying the second would take away the only check the app
has today, and would silently invalidate the histories people already have.

🔴 **Requirement: "raw" stays available for a regular verification chart, and
the panel says what it will measure.** The danger is not that someone picks it —
it is that they pick it *expecting an accuracy check* and get a drift check
without noticing. So the notice is about the **question being answered**, not
about a rule being broken:

> **Printing raw measures your printer, not your profile.**
>
> The sheet goes to the printer exactly as it is, with no profile involved. That
> is useful for one particular question: *"is my printer still behaving the way
> it did last time?"* Print the same chart the same way each month and compare
> the results, and you will see it change before it becomes visible in your work.
>
> What it cannot tell you is how accurate your profile is, because no profile
> took part. For that, choose **Through this run's profile** above — then the
> sheet is your profile's own prediction, and measuring it shows how close the
> prediction came.
>
> Whichever you choose is written on the report, so you can always tell later
> which of the two questions a set of figures answered.

**The report must carry this too**, and it is not extra work: `reference_source`
(row A19/B4) and the printing route (A18) are already recorded. The report
should name the **question** in plain words — "how accurate is this profile?"
versus "has this printer changed?" — rather than leaving the reader to infer it
from two technical fields.

**Test T12** (§9): a regular verification chart offers both options with neither
disabled, and the notice changes with the selection.

#### ⏳ Awaiting confirmation: no finished profile yet, said the same on every tab (4.3.138, 2026-12-30)

**Confirmed by:** *nobody yet.*

A verification checks the finished profile of its run. While the run has none,
START and IMPORT refuse (M-VERIFY-NO-PROFILE, unchanged). The other tabs
promised something else: Create Chart said that printing has to wait too, and
Print Chart said that the raw sheet can be measured. So a drift check of the
printer in a run without a profile, which the text above describes, is not
offered today.

| Where | What it says or does now |
|---|---|
| Create Chart (M-VERIFY-CREATE-NO-PROFILE) | the chart can be made and printed raw; measuring waits for the profile; to judge the profile the sheet is printed again through it |
| Print Chart, notice S7 (row A4) and its two forms that name another run | the same; raw printing stays available |
| Opening Measure | the window "Before you measure this verification chart" is held back, and is owed again once the profile exists, also when it is built while the tab is open |
| START MEASUREMENT | this refusal comes before every other question; the button stays enabled, because its window says the way out |
| IMPORT, and charts outside a run | unchanged |

⏳ **Awaiting confirmation (K51, #182 5846167083, "yes for both"; built for
beta 44, B8-1330):** Knut's answer is confirmed, what was built is not. On
the report a raw print of a regular chart stays a drift check, with one
change: the paper row and the two solid rows, whose reference is the
profile's own description of the printing condition (§41.7 of
`measurement_report_limits.md`), are judged where the limit set limits them;
every row compared with the chart's design colours stays for information.
The sentence under the results names the judged rows. See
`measurement_report_limits.md` §45.2. **Confirmed by:** *nobody yet.*

✅ **Confirmed behaviour (K59, the word and the cells).** **Confirmed by:**
Knut, 2026-09-26, #182
[5849392788](https://github.com/itsab1989/ChromIQ/issues/182#issuecomment-5849392788),
for exactly these answers. On the report a raw print is not called a
"drift check", and "drift" is not used anywhere: *"The word drift is not
used at all. A user can analyse the trend graphs to ascertain if what he
sees is a drift. The comparison of prints is in the reports called trend
graphs."*; *"Use the word "Change" instead of "Drift"."* Option C of the
K56 analysis is to be built (*"Yes, but see above."*), its cell word INFO
*"but also [with] a numbered reference to a note that explains the issue,
where that is relevant"*. The notice quoted above reads "you will see it
change" (it said "drift"), the only change to it.

⏳ **Awaiting confirmation (K59, what was built):** a raw print's cells
read the words its rows hold: PASS or FAIL on the paper and solid rows
where the set limits them, INFO with the numbered note
M-REPORT-RAW-PRINT-INFO on every value compared with the chart's design
colours, N-A with its note where the sheet cannot answer; the Overall word
is the judged rows' word, else INFO; "Judged against" names the raw print
once. The texts are ours and wait in §M-PROPOSED of
`unified_measurement_management.md`. See `measurement_report_limits.md`
§49. **Confirmed by:** *nobody yet.*

### ⏳ 3.1c — the printer calibration the profiling chart was printed with (B7, 2026-10-02)

**Awaiting confirmation.** **Confirmed by:** *nobody yet.* Sebastian approved
the behaviour on #182 (5959070209, answering 5958466861); what was built is
below, and its window texts wait in §M-PROPOSED of
`unified_measurement_management.md`. **It adds rows to §3.1 A3; it does not
change A3 for a run printed without a calibration, or with `-I`.**

A profile built from a chart printed with **`-K`** (the calibration applied to
the printed pixels, the `.ti2` and `.ti3` left uncalibrated, printtarg.c
3348-3352 / 3791-3795) describes the printer *behind* the calibration, so a
sheet printed through it must be calibrated too. printtarg writes the same
`.ti2` for `-K` and `-I`, so how the chart was printed is recorded at build
time (`"printer_calibration"` in the chart's `.channels.json`, both engines,
`workflow/chart_creator.py::_write_channel_sidecar`) and read back through
one helper, `workflow/printer_calibration.py::calibration_mode_of`, in this
order: the record; for a printtarg chart its Create Chart snapshot
(`printtarg-K` / `printtarg-I`); for an engine chart without a record, a
`.ti3` whose device values differ from the `.ti1` by more than 0.05 is the
older engine `-K` (`old_engine_apply`), otherwise the printed pixels decide,
and `unknown` when they cannot.

| # | Profiling chart printed | Verification chart | Colour | Action | Where |
|---|---|---|---|---|---|
| A3d | `-K` (`apply`) | not `-K` | through | `cctiff … sRGB.icm … <run profile> <the run's .cal> page out`: the CAL is extracted from the run's own `.ti3` (else its `.ti2`), the calibration that was printed; never `calibrated.icc`, which can be stale or built from `<stem>.icc` instead of `merged.icc` | `verification_print.py::plan_calibration`, `cctiff_apply.py::convert_args(calibration=…)`, `tab_print.py::_apply_verification_colour` |
| A3e | `-K`, and no CAL to be found in its `.ti3` or `.ti2` | any | through | the conversion fails with M-CM-CONVERT-FAILED and prints nothing (the profile alone would print uncalibrated) | same |
| A3f | `-I`, none, the older engine `-K`, or unknown | any | through | as A3, the profile alone, with a log line naming which and why | same |
| A3g | any | built with `-K` (or the older engine `-K`) | through | **refused**, nothing printed, M-CM-K-CHART-THROUGH: its pixels are calibrated device values, and this route reads them as sRGB design values | same |
| A3h | `-K` | not `-K` | raw | warning M-CM-RAW-UNCALIBRATED, Cancel default; "Print Raw Anyway" prints as before | `tab_print.py::_confirm_raw_uncalibrated` |
| A3i | every verification print | | | the print record carries `printer_calibration`: how both charts were printed, whether ChromIQ applied a calibration, from which file, its SHA-1 | `verification_print.py::write_print_record` |

Measured on a model printer (report folder `AJ_K_verify_and_warn/model`):
a `-K` run's verification through the profile alone missed by 33.4 ΔE76 mean;
through the profile and the run's calibration 1.48, against 1.14 for the
same printer profiled with no calibration at all.

**Open for Knut:** whether A3f's `unknown` should refuse rather than print the
profile alone, and whether approved text 5959070209 ("goes through
`calibrated.icc` … asks to run Apply Calibration first") should be read as
this chain, which needs no Apply Calibration step and cannot be stale.

### 3.2 Feature A — the conversion itself

| # | Condition | Action | Where |
|---|---|---|---|
| A7 | Conversion needed (A3) | `cctiff -p -f T -i <intent> <sRGB.icm> -i <intent> <run profile> page.tif out.tif` | `workflow/cctiff_apply.py` — `convert_args()` at `:47` **must be generalised**: it hardcodes `-i r` for both ends |
| A8 | Where the converted sheets go | `Verification.cache_dir` | `core/file_manager.py:1200`; documented as always safe to delete |
| A9 | Which source profile | Argyll `ref/sRGB.icm`, else the bundled copy | `tab_profile.py:3934` `_default_gamut_src` — **must be lifted** to a shared helper |
| A10 | `cctiff` missing from the Argyll folder | refuse, explain, offer raw | NEW → message **M-CM-NO-CCTIFF**, §M-PROPOSED |
| A11 | A page fails to convert | stop, name the page, print nothing | NEW → message **M-CM-CONVERT-FAILED**, §M-PROPOSED |
| A12 | The profile is unreadable / not RGB | refuse, explain | `cctiff_apply.py:63-78` already parses these errors |
| A13 | Converted sheet then printed | the existing raw path, unchanged | `tab_print.py:890` / `:1335`; locks at `cups_printer.py:45` and `native_print_macos.py` |
| A14 | Double conversion (driver also converts) | **must remain impossible** | already prevented; **a test must pin it** — see §9 T7 |

### 3.3 Feature A — what is recorded, so a number can be interpreted

| # | Fact | Stored | Shown | Where |
|---|---|---|---|---|
| A15 | Printed through the profile, or raw | `Verification` meta | report block | NEW → `CalibrationMeta`-style field; report at `measurement_report.py` |
| A16 | Rendering intent used | same | same | NEW |
| A17 | Which profile file, and its modification time | same | same | NEW — a profile rebuilt after printing invalidates the comparison |
| A18 | Route: printed by ChromIQ or elsewhere | same | same | NEW — this is #133 §8's second row, folded in here (§4) |
| A19 | The reference the ΔE was computed against | already `report["reference_source"]` | report block | `measurement_report.py:355-379`; today only `design` / `device` |
| A20 | Whether the readings belong to the chart at all | `report["patch_identity"]` | its own notice today — **should move into this block when A lands**, so the report gives one account of its conditions | **shipped** beta.206, `measurement_report.verify_patch_identity` |

### 3.4 Feature B — the reference source, which is where B meets A

| # | Chart kind | `reference_source` | Correct today? | Where |
|---|---|---|---|---|
| B1 | Profiling chart | `design` (sRGB reading of device values) | yes | `measurement_report.py:362` |
| B2 | Verification chart, printed **raw** (today) | `design` | **no** — compares ink numbers read as sRGB against a print nothing converted | `measurement_report.py:191` `_reference_labs` |
| B3 | Verification chart, printed **through the profile** (feature A) | **`source`** since beta 12 (was `design`) | **no, until beta 12**: the `.ti2`'s design XYZ is ArgyllCMS targen's own sRGB model, not the source profile the print was converted from, and the gamut split ran in absolute colorimetry. See §3.4a | `measurement_report.source_reference`, `profile_accuracy_block` |
| B4 | #133 gamut chart | **`colorimetric`** — a new value | n/a, does not exist | NEW → `measurement_report.py` |
| B5 | Imported measurement, no `.ti2` | `device` | yes | `measurement_report.py:370` |
| B6 | #133 chart, colorimetric reference missing | **must refuse**, not fall back | n/a | NEW — a silent fallback to `design` produces a plausible wrong number. **Follow the pattern beta.206 set**: state what could not be established rather than substituting something plausible |

**B3 is the single most important line in this document.** Feature A does not
just add an option; it makes the report's existing reference correct for the
first time. (Beta 12: it did not, quite. The design XYZ was the wrong
reference for a sheet printed through the profile; §3.4a is Knut's ruling.)

### 3.4a A sheet printed through its profile is judged twice (#182, beta 12)

#### ✅ Confirmed behaviour

**Confirmed by:** Knut, 2026-10-07, 6045500910 (#182 [6045500910](https://github.com/itsab1989/ChromIQ/issues/182#issuecomment-6045500910), answer 1: *"OK"* to question 1 of [6044584365](https://github.com/itsab1989/ChromIQ/issues/182#issuecomment-6044584365): *"judge the profile's accuracy against its own prediction, and judge colour fidelity against the true source colour on in-gamut patches only (gamut test in the print's intent, relative), with out-of-gamut patches reported separately and not failing any limit. OK? (This changes row B3 of the verification specification.)"*).

| # | Condition | Action |
|---|---|---|
| B3a | A verification printed **through the profile** | its **profile accuracy** is judged against the run profile's own prediction of what was printed |
| B3b | the same sheet | its **colour fidelity** is judged against the **true source colour**: the chart's colours through the source profile the print used (`sRGB.icm`), not ArgyllCMS targen's internal colour model |
| B3c | the same sheet | colour fidelity is judged on the patches **inside the profile's gamut** only, the gamut tested in the **print's intent** (relative for a relative print) |
| B3d | the same sheet | the patches **beyond the gamut** are reported separately and never fail a limit |
| B3e | a sheet printed **raw** (FROM PROFILE GAMUT, B4) | unchanged |

Measured on Basti's ET8550 run1 verification of 2026-10-06 (616 patches, relative, sRGB.icm): colour fidelity, in gamut (443 of 616), average 0.77, maximum 3.66 ΔE00 (it was 437 in gamut, average 1.50, maximum 5.27 against the design); profile accuracy, all 616, average 0.51, 95th percentile 1.01, maximum 2.13.

#### ⏳ Awaiting confirmation — how 3.4a is built

**Confirmed by:** *nobody yet.*

| # | Condition | Action | Where |
|---|---|---|---|
| B3f | through the profile, printed by ChromIQ (`route` `chromiq`), the source profile readable (the recorded path, else the same file name in the Argyll folder), and, for a white-mapping intent, a paper patch on the sheet | `reference_source` `source`; the aims are the `.ti3` RGB through the source profile, `xicclu` relative (absolute for an absolute print); the sheet is read relative to its paper patch by Bradford, as ArgyllCMS relates absolute and relative colorimetry (the FROM PROFILE GAMUT media-relative chart's rule, K51-D) | `measurement_report.source_reference` |
| B3g | otherwise (another route, no source profile, no paper patch on a relative print) | the design reference, exactly as before | `build_report` |
| B3h | the gamut split | the same safe margin and referee as before, in the print's intent; `gamut_split.intent` records it | `build_report` |
| B3i | profile accuracy | every patch against the live check's prediction of the values sent (§3.5, A24 to A28: the same decision, so a profile changed since the print, another light or an unreadable calibration gives no prediction and the report says so), in the sheet's yardstick; the five ΔE00 colour-accuracy figures, judged with the same five limits | `profile_accuracy_block`, `profile_accuracy_verdict`, `verify_expected.report_prediction` |
| B3j | the verdict | ~~the sheet's overall word stays the colour-fidelity rows'; profile accuracy does not change it~~ (beta 12). **Beta 15, k40** (Knut 6059912998, answer 1: *"a fail of these should also fail the overall judgement"*): the Profile accuracy table's five words count among the column's values, so a FAIL there fails the sheet (`measurement_report_limits.md` 58.8) | `stamp_verdict`, `profile_accuracy_pairs` |
| B3n | **beta 15, k41**: printed through the profile with the **perceptual** or **saturation** intent (Knut 6059912998, answer 2: *"Check what is done in the industry for same situation and do that"*) | the five colour-accuracy rows against the source are shown for information (INFO, with a note naming the intent); the sheet is judged on its Profile accuracy table, which does not depend on the intent; the source aims and the gamut split stay relative colorimetric (`measurement_report_limits.md` 58.9, where the industry sources are quoted) | `RE_RENDERING_INTENTS`, `row_values`, `source_reference` |
| B3k | everything else on the sheet that reads the aims (worst patches, the sixteen colours, cube corners, grey and tone rows, evenness) | reads the source aims too, in the same yardstick | `build_report` |
| B3l | the words | M-REPORT-THROUGH-PROFILE (§M-PROPOSED of the UMM) | `measurement_report_dialog` |
| B3m | the gamut split leaves **no patch inside the gamut** (beta 12 review) | the within-gamut rows (the five colour-accuracy rows and the two evenness rows) read N-A with the reason "no patch of the measured chart lies inside the profile's gamut, and the patches beyond it are never judged against a limit" (`no_patch_in_gamut`). Before, the verdict fell back to every patch, so the colours beyond the gamut failed limits against B3d. Any sheet with a split, not only a through-profile one (§26.4) | `measurement_report.graded_de00`, `no_patch_in_gamut`, `row_values` |

### 3.5 The live expected colour while a verification sheet is measured (#182, 2026-10-03)

The print record of §3.3 is what makes this possible: it says what was sent to
the printer. The full rule and how it was built are in
`unified_measurement_management.md` §10.8; the rows below are the part that
belongs to this document.

#### Confirmed behaviour — the live check of a sheet ChromIQ printed

**Confirmed by:** Knut, 2026-10-03, #182 [5964173774](https://github.com/itsab1989/ChromIQ/issues/182#issuecomment-5964173774) / [5964384250](https://github.com/itsab1989/ChromIQ/issues/182#issuecomment-5964384250) (questions 1 to 4 of [5963902307](https://github.com/itsab1989/ChromIQ/issues/182#issuecomment-5963902307)). Only these points:

| # | Sheet | Live expected colour while measuring | Limit |
|---|---|---|---|
| A21 | printed by ChromIQ raw, or through the profile with any intent, with a profile | the run profile's prediction of the ink values really printed | ΔE 30 (the limit for a chart made with a pre-conditioning profile); the strip outlier setting is ignored |
| A22 | printed outside ChromIQ, or a run with no profile | the chart's sRGB estimate, as before | the limit for estimated charts, ΔE 92 (95 until 4.3.126) |
| A23 | the profile was built with an illuminant other than D50, another observer, or FWA | the chart's sRGB estimate | the same, ΔE 92 (95 until 4.3.126) |

The 92 in A22 and A23 is not a new rule: 4.3.126 adapts the sRGB estimate from
D65 to D50, and 92 is as strict there as 95 was before
(`unified_measurement_management.md` §10.6b).

The hover card says when the expected colour is the profile's prediction
(M-PATCH-EXPECTED-PREDICTED, §M-PROPOSED). The Measurement Report's references
(§3.4) are not changed by this.

#### ⏳ Awaiting confirmation — the record fields the live check reads (phase 1)

**Confirmed by:** *nobody yet.*

| # | Condition | Action | Where |
|---|---|---|---|
| A24 | `colour` raw | predict the `.ti2` RGB | `workflow/verify_expected.py::_sent_values_plan` |
| A25 | `colour` through-profile | predict cctiff's output for the `.ti2` RGB through the recorded `source_profile` and `intent` and the run profile (A7's chain), at the page images' bit depth, never the `.ti2` RGB | `verify_expected.convert_like_the_print` |
| A26 | `printer_calibration` with `applied_at_print` and the run's own `cal_sha1` (A3d) | predict before the `.cal`; a recorded calibration with another SHA-1 that can still be read: with it | `verify_expected._sent_values_plan` |
| A27 | A17 `profile` / `profile_mtime` (through) differ from the run's profile now; or (raw, which records no profile) the profile is newer than `printed_at` | the sRGB estimate at 95, and the log says why. Knut's earlier Q4 ruling asked before measuring; that window is replaced by the one asked when Verification is chosen after the profile was replaced (UMM §6f, Knut 5964384250), never at Start | `verify_expected._decide` |
| A28 | no record, `route` not `chromiq`, or no `printed_at` (a `recorded` answer to M-HOW-PRINTED is not a print) | the sRGB estimate at 95 | same |

Nothing is written at print time; the record is read as it is.

#### ⏳ Question to Knut (4.3.5 beta 4): which limits judge a verification sheet that falls back to the chart's estimate?

**Confirmed by:** *nobody yet.* Nothing below is built; the behaviour is A22, A23 (confirmed) and A27 as they stand.

Knut, [6154440320](https://github.com/itsab1989/ChromIQ/issues/182#issuecomment-6154440320), on his run 2 verification with the verification limits at 5.0: *"the hover text refers to profiling neighbour check limit of 8.0, but this is the verification run, not profiling run. Correct the error and make sure that the patch error check and neighbour check are using the correct limits according to its run type and chart."* The cause is A27, not a wrong lookup: his sheet was printed raw on 2026-10-02 21:27 and the run's profile was built on 2026-10-03 00:39, after it (his log: "the chart's sRGB estimate ..., because the profile has changed since the sheet was printed (it is newer than the print)"). With no prediction the expected colour is the chart's sRGB estimate, and A22/A23 judge such a sheet with the estimate's limit (then ΔE 95; since beta 17 every limit of "Profiling charts with estimated colours", `workflow/misread_settings.py` docstring). Every other combination uses its own type's limits; proved with every limit set to a unique value and readings planted 0.01 under, on and 0.01 over each one, on screen and in `tests/test_435b4_limit_edges.py` (129 cases, beta 4 report, M1).

Judging the estimate against the verification limits would flag nearly every patch: the sRGB estimate is typically ΔE*ab 10 to 40 from a real print. Beta 4 makes the card say why (Knut's own approved sentence, 5983480953, now also on the neighbour check's red card: "The profile was made after this sheet was printed, so its prediction is not used."). The question: keep A22/A27 as they are (the estimate, judged with the estimated-colour limits, and the card says why), or judge such a sheet with the verification limits regardless (nearly every patch red), or offer to rebuild the prediction (the sheet would need the profile it was printed with, which A17 does not keep)?


---

### ⏳ 3.6 A built-in preset chosen in the FROM PROFILE GAMUT module (Basti, #182 6036695078, beta 12)

**Confirmed by:** *nobody yet.*

| Condition | Action | Code |
|---|---|---|
| Create Chart is in FROM PROFILE GAMUT and a built-in preset is chosen | the preset's **layout** only (page, patch size, strips, margins, stamp and notes), exactly as Manual seeds it; "Auto, fill the pages" is switched on, so the count is what fits that layout less the 8 cube corners (A3 Plus 616 preset: 608 + 8), capped as always by what the profile can print; the gamut chart is generated at once, as every built-in builds the moment it is picked | `tab_chart._apply_knut_layout_for_gamut` |
| the same preset in Manual or Guided, or in a profiling run | unchanged: the preset's own patch set is built | `tab_chart._apply_knut_preset` |
| (4.3.5 beta 3) the same, but the run has no built profile | the preset is refused and the tab put back, as before, and now SAID: M-GAMUT-NO-PROFILE (the module's own empty-state text) in a window at the moment of the click. Until beta 3 nothing visible happened (Knut, #182 6144104040: *"I tried selecting a preset, but nothing happened"*); the module's note says the same thing but sits below the fold at a laptop's window height. Reproduced on screen with his CLJ5550 project: with run 2's profile present, a preset picked from the dropdown or the ★ overlay in FROM PROFILE GAMUT builds the gamut chart in its layout (640 + 8); with the profile removed it did nothing. **Confirmed by:** *nobody yet.* | `tab_chart._apply_knut_layout_for_gamut` |

Until beta 12 the module built the preset's own (profiling) patches and left
its count where it was, which is not a test of the profile's gamut. Nothing
earlier in this document contradicts this: §2 already says a FROM PROFILE
GAMUT chart's colours come from the master set filtered through the profile,
and the layout from Manual's settings, which a preset fills.

### 3.7 The chart preview shows the sheet as it will print (#182, beta 12)

#### ✅ Confirmed behaviour

**Confirmed by:** Knut, 2026-10-07, 6045500910 (#182 [6045500910](https://github.com/itsab1989/ChromIQ/issues/182#issuecomment-6045500910), answer 4, to question 4 of [6044584365](https://github.com/itsab1989/ChromIQ/issues/182#issuecomment-6044584365), *"should a chart that will be printed raw be shown soft-proofed through the run's profile (as it will look on paper), as CMYK pages already are?"*: *"preview should always look as paper would look printed, assuming normal printing path, as Sebastian said."*); Basti, 2026-10-07, 6045468325 ([6045468325](https://github.com/itsab1989/ChromIQ/issues/182#issuecomment-6045468325): *"ChromIQ is logging how a chart was built (regular way or through the profile) and how it was printed (raw, relative or absolute). So as soon as those settings are locked in for a verification run I think showing the softproofed version makes sense. Maybe the tiff preview could show a little indicator that gives this information without being a distraction."*).

* The chart preview looks as the paper will look printed, by the normal printing path of that chart.
* A small indicator on the preview says what it shows, without being a distraction.

#### ⏳ Awaiting confirmation — how 3.7 is built

**Confirmed by:** *nobody yet.*

| # | Condition | The preview shows | Indicator (M-PREVIEW-AS-PRINTED, §M-PROPOSED) |
|---|---|---|---|
| P1 | a profiling chart, the run has no profile yet | the page's device values as screen colours, as before | "Device values, no profile yet" |
| P2 | a profiling chart, the run has a profile | the page through the run's profile (a profiling chart is printed raw) | "As on paper, via the run's profile" |
| P3 | a FROM PROFILE GAMUT verification chart (§3.1a: always raw) | the page through the run's profile | "As on paper, via the run's profile" |
| P4 | a regular verification chart printed (or to be printed) raw | the page through the run's profile | "As on paper, via the run's profile" |
| P5 | a regular verification chart printed (or to be printed) through the profile | the page converted exactly as the print converts it (`cctiff_apply.convert_args`: the source profile and intent of the print), then through the run's profile | "As on paper, printed through the profile" |
| P6 | the page carries the printer calibration (`printtarg -K`, an older engine's `-K`, or unknown) | the device values: the profile describes the values before the calibration, so it cannot be applied to these pixels | "Device values, calibrated pages" |
| P7 | the soft-proof cannot be made (no cctiff, no `sRGB.icm`, cctiff refuses) | the device values | "Device values, profile not applied" |
| P8 | a calibration chart, a chart opened from elsewhere, a page outside a run, a CMYK or multi-ink page | unchanged (CMYK pages keep their own "True colours" render and badge) | none |

Which way a verification chart prints (P4/P5): in the **Print Chart** tab the Colour row's live choice, because it is what the next print does; in **Create Chart** and **Measure** the chart's print record once it has been printed (only a record written after the page was made: a chart generated again is a new chart), else the target's stored Colour, else the same history-aware default the Print Chart tab starts from (`verification_print.default_colour_for_run`).

The screen end is relative colorimetric into ArgyllCMS's `sRGB.icm`, as the CMYK preview's "True colours" render already is: the paper is shown as the screen's white. **Our choice, a question for Knut**: should the preview also show the paper's own tone (absolute colorimetric), which would also make the white margins of the page read as the paper rather than as white?

Each page is soft-proofed once per session and kept, keyed by the page, the profile (path, modification time and size) and the chain; a failure is remembered too. Nothing that is printed changes: the print path never reads the preview's files. (Since build C of beta 12 there are no preview files: see S5 below.)

Measured on a copy of Basti's ET8550 project (relative L* of the inked pixels, as shown on screen): run2's FROM PROFILE GAMUT verification chart, printed raw, 59.1 as device values, 53.6 as it prints (5.5 L* lighter as device values, 20.5 at the 95th percentile); the profiling charts, 53.5 against 47.0; run1's verification chart, printed through the profile, 53.5 against 53.3 (the conversion aims at the sRGB colours the page holds; colours beyond the gamut differ, 6.7 at the 95th percentile).

Built in `workflow/print_preview.py` (`plan_for_page`, `softproof_page`), `ui/tiff_preview.py` (`set_print_preview`, `_as_it_will_print`, the indicator in `_update_render_badge`), and the three tabs (`tab_chart`, `tab_print`, which passes its Colour row, `tab_measure`). Verified by `tests/test_beta12_b_preview_as_it_will_print.py`.

#### ⏳ Awaiting confirmation: the indicator is a switch (Basti, 2026-10-08, beta 12 build C)

**Confirmed by:** *nobody yet.*

Basti asked for this on 2026-10-08. It adds a user's choice to 3.7 and leaves its confirmed default alone: the preview still opens as the paper will look, and only a user who asks sees the device values.

| # | What | How it behaves |
|---|---|---|
| S1 | the indicator | collapsed it is only an icon in the preview's top right corner: a paper sheet with a folded corner (as on paper) or a small screen (device values), drawn on an opaque pill of the appearance's own ground (light in Light and Neutral, dark in Dark); quiet and neutral: the short line and the click hint in the theme's greys (at least 4.5:1 on the pill), the icon alone in the CURRENT TAB's own accent (Create Chart, Print Chart, Measure), muted to at least 3:1 and the same in both views, ACTION in Neutral; the view is told apart by the icon's shape and the words, never by a colour (Basti, 2026-10-08, review C); on hover it slides open to the LEFT in about 170 ms (OutCubic) to its short line and what a click does, and closes when the pointer leaves; it floats over the image, so the preview does not move; with macOS "Reduce motion" (or Windows' animations off) it opens and closes at once |
| S2 | a click, Space or Enter on it, or ⌘Y / Ctrl+Y in the main window | switches between as on paper and device values; the same choice in Create Chart, Print Chart and Measure, remembered app-wide (AppSettings `preview_show_device_values`, not per target); nothing printed reads it |
| S3 | a page with no view on paper (P1, P6, P7) | the screen icon with that row's text and explanation; a click and the shortcut do nothing, and the tooltip says so |
| S4 | the keyboard | the indicator takes Tab focus, shows a focus ring and opens while it has keyboard focus; it is a button to a screen reader (VoiceOver, Narrator), its accessible name is its short line and its description the tooltip. Open, it never runs past the image area's left edge: where the line does not fit, the click hint is left out, then the short line is shortened with an ellipsis. ⌘Y / Ctrl+Y is a window shortcut of the main window, so the chart layout editor (its own window) keeps Ctrl+Y as Redo while it is in front; the shortcut is listed in the Keyboard shortcuts card |
| S5 | speed and files | the soft-proof is made in memory: cctiff is asked only about the colours a chain (profile, route, intent) has not met yet, as a small image of those colours, and its answers are kept in a sparse colour table (about 6 MB for a 4000-patch chart, never more than 65 MB; two chains at most); a page is mapped through it with numpy at its full resolution, with pixels identical to cctiff over the whole page. Rendered pages are kept as pixmaps in ONE store for the whole app (in memory only, at most 144 MB: both views of the page on screen and of the one before it, least recently shown first out, never fewer than two), so a switch is a swap; the chart's other pages' colours are worked out in the background. Nothing is left on disk: each cctiff call's two small files live in a temporary folder named after the process, removed when the call returns, and one left by a ChromIQ that was killed mid-call is removed by the next ChromIQ (review C) |

Verified by `tests/test_beta12_c_preview_switch.py`.

#### ⏳ Awaiting confirmation: Simulate paper white inside the indicator (Basti, 2026-10-08, beta 14)

**Confirmed by:** *nobody yet.*

Basti asked for this on 2026-10-08: *"when the user hovers the label icon and it extends and the proof view is active could then there be also a button inside that activates and deactivates simulate paper white? ... the choice should also be remembered."* It is the absolute-colorimetric view the question to Knut above asks about, offered as the user's choice; the default (off) leaves 3.7 exactly as it was.

| # | What | How it behaves |
|---|---|---|
| W1 | where it is | while a page is shown as on paper (P2 to P5) and the indicator is open (hover or keyboard focus), a small button at the open indicator's left end: a tick box and "Paper white" (M-PREVIEW-PAPER-WHITE, §M-PROPOSED). It is not there over device values (S2, by choice) nor over a page with no view on paper (P1, P6, P7). When the room the indicator may open to (the image area) cannot hold the button and the whole short line beside it, the button is left out (the hint goes first, then the button, and only then is the line shortened): the indicator never opens past the image and never keeps the button beside a line cut to one letter |
| W2 | a click, or Space or Enter on it | switches Simulate paper white on or off and never the view: the indicator's own click is not triggered. One choice for the whole app, remembered (AppSettings `preview_simulate_paper_white`, not per target), default off; the three tabs follow it as they follow S2. No shortcut of its own (Photoshop has none either) |
| W3 | on | the last step only, print to screen: the run's profile read absolute colorimetric into `sRGB.icm` (read relative), so the paper keeps the tone of the profile's media white point, adapted from D50 to the screen's white as Photoshop's Simulate Paper Color shows it. A chart printed through the profile (P5) is still converted for the print with the print's own source profile and intent. The page's blank margin (device white) and the frame the preview draws round the page take the blank paper's colour: the printer's device white through the profile, absolute (`print_preview.paper_colour`), also for P5, whose margin is converted for the print first: measured on the ET8550 profile (paper Lab 93.2, -0.5, -3.1), the margin and the frame are both (232, 237, 243) through relative, perceptual and saturation; a P5 page printed **absolute** puts ink on its margin, and the preview shows that ink (217, 227, 241) inside a frame of the bare paper. The frame keeps the width it has without the simulation, so switching recolours the sheet and never moves the page |
| W4 | the words | the indicator's short line stays "As on paper"; its accessible name becomes "As on paper, paper white simulated", and its tooltip's explanation says "with the paper in its own tone (paper white simulated)" instead of "with the paper shown as white". The button's tooltip says whether it is on and what a click does; the Keyboard shortcuts card says how to reach it (Tab from the indicator, then Space) |
| W5 | the keyboard | Tab from the open indicator moves to the button and keeps the indicator open; Tab again leaves both and it closes; Shift+Tab goes back to the indicator. The button takes focus from Tab only, so a click on it does not keep the indicator open after the pointer has gone |
| W6 | speed and memory | its own colour table per chain (S5: two chains at most, so on and off of one chart are both held) and its own kept renderings, keyed by the flag in the same 144 MB store; nothing on disk. Only the chain on screen is worked out in the background, so turning it on costs one cctiff call for the page on screen, and after that switching back and forth is a swap |

Verified by `tests/test_beta14_simulate_paper_white.py`.

### 3.8 Printing a verification chart on the macOS dialog route (k81, 4.3.5)

#### ✅ Confirmed behaviour

**Confirmed by:** Knut, 2026-10-10, #182 [6102031563](https://github.com/itsab1989/ChromIQ/issues/182#issuecomment-6102031563), his answer to point 4 of [6099862394](https://github.com/itsab1989/ChromIQ/issues/182#issuecomment-6099862394).

| # | Chart | Rule | Knut's words |
|---|---|---|---|
| K81a | FROM PROFILE GAMUT | prints without colour management on the macOS dialog route as well as on the direct route, without the user having to find a "No colour management" setting (many laser drivers have none) | *"it is not possible for me to print a chart made with From Profile's Gamut using the macOS dialog, unless ChromIQ configures that the printer dialog is set to "No color management" or "Colour management forced off" … This should be fixed and made correct for a user"* |
| K81b | a regular verification chart (preset or Manual) | "through the profile" is available **and the default** | *"then the option to print through the profile should be available and selected as default"* |
| K81c | the same, macOS dialog route | the user is clearly told to install the run's profile and choose it under Color Matching when printing | *"for the macOS dialog, then it must be clearly described that the user must install the profile created in the profile run, and then select that profile under Color Matching when printing"* |
| K81d | the direct route | every case above works without hassle | *"For the direct route all the cases described above should be done correctly without hassle."* |

K81b replaces §11 Q3's history-aware default (a run whose history was printed raw, or carries no print record, defaulted to raw; confirmed on hardware by Sebastian, 2026-08-10). **Agreed by Sebastian, 2026-10-11** (Basti: regular, non-FROM PROFILE GAMUT verification charts default to "Through the profile" on the Print Chart tab, as Knut ruled), so K81b is confirmed by Knut (#182 6102031563) and Sebastian and supersedes §11 Q3's default rule. **The user's own choice is kept per target**: a click on the Colour row is stored in the target's print settings (`meta.print_settings["colour"]`, `tab_print.save_target_settings`) and loaded with the target (`load_target_settings`); the default applies only to a target with nothing stored, and a forced state (§3.1a, A4) never overwrites the stored choice. The print record beside each printed sheet still says how that sheet was printed.

**K81c superseded by Sebastian, 2026-10-11 (Knut to confirm):** Basti decided that the user need not install the run's profile or select it under Color Matching, because ChromIQ converts the sheet through the profile itself before the dialog opens and protects it on the way; the note says so (M-PRINT-VERIFY-DIALOG-THROUGH, approved by Basti 2026-10-11, in place of K81c's instruction). Reported here because it changes Knut's confirmed K81c; Knut owns this specification.

#### ⏳ Awaiting confirmation: how k81 is built (4.3.5)

**Confirmed by:** *nobody yet.*

Measured on capture queues (socket to a file, never a printer; report folder `2026-10-11_435_fpg_verify`, `runs/regress_summary.txt`), Knut's run 5 FROM PROFILE GAMUT chart and his profiling chart, v4.3.4 against 4.3.5:

| Queue | 4.3.4 dialog route | 4.3.5 dialog route |
|---|---|---|
| Generic PostScript, Knut's run 5 profile set in ColorSync Utility | CIEBasedABC (the printer's own colour rendering converts), values unchanged | **DeviceRGB**, 1,372,807 of 1,372,807 chart pixels unchanged, the dialog's options in the job |
| HP Color LaserJet 5550 PPD, the same profile | CIEBasedDEF (a colour table from the ColorSync profile, then the printer's rendering) | **DeviceRGB**, unchanged, every HP option of the dialog in the job (HPTextRGB/HPGraphicsRGB/HPPhotoRGB=Device, ColorModel, paper) |
| Canon PRO-300, Epson ET-8550 (vendor PPDs), Gutenprint RGB raster, Gutenprint CMYK raster | as measured in 4.3.4 | **byte-identical raster to 4.3.4**, both charts |

| # | Condition | Action | Where |
|---|---|---|---|
| D1 | macOS dialog route, the printer chosen in the dialog is a PostScript queue (`ppd_color.is_postscript_queue`), any RGB chart | after the dialog, ChromIQ's own PostScript (the direct route's `PostScriptGenerator`, DeviceRGB, `cups-disable-cmm`, one page per chart page, centred on the dialog's paper) is submitted with the dialog's print settings and page format (`PMPrinterPrintWithFile`, `application/postscript`); the print view and the re-tag are not used | `native_print_macos.print_frames`, `_print_device_rgb_postscript`, `_postscript_for_pages` |
| D2 | the same, candidates measured and NOT taken | an exact-size PDF with DeviceRGB through the dialog (`application/pdf`): still CIEBasedABC after macOS's PDF to PostScript filter; the bitmap left untagged: CIEBased and converted (17.9 levels mean, max 100) | none |
| D3 | every other queue | unchanged (the re-tag with the job's output profile, as 4.3.4) | `print_frames` |
| D4 | read-back of a D1 job | not reported as untagged (there is no tag), M-PRINT-JOB-TAGGED-INTENT not added; M-PRINT-JOB-DEVICE-RGB (§M-PROPOSED) added once approved | `native_print_macos.read_back`, `tab_print._report_job_ticket` |
| D5 | a regular verification chart with a profile, nothing stored for the target | Colour "Through this run's profile" (K81b) | `verification_print.default_colour_for_run` |
| D6 | through the profile, either route | ChromIQ converts the pages itself (cctiff, A7) before printing, as before; measured: the converted sheet reaches a PostScript queue as DeviceRGB unchanged on both routes, and the PRO-300 raster unchanged on both routes | `tab_print._apply_verification_colour` |
| D7 | the Print Chart tab's verification note | M-PRINT-VERIFY-ROUTE paragraph 1 only, because its paragraphs 2 and 3 became untrue for PostScript printers; then, on the dialog route, M-PRINT-VERIFY-DIALOG-AS-IS (sheet printed as it is) or M-PRINT-VERIFY-DIALOG-THROUGH (through the profile; nothing to install or select, Sebastian 2026-10-11), both approved by Basti 2026-10-11, except when the printer the dialog opens on takes CMYK raster (there macOS converts the chart into CMYK itself and the notice carries M-PRINT-CMYK-RASTER-ROUTE; combined review of 4.3.5); and M-PRINT-VERIFY-PS-EARLIER once its corrected wording is approved. **Changed 2026-10-13 (P10 to P12 below):** the dialog-route paragraphs are no longer shown, because the printer is chosen only in the dialog | `tab_print._update_verify_route_note` |

**A consequence to decide on (ours, not Knut's ruling):** D1 applies to every RGB chart on a PostScript printer, the profiling chart too, so that the profiling chart and its verification charts go the same way, which K81a needs: a FROM PROFILE GAMUT chart's values are only "without colour management" against a profile made without it. A profile made with 4.3.4 or earlier from a chart printed through the dialog to a PostScript printer describes the printer together with its own colour rendering; M-PRINT-VERIFY-PS-EARLIER (proposed) says to print that profiling chart again. Canon, Epson and other raster printers are not affected.

#### ⏳ Awaiting confirmation: the PostScript printer's form is a choice per project, which a run may override (4.3.5 beta 2)

**Confirmed by:** *nobody yet.*

Basti, 2026-10-12, on D1: *"personally i think giving the user the choice here is better because what if he then wants to make use of the profile he created just to notice the app he wants to print from does not support postscript and thus the profile does not match"*. Measured on capture queues (report folder `2026-10-12_b2_postscript`, `runs/app_table.md`): Photoshop writes its own PostScript and sends a photo DeviceRGB with the profile's values under "Photoshop Manages Colors" with the printer profile (D1's form); "Printer Manages Colors" sends CIEBasedABC (sRGB), or CIEBasedDEF from the document's own profile; Preview goes through macOS, CIEBasedABC (sRGB), or CIEBasedDEF with a ColorSync profile set (4.3.4's form).

| # | Condition | Action | Where |
|---|---|---|---|
| P1 | macOS dialog route, PostScript queue, the form that applies (P3) is `device`, or nothing is chosen and nobody can be asked | D1 (its own RGB), the default | `native_print_macos.print_frames(postscript_form=…)` |
| P2 | the same, `macos` | the print view as 4.3.4 (D3); measured byte-identical to 4.3.4 on generic PS, HP 5550 and HP 5550 with a ColorSync profile | `print_frames` |
| P3 | the choice | **belongs to the PROJECT** (Basti, 2026-10-13: the calibration is the first step and the profiling runs follow it): kept in `project.json` (`print_settings["postscript"]`, `Project.print_setting`). The form that applies to a target is: the run's own (`print_settings["postscript"]` of its `meta.json`, set by the row P4), else its parent run's (P13), else the project's. The calibration (and a new run) use the project's. The profiling chart and its verification charts read and write the run's own `meta.json` (not `verifications/meta.json`) | `tab_print._ps_form_stored`, `_ps_run_own_form`, `_ps_project_form`, `_store_ps_form`, `_store_ps_project_form` |
| P4 | the row M-PRINT-PS-FORM-CHOICE | shown on macOS, dialog route, chart loaded, a profiling or verification run (not the calibration, which follows the project, nor a new run), **only when a choice applies to it** (P3: its own, its parent's or the project's), with M-PRINT-PS-FORM-APPLIES under it (approved by Basti 2026-10-13); changing it gives the run its own choice, the project's stays; never decided from the printer the dialog opens on (2026-10-13; was: "the dialog's printer a PostScript queue"). Since 4.3.5 beta 4 its label and choices are M-PRINT-PS-FORM-CHOICE-EXPLAINED (“Colours to the printer”: “Send the colours unchanged (like Photoshop)”, “Let the printer adjust the colours (like Preview)”), its ⓘ M-PRINT-PS-FORM-HELP-PROJECT-EXPLAINED and the line under it M-PRINT-PS-FORM-APPLIES-PROJECT, all approved by Knut on 2026-10-13 (#182 6152691121); before that M-PRINT-PS-FORM-CHOICE, M-PRINT-PS-FORM-HELP-TITLE and M-PRINT-PS-FORM-APPLIES | `tab_print._update_ps_form_row` |
| P5 | a run on `macos`, or with no stored choice that can still be asked (P10) | M-PRINT-VERIFY-PS-EARLIER is left out (untrue there, or not known yet); M-PRINT-VERIFY-DIALOG-AS-IS / -THROUGH are not shown on the dialog route at all since 2026-10-13 (P12) | `tab_print._update_verify_route_note` |
| P6 | the dialog route's notice | the same for every printer since 2026-10-13: the approved notice without its paper-profile sentences and "This works with any printer…" (untrue on a PostScript or CMYK raster printer, combined review item a), as a CMYK raster printer got it since B2. M-PRINT-CMYK-RASTER-ROUTE is no longer put into it (P11 says it after the job); M-PRINT-PS-ROUTE-OWN-RGB / -AS-MACOS are RETIRED (2026-10-13): after the dialog their advice comes too late and the status line already says what they said (M-PRINT-JOB-DEVICE-RGB, M-PRINT-JOB-TAGGED-INTENT) | `tab_print._macos_dialog_notice` |
| P7 | the Through notice (S6) where the colours may be converted on the way (CMYK raster queue on the direct route; the dialog route always, since the printer is chosen only in the dialog) | its sentence "Nothing between here and the paper may change these colours." is left out (combined review, item b; the notice's words as the app has them since 4.3.132, awaiting confirmation) | `tab_print._colours_converted_on_the_way` |
| P8 | D1, the dialog's paper neither listed by the PPD nor within its custom size | M-PRINT-PS-PAPER-NOT-LISTED, nothing sent (combined review, item c: an A3 job whose ticket said Letter; approved by Basti 2026-10-13) | `native_print_macos.ppd_takes_paper`, `PaperNotOnPrinter` |
| P9 | D1's job | carries the chart's file name as its title and "ChromIQ" as its application (combined review, item d) | `native_print_macos._name_the_job` |
| P10 | the dialog closed with Print, the printer chosen IN the dialog a PostScript queue, no choice applies (P3: none of the run's own, its parent's or the project's), any chart: calibration, profiling or verification | before anything is sent, M-PRINT-PS-ASK-EXPLAINED (since 4.3.5 beta 4, approved by Knut 2026-10-13; M-PRINT-PS-ASK before): line 1 (default) and line 2 of M-PRINT-PS-FORM-CHOICE-EXPLAINED as its buttons, Cancel. The answer is stored **for the project** and that job goes in it; Cancel sends nothing, stores nothing, records no print. A choice that applies is used without asking, an inherited one included; any other printer is never asked (Basti, 2026-10-13, "go with 2", and the project rule the same day) | `native_print_macos.form_after_dialog`, `print_frames(ask_postscript_form=…)`, `tab_print._ask_ps_form` |
| P11 | a job sent through the dialog that macOS rasterises in CMYK (`Submission.cmyk_raster`) | after the job, M-PRINT-CMYK-RASTER-ROUTE in a window, once per run (`print_settings["cmyk_hint_shown"]`; once per printer and session where there is no run) | `tab_print._tell_cmyk_raster_once` |
| P12 | the verification note on the dialog route | paragraph 1, and M-PRINT-VERIFY-PS-EARLIER where the run's form is its own RGB for certain (stored, or the default with nobody to be asked). M-PRINT-VERIFY-DIALOG-AS-IS / -THROUGH are true only on printers that are neither CMYK raster nor PostScript as macOS sends it, which the tab cannot know before the dialog, so they are no longer shown; Basti, 2026-10-13: dropped, RETIRED in §M. **This touches the note that replaced K81c (Sebastian, 2026-10-11): to be confirmed by Sebastian** | `tab_print._update_verify_route_note` |
| P13 | a run with no choice of its own whose `meta.json` names a `parent_run` (made by "Use as Pre-conditioning") | its parent's choice (the parent's own, up the chain), before the project's, until it is given its own (combined review of beta 2: the second pass of a run printed P2 fell back to P1 unasked) | `tab_print._ps_form_stored` |
| P14 | the DIRECT route (lp) to a PostScript queue, the form that applies (P3) is `macos` ("Preview and most other apps") | the direct route can only send DeviceRGB (the "Photoshop" form), so before anything is sent, on every such print, M-PRINT-DIRECT-LIKE-PREVIEW: "Use the print dialog" (default: the same pages through the macOS dialog, the printer already chosen, in the run's form), "Print anyway", Cancel (nothing sent, no record). Basti's decision (e), 2026-10-13. Its words were approved by Basti 2026-10-13 and it is shown since the final review of beta 2, which drove all three answers on capture queues | `tab_print._ask_direct_like_preview`, `_print_pages` |
| P15 | “Use default macOS printer dialog” is switched in Preferences (on to off or off to on; Preferences writing the same value again does not count) | the project's choice (P3) no longer applies: at the next print to a PostScript printer through the macOS dialog the project is asked again (P10), and the answer is kept with the new state. The old choice stays in `project.json` until then; a run's own choice (P4) and its parent's (P13) are kept. Knut, #182, 2026-10-13. The setting is global, so it counts its switches (`print_dialog_setting_changes`) and the project keeps the count it was asked at (`print_settings["postscript_dialog_changes"]`); a project stored before 4.3.5 beta 4 has no count and keeps its choice until the setting is next switched. While the setting is OFF the choice still answers (combined review of beta 4): the direct route never asks P10, and P14 reads the choice, so a project that chose “Let the printer adjust the colours” and then switched to ChromIQ's own route is still asked P14 before its chart goes as unchanged colours; switched on again, P10 asks. **Awaiting confirmation**, except that a run's own choice is kept: answered by Knut, 2026-10-15, "keep as is" (see the confirmed block below the table). | `core.settings.AppSettings.set`, `tab_print._ps_project_form`, `_store_ps_project_form` |

**For Knut (K81a):** on `macos` a FROM PROFILE GAMUT chart also goes as macOS sends it, CIEBased, which the printer converts with its own colour rendering. That keeps it consistent with the profiling chart of the same run (the reason the choice is per run), but it is not "without colour management" in K81a's words. The default (P1) keeps K81a. To be decided by Knut and Sebastian.

#### ✅ Confirmed behaviour: a switch of the setting leaves a run's own choice alone (P15, Question A)

**Confirmed by:** Knut, 2026-10-15 ([#182 6181524471](https://github.com/itsab1989/ChromIQ/issues/182#issuecomment-6181524471)), to Question A of [6176326618](https://github.com/itsab1989/ChromIQ/issues/182#issuecomment-6176326618) (*"Should a switch of the setting also clear such a run's own choice, so the new answer applies to it too? Today the run keeps its own choice."*): *"keep as is."*

When "Use default macOS printer dialog" is switched in Preferences, only the project's choice is asked again (P15). A run's own choice made on the Print Chart tab's "Colours to the printer" row (P4), and the choice a refined run takes from its parent (P13), stay and keep winning over the project's answer for that run and its verification charts.

#### ✅ Confirmed behaviour: a verification chart follows the way its profiling chart actually went (4.3.8, Knut's run 6)

**Confirmed by:** Basti, 2026-10-20 (P16 to P18 as below, including the P18 window and the R3-1 rule; Knut has stepped back). **This changes P3 and adds to P14.**

Found from Knut's run 6 (report folder `2026-10-19_knut_highverif`, FINDINGS.md): a FROM PROFILE GAMUT chart printed raw on 2026-10-14 with 4.3.5 beta 5 by the direct route (lp, ChromIQ's PostScript, DeviceRGB) to his HP Color LaserJet 5550 measured mean ΔE00 8.7 against its profile (pure green ΔE76 39 from the same RGB on the profiling sheet). The profile came from a chart printed on 2026-10-01 through the 4.3.2 macOS dialog, where macOS sent it CIEBased and the printer converted it (D1's "consequence" above). Against a profile his printer made from a direct-route sheet on 2026-10-10 the same sheet measures mean ΔE00 2.0, as good as any of his verifications. The rule "the verification chart goes as its profiling chart went" (P3's purpose, and the industry rule above) was broken, and nothing could notice: P3 reads only a stored *choice*, P14 fires only when that choice is `macos`, the project had none (its charts predate the choice), and the print record said `route: chromiq` for both ways.

| # | Condition | Action | Where |
|---|---|---|---|
| P16 | every print ChromIQ makes | the print record also says `path` (`dialog` / `direct`), `printer` (the queue) and, on a PostScript printer, `postscript` (the form the colours reached it in: `device` on the direct route, the submitted form on the dialog route), and `app_version` | `verification_print.write_print_record`, `tab_print._note_print_path` |
| P17 | a verification chart, the run's profiling chart has a record with `postscript` | that form applies after the run's own row choice (P4) and before its parent's (P13) and the project's (P3): the dialog sends it without asking; the direct route asks P14 when it is `macos` | `tab_print._ps_form_stored`, `_profiling_chart_form` |
| P18 | a verification chart by the DIRECT route to a PostScript printer, the run's profiling chart's record has no `path` and is older than 4.3.5 beta 1 (2026-10-11 04:42), or there is no record and the run's profile is dated before it (ICC header, UTC; Knut's run 6 is a duplicated run whose profiling record did not come along, profile 2026-10-02 22:39 UTC) | before anything is sent, a window with its own wording, M-PRINT-VERIFY-PS-EARLIER-ASK (approved by Basti, 2026-10-20; the tab's note keeps M-PRINT-VERIFY-PS-EARLIER): it says why it appears and covers both ways the profiling chart may have gone. Buttons: "Use the print dialog" (this chart goes through the macOS print dialog in the "like Preview" form, for this print only, nothing stored), "Print anyway", Cancel (default; nothing sent, no record). Not asked when P14 was. **R3-1 (Basti, 2026-10-20):** after "Use the print dialog", M-PRINT-JOB-UNTAGGED is not shown for that print (the user chose to let the printer adjust the colours); the status line says the job was sent. Everywhere else M-PRINT-JOB-UNTAGGED is unchanged | `tab_print._ask_verify_after_an_old_dialog_profile`, `_ps_form_for_dialog` (`_ps_form_this_print`), `_report_job_ticket` (`printer_adjusts_by_choice`) |

Open for Sebastian: a profiling chart printed by 4.3.5 to 4.3.7 has no `postscript` in its record either; for it the stored choice (P3) still applies, which is what those versions printed with on the dialog route.

#### ⏳ Awaiting confirmation: what the industry prints a verification chart through (4.3.5 beta 3)

**Confirmed by:** *nobody yet.*

Knut, #182 6143186611, on the question above: *"verify what the industry does for this situation and do that."* What the sources say:

| Source | What it says |
|---|---|
| A. Sharma, *Methodology for Evaluating the Quality of ICC Profiles: Scanner, Monitor, and Printer*, J. Imaging Sci. Technol. 50(5), 2006 | The output profile's B2A is tested by converting known L\*a\*b\* values to device values with the profile, printing those values and measuring them; the profile is *"a profile between the CMYK values sent to the printer and the Lab values that result from measurement"*, and the RIP *"is used merely to print to the device"*. |
| ArgyllCMS, *Scenarios*, printing a profile test chart | *"any sort of color conversion or color correction [must] be turned off so that the device values in the PostScript or TIFF file are sent directly to the device"*. |
| X-Rite, i1Profiler RGB printer profiling, and *ColorSync pre-selected when printing chart from i1Profiler* | colour management is turned off for the chart, *"the same quality as you will use to print your final images"*; on macOS ColorSync is shown pre-selected but *"disabled and will be bypassed"*. |
| M. Segal, *Stress Testing the Printer Workflow*, Luminous Landscape | profiling targets printed with colour management *"neutered"*; evaluation targets printed from Photoshop through the custom profile, absolute colorimetric, in the application-managed workflow. |
| ISO 12647-7 practice (Fogra Media Wedge; EFI Fiery XF documentation) | the control strip goes through the RIP with the same colour management settings as the job it checks. |

So the practice is: the verification colours are converted to device values by the profile (by the application or RIP), and those values reach the printer by exactly the path the profiling chart's values took, with nothing converting them again. That is what ChromIQ does: a FROM PROFILE GAMUT chart holds device values made by the profile and prints raw; a regular verification chart is converted by ChromIQ through the profile (cctiff) and then printed raw; both follow the run's own form (P3), so on a PostScript printer the verification chart goes as its profiling chart went. On `macos` the printer's own rendering applies to both, so it is part of the "device" the profile describes, and the verification is consistent with it, which is the industry's condition; on `device` (the default, and the usual way to make a profile, as ArgyllCMS and X-Rite describe) nothing converts on the way. No behaviour change. Measured again on capture queues in this round (report folder `2026-10-13_b3_knut/item3`): the From Profile Gamut chart on the HP 5550 PPD went DeviceRGB unchanged on `device` and CIEBasedDEF on `macos`, exactly as the profiling chart did, whatever the dialog's Colour Matching showed.

## 4. The Print Chart tab, reconciled

#133 §8 proposed two rows on this tab (**Route**, and **Recorded on the
report**). Feature A proposes two more (**Colour**, **Rendering intent**). Four
rows from two documents would be incoherent, so they are reconciled here into
**one section with three rows**, and the fourth becomes a consequence rather
than a control.

| Row | Shown when | Choices | Applies to |
|---|---|---|---|
| **Colour** | Run type = Verification | through this run's profile · raw | verification only — a profiling chart is always raw, and offering the choice would invite the one mistake that ruins a profile |
| **Rendering intent** | Colour = through the profile | relative · absolute · perceptual · saturation | verification only |
| **Route** | always | print here · print in another application | every chart — a profiling chart printed through a foreign conversion is wrong in exactly the same undetectable way |
| ~~Recorded on the report~~ | — | — | **not a control.** ChromIQ knows both answers from the two rows above; it records them rather than asking a third time |

**Why "Route" survives and stays global**: ChromIQ can see whether it printed a
chart itself; it cannot see whether an application it never spoke to had colour
management switched on, and those two failures look identical on the report.

**How the two interact**, which is the question that needed thinking through:

| Colour | Route | What ChromIQ hands over | What the other application must do |
|---|---|---|---|
| through the profile | here | converted sheets, printed raw | — |
| through the profile | elsewhere | **converted** sheets in `cache/` | nothing but print them untouched — the colour work is already done |
| raw | here | the chart sheets, printed raw | — |
| raw | elsewhere | the chart sheets | print untouched |

**The reassuring outcome: the instruction to the outside world is the same in
every row — "do not convert these colours."** Feature A does not complicate the
external route; it removes the only reason someone would have wanted their
external application to colour-manage.

### ⏳ Awaiting confirmation: Route is held for a chart of the black and white mode (Beta, 4.3.138)

**Confirmed by:** *nobody yet.*

While a chart for the printer's own black and white mode is shown (its stored
layout carries the mark `bw_mode`, it holds greys only, and that Beta is on),
**Route** stands on "In another application" and "Print here" is greyed. An (i)
beside it says why: the chart has to go through the printer's own mode, as the
pictures will. The person's own choice is not changed: nothing is saved, and
with any other chart the row is back as it was left. This is the one exception
to "Route survives and stays global" above. The instruction to the outside
world is also different for these charts, "let the printer manage the
colours" instead of "do not convert these colours", so M-BW-PRINT stands in
place of the usual notice. The files handed over carry sRGB inside. Nothing in
the print code itself was changed. The whole mode: `black_and_white_mode.md`.

### 3.9 Printing on Windows: the two routes (#205, 4.3.8)

#### ⏳ Awaiting confirmation: what was built and measured

**Confirmed by:** *nobody yet.*

Basti, #205 (2026-10-10): Windows gets the macOS switch. Preferences ▸ "Use
default Windows printer dialog", **on by default** (Basti, 2026-10-20: "like
macos the os default path should be default"). Measured and driven on
Windows 11 25H2 ARM64; evidence in
`~/Desktop/ChromIQ-work/2026-10-20_205_windows_direct_print`.

| Condition | Action | Code |
|---|---|---|
| Switch on (the default) | The Windows print dialog (Qt, GDI). The chart is placed at exactly 100 %, centred on the paper chosen there, turned a quarter when only that fits. Until 4.3.8 it was scaled into the printable area (measured: A4 on A4 93.2 %, an A5-size chart 135.7 %, A3 on A4 64.8 %) | `TabPrint._print_native_qt` |
| Switch on, chart larger than the paper in either orientation (2 % slack) | Nothing printed, no print record: M-PRINT-WIN-DIALOG-TOO-BIG | same |
| Switch on, chart not RGB (from its ink list) | Refused before the dialog, no record: M-PRINT-WIN-DIALOG-NOT-RGB. Until 4.3.8 a CMYK chart was converted to RGB without a word, a 5 to 7 ink chart failed in PIL | `TabPrint._non_rgb_inks` |
| Switch off, a PostScript printer (its driver's data file is a PPD, or the driver is PSCRIPT5) | ChromIQ's own PostScript (the macOS direct route's: DeviceRGB, DeviceCMYK or DeviceN, the chart's own values, 1:1) with the PPD code of the chosen options, raw through the spooler: RAW for a v3 driver, XPS_PASS for a v4 (XPS) driver. Measured byte-identical at the port on 33 PostScript drivers, and rendered pixel-exact with Ghostscript | `win_spooler`, `win_raw_printer` |
| Switch off, a printer that is not PostScript, RGB chart | The Windows print dialog, opened on that printer | `TabPrint._print_windows_not_postscript` |
| Switch off, a printer that is not PostScript, any other chart | Refused, no record: M-PRINT-WIN-INKS-NOT-POSTSCRIPT | same |
| Switch off, the spooler refuses the job | M-PRINT-WIN-SPOOLER-FAILED, no record | `TabPrint._on_print_done` |

Found on the way, and true of the macOS direct route as well: a DeviceN chart
(CMY + one ink, or 5 to 7 inks) was drawn with `colorimage`, which ignores the
DeviceN colour space, so the extra ink printed as black (4 inks) or the job
ended in `/rangecheck` (5 to 7 inks). Since 4.3.8 such a chart is drawn with
the dictionary form of `image` (`postscript_generator._build_ps`), measured
ink by ink with Ghostscript's `tiffsep`.

### 3.10 A chart a little larger than its paper (jctay 149803, 4.3.10)

#### ⏳ Awaiting confirmation: printed at 100 % when only empty margin is lost

**Confirmed by:** *nobody yet.*

jctay (forum 149803): a 4 x 6 in chart (101.6 x 152.4 mm) was refused by
Print Direct on a photo printer whose card is about 100 x 148 mm. Basti,
2026-10-23: *"ideally i don't want an additional dialog for this but a way
that this gets printed without a warning on a printer like jctay has"*.
Built in `workflow/overhang.py`; every route asks it the same question.

**The rule.** A chart larger than the paper by at most 5 mm and at most 3 %
on each axis is printed at exactly 100 %, never scaled, when everything that
would fall off the paper is empty: no ink at all (patches, strip letters,
numbers, notes, ChromIQ's settings stamp and the ruler marks count as ink;
printtarg's caption line is the one exception, below), and the white the
instrument needs beyond the PATCHES kept, with 1 mm to spare for the paper
feed. The white is ArgyllCMS 3.5.0 printtarg's own (`target/printtarg.c`,
checked against the source by agent 22, 2026-10-23): along the strips, at
both ends because a strip can be read either way, the larger of `lcar`
(the clear area before the first patch) and `tspa` (the run-off after the
last): i1Pro family 10 mm (lines 2158, 2164), i1Pro 3 Plus 20 mm (2171,
2177), ColorMunki 25 mm (2217, 2223: 20 before, 25 after), DTP41 25 mm
(2034-2040: 12.7 before, two patch steps after, 18.8 mm at the default
patch size), DTP51 6.35 mm (2073); across the strips printtarg asks for
none, except the i1Pro holder's clip border on the left (2138-2139: 26 mm
from the paper's edge), kept whenever the layout has one. The SpectroScan
and the CR30 need none from printtarg; ChromIQ keeps 5 mm. A chart whose
instrument is not known keeps 25 mm on every side. A printtarg chart that
names only "GretagMacbeth i1 Pro" (printtarg writes that for the i1Pro and
the i1Pro 3 Plus alike) is taken as the i1Pro 3 Plus.

**printtarg's caption line may be cut (Basti, 2026-10-23, approved).** The
line printtarg writes in a 5 mm column after the last strip ("ArgyllCMS -
Chart "<name>" (Chart ID n) <date>", printtarg.c:2805, 3735) runs from
edge to edge on a 4 x 6 in card, and no instrument reads it. On a chart
printtarg laid out (its .ti2 says `ORIGINATOR "Argyll printtarg"`), a
column of ink that starts within 1.5 mm of the patches' right edge and
ends within 6.5 mm of it is that line, and may be cut; everything else,
anything further right included, is content. The log line then says so
(M-PRINT-CHART-CUT-PARTS `_OVER_PAPER_LOG_CAPTION`) and the print record
keeps `caption_outside_paper_mm`. The DTP51 has no caption
(`dopglabel = 0`).

**The layout engine's ruler helper markers may be cut too (Basti,
2026-10-23, through the orchestrator).** The short dashes along the page
edges (#152, `geometry.helper_marker_lines_mm`, `helper_marker_edge` mm
from the edge, `helper_marker_len` mm long) only help a person line up a
ruler; no instrument or tool reads them. Everything else the engine draws
is content: the patches and spacers (the instrument reads them), the strip
letters, their underline and the row numbers (a person needs them to find
the strip), the sheet text, the settings stamp, the clip-border notes and
the wordmark (the chart's record). The engine prints no scanner fiducials,
and nothing here touches an i1iSis chart (laid out by i1Profiler). A dash is
recognised only on a chart whose recipe has the markers on, and only as
the engine draws it (one straight run of the marker length, at most 0.6 mm
thick, starting the marker distance from its edge, nothing beside it in
its band); a dash that crosses other ink stays content. When some are off
the paper, the log line names how many on which edge
(M-PRINT-CHART-CUT-PARTS `_OVER_PAPER_LOG_MARKERS`) and the print record
keeps `ruler_marks_outside_paper`. Every route asks the same plan, so the
Windows and macOS dialogs print such a chart too, and still refuse when
anything else would be cut. The chart is centred when that keeps all of it; otherwise it is moved
just far enough that the cut falls in the side that has the room. More than
that, or a chart that cannot be read as RGB or grey: the old answers stand.

| Condition | Action | Code |
|---|---|---|
| Direct route (macOS, Linux; Windows with the switch off and a PostScript printer), safe | Printed at 100 %, placed as above, no extra window; the usual confirmation shows no size warning. A line in the log and the status bar, M-PRINT-CHART-CUT-PARTS `_OVER_PAPER_LOG`, and the print record keeps `outside_paper_mm` | `TabPrint._print_pages`, `_overhang_plan`, `_note_overhang`; `overhang.placed` read by `postscript_generator` (PS and the exact-size PDF) |
| Direct route, not safe (overhang within the limits) | The confirmation window shows M-PRINT-CHART-CUT with "If you print anyway ..." even when the confirmation is switched off; Print prints at 100 %, centred, cut | `TabPrint._print_pages`, `_overhang_text` |
| Windows dialog route, safe | Printed at 100 %, placed as above (replaces the 2 % slack, which printed any chart up to 2 % larger centred, whatever was cut) | `TabPrint._print_native_qt` |
| Windows dialog route, not safe | Refused, no record: M-PRINT-CHART-CUT with "Nothing was printed." | same |
| macOS dialog route, safe | Printed at 100 %, placed as above | `native_print_macos._ChartPrintView`, `last_overhang` |
| macOS dialog route, not safe | Refused after the dialog (`ChartOverPaper`), M-PRINT-CHART-CUT | `native_print_macos`, `TabPrint` |
| More than 5 mm or 3 % over | Unchanged: the mismatch warning (direct) or M-PRINT-WIN-DIALOG-TOO-BIG (Windows dialog) | as before |

Measured on screen, 2026-10-23, with a capture queue (no printer; agent20
`part2/`): ChromIQ's default printtarg 4 x 6 in i1Pro chart is NOT safe on
100 x 148 or 100 x 150 mm, because printtarg's caption line ("ArgyllCMS -
Chart ...") runs from edge to edge on a card that small; the same chart
with the caption whitened printed at 100 %, the job's patches 1.0 mm right
and 2.2 mm up (100 x 148) or 1.2 mm up (100 x 150), exactly as planned
(rendered with Ghostscript); Knut's 600-patch 10 x 15 cm card (ruler marks
2 mm from the edge) is not safe on 100 x 148 mm (answered 2026-10-23: those
marks may be cut, rule above). The named papers
"10 x 15 cm (100 x 150 mm)" and "Postcard (100 x 148 mm)" in Create Chart
are what makes a chart for such a printer fit. Whether printtarg's caption
line may be cut was a question for Basti; his answer (2026-10-23, yes, and
only the caption) is the rule above, measured on screen by agent 22.

---

## 5. Implementation plan, ordered to be de-risked

Each step ends somewhere shippable. Nothing later is required for anything
earlier to be useful.

### Phase A0 — correct the record (no user-visible change)

| # | Work | Risk |
|---|---|---|
| A0.1 | Correct the §M text so it stops instructing something the app prevents. **Goes to §M-PROPOSED for approval; it is approved text and cannot be quietly rewritten** | none |
| A0.2 | Generalise `cctiff_apply.convert_args()` to take an intent | none — one parameter |
| A0.3 | Lift `_default_gamut_src` out of `tab_profile` into a shared helper; both callers use it | none, removes a duplication |

### Phase A1 — the conversion, with no UI at all

| # | Work | Risk | Mitigation |
|---|---|---|---|
| A1.1 | `convert_pages_through_profile(pages, profile, intent, out_dir)` in `workflow/` | low | pure function over paths; testable with a stub runner exactly as `xicclu_runner` is |
| A1.2 | Unit tests including A10–A12 failures | — | — |

**Shippable checkpoint:** nothing changes for users; the machinery is proven.

### Phase A2 — the UI and the record

| # | Work | Risk | Mitigation |
|---|---|---|---|
| A2.1 | The three-row section of §4, visibility per table 3.1 | low | the tab already switches on run type |
| A2.2 | Wire the conversion into the **one** place both print buttons funnel through (`_on_print_current` `:867` and `_on_print_all` `:879`) | **medium** — two entry points, and missing one means the option silently does nothing | insert below both, at `_print_pages`/`_print_native`; test T4 drives **both buttons** |
| A2.3 | Record A15–A18; show them in the report block | low | — |
| A2.4 | Help texts §6, and the two new §M messages | low | approval needed before they reach a tab |

**Shippable checkpoint:** feature A complete.

### Phase A3 — the honest migration

| # | Work | Risk | Mitigation |
|---|---|---|---|
| A3.1 | Decide and implement the default for projects that already have verification history (§11 Q3) | **highest risk in A**, and it is a *design* risk, not a coding one | a trend that silently changes meaning is worse than no trend; the report must mark the point where the method changed |

### Phase B — #133, only after A

Not planned in detail here, because **B's own open questions are unanswered**
(#133 §16: set size, whether colours are redrawn, the margin default, and nine
more). Planning it in detail now would be inventing those answers. What B
inherits from A: the vocabulary, the report block, the intent record, and the
`reference_source` enumeration extended with `colorimetric` (B4).

**One scoping note that is now known**, and it makes B smaller: B was assumed to
need a new Check & Refine module. §2b shows the existing `profcheck` modules are
a valid check for B's chart, so what is missing there may be framing rather than
a panel. Settle that before designing B's UI — it is the difference between a
new module and a paragraph.

---

## 6. Help texts — drafted, with stable IDs

IDs are used so translations attach to the **ID**, not to the English sentence.
That matters: the catalogue key is the exact English string
(`scripts/i18n_extract.py`), so a reworded sentence discards every translation
of it. With IDs, re-approval is a mapping exercise instead.

| ID | Where | Kind |
|---|---|---|
| S1 | Print tab, "Colour" row label | label |
| S2 | S1's two options | labels |
| S3 | Print tab, "Rendering intent" label | label |
| S4 | ⓘ behind S1 | long help |
| S5 | ⓘ behind S3 | long help |
| S6 | on-panel notice, profile present | state |
| S7 | on-panel notice, no profile | state |
| S8 | report block headings | labels |
| S9 | M-CM-NO-CCTIFF | §M message |
| S10 | M-CM-CONVERT-FAILED | §M message |
| S11 | Dictionary: rendering intent | glossary |
| S12 | Dictionary: verification | glossary |

The full English text of S4–S7 is what the mockups in §8 render, and is drawn
from `scripts/mockup_cm_verification_print.py` so the document and the picture
cannot drift. S9–S12 are drafted below.

**S9 — M-CM-NO-CCTIFF**

> **ChromIQ cannot find the tool that applies your profile**
>
> To print this chart through your profile, ChromIQ uses a program called
> `cctiff`, which comes with ArgyllCMS. It is not in the ArgyllCMS folder
> ChromIQ is set to use.
>
> You can still print this sheet raw — choose "Raw" above — but measuring it
> will tell you about your printer rather than about your profile.
>
> To fix it: open Preferences and check that the ArgyllCMS folder is the one
> you installed, then reopen this tab.

**S10 — M-CM-CONVERT-FAILED**

> **This sheet could not be prepared**
>
> ChromIQ was working out the colour values your profile predicts for page {n} of
> {total}, and that did not finish. Nothing has been printed and nothing has
> been changed.
>
> The most common reason is that the profile file is damaged or is not a
> printer profile. Rebuilding the profile on the Build Profile tab usually
> fixes it.
>
> Details: {reason}

**S11 — Dictionary: rendering intent**

> Your printer cannot make every colour that exists. The rendering intent is the
> rule for what happens to the colours it cannot reach — whether they are moved
> to the nearest colour it can print, and whether the shade of your paper counts
> as an error. For checking a profile, relative colorimetric is the usual
> choice.

**S12 — Dictionary: verification**

> A verification is a check on a profile you have already built. You print a
> chart through that profile, measure it, and see how close the colours came to
> what the profile promised. It answers "is my profile still good?" — unlike a
> profiling chart, which is what you print to *create* a profile in the first
> place.

---

## 7. Translations

**The recommendation is not to translate yet, and the reason is a lesson this
project already paid for.** The catalogue key is the exact English source string
(`scripts/i18n_extract.py`), so every word changed during review discards that
string's translation in all twelve languages. §6's English is a draft awaiting
approval; translating it now would mean translating it twice.

**What is prepared instead, so nothing is slow later:**

- Every string has a stable ID (§6), so translations can be produced against
  IDs and mapped when the English is signed off.
- Twelve languages are live and complete today — `data/i18n/*.json`: de, es,
  fr, it, ja, nl, no, pl, pt, ru, sv, zh_CN.
- The pipeline exists and is enforced: `scripts/i18n_extract.py --missing <lang>`
  lists what a language lacks, `--stats` reports coverage, and
  `tests/test_i18n.py` fails on missing keys, stale keys, placeholder mismatches
  and over-long short labels.
- `scripts/i18n_check_name_widths.py` guards the short labels (S1–S3, S8), which
  are the ones that can break a layout — German is typically the longest.

**So the sequence is: approve the English → run the extractor → translate → the
tests prove completeness.** Doing it in that order costs one pass instead of two.

---

## 8. Mockups

Drawn with the real ChromIQ widgets and the real stylesheet, so they show what
the app would render. Generator: `scripts/mockup_cm_verification_print.py` —
committed, so a wrong detail is a re-run rather than a redraw.

| Screen | File |
|---|---|
| Print Chart, the new section | `docs/mockups/cm130/cm_1_print.png` |
| The ⓘ window behind it (the real `_InfoDialog`) | `docs/mockups/cm130/cm_2_info.png` |
| The report block | `docs/mockups/cm130/cm_3_report.png` |
| The no-profile state | `docs/mockups/cm130/cm_4_no_profile.png` |
| **The reconciled section of §4** — Colour + Intent + Route together | `docs/mockups/cm130/cm_5_reconciled.png` |
| **§3.1a — a chart that already has the profile applied**, with the option disabled | `docs/mockups/cm130/cm_6_already.png` |
| **§3.1b — the mirror case**: a regular verification chart printed raw, with **nothing** disabled | `docs/mockups/cm130/cm_7_raw_chosen.png` |

The last one supersedes `acc133/acc_3_print.png`, which shows #133 §8's earlier
two-row proposal. That mockup stays where it is as the record of what was
proposed there; §4 and `cm_5_reconciled.png` are what would actually be built.

---

## 9. Tests

| # | Proves | Kind |
|---|---|---|
| T1 | The row appears for exactly the rows of table 3.1 and no others | unit, all three run types |
| T2 | Converted sheets land in `Verification.cache_dir`, never in the run root | unit |
| T3 | The `cctiff` arguments carry the chosen intent — not the hardcoded `-i r` | unit |
| T4 | **Both** print buttons convert — `_on_print_current` and `_on_print_all` | unit; the A2.2 risk |
| T5 | A missing `cctiff` shows S9 and prints nothing | unit |
| T6 | A failed page shows S10, prints nothing, changes nothing | unit |
| T7 | The colour-management locks are still asserted on both print paths | **regression**; pins A14 |
| T8 | The report block shows intent, route and reference; absent when not applicable | unit |
| T9 | An existing verification project opens unchanged (migration) | unit |
| T10 | On-screen: the real app, verification selected, both buttons, files checked on disk | driver script, per the project's practice |
| T11 | A chart with stored colorimetric targets **forces Raw and disables "through the profile"**, and cannot be re-enabled by toggling the run type | unit; pins §3.1a |
| T12 | A **regular** verification chart offers **both** options, neither disabled, and the notice follows the selection | unit; pins §3.1b — the asymmetry is deliberate |
| T13 | Check & Refine **refuses, or clearly warns**, when asked to `profcheck` a measurement whose chart was converted at **print** time | unit; pins the §2b trap — the `.ti2` holds unconverted values, so the numbers would be confident and meaningless |

---

## 10. Edge cases

- **A profile rebuilt after the sheet was printed** — the comparison is against
  a profile that no longer exists. A17 records the file and its modification
  time so the report can say so.
  Since #182 5964384250 a rebuild moves the profile only; choosing
  Verification afterwards offers to archive the measurements and reports of
  the earlier profile, and to make a new FROM PROFILE GAMUT chart from the
  current one (UMM §6f).
- **An existing project with verification history** — see A3.1 and Q3. The
  trend's meaning changes; the report must mark where.
- **A chart with no pages generated** — row hidden, handled by the tab's
  existing empty state.
- **Calibration selected** — never offered (A2). A calibration has no profile
  to print through.
- **"New run" selected** — no run, no profile, nothing to print.
- **Verification chart printed raw on purpose** — legitimate and kept (A5); it
  measures the printer, and the report says so.
- **16-bit sheets** — already the default (`tiff_16bit=True`), so the
  conversion does not visibly quantise.
- **Old projects** — nothing in the folder model changes; `cache/` is created
  on demand and is documented as safe to delete.

---

## 10a. The external audit of 2026-08-13, and what it changed

An independent review (PDF, delivered by Sebastian 2026-08-13) checked the
four methodological concerns about #133's module against issue #133 and this
document. Its verdicts held up against the shipped code, with these outcomes:

**Adopted — wording approved by Sebastian, 2026-08-13** (approval covers the
wording; the rendered windows are ⏳ until he sees them live):

1. *"How to read this report"* gains a paragraph naming what the one ΔE
   figure bundles (profile conversion, the printer on the day, instrument
   uncertainty) and pointing to Check & Refine ▸ "Analyse Profile Quality"
   as the check that isolates the profile. Closes the audit's concern 3.
2. *"How to read this report"* gains a comparability paragraph: compare a
   profile with itself over time; filtered averages are not a fair ranking
   across papers or printers (glossy keeps harder colours than matte, so a
   better paper can score worse). Closes the audit's concern 1, first half.
3. The chart tab's coverage line and the report's gamut-split note carry the
   percentage besides the absolute counts. Closes concern 1, second half.

**Rejected — profcheck's A2B figure inside the verification report.** The
audit suggested showing it beside the B2A figures. Decided against
(recommendation mine, Sebastian delegated): it would put the two measurands
the audit's concern 3 wants separated into one window; the profiling `.ti3`
it needs is often gone (imports, deleted runs), so the slot would frequently
be an apology; and the pointer text in item 1 reaches the same diagnostic
without a second number to misread.

**Recorded as an open question (§11, question 9): device-space sampling.**

## 11. Open questions

1. **Build feature A?** Recommendation: yes. Today's verification does not
   measure what its own messages claim.
2. **Build A and B together?** Recommendation: **no** — A first. They share the
   idea and almost no code (§2), and B is blocked on its own unanswered
   questions.
3. **Default for projects that already have verification history?** Options:
   on everywhere (the trend changes meaning); off for existing projects, on for
   new ones (**recommended**); always ask once. This is the highest-risk
   decision in A, and it is a judgement about users, not code.
4. **Default rendering intent** — and it is **two questions, not one.**
   I had been treating it as a single decision, and describing my own answer as
   "weak" because it seemed to contradict the original #133 request. Sebastian
   pointed out that it need not: the two features choose their intent at
   **different moments, in different tabs**, so they can hold different defaults
   without disagreeing. He is right, and #133 §7.C already said so — *"one
   choice, made when the chart is generated"* — for its own feature.

   | | Chosen where | At what moment | Recommended default |
   |---|---|---|---|
   | **Feature A** (regular chart) | **Print Chart** tab | print time, when `cctiff` runs | **relative colorimetric** — the usual choice for judging a profile on its own paper |
   | **#133's module** | **Create Chart**, in *From profile gamut* | chart-build time, when `xicclu` runs, and written into the reference file | **absolute colorimetric** — matches the practice #133 sets out to replace, and keeps the figures comparable with it |

   This also matches what the mockups already show: `cm_6_already.png` has the
   Print tab's intent control **disabled** for a #133 chart, with the note *"the
   rendering intent was chosen when this chart was created, and is stored with
   it."* The design was already consistent; only this question was written up as
   though it were one decision.

   **What still needs answering** is therefore much smaller: confirm the two
   defaults above. Neither is a constraint — both intents are offered in full,
   and whichever is used is recorded on the report.

5. **Where would the Print tab's intent be *stored*?** Raised by Sebastian, and
   it has no answer today: **`tab_print` is not one of the storing tabs.** Only
   Create Chart, Measure and Build Profile implement
   `load_target_settings` / `save_target_settings`
   (`ui/tabs/tab_chart.py`, `tab_measure.py`, `tab_profile.py`) — the Print tab
   stores nothing per target.

   So Feature A's intent needs a decision the #133 one does not: make the Print
   tab a fourth storing tab, keep the setting app-wide, or record it only onto
   the verification it produced. **#133's intent needs none of this** — Create
   Chart's store is generated from `per_target_widgets()`, so a new row there is
   carried automatically.

   That is a point in favour of putting as much as possible in Create Chart, and
   worth weighing before Phase A2.

   **And it lowers the stakes of question 4 considerably.** Once a setting is
   stored per target, a default is only ever the *first* answer a target gets;
   the user's own choice is written to that target's `meta.json` and comes back
   next time. A default here is a starting point, not a policy.

6. **Does the Route row of §4 ship with A**, or stay with #133? Recommendation:
   with A, because §4 only becomes coherent once both exist.

---

7. **How big is the master set?** ⚠️ **I have now been wrong twice here, and
   the second time is instructive.**

   First I invented 1 500. Then I "corrected" it to **1 617** by counting the
   professional reference sets shipped with i1Profiler — but every one of those
   lives under `ColorSpaceCMYK/`. **1 617 is IT8.7/4, a CMYK printing-press
   number.** ChromIQ profiles **RGB** printers, so I took a figure from the
   wrong colour space, which is the same mistake as the §5.3 capacity table:
   a real number read against the wrong key.

   **What RGB practice actually looks like**, from `ColorSpaceRGB/` in the same
   installation and from ChromIQ's own bundled charts:

   | Set | Patches |
   |---|---|
   | i1Profiler `printer test` | 90 |
   | i1Profiler TC2.83 RGB | 294 |
   | i1Profiler default for **i1Pro** (handheld) | 800 |
   | i1Profiler TC9.18 RGB | 918 |
   | i1Profiler defaults for **i1iSis / i1iO** (automated) | 957 / 999 |
   | ChromIQ `redriver` standard patch set | 2 052 |
   | ChromIQ `knut` scanner A4 | 3 430 |
   | i1Profiler `RGB_default` measurements (iSis / iO / i1Pro) | **8 132** |
   | ChromIQ `knut` scanner A4, 3 pages | **10 290** |

   **So "more than 3 234 makes no sense" is false**, and provably so from files
   already on disk. What actually sets the sensible size is **how the chart is
   measured**, not any standard: i1Profiler's own defaults scale with the
   instrument — 90 for a quick single-patch check, 800 for a handheld i1Pro,
   ~1 000 for an automated table, 8 132 when reading is essentially free.

   **Revised recommendation:** generate the master set **large — 6 000 to
   8 000** — since nesting means the size costs nothing until someone prints it,
   and make the *offered* size follow the instrument the way i1Profiler does,
   using the per-instrument capacities `data/patch_db.py` already holds. The
   default should be a number of **sheets** the user will accept, not a number
   of patches picked from a standard.

   ⚠️ Note the big ChromIQ figures above are **scanner** charts, where a flatbed
   reads a whole sheet at once. They show the format is not the limit; they are
   not evidence that anyone wants to hand-measure 10 290 patches.

8. **The margin default** — "safely inside" or the full printable range?
   ⚠️ Also weak: no measurement stands behind it. Worth settling with one real
   print rather than an argument.
9. **Device-space sampling** (raised by the external audit of 2026-08-13,
   its concern 4). Generating the test colours directly in the *printer's*
   device space would make every patch in-gamut by construction — the
   gamut-edge problem, and with it the margin threshold, would disappear.
   The trade-off is total: the fixed reference base would disappear with
   it, because every printer would define its own colours — no shared
   master set, no cross-check against the same list, and the corners'
   "how far does this ink reach" question loses its fixed yardstick. The
   current design (fixed set sampled in sRGB space by targen, selection by
   B2A round trip) chooses the reference base deliberately. Revisit only
   if a second, printer-local chart type is ever wanted *alongside* the
   fixed one — never as a replacement.
   *(4.3.5: the fixed set is no longer sampled in sRGB only; see 9a. The
   reference base this answer chose stays: one fixed list for every
   printer.)*

9a. **The candidate list and how a chart is spread over the gamut (k83 and
    k82, 4.3.5).**

#### ✅ Confirmed behaviour (k83, k82)

**Confirmed by:** Knut, 2026-10-10, #182 [6102031563](https://github.com/itsab1989/ChromIQ/issues/182#issuecomment-6102031563), answers to questions 5 and 6 of [6099862394](https://github.com/itsab1989/ChromIQ/issues/182#issuecomment-6099862394); agreed by Sebastian, 2026-10-11 (Knut: *"Confirm with Sebastian."*).

| # | What | Knut's words |
|---|---|---|
| k83 | The list the chart's colours are chosen from holds colours any professional printer may achieve, more than sRGB and Adobe RGB (1998): a whole 22 × 22 × 22 cube (10,648 colours) in a wide colour space. It is still filtered by the profile's gamut, by the round trip in the print's intent, as before. | *"That list of colors should contain colors that any professional printer may achieve. That possibly means even larger than AdobeRGB1998 color space. And, I think the color list is a bit small. Can't you make the list covering a whole cube of 22x22x22 (10648 colors) covering more than sRGB, AdobeRGB1998 and possibly an even bigger colour space?"* |
| k82 | The chart's colours are spread evenly over the profile's whole gamut volume: they follow the profile's shape, fill all gaps, and are not too close together. The spacing follows the number of colours (fewer colours, larger distance). The grey steps follow the neutral line in addition, and the 8 cube corners as always. The chart holds exactly the number asked for (324 = 316 + 8 corners). | *"I would expect selected colors would be randomly but almost evenly spread over the full gamut of the profile (plus the gray steps following the neutral line), with the number of colors selected. For the 324 patch chart, that would be 316+8 cube corners."*; *"Colors should also not be allowed to be too close together... they shall be spread out. Why can't they be spread evenly out for the whole gamut volume, so that the chosen numbers follow the profiles shape and spreads evenly out filling all gaps, and all colors having the same distance from each other, adapted so that the selected number always fits the whole gamut."* |

#### ⏳ Awaiting confirmation: how k83 and k82 are built (4.3.5)

**Confirmed by:** *nobody yet.*

| # | Choice | Why, measured (report folder `2026-10-11_435_fpg_verify/k83`) |
|---|---|---|
| L1 | The wide space is **ProPhoto RGB** (ROMM RGB, ISO 22028-2, D50, its own transfer curve), steps 0, 1/21 … 1 per channel (`gamut_target.wide_cube_labs`). | It contains sRGB and Adobe RGB (1998) (every primary of both is inside its cube) and every surface colour a printer can put on paper. Share of each printer's gamut VOLUME outside a space: ET-8550 glossy 21.8 % outside sRGB, 6.9 % outside Adobe RGB, 2.9 % outside ECI-RGB v2, 0 % outside ProPhoto RGB. ECI-RGB v2 does not contain Adobe RGB's blue. |
| L2 | The list (`PROVISIONAL-r2`, 16,608 colours) is the r1 sRGB set (5,960, unchanged, still read from its file) **plus** the cube. | The cube alone is coarse where most printers are: of its 10,648 colours Knut's run 5 profile reaches 731 (safe margin, ProPhoto with an L* curve) to 856 (ProPhoto's own curve), too few for a 1,000-patch chart, against 2,357 of r1. Together: 3,213 for Knut, 5,950 for the ET-8550 (r1: 4,132), 1,418 for a small plain-paper gamut (r1: 1,055). |
| L3 | The cube's colours that are no surface colour (outside the D50 optimal-colour solid, 4,140 of them) stay in the list. | In absolute colorimetry no profile reaches them (0 on four profiles), but in RELATIVE colorimetry 5 to 15 of them are reached, so dropping them would change charts. |
| L4 | Only colours that can be near the gamut are asked about: a colour further from every point of a 25-step device grid read through the profile than the grid's largest cell plus the wider margin's threshold plus 1 ΔE76 cannot pass the round trip and is not sent to xicclu (`_round_trip_near`). | Same charts, patch for patch, over 36 cases (three profiles, both intents, both margins, 100/324/1000). The inverse costs about 0.5 ms a colour: Knut's profile 3.6 to 4.4 s a chart against 8.3 to 9.5 s without it (4.3.4: 2.6 s); ET-8550 1.9 to 2.7 s (0.7 s); small gamut 1.2 to 1.7 s (1.0 s). |
| S1 | The spread (`_even_spread`): farthest point from the corners and grey steps as a start; then **Lloyd's relaxation** over the gamut VOLUME (each patch moves to the centre of the part of the gamut it is nearest to; the volume is the 25-step device grid's 13,824 cells, each weighted by its Lab volume); each patch then takes the nearest free candidate colour; then a **maximin exchange** (the patch in the tightest spot moves to a free candidate further from every other patch, while one exists). ΔE76 in the print's intent. | Compared on three profiles at 100/324/500/1000: farthest point alone (4.3.4's method) over-samples the gamut's shell and leaves near pairs; Lloyd alone spreads by volume but snapping to the list leaves pairs 1.4 ΔE apart; both together gave the most even spacing (nearest-neighbour spread 0.06 to 0.10 of its mean, 4.3.4: 0.13 to 0.32). Argyll targen's own optimiser was not used: it places colours in device space, not from the fixed list. |
| S2 | **Grey steps** (4.3.5 to 4.3.9, **replaced in 4.3.10 by S2b below**): evenly spaced in L* in the middle of equal slices between the black and the white corner as printed (half a step from each corner), as many as fit at the chart's spacing ((gamut volume / patches)^1/3), never fewer than 8 (the report's grey ramp needs 8, K31) and never more than about one patch in eight (Sebastian, 2026-08-12). The candidate's whites and blacks that would only repeat a corner are never steps. | With whole steps from the ends, 22 built-in presets lost the grey ramp rows (*"neutral_aims_no_white"*); with half steps none does. On a printer whose black is not neutral it failed (S2b). |
| S3 | **Control strip rungs**: a rung of the strip ladder (`control_strip.py`) the spread leaves empty is filled by exchanging the nearest chosen patch for a candidate within the rung's tolerance, only when that candidate is no closer to any other patch than the spread's closest pair. | Without it four built-in presets (84 to 192 patches) fell below the 20 rungs the 95th-percentile row needs. |
| S4 | **Nesting is given up**: a smaller chart is no longer a subset of a larger one for the same profile; each count is spread on its own. Same profile, settings and count still give the same chart. Charts already made keep their files and are read as before. | k82 asks for the spacing to follow the count. |

Measured, absolute intent, safe margin unless named, chart + 8 corners as the profile predicts them printed (`eval_impl.txt`; ΔE76 unless named):

| Profile, patches | closest pair 4.3.4 → 4.3.5 | median nearest neighbour | closest pair ΔE00 | largest empty place in the gamut | share of patches vs share of volume, worst band |
|---|---|---|---|---|---|
| Knut run 5, 100 | 1.12 → 4.66 | 14.70 → 14.06 | 1.22 → 3.42 | 14.44 → 14.12 | 12.5 → 5.5 pp |
| Knut run 5, 324 | 1.12 → 4.66 | 9.05 → 8.85 | 1.22 → 2.46 | 10.80 → 10.67 | 7.9 → 3.8 pp |
| Knut run 5, 324 full | 1.12 → 4.66 | 9.17 → 9.02 | 1.22 → 2.12 | 10.59 → 9.92 | 9.7 → 3.1 pp |
| Knut run 5, 500 | 1.12 → 4.66 | 7.49 → 7.43 | 1.22 → 1.69 | 9.78 → 8.23 | 5.3 → 4.2 pp |
| Knut run 5, 1000 | 1.12 → 4.66 | 5.64 → 5.64 | 1.22 → 1.33 | 7.43 → 7.24 | 3.8 → 2.8 pp |
| ET-8550, 100 | 2.90 → 5.68 | 19.19 → 20.37 | 1.82 → 4.19 | **36.88 → 18.68** | 10.3 → 12.1 pp |
| ET-8550, 324 | 2.90 → 5.68 | 11.59 → 12.43 | 1.82 → 3.24 | **35.70 → 13.00** | 7.5 → 4.9 pp |
| ET-8550, 500 | 2.52 → 5.68 | 9.78 → 10.44 | 1.82 → 2.49 | **34.41 → 11.89** | 6.8 → 3.5 pp |
| ET-8550, 1000 | 2.52 → 5.68 | 7.23 → 7.88 | 1.70 → 1.77 | **33.34 → 10.25** | 5.2 → 2.4 pp |
| small gamut, 100 | 2.92 → 4.72 | 10.08 → 9.98 | 1.88 → 4.01 | 9.99 → 11.04 | 12.6 → 8.9 pp |
| small gamut, 324 | 2.52 → 4.72 | 6.03 → 6.11 | 1.88 → 2.22 | 7.31 → 6.72 | 6.4 → 5.3 pp |
| small gamut, 1000 | 2.52 → 3.23 | 4.01 → 4.02 | 1.47 → 1.44 | 4.93 → 5.07 | 4.7 → 4.5 pp |

The closest pair of 4.3.5 is the grey axis (a step half a step from a corner); among the colours spread over the volume the closest pair is at least 0.75 of their median spacing (`tests/test_k82_k83_fpg_even_spread_and_wide_list.py`). Everything that reads these charts was checked: the built-in presets' FROM PROFILE GAMUT certificates (`scripts/make_preset_certificates.py`, 189 presets: none loses a metric, one gains the control strip's 95th percentile), the strip layout (no low-contrast pass in 20 layouts of each chart), the neighbour check on simulated readings (false reds unchanged within the simulation's own scatter), the report (no in/out-of-gamut split on these charts, see k71 below).

#### ⏳ Awaiting confirmation: S2b, every reachable grey step again (4.3.10)

**Confirmed by:** *nobody yet.* **Ruled by:** Basti, 2026-10-23 (forum post 149811, jctay's Canon Selphy CP1500; approved to be built, as relayed in agent 28's brief), on agent 27's analysis. k82's confirmed part (the grey steps follow the neutral line) stands; only how many and where they sit changes. Not changed: the candidate list (a denser grey wedge was declined, *"not now"*), the report's grey rules (K28a, K31: `pick_even_grey_steps`, `NEUTRAL_AIM_END_REACH`).

| # | What | Why, measured (report folder `2026-10-22_forum_worst_patches/agent28`) |
|---|---|---|
| S2b | **Grey steps** (`gamut_target._grey_steps`): every neutral of the candidate list (hypot(a*, b*) < 1) the profile reaches, one per distinct step (a candidate within 0.5 L*, `GREY_LEVEL_TOL`, of a step already taken is the same step for the report and is not taken again; the list holds the sRGB wedge and the ProPhoto cube's own greys, a few 0.1 to 0.4 L* apart), up to `_neutral_budget` (about one patch in eight, floor 6, as 4.3.4 placed its neutral block). When more are reachable than the budget allows, the budget's number are chosen **evenly spaced in L* from the darkest to the lightest neutral the profile reaches, both included**, each the reachable neutral nearest its place. A neutral within 1 ΔE76 (`GREY_CORNER_REPEAT_DE76`) of the black or the white corner as printed would only repeat the corner and is never a step. | jctay's black prints at L* 13.6 with a cast (chroma 17.8) and no neutral darker than L* 24.2 can be printed, so S2's steps, placed between the corners, bunched: 8 steps from L* 24.2 to 89.8, and the grey rows read N-A (*"neutral_aims_bunched"*, no step near L* 34.4) at every patch count. Grey steps before → after (absolute intent, safe margin; 100 / 200 / 324 / 568 / 600 / 1000 colours): jctay 8 / 8 / 8 / 8 / 8 / 10 → 12 / 25 / 35 / 35 / 35 / 35; ET-8550 (a neutral black, L* 8.6) 8 / 8 / 8 / 8 / 8 / 9 → 12 / 25 / 38 / 38 / 38 / 38; Knut run 5 8 / 8 / 8 / 9 / 9 / 10 → 12 / 25 / 36 / 36 / 36 / 36; Knut run 2 8 / 8 / 8 / 8 / 8 / 10 → 12 / 25 / 34 / 34 / 34 / 34; a rough profile 8 / 8 / 8 / 8 / 8 / 9 → 12 / 25 / 37 / 37 / 37 / 37; a small plain-paper gamut 8 / 8 / 8 / 10 / 10 / 12 → 12 / 25 / 29 / 29 / 29 / 29. The report's grey rows on those charts: before, jctay absolute N-A at every count; after, answered on every chart of every profile and both intents, except jctay absolute at 200, 324, 700 and 800 colours (below). |
| S2c | **What S2b does not fix, reported and not changed (a confirmed judge rule):** K31 asks the darkest neutral aim to lie within `NEUTRAL_AIM_END_REACH` (10 L*) of the darkest aim on the chart. On jctay's profile the even spread over the gamut sometimes picks a coloured dark (L* 14.0), and his darkest neutral is L* 24.2: 10.2 apart, so that chart reads N-A *"the grey ramp in the measured chart does not reach black"*. Whether the body holds that one colour depends on the count: absolute, answered at 100, 150, 250, 300, 400, 450, 500, 568, 577, 600 and 1000 colours, N-A at 200, 324, 700 and 800 (relative: answered at every count). It is a property of this printer (it cannot print a neutral darker than 24.2) meeting a rule written for printers that can; changing either the rule or the spread waits for a decision. | `greys_after.txt`, `greys_after_jctay_more.txt` |
| S2d | Charts already made keep their files and are read and laid out exactly as saved: only Generate in Create Chart chooses colours (`TabChart._on_generate_gamut`). The built-in presets' FROM PROFILE GAMUT certificates change with it (more grey steps on every gamut variant; see `data/preset_certificates.json`). | |
| S2e | For comparison (evidence only, not a requirement; Basti: matching the profiling chart's count *"not now"*): the chart jctay profiled with, pharmacist's "ArgyllCMS 576-patch target + 64 greys" (forum 16957, post 147989), has 68 patches with R = G = B at 64 device levels (0, 4, 8 … 251, 255). Read through jctay's rebuilt profile (absolute) they print from L* 13.6 to 94.7 but **none of them is neutral**: chroma 5.6 to 17.8 (relative: only the paper white and the step below it under 1). From Profile Gamut's steps are the opposite kind: colours that ARE neutral on this printer (a*, b* within 1 of 0), 35 of them from L* 24.2 to 94.3 on his 577-colour chart (4.3.9: 8). | `pharmacist_576.txt` |

#### ⏳ Awaiting confirmation: what "evenly" is measured in, and the 3D tool's colour view (4.3.5-beta.2)

**Confirmed by:** *nobody yet.*

Knut, #182 6108217111 / 6113365581: a chart from his CLJ5550 run 2 profile shows holes and clusters in Show patch distribution (3D), and he expects it to look evenly spaced there (0 to 100 %). Analysis only for the chart (report folder `2026-10-12_b2_fpg`); the tool gained a view.

| # | Finding or choice | Measured |
|---|---|---|
| E1 | The 3D tool plots the chart's **device RGB** (the ink amounts in the `.ti2`, 0..100). k82's spread (S1) is even in **L\*a\*b\* (ΔE76)**. The two differ because a printer's response is not even: on Knut's CLJ5550 profile 56.5 % of the device cube makes 5 % of the gamut's L\*a\*b\* volume (ET-8550: 13.8 %, small plain-paper gamut: 13.6 %). Not a bug: the chart is even where k82 measures it. | 648 patches: device nearest-neighbour spread (cv) 0.53, largest empty sphere 40 to 43 device units, on the cube's faces; Lab cv 0.09, largest empty place 8.5 to 8.9 ΔE76. 1,944 patches: device cv 0.49 to 0.50, hole 40.2; Lab cv 0.09 to 0.10, hole 8.1 to 8.3. |
| E2 | No choice from the fixed list (k83) can look even in device RGB on this printer: **all** 3,272 reachable candidates together leave a 46-unit hole in the device cube. | ET-8550: 13.9, small gamut: 17.3. |
| E3 | Knut's stepwise grid, done in L\*a\*b\* (a lattice whose spacing is doubled, then halved in alternating directions until the count inside the gamut equals the goal, remainder at cell centres): reaches the exact count in 7 to 18 steps, as even in Lab as S1 (cv 0.07 to 0.11), just as uneven in device RGB (cv 0.53, hole 42), and 5 to 30 times slower (26 to 176 s, 14,000 to 83,000 profile look-ups). Its points are not on the k83 list; snapped to it, 6 to 214 collide and Lab evenness drops to cv 0.20. Done in device RGB: perfectly even in the tool (cv 0.07, hole 12) but, on Knut's printer, colours 0.09 ΔE apart and Lab cv 0.64 to 0.71, and a printer-local list, which §11 Q9 declined. | `knut_method.py`, `baseline.py` in the report folder. |
| E4 | Recommendation: keep S1. The tool shows both views: **Show: Ink amounts (RGB cube)** (default, as before) and **Colours through the profile (L\*a\*b\*)**, to scale (one ΔE\*ab the same length on every axis), inside the profile's gamut outline (the device cube's 12 edges and 6 faces through the profile, in the chart's intent), with its spacing in ΔE\*ab in the footer. | On screen: the 648 chart, 6.98 median / 5.71 closest ΔE\*ab. |
| E5 | (4.3.5 beta 3, Knut #182 6144104040) His screenshots were of run 2's chart made by 4.3.4 (r1 list, farthest point: closest pair 0.41, median 8.16 ΔE*ab, the tool's own footer), not of a 4.3.5 chart. On his profile, absolute, safe margin, against a volume-equal spacing s = (V/N)^1/3, largest hole (the furthest any colour of the gamut is from a patch), how far the shell is from its nearest patch (median/max), the same for the twelve seams, and the closest pair: **4.3.4 chart 324**: hole 19.3 (1.97 s), shell 5.9/20.6, seams max 14.1, closest 0.41. **Shipped even spread (S1)**: 100: hole 16.4 (1.14 s), shell 7.5/16.0, seams 12.6; 324: 10.7 (1.10 s), 5.3/12.5, 9.1; 600: 8.6 (1.09 s), 4.4/9.2, 8.5; 1296: 8.3 (1.35 s), 3.4/9.0, 7.2. **Knut's stepwise grid in L\*a\*b\***, implemented as `select_gamut_targets(spread="grid")` (exact goal or just below it in 13 to 18 steps, remainder at the cell centres, 5 to 7 s; inside test on the device grid's tetrahedra, then the same round trip as the list): 100: hole 20.5 (1.42 s), shell 8.8/20.5, seams 19.1; 324: 11.8 (1.21 s), 6.1/13.5, 13.5; 600: 9.5 (1.20 s), 4.8/10.9, 10.9; 1296: 7.6 (1.24 s), 3.8/10.0, 10.0. The grid is a little more even inside at 1296 (nearest-neighbour cv 0.07 against 0.09, hole 7.6 against 8.3) and reaches the shell, the seams and the corners worse at every size (seams max 13.5 against 9.1 at 324); ET-8550 the same picture. Neither method puts patches ON the shell: evenly spaced patches stand about half a spacing inside it (shell median 0.52 to 0.55 s), which is what the tool shows. Recommendation: keep S1; the grid stays behind the hidden setting `gamut_target_spread` = `grid` (no control shows it, default `even`), for Knut and Sebastian to decide; switching it on also contradicts k83 (its colours are lattice points, not candidates of the list) and is marked in the reference (`CHROMIQ_SPREAD "grid"`). Report folder `2026-10-13_b3_knut/item1`, on screen side by side for 100/324/600/1296 (`onscreen/SIDE_*`). | `gamut_target._stepwise_grid`, `_grid_selection`, `_GamutSolid`; `compare.py` |
| E6 | (4.3.5 beta 3) Why the dark lines do not follow the grey skin's outline: they are the RGB cube's twelve edges through the profile, seams on the skin. On his CLJ5550 the most colourful colour of 17 of 24 hue sectors lies inside a face (its most colourful green is G=53, not G=100), and the skin bulges up to 38.9 ΔE*ab past the seams (dark violet, L* 20 to 30); and a 3D outline is where the surface turns away, which no fixed line follows. One real misalignment: the skin was sampled at 17 steps a side against 33 along the seams, so its border cut across the seam by up to 4.2 ΔE*ab where his seams hook round near a corner. Now 33 and 33, and the skin is lit (opacity 0.14) so its own outline reads; seams width 2, opacity 0.45. The ⓘ wording that names them seams waits as M-HELP-COLOUR-VIEW-SEAMS. | `patch_cube.OUTLINE_FACE_STEPS`, `outline_traces` |

**k71 (analysis only, nothing changed).** A FROM PROFILE GAMUT sheet is judged against its colorimetric reference and the report makes **no** in/out-of-gamut split for it (`measurement_report.build_report`, the split runs only for the `design` and `source` references); all of its colours are judged. Measured on Knut's run 5 profile, a full-margin 316-colour chart built and read through the profile: `reference_source` colorimetric, no `gamut_split`. The "safe" split applies to regular verification charts only, which carry no margin of their own. Were a split ever made for a full-margin chart, the safe test would put 26 of its 316 colours outside (4.3.4's selection: 39 of 324). Recommendation: no change; if a split is ever added for these charts, use the margin the chart records (`CHROMIQ_MARGIN` in its reference). **Confirmed by:** *nobody yet.*

## 12. Rating

- **Correctness 8** — the mechanism is verified against Argyll's own
  documentation and against the modules cited, and the reuse is real. Not
  higher because the application to a printer profile is an inference from a
  proofing example (§1), and nothing has been tested on hardware.
- **Robustness 8** — the failure paths are enumerated with messages and tests,
  and the print path itself does not change. The residual risk is A3.1, which
  is a design decision rather than a defect.
- **Maintainability 9** — one new function, one row, two existing duplications
  removed. Feature B inherits rather than duplicates.
- **Efficiency 9** — one `cctiff` pass per page, only for verification runs.
- **Evidence quality 8** — the three load-bearing quotations are verbatim from
  the shipped documentation and named by file; every code reference in §3 was
  checked against the tree on 2026-08-08. One gap named here has since been
  closed by measurement rather than argument — i1Profiler does preserve patch
  order — but that was **not** the load-bearing one. Still not higher, and for
  the same two reasons: the proofing→printer inference is mine, no ICC or ISO
  source was consulted, and **nothing about colour-managed printing has been
  tested on hardware**. One real print done both ways would close it.

## ⏳ Awaiting confirmation: a verification chart in pieces (i1iO, 2026-11-25)

**Confirmed by:** *nobody yet.* Its printed sheets are what is converted through the profile and
printed: the sheet image goes through `cctiff` as a page does, at its own size, into `cache/` under
the sheet's name. The copy is known as that sheet (inks, crosses, cut lines), so the overhang and
edge notes say the same of it as of the sheet. "In another application" opens the folder the sheets
are in (`exports/`).
