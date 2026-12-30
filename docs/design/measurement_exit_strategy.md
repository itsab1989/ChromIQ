# Every window that can end a measurement, and how it ends it

> **These specifications are binding.** Knut, 2026-08-06: *"These must always be
> consulted on changing code so that behaviour defined is not violated. And if
> faults are found that do not match with the specification [it] must be
> reviewed and approved."* So: read the relevant document before changing code
> in the area it covers, and if you find behaviour that contradicts it, **report
> it and get the change approved** rather than quietly correcting one side to
> match the other.

Issue #130. Knut, beta.150:

> *"List all windows during measurement (separate tables for stock chartread
> and chromIQ chartread, and for each table, separate columns for strip mode
> and patch-by-patch mode) that has a choice to exit/stop/save a measurement
> session, then list the exit command used for each button in each window,
> commenting what each command does. Make also note if any of the exit methods
> does not follow the single exit method for our model."*

Read from the code, not from memory: every row below names the handler it came
from, and the tests in `tests/test_unified_ending.py` and
`tests/test_knut_beta147_batch.py` hold the important ones in place.

---

## The single exit, in one paragraph

**Every way out of a session goes through `_confirm_end_of_session`**, which is
§1/§1a of the model. It asks nothing when nothing has been read — it says
*"Nothing was measured, so nothing was saved"* and ends (**M-END-EMPTY**) — and
otherwise raises **"Keep what you have measured so far?"** with three buttons:

| Button | What it does |
|---|---|
| Save and stop | `send_save_partial_and_quit()` — 'q', then a second 'q' at the give-up prompt, which is what makes chartread write the `.ti3` and exit |
| Discard and stop | `abort()` — kills the reader; the archived measurement is put back by `MeasurementSession.finish()` |
| Keep measuring | nothing; the window closes and the session continues |

A window that ends a session any other way is a second exit, and that is the
thing this document exists to catch.

---

## How the two readers differ

| | Stock ArgyllCMS chartread | ChromIQ chartread (the engine) |
|---|---|---|
| how ChromIQ hears about a prompt | printed prose, matched by regex (`_handle_line`) | typed JSON events (`_handle_engine_line`) |
| what a keystroke is | a character written to stdin | a JSON command, mapped by `KEY_TO_COMMAND` |
| Save Partial | **not available** — `q` at a misread prompt is "give up" and `chartread.c:1654` returns without writing | two `q` commands; the helper calls `cq_write_ti3_atomic()` before giving up |
| a key with no mapping | reaches chartread as itself | **is dropped silently** — see `KEY_TO_COMMAND`; every key a window can send must be in it |

That last row is why the tables list the raw key: on the engine the key is only
a name for a command, and a name with no command behind it is an instrument
that appears to stop responding.

### The rule that follows from all of this

**A window must not depend on which reader is running.** The two parsers are
separate — `_handle_line` for stock, `_handle_engine_line` for the engine — and
a condition recognised by only one of them raises its window for only half the
users. The stock half working is what makes this invisible: the feature is
demonstrably there, and a test at the handler passes either way.

It has now happened four times, and each was found by a user rather than by us:
the unmapped keys in `KEY_TO_COMMAND` (beta.138), the startup failure with no
window (beta.141), the abort window (beta.160, note 4), and — found by auditing
every signal after that last one, rather than by a fifth report — the three
startup failures the beta.141 fix left behind: **wrong instrument capability**,
**CCMX/CCSS load failure** and **instrument mode failure**. All three are
printed as prose by the helper, so all were reachable on the engine, and none
raised a window there.

Anything both readers can produce belongs in code both parsers call;
`_check_startup_failures` is that place for startup failures.
`tests/test_both_readers_raise_the_same_windows.py` enforces it two ways: it
feeds each reader the exact line the helper prints and requires identical
signals out of both, and it fails structurally if one of these signals is
emitted from the stock parser alone. **Ask what raises a handler, not only
whether the handler works.**

---

## Table 1 — ChromIQ chartread (the engine)

