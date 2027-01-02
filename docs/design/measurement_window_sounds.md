# Measurement windows and their sounds

> **These specifications are binding.** Knut, 2026-08-06: *"These must always be
> consulted on changing code so that behaviour defined is not violated. And if
> faults are found that do not match with the specification [it] must be
> reviewed and approved."*

Issue #130 / #131. Knut, 2026-08-06:

> *"Also make sure all the warning messages implemented for ChromIQ chartread
> engine have the correct defined sound before/upon loading the window. Sounds
> used for messages are specified in list in help icon in preferences sounds
> tab. These tables to be added in the design specification."*

**These tables are generated from `core/measure_windows.py`, which is also what
the Preferences → Sounds help card renders.** One source, so the specification,
the help card and the code cannot drift apart — an earlier version of the help
card was a hand-written second copy and the two disagreed.

Sound names are the ones in Preferences → Sounds, never the internal
identifiers.

## 1. Windows

| Window | Reading mode | Sound |
|---|---|---|
| Strip read failed | Strip reading | Slow down, or Strip read failed — ChromIQ reads Argyll's own wording and picks the one that fits (see the third table) |
| Patch read failed | Patch by patch | Strip read failed |
| Strip read quickly | Strip reading | Slow down |
| Wrong strip read | Strip reading | Strip read failed |
| Unexpected Colour Response | Both | Patch reading looks off |
| Strip may be misaligned | Strip reading | Strip read failed |
| Strip read interrupted | Strip reading | Strip read failed |
| These readings are too bright for paper | Both | Instrument error |
| Patches still unread | Both | Strip read failed |
| Averaging failed | Both | Strip read failed |
| Some patches are still not read | Both | Instrument error |
| Strip read twice | Strip reading | Instrument error |
| Calibration required | Both | Instrument error |
| Calibrate the instrument (K or Calibrate) | Both | No sound |
| The calibration did not succeed (K or Calibrate) | Both | Instrument error |
| Confirm abort | Both | Instrument error |
| Instrument disconnected | Both | Instrument error |
| No instrument found | Both | Instrument error |
| Instrument Not Available (in use by another program) | Both | Instrument error |
| Instrument in Wrong Position | Both | Instrument error |
| Instrument Not Accessible (claimed by a virtual machine) | Both | Instrument error |
| Instrument Failed to Initialize | Both | Instrument error |
| The instrument could not be calibrated (at the start) | Both | Instrument error |
| The instrument does not answer | Both | Instrument error |
| Instrument Type Mismatch | Both | Instrument error |
| Correction File Failed to Load | Both | Instrument error |
| Instrument Mode Rejected | Both | Instrument error |
| The instrument does not accept this filter choice | Both | Instrument error |
| Instrument Error (anything else the instrument reports) | Both | Instrument error |
| Pause after a page (Preferences option) | Strip reading | No sound |
| All strips read / All patches read | Both | Measurement finished |

### 1a. The calibration the user asks for (#182, 2026-10-03)