| Window | Button | Sends | What that does | Single exit? |
|---|---|---|---|---|
| **Stop button** (not a window) | — | `_end_session(_confirm_end_of_session(END_STOP))` | the ending itself | ✅ |
| **Keep what you have measured so far?** | Save and stop | `send_save_partial_and_quit()` | `q`, then `q` again at the give-up prompt | ✅ the ending |
| | Discard and stop | `abort()` | kills the reader; the archive is restored. While an i1Pro 2 dual strip waits for its press, the first Discard and stop sends what Save and stop sends and the engine ends at the press; a second one kills (Note 14, confirmed by Sebastian (Basti), 2026-11-29) | ✅ the ending |
| | Keep measuring | — | returns `None`; the session continues | ✅ |
| **No Instrument Found** (M-NO-INSTRUMENT) | OK | `_end_session(_confirm_end_of_session(END_FAILURE_WINDOW))` | the ending | ✅ *(fixed in beta.154; it used to appear only after the process had already exited)* |
| **Instrument Error** (wrong dial, etc.) | Retry | `\r` → `{"cmd":"ok"}` | try the same read again | ✅ not an exit |
| | Give Up | `GIVE_UP_PENDING` → the ending, then its key | Esc/`q` → `{"cmd":"quit"}`, or the save chain | ✅ |
| **Wrong Strip Read** | Use Anyway | `\r` | keep the reading as the expected strip | ✅ not an exit |
| | Retry | `space` → `{"cmd":"retry"}` | discard and re-scan | ✅ not an exit |
| | Give Up | `GIVE_UP_PENDING` | as above | ✅ |
| | *dismissed — the X, Esc* | `space` → Retry | a dismissal is a withdrawal, so it takes the option that changes nothing — **note 8b**; it used to send `\r`, which files the reading the window has just called wrong | ✅ not an exit |
| **Unexpected Response** | Use Anyway / Retry / Give Up / *dismissed* | as Wrong Strip Read | | ✅ |
| **These readings are too bright for paper** (M-TOO-BRIGHT, unified measurement management §3d, ⏳ awaiting confirmation) | Stop measuring | `_on_stop()` | the Stop button: **"Keep what you have measured so far?"** | ✅ the ending |
| | Continue anyway | — | the measurement goes on; every reading stays | ✅ not an exit |
| | *dismissed: the X, Esc* | — | the measurement goes on; Build Profile asks | ✅ not an exit |
| **Strip Read Interrupted** | Continue / Give Up | `\r`, `GIVE_UP_PENDING` | | ✅ |
| **Place the sheet** (XY mode) | Continue / Give Up | `\r`, `GIVE_UP_PENDING` | | ✅ |
| **Strip Read Failed** | Retry | `\r` → `{"cmd":"ok"}` | read the same strip again | ✅ not an exit |
| | *the instrument's button* (i1Pro, i1Pro 2, i1Pro 3 / 3 Plus, ColorMunki; **note 10**, approved by Basti 2026-10-21) | the window's own Retry is clicked → `\r` → `{"cmd":"ok"}` | exactly Retry; the next press is the normal scan press | ✅ not an exit |
| | *a double or triple press of the button* (Instrument button shortcuts on; **note 13**, ⏳ awaiting confirmation) | the window closes as Skip Strip does: `{"cmd":"ok"}`, then `back` / `forward` / `next_unread` | the reader moves; nothing is read or written | ✅ not an exit |
| | Skip Strip | `skip_current_strip()` | | ✅ not an exit |
| | Keep M0 Only (i1Pro 2 dual scan, from the second time the two passes of the same strip could not be lined up; **note 17**, ⏳ awaiting confirmation) | `{"cmd":"keep_m0"}` | the strip is filed from its good first pass, without M1 and M2, and the next strip is offered | ✅ not an exit |
| | Save and stop | `send_save_partial_and_quit()` | the two-`q` chain | ⚠️ as note 1 |
| **Patch Read Failed** | Retry | `retry` | | ✅ not an exit |
| | Skip Patch | `skip` | | ✅ not an exit |
| | Save and stop | `send_save_partial_and_quit()` | the two-`q` chain | ⚠️ **note 1 — left as it is, by his ruling** |
| **Some patches are still not read** (M-UNREAD-NEXT-OR-JUMP-STRIP / -PATCH, #182 5958921500, confirmed by Knut 5962907586) | Continue to next | `{"cmd":"goto","strip":N}`, or nothing in patch mode | the reader goes to the strip or patch after the one just read; the answer is kept for the measurement | ✅ not an exit |
| | Jump to unread | `{"cmd":"goto","strip":U}` or `{"cmd":"goto","patch":U}` | the reader goes to the next unread strip or patch; kept for the measurement | ✅ not an exit |
| | *dismissed — the X, Esc* | — | the engine's own move stands, nothing is stored, and the next read where it matters asks again | ✅ not an exit |
| **Unread patches remain** | (three buttons) | `_end_session(choice)` | the ending | ✅ |
| **Abort?** (Esc pressed) | Yes | `n` to chartread, then the ending | chartread leaves its own question; ours runs | ✅ *(beta.156; **unreachable until beta.160** — see note 4)* |
| | No | `n` | keep measuring | ✅ |
| **Calibration required** | OK / Skip / Cancel | `\r` / `s` / `\x1b` | the instrument's own calibration prompt | ⚠️ **see note 3** |
| **Calibrate the Instrument** (M-CAL-REQUESTED; K or the Calibrate button, ⏳ awaiting confirmation, note 9) | Start Calibration | `\r` → `{"cmd":"ok"}` | the instrument calibrates; the same strip or patch is offered again | ✅ not an exit |
| | Skip this step (optional steps only) | `s` → `{"cmd":"skip"}` | as in "Calibration required" | ✅ not an exit |
| | Cancel calibration, Esc, the X | `{"cmd":"cal_cancel"}` | the calibration is dropped and measuring carries on with the old one; **never** Esc or `quit`, so the session is never marked as ended by the user | ✅ not an exit |
| **The Calibration Did Not Succeed** (M-CAL-REQUESTED-FAILED, ⏳ note 9) | Try again | `{"cmd":"calibrate"}` | another attempt; reading stays locked until one succeeds | ✅ not an exit |
| | Save and stop | `send_save_partial_and_quit()` | the two-`q` chain: the locked helper answers the first with the give-up prompt and writes the `.ti3` on the second | ⚠️ a direct save, like note 1 |
| | *dismissed* | — | reading stays locked; K, Calibrate and Stop still work | ✅ not an exit |
| **Calibrate your CR30 before measuring** (M-CR30-CALIBRATE) | Calibrate now | ChromIQ triggers the instrument's calibration | not an exit — the session has not begun | ✅ *(see note 5)* |
| | Cancel | a bare `return` from `_on_start` | the measurement never starts | ✅ *(see note 5)* |
| **The instrument stopped answering** (M-CR30-INSTRUMENT-GONE) | (three buttons) | `_end_session(choice)` | the ending | ✅ *(see note 6)* |
| **Instrument disconnected** (the shared handler, every instrument) | (three buttons) | `_end_session(choice)` | the ending | ✅ *(see note 7)* |
| **The pause between pages** (M-PAGE-PAUSE / -END; Preferences ▸ Measurement, off by default; ⏳ awaiting confirmation, **note 11**) | Continue with page N, Return, space, *the instrument's button* | `{"cmd":"goto","strip":T}` (T: the first strip to read on the next page) | the engine leaves its hold and arms T; nothing is read | ✅ not an exit |
| | Continue (after the last strip of the chart) | `{"cmd":"resume"}` | the engine goes on as without the pause: "All Strips Read" (or "Some patches are still not read") comes next, and is where the measurement is finished | ✅ not an exit |
| | Re-read strip X, a click on a strip in the preview, f / b / n | `{"cmd":"goto","strip":X}`, `forward`, `back`, `next_unread` | the engine moves from the strip just read; once the strip is read the pause comes back | ✅ not an exit |
| | Stop (the tab's button), Esc | the single exit: **"Keep what you have measured so far?"** | Save and stop's first `q` ends the hold and is left for the strip menu, which answers it with the give-up prompt; the second `q` writes the `.ti3` (measured on the replay engine) | ✅ the ending |
| **All Strips Read / All Patches Read** | Go to … Tab | `d` | "done" — chartread writes and exits normally; keeps the measurement and moves on | ✅ not a failure exit |
| | Re-read … | — (⏳ since 4.3.10: `{"cmd":"resume"}`, **note 12**) | the window closes; the session continues | ✅ |
| | Close | — | raises **"Keep what you have measured so far?"** — the single exit | ✅ |
| | *dismissed: the X, Esc* (**note 14**, ⏳ awaiting confirmation) | nothing (the hold of note 12 is let go) | back to the measurement, as with Re-read; nothing is ended, averaged or built | ✅ not an exit |
| **Measurement Complete** (averaging on, after the reader has ended; **note 14**, ⏳) | *dismissed: the X, Esc*, several reads | — | nothing: the window stays until a choice is made | ✅ not an exit |
| | *dismissed: the X, Esc*, one read | — | Close: the reading is kept, nothing is built | ✅ |

**The Close row, corrected 2026-08-14.** It read *"keeps the measurement, goes
nowhere"*, which described the **Go to … Tab** button rather than Close. Knut, on
being asked which of the two was right: *"(A) Close should raise the 'Keep what
you have measured so far?' window. However, the description 'keeps the
measurement, goes nowhere' is still correct, because it is referring to the other
button that says to jump to build profile tab."* So the table was not stale — it
was read against the wrong button, and a message written from that reading would
have told users to press something that does not do what it says.

**Two wordings since 4.3.141. Confirmed by:** Sebastian, 2026-12-30, these two only. The button of *Strip Read Failed* and
*Patch Read Failed* that saves and ends is **Save and stop**, the words of the ending window ("Save Partial & Quit"
before); the window that asks after Esc is titled **Stop measuring?** ("Confirm Abort" before), and that line no longer
stands in it a second time. The keys sent and what the buttons do are unchanged.

## Table 2 — stock ArgyllCMS chartread

Same windows, same buttons; three differences, all in what the key means.

| Window | Button | Sends | Difference from the engine |
|---|---|---|---|
| **Keep what you have measured so far?** | Save and stop | the strip-menu route: retry → `d` → `y` | the two-`q` chain would **throw the readings away** here: stock `q` at a misread prompt is "give up" and never writes |
| **Patch Read Failed** | Save and stop | same | same reason |
| **Instrument Error / Wrong Strip / Interrupted** | Give Up | `\x1b` written to stdin | on the engine it is `{"cmd":"quit"}`; the meaning is the same |
| **K** (no window) | — | **nothing**: a log line says calibrating during a measurement needs ChromIQ's engine. Not forwarded: stock strip mode reads an unknown key as "start reading", and stock patch mode's own `k` ends the program on a Cancel with no `.ti3` written (note 9) | on the engine K opens "Calibrate the Instrument" |
| **Esc / q** (no window) | — | **nothing** since 4.3.126: the ending opens, as after Stop (note 2a, ⏳ awaiting confirmation) | on the engine the key goes out as `quit` and the ending follows the helper's answer |
| **Calibration required** | Cancel, with something read | **nothing** until the ending is answered, since 4.3.126 (note 2a, ⏳ awaiting confirmation); with nothing read `\x1b`, as before (note 3) | on the engine the readings are written before it ends |
| everything else | | identical | |

### Strip mode vs patch-by-patch — where they genuinely differ

| | Strip mode | Patch-by-patch |
|---|---|---|
| Wrong Strip Read, Strip Read Interrupted | yes | never raised |
| Patch Read Failed (Retry / Skip Patch) | never raised | yes |
| a wrong-dial failure leaves the reader… | **at the strip menu** — so a single quit interrupts the armed read and the reader answers with a *second* prompt | **at a retry prompt** — one quit ends it |
| the completion window | All Strips Read | All Patches Read |

That first difference is the whole of the beta.147/148 faults: the same Give Up
needed one key in one mode and two in the other, and the second key was being
swallowed by the guard that stops the user being asked twice.

---

## Notes — the ones that are not yet the single exit

The first three were put to Knut and he ruled on each (beta.155); the
fourth is new in beta.160 and its open half is with him.

**Note 1 · "Save and stop" on the Patch Read Failed window** calls
`send_save_partial_and_quit()` directly rather than going through
`_confirm_end_of_session`, so it never offers Discard or Keep measuring. **His
ruling: leave it.** *"As long as 'Save Partial & Quit' calls the save chain
directly, that is ok, since we know it works today. We do not want to touch
anything what works right now, unless it is dangerous."* Recorded as a known
second door rather than changed. (He also noted that Retry on these windows is
the same thing as "Keep measuring", which it is.)

**Note 2 · the "Abort?" confirm** (`_on_abort_confirm`) answered chartread's own
question with `y`, which ends the session **without** the ending window — so
readings could be lost with no offer to save them. **His ruling: replace it**,
*"with calling the 'Keep what you have measured so far?' chain"*, and his
warning with it: the keys differ between the two modes, so each Abort must use
the chain belonging to ITS mode.

**Fixed in beta.156, and the warning is what shaped the fix:** chartread is told
**`n`** — it leaves its own question and returns to the prompt it came from —
and our ending runs instead. That way this path sends **no mode-specific key of
its own**; `_end_session` delegates to `send_save_partial_and_quit()` or
`abort()`, which already know which mode and which reader they are in. Engine
only; stock chartread's chain is different and works. *(Both readers since
4.3.126: note 2a.)*

**Note 2a · Esc and q on the ORIGINAL chartread are Stop (4.3.126)**

⏳ **Awaiting confirmation.** **Confirmed by:** *nobody yet.* Decided by
Sebastian (Basti), 24 Dec 2026: with the original chartread too, Esc and q lead
to *"Keep what you have measured so far?"*, the same ending as Stop. The rows
below are how it was built.

What was wrong, measured on ArgyllCMS 3.5.0's own `chartread.c` with a
simulated instrument (`native/chartread_helper/tests/stock_chartread_sim.c`),
one good read taken first:

| Where chartread waits | Esc before 4.3.126 | Stop, Save and stop before 4.3.126 |
|---|---|---|
| the menu | *Strip Read Interrupted*; Give Up, Save and stop then sent `d`, which chartread took as "any other key to retry": nothing saved, the session went on | saved |
| a calibration asked for in mid-chart | chartread ended, no question, **the readings were lost** | `d` started the calibration; nothing saved, the session went on |
| *"Seem to have read strip pass …"*, *"very unexpected response"* (only with ArgyllCMS's own warnings switched on) | the same loss | nothing saved, the session went on |
| a misread, a communication or another error (ChromIQ's own windows) | | saved |

**After "Save and stop" there are two outcomes: the file is written, or the
person is told clearly that it is not yet, and what to do.** An ending is a goal
the manager keeps (`MeasureManager._stock_goal`), and every question chartread
prints is answered towards it. That is needed because a strip and a calibration
take time, chartread does not look at the keyboard meanwhile, and it empties its
keyboard buffer at most prompts. So an answer is sent to the prompt that is
there, not to the one that was expected (review of 24 Dec 2026: a swipe that
failed right after "Save and stop" left the session open with nothing saved and
nothing said).

Every question of `chartread.c` 3.5.0 (line numbers from `chartread.c.orig`) and
of its calibration (`instappsup.c`), in both reading modes, for every run type.
Esc, q and Stop send nothing by themselves: they open the ending question.
With nothing read there is no question, and "Discard" is carried out.

| chartread asks or does | Save and stop | Discard and stop | Keep measuring |
|---|---|---|---|
| the menu (1540, 2144), nothing under way | `d`, `y` | Esc, `q` | nothing |
| the menu, a read under way that is then good | the read counts too, `d`, `y` | Esc, `q` | nothing, the read counts |
| … that ends in a misread (1651), a communication error (1670), another error (1716, 2280) | `r`, then the menu's `d`, `y`; no failure window | `q` | nothing, then the usual failure window |
| … that ends in the wrong sensor position (1644, no question) | `d` again if the menu lost it, `y` | Esc, `q` | nothing, then the usual window |
| … that ends in "Seem to have read strip pass …" (1853) or "very unexpected response" (1886); only with ArgyllCMS's own warnings on | `r` (the doubtful strip is not kept), `d`, `y` | `q` | nothing |
| one of those questions, already on screen | `r`, `d`, `y` | `q` | nothing |
| a calibration, wanted or failed ("hit any key to continue / to retry") | **nothing**: "Calibration Required" opens and says why (M-SAVE-NEEDS-CALIBRATION); its Start Calibration sends Return, then `d`, `y`. If it fails the window comes back | Esc | nothing |
| "Done ? … Are you sure" (1593, 2345) | `y` | Esc, and on from the menu | as "Unread patches remain" |
| "Enter patch to go to" (2074) | Return, `d`, `y` | Return, Esc, `q` | nothing |
| "Abort ? - Are you sure" (2295, only for values typed in, `-x`) | `n`, `d`, `y` | `y` | `n` |
| "Please place sheet …", "hit return to continue" and errors on an XY table (395, 1121, 1193) | **not possible**: chartread writes one file, after the last sheet. A window says so (M-SAVE-ONLY-AFTER-LAST-SHEET), the session stays | Esc or `q` | nothing |
| anything else, or no answer | after 30 s without a new question, or after three failed rounds: M-SAVE-NOT-FINISHED says that it is not saved yet and what to do. The session stays, Esc and Stop ask again, and if chartread comes back the save goes on | after 5 s chartread is ended by ChromIQ | |

* **Quitting ChromIQ** asks the same question. Discard closes the app. Save
  closes it only when chartread has ended: where the table says a window opens,
  the quit is called off and that window appears. Before the review ChromIQ
  closed after 20 s, saved or not.
* **ChromIQ never starts a calibration by itself.** The instrument lies on the
  chart, and a calibration on paper would make every later reading wrong.
* **Discard lets chartread close the instrument.** Killing it is the backstop
  after 5 s: on Windows an i1Pro 2 whose reader was killed could not be opened
  again for a while (`ArgyllRunner.end_cleanly`).
* **"Keep measuring" also cancels a save that still waits.** If chartread takes
  up the `d` afterwards, its "Are you sure" is answered with `n`.
* **Esc and Stop while the ending is under way** send nothing and say in the
  status line that ChromIQ is saving.
* **At "Enter patch to go to" every letter is a letter**, q and K included.
* **Quitting while "Calibration Required" is open asks once** (4.3.127). The
  quit closes that window before the main window asks, and until then the
  window took it for its own Cancel and asked a second time, about a reader
  that had already ended. After "Keep measuring" the window comes back, because
  chartread still waits for the calibration. The ending question and the window
  also close by themselves when the measurement ends.
* **A calibration that fails brings "Calibration Required" back** (4.3.127),
  with what chartread reported (M-CAL-FAILED-TRY-AGAIN). chartread asks for the
  position once and then only says "Hit any key to retry", which used to be in
  the log only. This holds for the instruments that have this window at all on
  the original chartread (the ColorMunki / i1Studio); an i1Pro's calibration is
  asked for in the log there, the first time and again.
* **A line that arrives in two pieces is recognised once, as a whole**
  (4.3.127). chartread's prompts end without a newline, so ChromIQ takes 0.15 s
  of silence for the end of a line; on a busy computer that pause can fall
  inside one, for any length of time. A piece that is not a whole prompt now
  waits for its rest, however late it comes. The log shows every piece at once,
  as before.
* **"Nothing was measured" does not depend on one line** (4.3.127). While
  chartread waits for the instrument it prints nothing by itself. If it does,
  without a key that moves in the chart, a reading may be there until a line
  says that it failed, and ending then asks (M-END-UNCOUNTED when nothing has
  been counted).
* **Cancel in "Calibration Required"** asks the ending first when something has
  been read; with nothing read it is as Knut ruled (note 3).
* ChromIQ's own chart-reading engine, the default, is not touched by any of this.

**Gaps that remain.** (1) No saving between the sheets of an XY table: it is not
in chartread. (2) A calibration that never works again means the readings cannot
be saved by chartread; the window says what is needed, there is no other way to
its file. (3) After "Keep measuring" at a question that ChromIQ has no window
for (a calibration without a dial, the two warnings), the question is in the
log only, as before. (4) Not proved: a real instrument, whose scan and
calibration times differ, and Windows, where the keys go to a hidden console
instead of a pty. The XY row is proved with chartread's lines played in, because
the simulated instrument has no table.

`tests/test_4426_stock_ending_matrix.py` (every ending chosen while a read runs,
with scan and calibration time) and `tests/test_4426_stock_esc_keeps_readings.py`
(at each question) count the readings in the file chartread wrote.
`tests/test_4427_stock_leftovers.py` holds the three points of 4.3.127.

**Note 4 · the window could not be reached on the engine at all.** Knut, #130:
*"How can I reach the window during measurement session that have an abort
button?"* He could not, and the answer is not a documentation gap — it was a
defect this table had already declared fixed.

Esc goes out as `{"cmd":"quit"}`; the helper registers that as an abort
(`chromiq_chartread.c:2642`), prints `Abort ? - Are you sure ? [y/n]` and emits
an `abort_confirm` event. **Neither was dispatched on the engine path** —
`_ABORT_CONFIRM_RE` is matched only in `_handle_line`, which is stock chartread's
handler — so nothing appeared on screen and the helper sat at its own prompt
waiting for an answer that could not be given. The same shape as an unmapped key
in `KEY_TO_COMMAND`: an instrument that appears to stop responding.

The consequence for this document is worse than the bug: **the beta.156 fix
recorded in note 2 was never reachable on the engine**, so the row above claimed
a single exit that no user could ever take. Fixed in beta.160 by dispatching the
event, with `tests/test_abort_window_is_reachable.py` holding both readers level
— the stock path working is what hid this.

**Open, and Knut's to rule on:** the window says *"Stop measuring without
saving?"*. That is true on stock chartread, where Yes sends `y` and the readings
are gone. On the engine Yes now routes to *"Keep what you have measured so
far?"*, which **offers** to save — so the question and the outcome disagree on
the default reader. Proposed on the issue rather than changed here, because the
text belongs to §M. *(Since 4.3.126 Yes offers to save with both readers:
note 2a.)*

**Note 3 · the calibration prompt** (`_on_calibration_prompt`) sends `\x1b` for
Cancel, which ends the session before any reading exists. **His ruling:** *"The
calibration prompt's Cancel is ok. Leave it."* Recorded here rather than
pretended away.

## Note 5 — the CR30 calibration window is not an exit, and that is why it is safe

⏳ **Awaiting confirmation.** **Confirmed by:** *nobody yet.*

M-CR30-CALIBRATE opens inside `TabMeasure._on_start`, **before the helper is
started and before anything irreversible has happened** — after the user has
agreed to replace the measurement, and before the run's existing `.ti3` is moved
to `old/`. So its Cancel is not an ending at all: no session exists to end, and
the correct behaviour is a bare `return`. That is exactly why it sits there. One
line later it would be a genuine exit, and a Cancel would have cost the user the
measurement that run was holding for a measurement that never began.

The one thing already done that the Cancel must undo is the armed per-patch
sound (#131: sounds must not be live outside a read).

Verified on screen, 2026-08-29: after Cancel the run's `.ti3` was byte-identical,
`old/` had not grown, no file in the run folder had changed, Start was enabled
again and the session was not live.

## Note 6 — a lost instrument ends through the one exit, and may also be resumed

⏳ **Awaiting confirmation.** **Confirmed by:** *nobody yet.*

When ChromIQ loses contact with a CR30 mid-measurement it does **not** call
`abort()`. `abort()` is a second exit, which §1 forbids, and on any instrument
that is not a CR30 it destroys the session outright, because stock chartread
writes its `.ti3` only on a clean exit. The window's OK therefore routes into
`_end_session(_confirm_end_of_session(...))` like every other ending.

Nothing is at risk either way for a CR30: the helper writes the measurement file
after **every** patch, so a session that dies still has every reading that was
taken.

"Keep measuring" remains offered, and it is honest: the handle to the vanished
instrument is released when contact is lost, so a reconnected instrument can be
opened, and the outstanding patch is armed again. Without both of those the
button would leave a live session with nothing listening — the dead end this
work removed everywhere else.

## Note 7 — the shared disconnect handler now ends through the one exit

⏳ **Awaiting confirmation.** **Confirmed by:** *nobody yet.*

`TabMeasure._on_instrument_disconnected` is the handler for EVERY instrument,
not only the CR30, and it used to call `MeasureManager.abort()` directly. That
is a second exit, which §1 forbids — and on any instrument that is not a CR30 it
**destroyed the session**, because stock chartread writes its `.ti3` only on a
clean exit (CLAUDE.md: *"chartread writes .ti3 ONLY on clean exit — kill = data
loss"*). So the same line made a disconnection survivable for one instrument and
fatal for another.

It now raises the ending window every route shares, and the user chooses. The
instrument-fault sound still plays first, because the window blocks.

**This is a behaviour change for the established instruments** and is recorded
here for that reason: an i1Pro user who unplugs mid-measurement is now offered
Save / Discard / Keep instead of losing the session outright. It is reported as
a change rather than assumed to be wanted.

## Note 8 — what a keystroke at one of OUR windows does, and what the title-bar X means

⏳ **Awaiting confirmation.** **Confirmed by:** *nobody yet.*

Both halves were found by driving the real Start button with a real
`ArgyllRunner` and reading what arrived at the far end of the pipe (round 23,
2026-09-18). Neither was a row in this document, and the tables above list
buttons only, so both are added here.

### 8a · No key pressed at a window ChromIQ raises reaches the instrument

`TabMeasure` installs an **application-wide** event filter while a session is
live, so it is first in line for every keystroke — including one pressed at a
modal window ChromIQ has put in front of the user. It forwarded that key to the
reader and then consumed it.

Measured: with *"Keep what you have measured so far?"* on screen, Escape put
`\x1b` down a real PTY, the runner logged `send_key ESC -> pty OK`, the
reader's own file recorded the byte and the window stayed up. On stock
chartread `\x1b` at a prompt is **give up**, and the `.ti3` is then never
written — so the key the user pressed to dismiss a window offering to save
their work had already thrown it away. Return was consumed too, so the default
button could not be pressed from the keyboard at all.

Nine failure-window slots each removed the filter by hand before showing their
window; `_on_stop`, `_confirm_end_of_session` and
`confirm_quit_during_measurement` did not, and a tenth removal would only leave
the eleventh window to remember. **The filter now asks whether a modal window
is up** (`QApplication.activeModalWidget()`) and, if one is, leaves the key to
that window. Nothing is removed and nothing is put back, so a window closed by
any route — a button, Escape, the title-bar X, `_close_measurement_windows()`,
the application quitting — simply stops being the active modal and forwarding
resumes on its own.

The **CR30 read-failure window is deliberately modeless** and is deliberately
left alone by this: its remedy is to press the button on the instrument, so it
must not stand between the user and that press.

### 8b · A dismissal is a withdrawal, and on these two windows it was the opposite

`unified_measurement_management.md` already rules on what dismissing a window
means, in two places and on three windows: *"Skipping a calibration step is a
positive decision and keeps its own button. Dismissing a window is a
withdrawal"*, and at M-CR30-INSTRUMENT-GONE *"`clickedButton()` is None for the
red traffic light, the Windows X and Esc alike, and ending is the consequential
act, so a dismissal takes the option that changes nothing"*.

**Wrong Strip Read** and **Unexpected Colour Response** did the opposite.
Measured at the far end of the pipe: dismissing either with its own close button
sent `\r`, which is **Use Anyway** — so the two windows whose whole job is to
say *this reading is probably wrong* filed the suspect reading under the
expected strip's name, with no confirmation and nothing in the window warning
anybody.

Applying the rule above: the consequential act on these windows is **filing the
reading**. Retry files nothing and ends nothing (Knut, note 1: Retry here *"is
the same thing as 'Keep measuring'"*), and Give Up ends the session. So a
dismissal is **Retry**, and that is what it now sends.

| Window | Dismissed with the X / Escape | Why |
|---|---|---|
| **Wrong Strip Read** | `space` → Retry | filing the reading is the consequential act |
| **Unexpected Response** | `space` → Retry | same |
| **Strip Read Interrupted** | `\r` → Resume — **unchanged** | Resume files nothing and ends nothing; it was already the option that changes nothing |
| **Patch/Strip Read Failed** | `retry` — **unchanged** | already correct |
| **Instrument Error** | `\r` → Retry — **unchanged** | already correct |
| **Abort?** | `n` — **unchanged** | already correct |

⏳ **Awaiting confirmation (4.3.129): in "Wrong Strip Read" the filled button is Retry.** Return and
Space press it too; until 4.3.128 they pressed Use Anyway, which files the reading under the strip
asked for. The question is on for everybody since 4.3.129 and is almost never a false alarm on a
shuffled chart. Use Anyway stays and needs its own click. "Unexpected Colour Response" is unchanged.
**Confirmed by:** *nobody yet.* Basti approved the change on 2026-12-25.

Nothing was changed on the four windows that were already right, and no window
text was touched: the wording of these windows is §M's and says nothing about
closing them. **Whether the windows should SAY what closing them does is a §M
question and is not decided here.**

## Note 9 — calibrating during a measurement is not an exit, and its failure locks reading

⏳ **Awaiting confirmation.** **Confirmed by:** *nobody yet.*

The behaviour was approved by Knut (#182 5965478577, 5965735823) and Basti
(5965500670); the rows above are how it was built, and this note is what has
not been put to them as rows.

* **Cancel keeps the session.** "Calibration required" sends `\x1b` for Cancel
  (note 3, ruled fine because no reading exists yet). The calibration the user
  asks for comes after readings, so its Cancel is a command of its own,
  `{"cmd":"cal_cancel"}`, which the helper honours only inside that
  calibration. It never sets `_user_quit`, never sends `aborted`, never sets
  `_engine_fatal`, and a session in which the user asked for a calibration is
  never restarted on stock chartread by either fallback.
* **K pressed during a swipe or at a question is held** and sent at the next
  strip or patch prompt; the status line says so. The helper holds it too: the
  request is a flag that only the waiting strip or patch loop acts on, so no
  prompt can read it as an answer (at "Wrong Strip Read" an "any other key"
  would have thrown the reading away).
* **A failure locks reading** until a calibration succeeds, because the
  instrument may now hold a calibration measured off its tile. The window
  offers Try again and Save and stop. Save and stop calls the save chain
  directly, like note 1, rather than raising "Keep what you have measured so
  far?": the user has just been told what is at stake and chose to keep it.
  Stop and Esc still raise the one ending window from the lock.
* **On stock chartread K does nothing** (Basti, 5965500670): a log line, nothing
  forwarded, in both reading modes. This changes what a typed `k` did in stock
  patch-by-patch, where it was Argyll's own calibrate; that one ended the
  program on any non-ok answer, a Cancel included, without writing the `.ti3`.
* **Not for the CR30 and not for whole-sheet readers** (Knut, 5965735823): a log
  line, and the helper ignores the request on those paths too.

## Note 10 — the instrument's button is Retry at Strip Read Failed (B1, 4.3.8)

**Approved by:** Basti, 2026-10-21 (approver while Knut is away), forum 149774.
⏳ **Awaiting confirmation** of the rows as built. **Confirmed by:** *nobody yet.*

After a failed strip the window can be answered from the instrument, so the
user does not have to reach for the computer between two swipes.

* **Two presses.** Press 1 is Retry: the window's own Retry button is clicked,
  so it sends what Retry sends and nothing else. Press 2 is the normal scan
  press of the strip that is armed again. One press cannot do both: the driver
  counts a scan press only after the strip has been re-armed
  (i1pro_imp.c:2994), and a scan must not start before the instrument is
  placed.
* **Where it works.** Only where the driver's switch thread reports a press
  outside a scan: i1Pro, i1Pro 2, i1Pro 3 and 3 Plus (`i1pro3`), ColorMunki. The
  engine's misread event says so (`"button_retry": true`) and only then does
  the window mention the button (M-STRIP-FAILED-BUTTON). Not the DTP20, DTP22,
  DTP41 or SpectroScan (no switch thread; the DTP41 is motorised and the
  SpectroScan reads no strips), not the CR30 (it reads patch by patch, so
  this window is never its window; its own button already takes the
  reading), not the i1iSis (left alone), and not on stock ArgyllCMS chartread.
* **Where it never works.** The engine reports a press (`{"event":"switch"}`)
  only while it waits at the misread prompt (a gate opened around that one
  wait). Never at Wrong Strip Read, Strip Read Interrupted, a calibration, the
  strip menu (where a press is the scan trigger, as always), or Patch Read
  Failed. The app acts on it only while the Strip Read Failed window is open
  and offered the button, so a click and a press can never both be applied.
* **Debounce.** A press within 0.3 s of the window opening is ignored: it is
  the press or release that ended the failed scan, not an answer.
* The press plays no sound (`measurement_window_sounds.md` §4d).

## Note 11 — the pause between pages, and how it meets the ending windows (4.3.10)

⏳ **Awaiting confirmation.** **Confirmed by:** *nobody yet.* (Asked for by
jctay, forum 149802; Basti asked for it as an option on 2026-10-23, as a
review moment also after the last strip of the chart, with a note that comes
and goes, and with nothing extra when that note is switched off.)

* **What holds.** With Preferences ▸ Measurement ▸ *"Pause after each page so
  I can check it"* on, the manager asks the engine at every strip menu to hold
  after that strip (`hold_after`). Once the strip is read and accepted, and the
  engine's own questions about it answered, the engine does not arm the next
  strip: it reports `held` and waits. The Measure tab then decides: a pause
  when the next strip to read is on another page, or after the last strip of
  the chart (or the read that completed it); otherwise it lets the engine go
  at once (`resume`). A question the tab asks about the strip (*Strip may be
  misaligned*, *Was a strip read twice?*, *Strip read quickly*) is answered
  first; its "read it again" answer leaves the hold through the menu as always.
* **The instrument's button cannot start a scan in the hold.** The switch gate
  is open only there and at the misread prompt (note 10); a press is reported,
  the driver counts a scan press only after a strip is armed
  (i1pro_imp.c:2994), so the press that continues is never the press that
  reads. A press within 0.3 s of the pause is ignored (the end of the scan).
* **No second question at the end.** The pause after the last strip is not a
  window and asks nothing: Continue lets the engine go on, and the window that
  already finishes a measurement (*All Strips Read*, or *Some patches are still
  not read*) comes next and keeps its own buttons. A re-read made from that
  pause holds *All Strips Read* back until the pause's own Continue, so the
  finishing window never opens over a strip being read again.
* **Where it is said** (4.3.141; Basti, 2026-12-30). The box on the left of
  the Measure tab names the page, what to do and the strips worth a second
  look, with Continue and Re-read buttons, and stays until the pause ends. It
  takes no keyboard focus, so Return and the space bar continue wherever the
  keyboard is. Open settings close, so that its buttons are there. After the
  last strip it speaks of all pages. The whole list goes to the measurement
  log. The see-through note over the preview and its option *"Show a note when
  it pauses"* are gone; a stored value of the option is ignored. Only the FD-9
  still has a note there, its own.
* **No scan arrow in the pause.** The engine arms no strip while it holds,
  so the preview keeps the page just read on screen (to look it over) with
  no "read this strip" arrow on it, and none on any page turned to by hand.
  After Continue the arrow stays away until the engine has armed the next
  strip, and then appears on that strip, on its page (the preview turns to
  it). A re-read brings it back on the strip being read again. (Basti's
  screenshot, 2026-10-23: the arrow stood on page 1 at the pause.)
* **Where it never holds.** Patch by patch, guided re-measurement, whole-sheet
  readers, the CR30's external values, stock ArgyllCMS chartread, and an engine
  that does not announce `hold_after` in its session start.

## Note 12 — behind the window that finishes a measurement, the reader reads nothing (4.3.10)

⏳ **Awaiting confirmation.** **Confirmed by:** *nobody yet.* (Found in
Basti's ColorMunki hand test of the end-of-chart pause, 2026-10-23, and
reproduced on the replay engine on 4.3.9 and 4.3.10, on screen.)

* **What went wrong.** On a chart whose last unread strip is not its last
  strip (Basti's: A to F, all read but E), the read that completed the chart
  moved the reader on to the next strip, F, which was already read, and the
  engine was armed there while *All Strips Read* was open. A press of the
  instrument's button and a slide behind that window read F again and
  replaced its reading in the `.ti3`. 4.3.9, which has no pause, does the
  same.
* **Where the reader is.** The read that completes the chart leaves the
  reader on the strip just read: no move while the completion window is
  about to open (`MeasureManager._after_a_read`). A read made after that
  window (its Re-read) still moves on to the next strip (Knut, #182
  6154440320).
* **The hold.** When *All Strips Read* (any of its forms) or *Some patches
  are still not read* is about to open, the manager asks the engine to hold
  at the strip it is armed at (`{"cmd":"hold"}`; the engine reports
  `{"event":"held","here":true}`). It is the hold of note 11: the switch
  gate is open, a press is only reported and does nothing, and no reading can
  start. The window's buttons are unchanged: *Go to … Tab*, *Finish* and
  *Close* send `d` as before, which ends the hold and finishes; Stop's
  *Save and stop* is the same two `q`; *Re-read …* and *Keep measuring*
  send `{"cmd":"resume"}`, and the same strip is offered again. A resume is
  never sent after the window's own command, because the engine keeps one
  waiting command and a resume would replace it.
* **`scan_started` means a scan.** The i1Pro and ColorMunki drivers report
  "triggered" after their wait however it ended, a command included, so a
  goto at an armed strip came out as `scan_started` with nothing scanned (the
  line in Basti's log). The engine now reports it only when the wait ended in
  a trigger.
* **Patch by patch too** (agent 33's review, 2026-10-23). On a complete
  chart the patch loop stays armed at a patch (A1 after the last one), and a
  ColorMunki's or i1Pro's button triggers a spot reading exactly as it
  triggers a strip, so a press behind *All Patches Read* read that patch
  again and the autosave wrote it at once (replay engine, 4.3.9 and 4.3.10
  before this). The patch menu now holds the same way (`{"cmd":"hold"}`,
  `{"event":"held","patch":…,"here":true}`, announced as `hold_here_patch`
  in the session start), with the same buttons: *Go to … Tab* and *Finish*
  send `d`, *Re-read Patches* sends `{"cmd":"resume"}` and the same patch is
  offered again.
* **Where it does not hold.** Whole-sheet readers, the CR30's external
  values, stock ArgyllCMS chartread, and an engine that does not announce
  `hold_here` (strips) or `hold_here_patch` (patch by patch) in its session
  start: there the reader stays armed behind the window, as before.

## Note 15 — behind a question about an accepted strip, the reader reads nothing either (4.3.133)

⏳ **Awaiting confirmation.** **Confirmed by:** *nobody yet.* (Found in a
tester's log of a real i1Pro 2 on 4.3.131, 2026-12-28, and reproduced on the
replay engine.)

* **What went wrong.** *Strip Read Quickly* asked about strip C, which was
  read and kept. The engine was already armed at strip D. The tester pressed
  the instrument's button and slid over C again: the engine read that slide as
  strip D, refused it, and a second window opened over the first.
* **The hold.** Every window that asks about a strip or patch that was
  accepted now holds the reader as note 12 does (`{"cmd":"hold"}`, the
  engine's `{"event":"held","here":true}`): *Strip Read Quickly*, *Strip may
  not have been read all the way* (and its two direction windows), *Strip may
  be misaligned* and its family, *Was a strip read twice?*, *Some patches are
  still not read* with its choice of what to read next, *These readings are
  too bright for paper*, and the window Stop opens.
* **When it is sent.** At once when the window opens, also between
  `strip_read` and the `strip_ready` after it: the engine keeps the command
  and holds at that menu before anything can trigger. Not while a command
  that moves the reader is on its way (the engine keeps one waiting command):
  then the strip it moves to is held. Not at a question of the engine's own,
  not in the pause between pages (the engine holds by itself there), and never
  while the second pass of an i1Pro 2 dual strip is due.
* **A press faster than the hold.** The instrument is then scanning already and
  takes no command. The hold is taken back (`resume` in its place) and sent
  again at the next strip while the window is still open, so it can never stop
  the reader after the window has closed.
* **In a pause made with the instrument's button** the engine holds already:
  nothing is sent, and the pause is still there when the window closes.
* **How it ends.** However the window closes. *Re-read Strip* sends its own
  `goto`, which the hold takes: the strip is offered, nothing else is armed in
  between. *Continue Anyway*, Escape and the close button send `resume`: the
  strip that was next is offered. An ending (*Save and stop*, *Discard and
  stop*, closing ChromIQ) sends its own keys as before. When the measurement
  ended by itself nothing is sent. Windows that follow each other or nest hold
  together; the last one to close lets the reader go.
* **The strip offered again** after such a hold is the same offer, not news:
  it does not announce the end of the chart and does not move a guided
  refinement on.
* **A press meanwhile** reads nothing and does not answer the window. The
  status line and the Measure log say so (M-PRESS-BEHIND-WINDOW).
* **Not held, because the reader is wanted there:** *Calibration Complete* and
  *Instrument in Wrong Position*. The strip on offer is the one they ask for.
* **An engine without the hold** (a session that does not announce
  `hold_here`, ArgyllCMS's own `chartread`) behaves as before.

## Note 16: "All Strips Read" never over another question, and not after the end (4.3.134)

⏳ **Awaiting confirmation.** **Confirmed by:** *nobody yet.* (Found in the
review of 4.3.134, 2026-12-28, and reproduced with both readers.)

* **What went wrong.** The window opens half a second after the last reading,
  so that its sound does not cover the reading's own. Whoever pressed Stop or
  Esc in that half second got it on top of *Keep what you have measured so
  far?*. After *Save and stop* or *Discard and stop* it opened for a
  measurement that was over, and its buttons sent `d` to a reader that was
  gone.
* **Over a question it waits.** This holds for every form of the window (*All
  Strips Read*, *All Patches Read*, *Re-measurement Complete*, *Calibration
  Measurement Complete*, the verification's, the averaging one) and for *Some
  patches are still not read*. The window follows once the question is
  answered, its answer has been acted on, and the measurement goes on
  (*Keep measuring*). The reader holds
  meanwhile (note 12).
* **An ending on its way counts as a question.** Until the reader has gone, the
  window waits. If a *Save and stop* is called off, the window comes. A `d`
  pressed in that half second counts for 3 seconds at most: on a complete
  chart it ends the reader without a question.
* **After an ending it does not come**, however the measurement ended. The
  reader is let go once all the same. What the end of a measurement says and
  asks stays as it was: the averaging choice is asked in *Measurement
  Complete*, and a refinement's note about the profile, which the window would
  have carried, is shown on its own.

| Route to the window | Reader running, session live as it opens | Now |
|---|---|---|
| ChromIQ's reader or ArgyllCMS's `chartread`: strips, single patches, a resumed chart, a refinement's strips or patches, an averaging set, a verification, a calibration, Guided and Manual | yes, both | as above |
| The pause after the last strip | yes, both (it comes after Continue) | as above |
| Held back by *Strip Read Quickly*, *Strip Read Failed*, the ruler check, *Was a strip read twice?* or *These readings are too bright for paper* | yes, both | as above |
| The i1iO table and the i1iSis | no: they have let go by then | unchanged, they open it themselves and never wait |
| Whole sheets in one go (SpectroScan and the like), the FD-9 | they never open it | unchanged |

Code: `TabMeasure._show_all_stripes_done_while_held`,
`_finishing_window_waits`, `MeasureManager.ending_under_way`; tests:
`tests/test_4434_all_read_never_over_a_question.py`.

## Note 13 — double and triple presses of the instrument's button (4.3.14)

⏳ **Awaiting confirmation.** **Confirmed by:** *nobody yet.* (Basti approved the feature on 2026-10-25, after jctay's forum post 149841; the details below are ours.)

Preferences ▸ Measurement ▸ *Instrument button shortcuts*, **off by default**. Off, the engine is started exactly as before (no `--gestures`) and nothing in this note applies: note 10 and note 11 stand as written.

* **Which instruments.** The i1Pro, i1Pro 2, i1Pro 3 and 3 Plus and the ColorMunki / i1Studio / ColorChecker Studio: the drivers whose switch thread reports every press (`cq_button_retry_ok`). The engine checks the connected model itself and announces `{"event":"gestures","active":…}`; for every other instrument (CR30, DTP, SpectroScan, i1iSis) nothing changes, and Preferences greys the section out for the instrument it knows about.
* **What the engine counts.** Every press from the trigger of a waiting strip or patch until its reading is decided, and every press while the switch gate is open (the misread prompt and the holds). Presses each within the wait (0.30 to 1.50 s, default 0.60 s) form one group. 2 or 3 presses with an action are a gesture; one press, or a group with no action, is exactly what one press does today, after the wait.
* **A gesture is never a reading.** At a waiting strip, a quick tap starts a scan that ends too short; if presses follow within the wait, no failure is reported, nothing is written, and the engine holds (as `{"cmd":"hold"}` does) for the app's command. A scan longer than 2 s from its trigger was a real attempt and is never waited on; a strip that reads is a strip, whatever was pressed during it. Patch by patch the reading the first press made is held for the wait and dropped if presses follow.
* **What a gesture sends.** One strip / patch back, forward, next unread: the keys ←, →, N send (`back`, `forward`, `next_unread`), from the hold. At *Strip Read Failed*: the window closes as Skip Strip does (`ok`, then the move). Pause / continue: the engine stays in the hold; one press, Return or space, or the same gesture goes on (`resume`, the same strip or patch again). In a pause (the pause between pages, or one a shortcut made) Pause / continue goes on, as Continue does, and the moves act from the strip the pause is at, as the arrow keys and N do there (Basti, 2026-10-25).
* **Where it never acts.** During a real scan, a calibration, behind a window that finishes the measurement (the hold that window asked for drops it), and on stock ArgyllCMS chartread.
* **What the user sees.** The Measure tab's status line and the log (M-GESTURE-STATUS): "Double press: back to strip B", "... back to patch C4". No sound (`measurement_window_sounds.md` §4f).
* **Try it.** Preferences' own area opens the instrument through the engine (`--button-test`), takes the instrument lease (`BUTTON_TRY`), refuses while anything reads, reads and writes nothing, and lets the instrument go on Stop and however the dialog closes.



## Note 14 — Discard and stop while an i1Pro 2 dual strip waits for its press (4.3.72)

✅ **Confirmed.** **Confirmed by:** Sebastian (Basti), 2026-11-29 (*"yes to both"*:
the first Discard and stop in the press wait waits for that one press, a second one still
kills; and the same hold after an accepted first pass). This changes the
Discard and stop row of Table 1 in one state only, and is reported as such
(docs/design/i1pro2_dual_scan.md section 21).

While the engine waits for the press of a hand dual strip (its second pass, or
the one press after a refused first pass), the instrument's ruler stream is open
and only that press closes it; a kill then left a tester's i1Pro 2 answering
nothing until it was unplugged. So in that state **Discard and stop sends what
Save and stop sends** (`send_save_partial_and_quit()`): the engine keeps the
request until the press (M-DUAL-PRESS-TO-END), then ends, and the session keeps
nothing all the same (`_discard_chosen`, `MeasurementSession.finish()`). Once
per wait: a second Discard and stop is the kill of Table 1, so an engine that no
longer answers can always be ended. Save and stop and End measurement in that
state reach the engine as before; the engine keeps them until the press too.
Everywhere else Table 1 is unchanged.

## FD-9 multi-page sheet handoff

### ⏳ Awaiting confirmation

**Confirmed by:** *nobody yet.*

The FD-9 adapter uses the existing page-pause panel between physical sheets.
M-FD9-NEXT-PAGE asks the operator to fully remove the ejected sheet and prepare
the named next page. It is queued automatically, without Continue. The worker
opens a new connection and waits read-only for mechanism 2 and paper 0, observed
when the old sheet clears the exit sensor. Only then does it read the model and
prepare insertion. The shared panel closes when the insertion prompt appears;
its Continue, reread and help buttons are hidden during this notice and restored
afterward. It never calls chartread's goto or resume commands.
Stop and quit still use the shared Save/Discard/Keep ending. A stopped wait or
failure on a later page keeps the verified prefix from earlier pages; Resume
skips complete pages and measures the remaining whole-row suffix of the first
incomplete sheet. No new home, eject or reset command is introduced.

A two-page, 2,040-patch M0 run on 2026-11-03 passed automatic exit-sensor
clearance and second-sheet insertion on one owned FD-9. Stop during this wait
is covered by synthetic tests; no physical stop during the new wait was tested.

## The i1Pro 2 lights (Beta) at every ending

### ⏳ Awaiting confirmation

**Confirmed by:** *nobody yet.*

With Preferences > Beta "X-Rite i1Pro 2: white light while the instrument
waits for you (beta)" ON, and only while the engine reports
`{"event":"lights","active":true}` for the session (a real i1Pro 2, reflective
strip or patch-by-patch reading), every ending switches the instrument's
lights off before the reader is gone. With the option OFF, or for any other
instrument, every row of Table 1 is unchanged.

| ending | what changes with the lights in use |
|---|---|
| Save and stop, Esc / quit, a finished chart, an error the reader closes on (`it->del`) | the close sends the immediate "off" first (`del_i1proimp`) |
| Discard and stop, declining to measure, a lost instrument (`abort()`) | instead of the kill, `{"cmd":"lights_off_exit"}`: the reader switches the lights off at its next poll (within 100 ms while it waits for the button) and then ends itself exactly as the kill would (SIGKILL; on Windows TerminateProcess with Qt's kill code), writing nothing. The kill follows after 1 s regardless, bound to that one process |
| the app quits mid-measurement (`ArgyllRunner.cleanup`) | the same command, after the runner's signals are disconnected; it waits up to 1 s, then kills as before |
| ChromIQ's end of stdin (ChromIQ crashed) | the reader switches the lights off at its next poll; the exit guard ends it 1.5 s later as before |
| an `error()` exit inside the reader | the lights go off on the way out (`atexit`, main thread only) |
| a signal, or the exit guard's `_exit` on a stuck close | nothing can be sent; the lights may stay white until the instrument is unplugged |

What this does not change: the session's verdict, the files kept or
discarded, and `ended_by_the_user()`; the process still ends without writing.
Built and tested on 2026-11-13 without an i1Pro 2 (fake USB layer and replay
instrument); nobody has confirmed it on hardware.

### ⏳ Awaiting confirmation: the endings that may leave the lights on

**Confirmed by:** *nobody yet.*

The last two rows above can leave the white light on, and so can a helper
crash or a kill the helper did not answer. With the option ON, ChromIQ keeps a
small marker for that (`core/i1pro2_lights_marker.py`, in ChromIQ's settings
folder beside the presets, or beside `CHROMIQ_SETTINGS_FILE` when that is set;
it holds the instrument type and a time):

| what happens | the marker |
|---|---|
| the engine reports `{"event":"lights","active":true}` (the white light is on) | written |
| `{"event":"lights","state":"off"}` (lights_off / lights_off_exit, ChromIQ's end of stdin, an `error()` exit) | removed |
| the helper exits normally (code 0 or 1): its close switched the lights off | removed |
| the app quits mid-measurement and the helper answers lights_off_exit with "off" | removed |
| a crash, the 1 s backstop kill, the exit guard (code 4), a signal, a failed light request | kept |
| `{"event":"lights","state":"unknown"}` (2026-11-13: the off could not be confirmed, a trigger was still pending or the off failed) | kept |

At the next Start of a chart for the i1Pro family with the option on and the
marker there, ChromIQ asks M-I1PRO2-LIGHTS-LEFT-ON (unified measurement
management §M-PROPOSED) before anything is armed, archived or connected:
Continue removes the marker and starts; Cancel keeps it and starts nothing.
With the option OFF the marker is never written or read, and the window
cannot appear; a chart for any other instrument never shows it.

## Note 14: Esc and the close button after a reading (4.3.129)

⏳ **Awaiting confirmation.** **Confirmed by:** *nobody yet.* (The three rules
were approved by the owner, Basti, on 25 Dec 2026: "yes to the esc suggestion,
usual workflow". What awaits confirmation is the behaviour as built.)

With "Enable measurement averaging" on. The title bar's close button does the
same as Esc everywhere below. Return presses the filled button, as since 4.3.128.

| Window | Before | Now |
|---|---|---|
| *All Strips Read*, one read or a set | ended the read; averaged the set and went on, or went to the profile tab | back to the measurement, which is still open, exactly as *Re-read Individual Strips*. Nothing is sent, ended, averaged or built |
| *Measurement Complete* with several reads | "Use last read only" | nothing. There is no later place to average saved reads, so the choice is made here |
| *Measurement Complete* with one read | "Go to … Tab" | Close: the reading is kept, nothing is built, the tab stays |

* **The question comes again.** Once the measurement is ended (`d`, or Stop and
  *Save and stop*), *Measurement Complete* asks the same choice.
* **Nobody is trapped.** Quitting ChromIQ closes *Measurement Complete* with
  several reads too, and so does ChromIQ itself. That is Close: the last read is
  the run's measurement, every read stays in `reads/`, nothing is built.
* **The other endings were like this already.** With averaging off, and for a
  verification, a calibration and a guided re-measurement, Esc in the finishing
  window goes back to the measurement. (Patch by patch with averaging on uses the
  same window as strip by strip.) The i1iO table and the
  i1iSis drive have let go when their window opens: there Esc is Close.

Code: `TabMeasure._show_all_stripes_averaging_dialog`, `_show_completion_dialog`,
`_WaitsForAChoice`; tests: `tests/test_4429_escape_after_a_reading.py`.

## The i1Pro 2 lights' two choices (Beta, 2026-11-13)

### ⏳ Awaiting confirmation

**Confirmed by:** *nobody yet.*

Inside the same option, two Preferences choices for the i1Pro 2 only
(`i1pro2_lights_signals`, default on when the option is first switched on;
`i1pro2_lights_during_reading`, default off). With both at "as in ChromIQ
4.3.33" the instrument receives byte for byte what 4.3.33 sent
(`tests/test_i1pro2_lights_modes.py` against a trace of the 4.3.33 driver), and
every ending above is unchanged. With either choice, the endings are the same
rows: the close still sends the immediate off, the marker is kept or removed
exactly as above; when the engine cannot confirm the off it says
`{"event":"lights","state":"unknown"}`, the marker is kept and the Measure log
says so in one line. The new programs were recorded on firmware 634 and go to
any i1Pro 2 the lights accept, like 4.3.33's; the engine reports the firmware
and the log names it. "Left on during a reading" still sends the off before
the first reading after connecting when no calibration was needed (the steady
white of the open is playing). Programs and their
moments: `measurement_window_sounds.md` §4h. Built and tested on 2026-11-13
without an i1Pro 2; nobody has confirmed it on hardware.

## The i1Pro 3 lights (Beta) at every ending

### ⏳ Awaiting confirmation

**Confirmed by:** *nobody yet.*

The same option also covers the i1Pro 3 (2026-11-13, from one user's
recording of i1Profiler 3.8.5; the engine reports
`{"event":"lights","active":true,"instrument":"i1pro3"}`). Every ending in the
table above behaves the same, with ArgyllCMS's own off (`00`, the bytes it
sends at every open) instead of the i1Pro 2's off. Two differences: between
measurements the i1Pro 3 shows i1Profiler's recorded patterns (after a
successful calibration, after a reading, after a reading the instrument could
not take), and the "lights may still be on" marker and its replug window
(M-I1PRO2-LIGHTS-LEFT-ON) stay the i1Pro 2's alone: their reason is
ArgyllCMS's note about the i1Pro 2's start-up, and Argyll's i1Pro 3 open reads
the instrument's memory and then switches the lights off itself. Built and
tested on 2026-11-13 without an i1Pro 3 (fake USB layer); nobody has confirmed
it on hardware.

## The lights' two choices on an i1Pro 3 (Beta, 2026-11-14)

### ⏳ Awaiting confirmation

**Confirmed by:** *nobody yet.*

The two Preferences choices of the option (now labelled "What the lights
show" and "During a reading", same settings keys) apply to the i1Pro 3 and
i1Pro 3 Plus too. With "Ready light; the instrument's own green / red (i1Pro 3)" and "Off
during a reading (the cautious choice)" the i1Pro 3 receives
byte for byte what 4.3.34 sent (`tests/test_i1pro3_lights_modes.py` against a
trace of the 4.3.34 driver), and the i1Pro 2 receives what 4.3.34 sent in all
four combinations. Every ending above is unchanged, with one addition: the
engine now reports `{"event":"lights","state":"unknown"}` for an i1Pro 3 too
when its off could not be confirmed (with "Left on during a reading" a pattern
can still play when a trigger was pending at the close); the Measure log says
so in one line and asks for nothing at the next Start, because Argyll's open
switches an i1Pro 3's lights off itself (no marker, no replug window). The
engine reports the i1Pro 3's firmware; the log names it with either new choice.
Patterns and their moments: `measurement_window_sounds.md` §4i. Built and
tested on 2026-11-14 without an i1Pro 3; nobody has confirmed it on hardware.

## The ruler check's question (Beta, 2026-11-14)

### ⏳ Awaiting confirmation

**Confirmed by:** *nobody yet.*

With Preferences ▸ Beta ▸ the ruler check on, the Measure tab can ask one more
question about an accepted strip, *"Strip {strip} may not have been read all
the way"* (M-STRIP-RULER-NOT-COVERED, `TabMeasure._prompt_ruler_not_covered`),
beside *Strip may be misaligned*, *Was a strip read twice?* and *Strip read
quickly*, and never together with one of them for the same strip (those win;
`TabMeasure._strip_verdict`). It is not an exit and ends nothing:

| answer | what is sent to the engine | the strip |
|---|---|---|
| Re-read Strip (the default) | `{"cmd":"goto","strip":"<strip>"}` (`MeasureManager.goto_strip`), as *Strip read quickly*'s Re-read Strip | read again; the next swipe replaces this reading; "Strip read OK" is not printed for it |
| Continue Anyway | nothing | kept, and the reader goes on as it would have |
| Escape or the title-bar X | nothing | kept, exactly as Continue Anyway (as *Strip read quickly*); since 4.3.40 written into the diagnostics file as "closed", and on the direction windows (M-STRIP-RULER-DIRECTION, M-STRIP-RULER-DIRECTION-COLOURS) not taken as an answer about how the sheet lies: only Continue Anyway on M-STRIP-RULER-DIRECTION tells the check that |

While the window is open the engine is at its strip menu and holds there
(since 4.3.133, note 15; before, it held nothing of its own), the window's nested event loop holds back the "All Strips Read"
window as for *Strip read quickly* (`_pace_prompt_open`), and a key pressed at
the window stays with the window (note 8a). The answer is written into the
measurement's ruler diagnostics file.

### ⏳ Awaiting confirmation: the i1Pro 2 has the ruler check again (4.3.38)

**Confirmed by:** *nobody yet.*

ChromIQ 4.3.36 and 4.3.37 paused the ruler check for the i1Pro 2 in the helper
(`cq_beta_pause.h`); 4.3.38 removes the pause. An i1Pro 2 is armed exactly as
in 4.3.35 (`cq_ruler_for_session` is 4.3.35's line for line): the two ruler
bits in the lit scan's measure command, the 0x85 reader, check only, never
0xD7, nothing written into the instrument's memory, and the strip read the
usual way when the ruler data is missing or late. The question about a strip
that may have been saved back to front (M-STRIP-RULER-DIRECTION) is asked for
the i1Pro 2 too, by the same rule as for the i1Pro 3.

With the lights on as well, the lights' hold before a trigger (rule B) comes
before the ruler's reader starts (`i1pro_trigger_one_measure`: the lights'
hook first, the ruler's bits and reader after), so the hold does not cut the
ruler's stream short, and the ruler sends no light write and no other write
during a reading (rule A). Proved on the fake USB layer for the lights off
and on with the ruler off and on (`tests/test_ruler_scan_trace.py`, the
`combo_*` lives), not yet on a real i1Pro 2.

## The X-Rite i1iO table (Beta, built job side only, 2026-11-17)

### ⏳ Awaiting confirmation: how a table session ends

**Confirmed by:** *nobody yet.*

Built in `workflow/i1io/table/job.py` (no window yet: the window is the next
build step) and proved on the simulators only, never on a table. Nothing in
the app reaches it. The table session ends through the EXISTING single exit
and the existing file states; what is new is only what follows from a
measuring instrument that moves.

| Situation | Ending (existing) | What happens to the `.ti3` |
|---|---|---|
| this session read nothing | M-END-EMPTY, no question | nothing written |
| it read something | **M-END**: Save and stop / Keep measuring / Discard and stop, no button pre-selected | as below |
| Save and stop, every patch of every page read | the measurement is COMPLETE (§3a, by location) | written as the run's `.ti3`, guarded as every measurement (`MeasurementSession`: the earlier file copied to `old/`, C₀ → C judged, §2a, §3b) |
| Save and stop, patches missing | PARTIAL (`0 < C < A`): the unread patches are absent | written; Refine / resume completes it later, reading only the missing patches |
| Discard and stop | nothing from the session | nothing written; the table's own session folder (its log and raw readings) stays in the run, marked as discarded, never used again; an earlier interrupted session this one completed is discarded with it (rule 6) |
| Keep measuring | the session continues | nothing written |
| the window's Esc or X on the ending | a withdrawal (note 8b): the option that changes nothing | nothing written, nothing discarded, **nothing moves**; the ending can be asked again |

Proposed rules new to this document:

1. **Nothing moves inside an ending.** The arm is held where it last read
   (motors holding). After Save and stop or Discard and stop it goes home only
   by its own step, which asks the hands-off confirmation first; Keep measuring
   reads on only after that confirmation too. A dismissed ending never resumes
   movement.
2. **After any stop or failure inside a row** (Stop between patches, a failed
   row, a declined move), the next movement asks the hands-off confirmation
   again (the safety review of 2026-11-17).
3. **Never over another measurement.** Save does not replace a measurement the
   run already holds, except the partial measurement this session completes;
   any other existing file must be dealt with by the Start rules of §5 of
   `unified_measurement_management.md` before the table starts.
4. **An interrupted session** (a crash, a logout, a power cut: readings on disk
   and no ending) is reported at the next Start, with a pending strip-move
   marker if one was left; the person may complete it (its readings count, only
   the rest is read) or discard it (its folder stays, marked).
5. A discarded session folder may later be moved to `old/i1io-table/<stamp>/`;
   ChromIQ never deletes it. A folder that still holds an unacknowledged
   pending strip-move marker is not moved, so the next Start still asks for the
   table to be switched off and on first.
6. **Discard after completing an interrupted session.** The ending counts the
   readings of an interrupted session this one completed together with its own
   (one measurement). Discard and stop drops that whole measurement: both
   sessions are marked discarded, both folders stay, nothing is deleted, and the
   result names every session that was set to discarded. Save and stop marks
   both as saved, so neither is offered as interrupted again.

### ⏳ Awaiting confirmation: the table's question whether the right sheet lies there (2026-11-25)

**Confirmed by:** *nobody yet.* The row identity check (`i1io_table_support.md`, the new chart
layout) asks M-I1IO-DRIVE-OTHER-PIECE (a chart of one page: M-I1IO-DRIVE-OTHER-SHEET; a chart in
pieces: M-I1IO-DRIVE-OTHER-OF-PIECES, with the same endings) at a row's
end, in both modes, at most once per page; the arm is held, nothing is sent for it. While it is
open no file of the row's values stands on the disk (its raw readings do).

| answer | what it does |
|---|---|
| It is the right sheet, and it was not moved | the row counts as read, as it was read; the next movement is preceded by the hands-off GO (with the guidance off: by the countdown), as after a failed row |
| The same answer, Stop pressed while the question was open | the same: the row is kept; then the stop's own page, before anything moves; “Next step” brings the arm home and asks for new aims |
| Stop alone | leaves the question open |
| End measurement (the footer's button; the question itself has one answer), the window closed, Esc, a lost link | the question is withdrawn, the row is dropped (nothing of it is kept anywhere, nor of earlier attempts of it in this sitting), then the existing ending: Save and stop, Discard and stop, Keep measuring. Save keeps the rows read before. Keep measuring brings the arm home, asks for the sheet and for new aims, then offers the dropped row as a row read again; Continue opens on the first unread row |
| the app killed, a crash | nothing of the row is kept; the next START removes what may stand there without the row's record, and empties the row's earlier attempts of that sitting, as if the answer had been no |

The aims from before the question are used for no row after it unless the answer is "right" without
a Stop (safety review, 2026-11-25, B1): the text asks to look without moving the sheet, and says that
the right sheet is laid after the arm has gone home. The same holds for every row the check dropped, however it ended (refused as read beside its place,
a reading that failed, Stop): "End this step" and then “Next step” bring the arm home, ask for new aims
and read that row first (M-I1IO-DRIVE-ROW-AIM-AGAIN, -PIECE); so does Back at the hands-off question
after "read it again", and Stop pressed on that page. Read again and patch by patch after "Go", and
Skip, keep the aims.

The ending after it names the strips read before the question that could not be judged
(M-I1IO-DRIVE-ROWS-NOT-JUDGED) and says they could be from the wrong sheet; they stay, nothing is
deleted without the person. The app log has the same list.

The same rule for the page between two pages or pieces (M-I1IO-DRIVE-NEXT-PAGE, -NEXT-PIECE;
coordinator's ruling, 25 November 2026): its one answer is Go on. End measurement is the footer's,
where it is on every page of the window; it was there twice until then. What it does is unchanged
(the ending M-I1IO-DRIVE-END).

### ⏳ Awaiting confirmation: Return and Enter in the table's pop-ups (item 80)

**Confirmed by:** *nobody yet.* **Decided by Basti, 27 Nov 2026** ("just allow it like for
everything else"), after he was told why the pop-ups had no default button.

The table's pop-ups (guidance off) take the keys as every other ChromIQ dialog: Return and Enter
press the answer filled in the accent (also Save and stop on M-END, as on the hand path), nothing
on a page without one (the countdown, whose only button is Stop) or while that answer cannot be
pressed yet; a held key counts once (its auto-repeat answers nothing, and a key still held when
the next page appears does not answer it); Space presses only a button the person moved the focus to; Esc and the close box are
a withdrawal, as before, never an answer that leads to a move. The panel (guidance on) has no
default button, as the Measure tab has none. Detail: `i1io_table_support.md`, condition 4.

### ⏳ Awaiting confirmation: an aiming page of the i1iO table has no End measurement button (2026-12-22)

**Confirmed by:** *nobody yet.* **Decided by Basti, 22 Dec 2026** (the footer's "End measurement"
and "Report a problem" on the aiming pages were for the early betas). This is an exception, for
the aiming pages only, to "End measurement is the footer's, where it is on every page of the
window" above. Nothing moves while an aiming page is open. Every other page keeps its footer.
Detail: `i1io_table_support.md`, "the small aiming window";
`tests/i1io_table/test_4419_small_aim_window.py`.

| On an aiming page | what it does |
|---|---|
| Aimed (also Return, Enter, the instrument's button) | the point is taken; the next question follows |
| Sheet not moved / Piece not moved (only when it is offered) | the last measurement's aiming points are checked, then used |
| End this step | the aims so far are given up; the next page offers End measurement |
| The window's close box, Esc | what the footer's End measurement did: the question is withdrawn with its own "no", nothing is moved, the report about the step is asked as after every step that was left, then the ending: when the measurement holds readings (a row the page check has not vouched for is dropped, as before): Save and stop, Discard and stop or Keep measuring; when it holds none: no question, the way home is offered |

### ⏳ Awaiting confirmation: every table ending leaves a table the next START can take (2026-11-21)

**Confirmed by:** *nobody yet.* The owner, 2026-11-21: *"remember that driving the table should
work without involving i1profiler"*. Detail in `i1io_table_support.md`, section "the table
without i1Profiler".

| Ending of a table sitting | Sent at the end | The table left | The next START |
|---|---|---|---|
| Save / Discard / nothing read, then "Bring the arm home" | s0 p0 [way home] i1 s0 f0 f4 f4 p0 | arm home, mode off | nothing to do |
| the same, "Not now" then Close; "Leave it there" after a Stop | nothing | arm where it was, aiming mode on | hands-off question, then the arm home and the mode ended |
| the window's close or the app's quit while the table is open | the ending is asked first (unchanged); then as the answers above | as above | as above |
| the app killed, a crash, a power cut | nothing | as it was; the in-use marker asks "switched off and on" | the start-up (511800 or 111800), then the mode ended |
| a fault: status, refusal, no answer, a move outside its time | nothing | not known | the power switch if a move may wait, then the start-up brings the arm home |
| the USB link lost | nothing | not known | the power switch, then START (the same) |

No ending asks for i1Profiler. f0 is never sent with the arm out (not recorded).

## Note 17: Keep M0 Only (2026-12-28)

⏳ **Awaiting confirmation.** **Confirmed by:** *nobody yet.*

* Only in an i1Pro 2 dual scan by hand, and only from the second refusal `uv_pass_not_lined_up` on the
  same strip. Retry stays the filled button. Esc, the X and the instrument's button do what they did.
* After any other failure the reading program takes `keep_m0` as a Retry, so a strip whose first pass
  was not good is never filed this way.
* Nothing ends: the strip counts as read, with M0, and the measurement goes on.
* A strip that already has M1 and M2 (it is being read again) would lose them. The window then says so before
  the choice, and that Skip Strip (`r`, then `f`, as always) leaves the earlier readings as they are.
  Detail: `i1pro2_dual_scan.md`, section 31.5.

## Note 18: going on after Esc ends nothing (4.3.140)

### ⏳ Awaiting confirmation

**Confirmed by:** *nobody yet.*

On ChromIQ's engine, Esc and q go out before anybody has been asked, and ChromIQ notes at that moment
that the person ends the measurement (`MeasureManager._user_quit`). The note used to stay when the
person then chose to go on. Until the measurement ended, a calibration that failed got neither a
retry nor a window while the reader waited for an answer, a refused first pass of a dual scan opened
"Strip Read Failed" (and sounded twice), and a reader that died was not replaced.

Every answer that goes on now takes the note back (`MeasureManager.measuring_goes_on`), and sends
nothing more than before:

| Window | Answers that go on |
|---|---|
| Strip Read Interrupted | Resume; the X or Esc; Give Up, then Keep measuring |
| Abort? | No; the X or Esc; Yes, then Keep measuring |
| Keep what you have measured so far? | Keep measuring; the X or Esc |
| A failure window | Retry, Use Anyway, Skip Strip, Keep M0 Only |

The note stays with Save and stop, Discard and stop, a measurement the reader has ended ("aborted")
and when ChromIQ closes. Tests: `tests/test_4440_going_on_after_esc.py`.

## Note 19: Space reads the waiting patch (4.3.140)

### ⏳ Awaiting confirmation

**Confirmed by:** *nobody yet.*

Patch by patch the log offers "<return> or <space> to read". On ChromIQ's engine Space went out as
`retry` (`KEY_TO_COMMAND`), which a waiting patch has no use for, so nothing was read. Stock
chartread gets a real space and always read.

| When | Space |
|---|---|
| ChromIQ's engine, a patch is waiting (`MeasureManager.patch_wait` = "waits") | `{"cmd":"read"}`, the same as Return |
| the key is held down | reads one patch; the repeats are dropped |
| pressed while a patch is being read, also when the instrument's button started it | dropped, so it cannot answer the next question. The reading ends at the next patch, a question, an error or the end |
| a failure question, a calibration, a strip | unchanged: `retry` |
| another window is in front, Help for example | reads nothing; the key goes to that window |
| the focus is on a button, a box, a list or a number field | the control gets the key: a focused Stop is pressed, a focused box is ticked. Nothing is read |
| after Stop and "Keep measuring" (every answer that goes on) | the focus goes from Stop back to the log, so Space reads again |
| stock chartread | unchanged: a real space |
| CR30; the i1iO table and the i1iSis | unchanged: ways of their own |

Return had the same gap and follows three of these rows, patch by patch on ChromIQ's engine: held
down it reads one patch, pressed during a reading it is dropped, and with another window in front it
goes to that window. On strips, on stock chartread and for every other key nothing changes: F, B, N,
a jump and Return on strips still go to the reader with Help in front, and F, B and N pressed during
a reading move the reader after it, as before.

`KEY_TO_COMMAND` stays as it is, and `retry` never starts a reading. The same for profiling,
verification and calibration runs. Tests: `tests/test_4440_space_reads_the_waiting_patch.py`.

---

## Quit on a Mac over an open window (4.3.140)

⏳ **Awaiting confirmation.** **Confirmed by:** *nobody yet.*

**Nothing about a running measurement changes.** macOS does nothing at all on
Quit in the app menu, on ⌘Q and on Quit in the Dock while a modal window is open,
unless that window allows it. Until 4.3.139 no window did ("Prepare black and
white pictures" was the first one). While ChromIQ is at work
(`MainWindow.quit_must_wait`: a measurement or a session of an instrument ChromIQ
drives, readings being averaged, a tool of ArgyllCMS, a chart being laid out, a
build with the profile engine) nothing gives way, not even an (i). With no window open Quit is what it
was: the ending asks "Keep what you have measured so far?".

At other times Quit closes these windows, one at a time, the front one first.
The code that opened a window goes on before the next one closes, and the main
window comes last, with its own questions (`core.macos_quit.Leaving`):

| Window | Quit |
|---|---|
| an (i), a message with nothing but OK; not a message opened from Print or Measure, because some of those go on to print or to measure | closes it |
| Profile Built, Black and White Profile Built, Calibration Applied, Calibration File Created, the result of a profile check, the notices about a duplicated run and about a loaded chart, "Update available", "ArgyllCMS Not Found", the 3D views, the inspectors of a profile and of a measurement | closes it |
| Preferences, the other windows of the Tools menu, soft proof, Measurement Report, limits, reference values | closes it while nothing in it was pressed or typed since it opened (tabs, scroll bars and an (i) do not count) and it is not at work; else nothing happens, as before |
| the patch set editor | its own question about unsaved changes comes first; "Keep editing" keeps ChromIQ open |
| Prepare black and white pictures | as since 4.3.139 (`black_and_white_mode.md`) |
| Read single patches; every question with more than one answer; a name or a file being asked for; windows that show progress; the windows of a measurement | nothing happens, as before |

Quit is given up when a window says no, when another window comes up in between,
or when work begins behind a closed window. ChromIQ then stays open. Windows and
Linux are unchanged.