**Confirmed by:** Knut, 2026-10-03 (#182 5965735823), for the first of the two
rows: a calibration the user asked for during a measurement, with K or the
optional Calibrate button, is not an error, so its placement window
(M-CAL-REQUESTED) plays **no sound**. "Calibration required" keeps Instrument
error, because that one interrupts the user. `tests/test_every_window_sounds.py`
holds both.

⏳ **Awaiting confirmation.** **Confirmed by:** *nobody yet.* The second row,
the window for such a calibration that did not succeed
(M-CAL-REQUESTED-FAILED), plays **Instrument error**: reading is locked until
a calibration succeeds, so it is a failure the user has to act on. Knut's
ruling covered the request, not its failure, so this value is ours until he
names one.

### 1a2. The calibration at the start did not succeed (4.3.117)

⏳ **Awaiting confirmation.** **Confirmed by:** *nobody yet.* The window for
an instrument that opened but could not be calibrated at the start of a
measurement, also after the automatic attempts (M-CAL-START-FAILED, issue
#226), plays **Instrument error**, as "Instrument Failed to Initialize", which
was shown for it before, does: the measurement has ended and the user has to
act on the instrument.

### 1a3. The instrument does not answer when the measurement starts (4.3.118)

⏳ **Awaiting confirmation.** **Confirmed by:** *nobody yet.* The window for
an instrument that has not opened 60 s after ChromIQ's engine began the
session (M-INSTRUMENT-NO-ANSWER, issue #226, Keep Waiting or Stop) plays
**Instrument error**: the user has to act on the instrument. The guided
restart of the i1Pro 2 dual scan (M-DUAL-RESTART) is the Strip Read Failed
window with other buttons and keeps its sound, Strip read failed.

### 1a4. Readings brighter than paper can be (4.3.131)

⏳ **Awaiting confirmation.** **Confirmed by:** *nobody yet.* The question
raised while measuring when the bare paper reads brighter than paper can be
(M-TOO-BRIGHT, unified measurement management §3d) plays **Instrument
error**: the likely cause is the calibration, so the user has to act on the
instrument. The question before a profile is built and the note after a
verification are not measuring windows and play nothing.

### 1b. The instrument refused the filter choice (4.3.45)

⏳ **Awaiting confirmation.** **Confirmed by:** *nobody yet.* The window for a
"Spectral filter type (-F)" choice the instrument does not accept
(M-FILTER-REFUSED, unified measurement management §M-PROPOSED; dpreview #349)
plays **Instrument error**, like its neighbour "Instrument Mode Rejected": the
read ended at start-up and the user has to change a setting. The value is ours.

## 2. Sounds that mark an event rather than a window

| Event | Reading mode | Sound |
|---|---|---|
| A patch was read and looks right | Patch by patch | Patch read OK |
| A patch was read and looks off | Patch by patch | Patch reading looks off |
| A strip was accepted | Strip reading | Strip read OK |
| A strip was accepted but read quickly | Strip reading | Slow down |
| The first pass of a dual scan strip was not read (i1Pro 2) *(awaiting confirmation, 4l)* | Strip reading | Strip read failed |
| The first pass of a dual scan strip looks wrong (i1Pro 2) *(awaiting confirmation, 4l)* | Strip reading | Strip read failed |
| The first pass of a dual scan strip was read (i1Pro 2) *(awaiting confirmation, 4n)* | Strip reading | First pass read (dual scan) |
| The measurement finished | Both | Measurement finished |
| A profile finished building | — | Profile build finished |

## 3. How a strip failure is classified

Row 1 of §1 broken out. Which of the two sounds a failed strip earns depends on
what ArgyllCMS says went wrong, because telling somebody to slow down when the
fault was positioning sends them the wrong way.

| What the reader reports | What it means | Sound |
|---|---|---|
| Not enough samples per patch - Slow Down! | Too fast — ArgyllCMS says so itself | Slow down |
| Reading is too short | Too fast — the whole swipe was over too quickly | Slow down |
| Not enough patches | Often too fast, but not always: the movement may also have begun after the first patch or ended before the last, or two neighbouring patches look alike *(reworded 2026-12-25 for 4.3.129, awaiting confirmation; the rule is 4.3.118's: at or above the slowest time per patch set in Preferences the failure is not called too fast)* | Slow down; Strip read failed when the speed was fine |
| Too many patches | Hesitant, not hurried — extra transitions were found, so telling you to slow down would be exactly the wrong advice | Strip read failed |
| Swipe didn't start and end on the media | Positioning, not speed | Strip read failed |
| Light level is too low / too high | The instrument or the sheet, not speed | Strip read failed |
| Reading is inconsistent | Uneven rather than simply quick — blaming speed could send you the wrong way | Strip read failed |

## 3a. The ending window is NOT here, on purpose, and one window is MISSING

⏳ **Awaiting confirmation.** **Confirmed by:** *nobody yet.*

**MISSING, and not fixed here.** `TabMeasure._show_cr30_read_failed_window`
("That reading did not come through") is a measurement window with **no row and
no sound**, measured on screen 2026-09-18. It is the one window in the app built
*because* a failure was going unnoticed: the owner, 2026-08-30, *"a message like
this would be better in a pop up so the user is aware of it instead of ruining a
whole measurement session when this is unnoticed"*. A CR30 session is spent
looking at the sheet and the instrument, so a silent window is that same failure
in a new shape.

The fix is one row in `core/measure_windows.py` plus one `_cue_window` call, and
it was built and driven (the window sounded once per patch, and stayed silent on
the suppressed second refusal of the same patch, keeping rule W-2). It was then
**withdrawn**, because the row is a new user-facing string and translating it
into thirteen languages was not something that round could finish; an untranslated
row would have raised every language's ledger by one. The nearest existing row is
2, *Patch read failed → Strip read failed*, and a CR30 chart is read patch by
patch, so that is the likely value — **but which sound it plays is Knut's to
name**, and that is the open question here.

**The window that is NOT here, on purpose.** *"Keep what you have measured so
far?"* (M-END) has no row, and it plays nothing. Until 2026-09-18 it cued
*Strip read failed* on **every** ending: Stop, Cmd-Q, Give Up, a disconnection,
a CR30 loss, the magnet warning, No Instrument Found, Stop measuring? ("Confirm Abort" until 4.3.141) and
*"Patches still unread"*. Two things were wrong with that.

* It said *Strip read failed* when no strip had failed. On the Stop and Cmd-Q
  routes nothing has failed at all: the user pressed a button.
* It played the row-8 sound **twice**. *"Patches still unread"* cues
  *Strip read failed* from the top of its own slot and then reaches M-END two
  lines later; `play_window` has no de-duplication (`core/sound.py`), so the
  second play restarts the same `QSoundEffect` and truncates the first. On the
  eight routes that arrive from a failure window, that window's own cue and
  M-END's played back to back.

Every route into M-END comes either from a window that has already sounded or
from a button the user has just pressed, so the removal leaves nothing
unannounced. **If a sound of its own is wanted for the ending window, that is a
new row here and Knut's to name.**

## 4. The rules these tables imply

**W-1 · The sound plays as the window opens, not after it closes.** `_cue_window`
is called from the **top** of the slot that raises the window. A modal dialog
runs its own event loop inside the slot, so a cue placed after `.exec()` is not
heard until the user has already dismissed the window — which is how a cue once
ended up playing on the next button press instead (beta.35, beta.43).

**W-2 · A window that is suppressed makes no sound.** Only one measurement
window is allowed at a time; when a second failure is swallowed by that guard,
the cue must be swallowed with it. So the cue goes **after** the
one-window-at-a-time check, never before.

**W-3 · The cue is not gated on a read being in progress.** Several of these
windows — the instrument ones especially — are raised only after the reader has
exited, by which time a gated `play()` would drop the sound. `play_window` is
the same sound without that gate.

**W-4 · A cue that names a sound `core.sound` does not define is silent, not a
crash.** `_cue_window` swallows the error so a missing sound can never block a
window. That makes a typo invisible at runtime, so it is a test instead.

**W-5 · Every row here is checked against the code.**
`tests/test_every_window_sounds.py` maps each handler to the sound this table
promises and fails if it is missing, wrong, stranded behind the modal, or names
a sound that does not exist. The audit that produced it found two windows
opening in silence — **Instrument in Wrong Position** and **Instrument Error
(anything else the instrument reports)** — both fixed in beta.164.

## 4a. Confirmed behaviour: the instrument's ready beep and the strip clock (#202)

**Confirmed by:** Knut, 2026-10-02 (#202 5943245399 / 5943350639)

After the instrument's button is pressed, the instrument warms its lamp and then
beeps; the beep is the moment it starts measuring. Knut's rulings:

- **R-202-1 · The beep stays ArgyllCMS's own.** It is not one of ChromIQ's
  sounds and is not in the tables above (Q2: *"keep current design"*). It plays
  at ArgyllCMS's own moment, about 0.7 s after the press on an i1Pro (200 ms
  plus the 0.5 s lamp time), not earlier (5943350639).
- **R-202-2 · A strip is timed from the beep** (Q3: *"the timing should start at
  the beep, as this is when measurement start happens"*). The lamp warm-up
  between the press and the beep is not counted. With stock ArgyllCMS chartread
  there is no strip timing at all, as before: it reports no start.
- **R-202-3 · The help says so.** Preferences ▸ Measurement explains that a
  strip is timed from the beep, and mentions the lamp warm-up between the
  button press and the beep (Q3).
- **R-202-4 · No other message changes** (Q1: *"current wording is good
  enough"*).
- **R-202-5 · Every instrument in the Instrument selection is timed by its own
  row** in Preferences ▸ Measurement ▸ Per instrument, except the SpectroScan
  and the CR30.
- **R-202-6 · The SpectroScan and CR30 rows are locked.** They do not read
  strips, so their "Readings per second", "Patches per strip" and "Minimum
  readings per patch" fields are disabled, showing their current values, to
  show that they are not configurable.

## 4b. "Strip read twice" plays Instrument error

**Confirmed by:** Knut, 2026-10-03 (#182 [5963903650](https://github.com/itsab1989/ChromIQ/issues/182#issuecomment-5963903650) Q5 approved the window; [5963044182](https://github.com/itsab1989/ChromIQ/issues/182#issuecomment-5963044182) ruled its sound for the first such window: *"When the window appears it is supposed to get the attention of the user, so the 'Instrument error' sound can be also used as a 'attention' sound. Use this sound."*)

The window *"Was a strip read twice?"* (M-STRIP-READ-TWICE, unified
measurement management §11b) interrupts a read to ask the user something, like
*"Some patches are still not read"*, so it plays **Instrument error** as it
opens (`TabMeasure._strip_read_twice_window`, row "Strip read twice" in §1).
Rules W-1 and W-2 apply: the cue is at the top of the slot, and a question that
is never opened (the measurement ended first) plays nothing.

## 4c. The earlier-profile window plays nothing

**Confirmed by:** Knut, 2026-10-03 (#182 [5964076758](https://github.com/itsab1989/ChromIQ/issues/182#issuecomment-5964076758) Q5, *"OK"* to "No sound").

The window that opens when Verification is chosen for a run whose profile was
replaced (M-VERIFY-EARLIER-PROFILE, M-VERIFY-EARLIER-PROFILE-KEEP-CHART,
M-VERIFY-EARLIER-PROFILE-NO-CHART, M-VERIFY-CHART-EARLIER-PROFILE; unified measurement management §6f) is not a
measurement window and plays no sound (`ui/earlier_profile_offer.py`).

## 4d. The instrument's button as Retry plays nothing of its own (B1, 4.3.8)

⏳ **Awaiting confirmation.** **Confirmed by:** *nobody yet.* (Basti approved the
behaviour on 2026-10-21; that no sound goes with it is ours.)

Pressing the instrument's button at *Strip read failed* (unified measurement
management M-STRIP-FAILED-BUTTON, `measurement_exit_strategy.md` note 10) is that
window's Retry, so it plays what Retry plays: nothing. The window's own sound
(§1 row 1, §3) is unchanged, and the strip that is then read beeps as every
strip does (§4a).

## 4e. The pause between pages plays nothing of its own (4.3.10)

⏳ **Awaiting confirmation.** **Confirmed by:** *nobody yet.* (Basti asked for
the option on 2026-10-23; that no sound goes with it is ours.)

With Preferences ▸ Measurement ▸ *"Pause after each page so I can check it"*
on, the Measure tab pauses after the last strip of a page and after the last
strip of the chart (`measurement_exit_strategy.md` note 11, unified
measurement management M-PAGE-PAUSE). The strip just read has already played
**Strip read OK** (or **Slow down**), and a pause the user asked for is not
news, so the pause adds **no sound**: a second sound would land on top of the
strip's own cue. Pressing the instrument's button to continue plays nothing
either, like Retry (§4d). At the end of the chart **Measurement finished**
still plays, as the window that finishes the measurement opens, which with the
option on is after the pause, when Continue is clicked.

## 4f. The instrument's button shortcuts play nothing of their own (4.3.14)

⏳ **Awaiting confirmation.** **Confirmed by:** *nobody yet.* (Basti approved the feature on 2026-10-25; that no sound goes with it is ours.)

With Preferences ▸ Measurement ▸ *Instrument button shortcuts* on, a double or triple press of the instrument's button moves the reader or pauses it (`measurement_exit_strategy.md` note 13, M-GESTURE-STATUS). It plays **no sound**: the quick taps already sound the instrument's own ready beep, which ChromIQ plays exactly as the driver would (§4a), the strip arrow moving and the status line are the feedback, and a second sound would land on top of that beep. No *Strip read failed* sound plays for the taps either, because no failure is reported for them.

## 4g. The i1Pro 2 lights' replug window plays nothing (2026-11-13)

⏳ **Awaiting confirmation.** **Confirmed by:** *nobody yet.* (The owner asked
for the window on 2026-11-13 in "the usual message style"; that no sound goes
with it is ours.)

M-I1PRO2-LIGHTS-LEFT-ON (Preferences ▸ Beta, the i1Pro 2's lights; unified
measurement management §M-PROPOSED) is asked at Start, before the
measurement's sounds are armed and before anything is connected, like the
other windows a Start raises before anything is opened (M-INSTRUMENT-BUSY,
M-FD9-SUPPORT-OFF) and like *Calibrate the instrument*, which plays no sound
(§1). It plays **no sound** and has no row in §1.


## 4h. The i1Pro 2's result signals follow the strip and patch verdicts (2026-11-13)

### ⏳ Awaiting confirmation

**Confirmed by:** *nobody yet.*

With Preferences ▸ Beta, the instrument lights on and "Ready light and result
signals" chosen, an i1Pro 2 shows i1Profiler's recorded patterns (recorded on
firmware 634; sent to any i1Pro 2 the lights accept) where ChromIQ decides
about a reading. Green means "kept": for a strip it goes with the strip-OK
sound, and a strip ChromIQ asks about is red, with the slow-down cue or the
question's window. Patch by patch, a kept patch is green even when it "looks
off" and plays PATCH_OUT_OF_TOL: the patch is kept, the sound only warns. The
lights play no sound and change no sound.

| moment | program sent | who decides |
|---|---|---|
| the instrument is opened | WHITE (32 B) | driver, as 4.3.33 |
| before a calibration's first trigger | OFF_SLOW (18 B) | driver, as 4.3.33 |
| a calibration returned | PULSE (2306 B, Argyll's `b3`) | driver |
| an accepted strip that ChromIQ keeps as it is (the STRIP_OK cue) | GREEN2 (2990 B) | the Measure tab's strip cue, sent to the engine as `{"cmd":"lights_result","n":…}` |
| an accepted strip ChromIQ asks about: read too fast (the SLOW_DOWN cue), the engine's or ChromIQ's slip check, read twice | RED2 (2990 B) | the manager (before any window opens) or the strip cue |
| a strip the engine refused: misread (not a button shortcut), wrong strip, unexpected response, an unexpected error | RED2 | the engine, at once |
| a patch kept, patch by patch (also one that plays the "looks off" sound) | GREEN2 | the engine |
| a patch misread | RED2 | the engine |
| no verdict within 3 s of an accepted strip, or the lights dark at the next prompt | PULSE | the engine |
| before a hand-held reading's triggers | OFF_SLOW when lit ("Off during a reading"); nothing while a pulse-family program plays ("Left on during a reading") | driver |
| the close | OFF_NOW (15 B) when anything plays | driver, as 4.3.33 |

A verdict is acted on only while the engine waits for the next strip or patch
(before any trigger) or at its prompts, only for the strip it was given for,
and never once the button has been pressed for the next reading.

## 4i. The i1Pro 3's result signals follow the same verdicts (2026-11-14)

### ⏳ Awaiting confirmation

**Confirmed by:** *nobody yet.*

With Preferences ▸ Beta, the instrument lights on and "Ready light and result
signals" chosen, an i1Pro 3 or i1Pro 3 Plus shows the patterns X-Rite's
i1Profiler 3.8.5 sent to a tester's own i1Pro 3 where ChromIQ decides about a
reading, with exactly the verdicts of §4h: GOOD (`0a 14 02 12 05 00`, seen by
the tester as green twice) where the i1Pro 2 shows GREEN2, BAD
(`06 14 02 12 05 00`, red twice) where it shows RED2, READY
(`01 fa 04 12 05 00`) where it shows PULSE. The lights play no sound and
change no sound.

| moment | "Ready light; the instrument's own green / red" (= 4.3.34) | "Ready light and result signals" | who decides |
|---|---|---|---|
| a calibration returned | READY | READY | driver |
| a reading returned (the instrument took it / could not) | GOOD / BAD | nothing | driver |
| ChromIQ kept the strip or patch / asks about it or refused it | nothing | GOOD / BAD | as §4h |
| no verdict within 3 s, or dark at the next prompt | nothing | READY | the engine |
| before each measurement of a calibration | the off `00` while a pattern plays | the same | driver |
| before each measurement of a hand-held reading | the off `00` while a pattern plays ("Off during a reading"); nothing ("Left on during a reading", and the driver's GOOD / BAD is then sent over the playing pattern) | the same | driver |
| the close | the off `00` while a pattern plays | the same | driver |

Not yet seen with ChromIQ on a real instrument: whether its own trigger shows
the instrument's single green flash at the press and lets the lights go dark
by themselves (as the tester saw with i1Profiler), and what GOOD looks like
after a single patch.

## 4j. The ruler check's question plays Strip read failed (2026-11-14)

### ⏳ Awaiting confirmation

**Confirmed by:** *nobody yet.*

With Preferences ▸ Beta, the ruler check on, an i1Pro 2 or i1Pro 3 and the
ChromIQ chart-reading engine, the window *"Strip {strip} may not have been read
all the way"* (M-STRIP-RULER-NOT-COVERED, §M-PROPOSED;
`TabMeasure._prompt_ruler_not_covered`) plays **Strip read failed**, as "Strip
may be misaligned" does: it is an accepted strip ChromIQ asks about. It is the
strip's only cue and only window (`TabMeasure._strip_verdict`): no "Strip read
OK" beside it, and when "Strip read quickly" is shown for the same strip (Slow
down), the ruler question is not, and the ruler finding stays in the log. With
the lights Beta on, the lights go red, as §4h and §4i say of any strip ChromIQ
asks about. The per-strip ruler lines in the Measure log play nothing. No new
sound was added.

## 4k. The i1iO table's pop-up windows are listed in the table's own specification (4.3.45)

### ⏳ Awaiting confirmation

**Confirmed by:** *nobody yet.*

The X-Rite i1iO table drive (Preferences ▸ Beta, quiet mode) asks through pop-up windows that are
not in the tables above, because `core/measure_windows.py` does not register them: which sound
each one plays is listed in [`i1io_table_support.md`](i1io_table_support.md), section
on the quiet mode's pop-up windows (awaiting confirmation there), and comes from
`ui/i1io_table_window.py::POPUP_SOUND`, whose names are checked against `core.sound` (W-4) by
`tests/i1io_table/test_last_review14_fixes.py::test_note_every_pop_up_sound_is_a_real_sound`.

## 4l. A dual scan's first pass that was not read plays Strip read failed at once (4.3.52)

### ⏳ Awaiting confirmation

**Confirmed by:** *nobody yet.*

The X-Rite i1Pro 2 dual scan (Preferences > Measurement), strips by hand. When ArgyllCMS did not
recognise a strip's first pass (the lamp pass), the engine still asks for the second pass,
because that pass closes the instrument's position reading. A tester (pharmacist, thread 17593)
asked to be told at once. The Measure tab now plays **Strip read failed** once, as the second
pass is asked for, and the status line headline says "pass 1 was not read" (M-DUAL-PASS-TWO-UNREAD).
After the second pass, "Strip read failed" opens as before, with its own sound. A first pass that
read plays **First pass read (dual scan)** since 4.3.140 (section 4n); before, it played nothing at
that moment. Nothing is sent to the instrument's lights for this:
i1Profiler too shows red only after the return pass (recording of 2026-11-17). (Since 4.3.52, with
the lights Beta's result signals, the blue "second pass due" comes after every first pass, read or
not, as recorded; it has no sound of its own: docs/design/i1pro2_dual_scan.md section 14.)

4.3.58 (item 17, approved as a direction by Basti, 23 Nov 2026; awaiting confirmation like the
rest of this section): after such a first pass no second pass is asked for (the status line says
M-DUAL-PASS-ONE-REFUSED: one press in place, then pass 1 again), and no "Strip Read Failed" window
follows the press, so its sound does not play a second time: the failure is heard once, at pass 1.
No blue after a refused first pass (docs/design/i1pro2_dual_scan.md section 18).

2026-12-31 (awaiting confirmation): a first pass that was read but looks wrong (another strip, back
to front, shifted, read twice, and since 2027-01-02 a patch passed over) plays **Strip read failed** too, in place of "First pass read"
(M-DUAL-PASS-ONE-DOUBT, docs/design/i1pro2_dual_scan.md section 34). If the second pass is read all
the same, the question that follows plays its own sound as before.

## 4m. The verification's measurement mode windows play nothing (F1a, 2026-11-30)

### ⏳ Awaiting confirmation

**Confirmed by:** *nobody yet.* M-VERIFY-MODE-DIFFERS (the person set another mode than the
profile's) and M-VERIFY-MODE-DIFFERS-START (START would measure in another mode) play **no
sound**: they are settings questions asked before anything is measured, like M-CAL-REQUESTED.
F1a of `per_target_settings.md`; this value is ours.

## 4n. A dual scan's first pass that read plays First pass read (4.3.140)

### ⏳ Awaiting confirmation

**Confirmed by:** *nobody yet.*

The X-Rite i1Pro 2 dual scan, strips by hand on ChromIQ's engine. When a strip's first pass (the
lamp pass) has been read, the Measure tab plays **First pass read (dual scan)** once
(`core.sound.DUAL_PASS_ONE_OK`, played by `TabMeasure._on_dual_pass` as the second pass is asked
for). It means "one more pass, please". It says that this pass was read, not that the strip is
accepted: whether the two passes fit together is known only after pass 2. **Strip read OK** stays
the only sign that the strip is finished.

* **The sound.** `one-more`: two soft notes going up (587 and 784 Hz), 250 ms, at about half the
  level of the bell, made by `scripts/make_default_sounds.py`. It has its own row in Preferences >
  Sounds and can be changed or set to "Off (no sound)". How it sounds: confirmed by Sebastian,
  2026-12-30, after listening to it. When it plays, and the texts, still await confirmation.
* **The switch.** Only while "Play sounds during measurement" is on, and never with stock ArgyllCMS
  chartread, like every measurement sound.
* **The moment.** In the app logs of six testers with a real i1Pro 2 (441 first passes that read)
  the next press came at the earliest 0.44 s after "pass 1 read" (0.61 s with the blue light), and
  the instrument's ready beep at the earliest 1.33 s (1.59 s) after it. So the sound is over before
  either. It sends nothing to the instrument and changes no light and no waiting time.

| Case | What is heard |
|---|---|
| First pass refused | Strip read failed at once (section 4l); never the new sound |
| First pass read, but quick | the new sound; the speed is judged after pass 2, as before |
| Second pass refused, both passes read again | the new sound again after the new first pass |
| A move or a calibration held while pass 2 is due | no second new sound |
| M1 and M2 ended, only M0 goes on | one pass per strip, so only Strip read OK |
| Continue Measurement; profiling and verification | the same everywhere |
| A calibration chart | it is read with one pass per strip, so only Strip read OK |
| Patch by patch, Read single patches | nothing new: one press reads both lights |
| The i1iO 2 table | nothing new: the table makes both passes itself |
| i1Pro 3 and every other instrument | nothing new: they have no second pass |
| A Stop chosen, or Esc pressed, while the first pass is read | nothing new: no second pass is wanted |
| ... and then Resume or Keep measuring | the new sound again with the next first pass that is read |

**ArgyllCMS's own beeps are heard beside ChromIQ's sounds** on ChromIQ's engine, whatever the switch
says (Knut's option C, #148, 2026-08-15): one when the instrument is ready to slide (§4a), one after
a good reading, two after a refused one. The help card in Preferences > Sounds said until 4.3.139
that they are silenced; it now says that they may be heard.

**With stock ArgyllCMS chartread** ChromIQ holds back only the sounds of single patches and strips
(`SoundManager.play`). The sounds of ChromIQ's windows (`play_window`), Measurement finished and
Profile build finished are played there too; the help card says so since 4.3.140.

**The tip.** With the switch off, one sentence in the Measure log names it, once per measurement, under
the first "pass 1 of 2 (lamp)" prompt, where it can still be read while the person gets ready
(M-DUAL-SOUND-TIP, unified measurement management §M-PROPOSED). There
is no question at Start and the switch stays off by default (the owner, 2026-12-30).

## 5. Related documents

- [`measurement_exit_strategy.md`](measurement_exit_strategy.md) — the same windows, from the point of view of how each one ends a session
- [`unified_measurement_management.md`](unified_measurement_management.md) — §M, the text each window shows
