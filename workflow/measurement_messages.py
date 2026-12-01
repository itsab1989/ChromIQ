"""The approved message catalogue — §M of the Unified Measurement Management
model, transcribed and used verbatim.

Knut, #130 beta.125: *"Only approved message text shall be used in any of the
windows. Verify that ALL message windows in the code for the Measurement
Management model conforms with the defined and reviewed Unified Measurement
Management model."*

He was right to ask. The first implementation wrote its own sentences —
better ones in places, but not the reviewed ones — and there was no way to
check the difference short of reading both documents side by side. So the
catalogue now lives **here**, once, and every window takes its text from it.
`tests/test_message_catalogue.py` parses §M out of
`docs/design/unified_measurement_management.md` and fails if the two disagree,
which is what makes "conforms with the model" a fact rather than a claim.

**Changing a message means changing the model.** Edit §M in the design
document and this module together, and say so on the issue — the text is
Knut's to approve, not mine.

Two conventions:

* ``{placeholders}`` are filled by the caller with real numbers. A message is
  never shown with one left in it (``tests/`` check this).
* IDs marked **PROPOSED** below are cases the reviewed model does not cover
  yet. They exist because the alternative was a window that prints something
  false — see ``M_REPLACE_UNCOUNTABLE``. They are flagged in the design
  document too, and listed on the issue for approval.
* **A PROPOSED TEXT IS SHOWN.** Knut, #182 6166519230 (2026-10-14): *"You
  keep hiding changed messages in new releases. This is not the right way
  ... You must always release the suggested text. We can approve the text
  after as usual, and if it is accepted no new beta is required for the sake
  of the text."* So ``approved`` is the review state of a text, never a
  switch: no window, card, help or log waits for it, and nothing outside
  this module reads it (``tests/test_a_proposed_text_is_shown.py``). Earlier
  comments below that say a text is "hidden until approved" describe how it
  was shipped before that rule.
"""
from __future__ import annotations

from dataclasses import dataclass

from core.i18n import tr


@dataclass(frozen=True)
class Message:
    """One entry of §M: an ID, a headline, and the body under it.

    Where a message states a count it carries **two** bodies. Knut, #130
    2026-08-03: *"Yes, use house rule with real singular and plural. You do not
    need to ask about this."* — so "1 dated verification measurements" never
    reaches the screen, and neither does the bracketed "(s)".
    """

    id: str
    title: str
    body: str
    #: False while the reviewed model does not carry this message yet.
    approved: bool = True
    #: The body used when :attr:`count_key` is exactly 1.
    body_one: "str | None" = None
    #: Which placeholder decides singular from plural.
    count_key: str = ""
    #: The headline used when :attr:`count_key` is exactly 1, for a headline
    #: that counts too ("One patch is still not read").
    title_one: "str | None" = None
    #: The body used when :attr:`count_key` is exactly 2 (4.3.11): "Both
    #: readings", never "All 2 readings".
    body_two: "str | None" = None
    #: 4.3.51 (re-review S1/S2): True when the message sends the person to i1Profiler 3.8.6
    #: or older for a way on with an i1iO 2 table. The table window then adds
    #: M-I1IO-DRIVE-I1PROFILER-LIMIT below the page (:func:`needs_i1profiler_limit`).
    needs_old_i1profiler: bool = False

    def render(self, **kw) -> "tuple[str, str]":
        """(title, body) with the placeholders filled and nothing left over."""
        body = self.body
        head = self.title
        if self.count_key and kw.get(self.count_key) == 1:
            if self.body_one is not None:
                body = self.body_one
            if self.title_one is not None:
                head = self.title_one
        if self.count_key and kw.get(self.count_key) == 2 \
                and self.body_two is not None:
            body = self.body_two
        title = tr(head).format(**kw) if "{" in head else tr(head)
        template = tr(body)
        text = template.format(**kw)
        if self.needs_old_i1profiler:
            mark_needs_old_i1profiler(text)
        try:
            # A4 (4.3.50): the app log names a shown window by this id
            from core.question_log import note_rendered
            note_rendered(self.id, title, text, template)
        except Exception:      # noqa: BLE001
            pass
        return title, text


def _m(id_: str, title: str, body: str, *, approved: bool = True,
       body_one: "str | None" = None, count_key: str = "",
       title_one: "str | None" = None,
       body_two: "str | None" = None,
       needs_old_i1profiler: bool = False) -> Message:
    return Message(id_, title, body, approved, body_one, count_key, title_one,
                   body_two, needs_old_i1profiler)


#: the texts shown last that send the person to i1Profiler 3.8.6 or older (rendered from a
#: message with ``needs_old_i1profiler``, or a window text marked by
#: :func:`mark_needs_old_i1profiler`), as rendered in the language shown
_OLD_I1PROFILER_TEXTS: "list[str]" = []


def mark_needs_old_i1profiler(text: str) -> str:
    """Mark *text* (already translated and filled) as one that sends the person to
    i1Profiler 3.8.6 or older; returns it unchanged."""
    if text:
        if text in _OLD_I1PROFILER_TEXTS:
            _OLD_I1PROFILER_TEXTS.remove(text)
        _OLD_I1PROFILER_TEXTS.append(text)
        del _OLD_I1PROFILER_TEXTS[:-64]
    return text


def needs_i1profiler_limit(page_text: str) -> bool:
    """4.3.51: True when *page_text* holds a part that sends the person to i1Profiler 3.8.6 or
    older (the part's flag decides, never the wording) and does not carry the limit notice
    yet."""
    if not any(t in page_text for t in _OLD_I1PROFILER_TEXTS):
        return False
    return tr(M_I1IO_DRIVE_I1PROFILER_LIMIT.body) not in page_text


# --- PROPOSED: a CR30 chart while Preferences selects stock chartread ------
M_CR30_STOCK_READER = _m(
    "M-CR30-STOCK-READER",
    "This chart can only be read by ChromIQ",
    "This chart was made for the CR30, and ChromIQ reads that instrument "
    "itself. Standard ArgyllCMS chartread does not know the CR30 at all: it "
    "would refuse the chart before reading a single patch, whichever "
    "instrument you have connected.\n\n"
    "Right now, “ChromIQ chart-reading engine” in Preferences → Measurement "
    "is switched off, so ArgyllCMS chartread reads your charts. Switch it on "
    "and this chart measures normally. The setting applies to every chart, "
    "and every other chart reads the same either way.\n\n"
    "Nothing is wrong with the chart, and nothing you have already measured "
    "is affected.",
    approved=False)


# --- PROPOSED: a CR30 read ended and there is no other reader to try -------
#: #159. When the engine run fails on an ordinary chart, ChromIQ restarts on
#: stock ArgyllCMS chartread and tells the user so — see M-ENGINE-FELL-BACK,
#: and the resume variant which promises "every strip you have already
#: measured has been saved and will be kept". Neither promise can be kept for
#: a CR30 chart: stock chartread does not know the name and refuses the file
#: before the first patch. So the fallback is not attempted, and this is what
#: the user is told instead. {reason} is the helper's own sentence.
M_CR30_READ_ENDED = _m(
    "M-CR30-READ-ENDED",
    "The measurement stopped",
    "Reading this chart has stopped before it finished.\n\n"
    "This chart was made for the CR30, and ChromIQ reads that instrument "
    "itself. There is no second reader to try: standard ArgyllCMS chartread "
    "does not know the CR30 and would refuse the chart before reading a "
    "single patch, so ChromIQ has not started it and has ended the "
    "measurement here rather than showing you a second failure.\n\n"
    "Nothing you have already measured is lost — every patch that was read is "
    "on disk, and you can carry on from it by ticking “Refine / resume "
    "existing measurement (-r)” before you press Start again.\n\n"
    "What went wrong: {reason}",
    approved=False)


# --- PROPOSED: calibrate the instrument before the measurement -------------
#: #159. Ruled by the instrument's owner on 2026-08-28: ChromIQ triggers the
#: calibration itself rather than asking for a button press, on both USB and
#: Bluetooth. The wording carries the one thing that actually protects the
#: user, and it is NOT "keep magnets away" -- the magnet is what makes this a
#: calibration rather than a measurement. The hazard is which FACE of the cap
#: is at the aperture: calibrating against the cap's green side is what
#: corrupted the research unit, and the error is one-sided and invisible in
#: every reading afterwards.
#:
#: It must not claim the calibration worked. The device reports the firmware's
#: nominal tile constant whenever the magnet gate engages -- white tile and
#: green face come back bit-identical, max difference 0.0 across all 31 bands
#: -- so there is nothing to check and no threshold that could be defended.
M_CR30_CALIBRATE = _m(
    "M-CR30-CALIBRATE",
    "Calibrate your CR30 before measuring",
    "Your instrument takes a white calibration before it measures a chart. It "
    "takes a couple of seconds and ChromIQ does it for you — there is no "
    "button to press on the instrument.\n\n"
    "Put the magnetic cap on the measuring end, with the WHITE TILE facing "
    "the opening. The cap is reversible and the other side is green, so it is "
    "worth a glance: white towards the instrument.\n\n"
    "Then press “Calibrate now”.\n\n"
    "ChromIQ cannot check the result for you. The instrument reports the same "
    "value whatever is under the cap, so a calibration against the green side "
    "looks exactly like a good one and would quietly shift every reading that "
    "follows. Your eyes are the only check there is.\n\n"
    "If you would rather not calibrate now, press Cancel — nothing has been "
    "changed and any measurement this run already has is untouched.",
    approved=False)


# --- PROPOSED: a magnet recalibrated the instrument mid-measurement ---------
#: #159, and it happened for real on 2026-08-30: the owner rested his paper on
#: a MacBook, whose magnets reached through the sheet. The old behaviour refused
#: the reading, told him to press the button again, and let the session carry
#: on — so every patch after it was measured against a white reference that had
#: just been overwritten with the colour of whatever the instrument was sitting
#: on. He noticed only because the numbers looked wrong.
#:
#: The refused reading is the least of it and the window says so. What matters
#: is that the instrument has already recalibrated itself, that nothing more may
#: be measured until that is put right, and that ChromIQ can put it right on the
#: spot rather than describing a procedure.
#:
#: Nothing measured BEFORE this moment is affected: the refusal happens before
#: any reading is accepted, so there is no suspect data to mark or throw away.
#: The window says that too, because "your calibration is wrong" invites a user
#: to bin work that is perfectly sound.
#:
#: ⚠ Prevention is impossible and the text does not pretend otherwise. The only
#: signal a magnet is present arrives IN the reading it has already ruined, and
#: a probe reading would itself be the calibration.
M_CR30_MAGNET = _m(
    "M-CR30-MAGNET",
    "Your CR30 has just recalibrated itself",
    "Something magnetic was against the measuring opening, and that changes "
    "what the instrument does: instead of measuring your patch, it takes a "
    "white calibration from whatever it is resting on.\n\n"
    "The usual culprit is not obvious. A laptop has magnets in its lid and "
    "body, and they reach straight through a sheet of paper; so do fridge "
    "doors, magnetic desk mats, tool trays and the instrument's own cap.\n\n"
    "EVERYTHING YOU MEASURED BEFORE THIS IS SAFE, and is already saved. "
    "ChromIQ refused this reading before using it, so nothing wrong has gone "
    "into your measurement file.\n\n"
    "But nothing more can be measured until the white calibration is taken "
    "again — until then every reading would be wrong by an amount nothing "
    "afterwards could detect.\n\n"
    "Move your chart onto something non-magnetic — a book, a pad of paper, a "
    "wooden desk — then press “Recalibrate now” and ChromIQ will take the "
    "white calibration for you and carry on from the patch you were on.\n\n"
    "What ChromIQ detected: {reason}",
    approved=False)



# --- PROPOSED: a calibration the user asks for during a measurement -------
#: Knut #182 5965478577 / 5965735823, Basti 5965500670: K, or the optional
#: Calibrate button, takes a new instrument calibration between strips or
#: patches on ChromIQ's own engine. The placement window is not the
#: "Calibration required" one: readings exist, so its Cancel keeps measuring
#: (it sends cal_cancel, never Esc) and it plays no sound (Knut). The
#: instruction for the instrument itself is the existing
#: calibration_instructions_html, shown under this text.
M_CAL_REQUESTED = _m(
    "M-CAL-REQUESTED",
    "Calibrate the Instrument",
    "You asked for a new calibration. Everything you have measured so far "
    "is already saved.\n\n"
    "Place the instrument as described below, then press \u201cStart "
    "Calibration\u201d. When it is done, you carry on with the strip or "
    "patch you were on.\n\n"
    "If you change your mind, press \u201cCancel calibration\u201d: nothing "
    "is measured, and you keep measuring with the calibration the instrument "
    "already has.",
    approved=False)

#: The short "carry on" variant of Calibration complete, after a calibration
#: the user asked for. The long variants explain how to start measuring, which
#: the user is already doing.
M_CAL_REQUESTED_DONE = _m(
    "M-CAL-REQUESTED-DONE",
    "Calibration Complete",
    "The instrument has a new calibration. Carry on measuring from where you "
    "were: the reader is waiting for the same strip or patch as before.",
    approved=False)

#: 4.3.5 beta 2 (Knut, #182 6123470301): an instrument with no reading board
#: (CR30, ColorMunki / i1Studio) leaves the surface under the chart to the
#: user, and on thin paper (80 to 100 g/m² plain paper) its colour shows
#: through into every reading. The i1Pro's board is white by design, so it
#: does not get this. One paragraph under the instrument's own steps in every
#: Calibration Complete window of those two instruments, and in the CR30's
#: "Ready to measure, patch by patch" window; its advice is the "Build my
#: first ICC profile" card's ("Why the backing has to be white"). Hidden until
#: approved: those windows are approved text. Combined review of beta 2
#: (Basti, 2026-10-13): rewritten in the friendly style of the cards, what to
#: do first, then why. APPROVED by Basti, 2026-10-13 ("the underlay text WAS
#: ok"), as the combined review wrote it, and switched on: shown for a CR30
#: and a ColorMunki / i1Studio only (``ti2_loader.underlay_tip_html``).
M_CAL_DONE_UNDERLAY = _m(
    "M-CAL-DONE-UNDERLAY",
    "Lay the chart on a white surface",
    "Before you measure, lay the chart on a white, even surface that nothing "
    "shows through, such as a stack of white paper or of the same paper as "
    "the chart. This instrument has no reading board of its own, so what "
    "lies under the chart is up to you. On thin paper, such as 80 to 100 "
    "g/m² plain paper, the colour of the table or desk mat shows through. "
    "It then changes every reading, and the profile takes that change on.",
    approved=True)  # Basti, 2026-10-13

#: A calibration the user asked for did not succeed. Reading is LOCKED until
#: one does: an i1Pro measures its white straight into its calibration and
#: checks it afterwards, so after a failure it would read on without an error
#: against a wrong reference (i1pro_imp.c:2230, 2429-2433). {reason} is the
#: instrument's own sentence, or "the calibration was cancelled" when a retry
#: was cancelled at its placement prompt.
M_CAL_REQUESTED_FAILED = _m(
    "M-CAL-REQUESTED-FAILED",
    "The Calibration Did Not Succeed",
    "The instrument could not be calibrated.\n\n"
    "Everything you measured before this is saved. Nothing more is read "
    "until a calibration succeeds, because a calibration that went wrong part "
    "of the way through can leave the instrument holding values that would "
    "make every following reading wrong, without any error to show for "
    "it.\n\n"
    "\u2022  Try again: place the instrument as asked and calibrate once "
    "more.\n\n"
    "\u2022  Save and stop: end the measurement with what you have measured. "
    "You can carry on later with \u201cRefine / resume existing measurement "
    "(-r)\u201d.\n\n"
    "What the instrument reported: {reason}",
    approved=False)


# --- PROPOSED: a reading that did not come through --------------------------
#: #159. The owner, 2026-08-30, with a screenshot of it in the log panel:
#: *"a message like this would be better in a pop up so the user is aware of it
#: instead of ruining a whole measurement session when this is unnoticed"*.
#:
#: The failure itself is recoverable and costs one button press — the patch is
#: armed again automatically. What is NOT recoverable is not noticing: the
#: instrument is waiting, the operator believes they have pressed it, and the
#: session sits there. A log line at the bottom of the window did not carry
#: that.
#:
#: It is MODELESS and closes itself as soon as the chart moves on, because the
#: remedy is to press the instrument's button — a window the user must dismiss
#: first would be standing between them and the only thing that fixes it.
#:
#: {reason} is the instrument's own words, which are technical. They stay: the
#: sentence above them says what to do, and the detail is what makes a report
#: worth reading when somebody sends one in.
M_CR30_READ_FAILED = _m(
    "M-CR30-READ-FAILED",
    "That reading did not come through",
    "The reading for patch {loc} did not arrive complete, so ChromIQ has not "
    "used it — nothing wrong has gone into your measurement file.\n\n"
    "Press the button on the instrument again, with it resting on patch "
    "{loc}. This window will close by itself when the reading comes "
    "through.\n\n"
    "What the instrument reported: {reason}",
    approved=False)


# --- PROPOSED: the dark reference, taken against air ------------------------
#: #159. The second calibration, and it asks for the OPPOSITE of the first —
#: cap OFF, opening pointing at nothing. Both windows carry the same
#: pair-of-steps picture with the current step marked, because the owner's
#: worry was that two similar windows would have someone do the same thing
#: twice; showing the pair makes the difference visible rather than remembered.
#:
#: THERE IS NO BLACK TILE. This unit has none and the vendor's own app
#: calibrates black against open air, port downward. The text says "pointing at
#: nothing" and never "put something in front of it", because the nearest dark
#: thing to hand is the cap's GREEN face — the surface that silently corrupted
#: this instrument's white reference during the research.
#:
#: The lamp-and-window clause is PRUDENCE, not a measured threshold: it follows
#: from the arithmetic of a dark reference and from the vendor's own
#: port-downward instruction. The one experiment that tried to measure it was
#: compromised and is filed as such.
M_CR30_CALIBRATE_BLACK = _m(
    "M-CR30-CALIBRATE-BLACK",
    "Now the dark reference",
    "This second step is the opposite of the first one, so it is worth a "
    "glance at the picture above.\n\n"
    "TAKE THE CAP OFF and put it aside. Hold the instrument with the opening "
    "pointing DOWNWARD into open space, about a metre above the "
    "floor, with nothing in front of it, and not aimed at a lamp or a "
    "window.\n\n"
    "There is nothing to place it on. Your CR30 has no black tile: it takes "
    "its dark reading from empty air, which is why the picture shows it "
    "pointing at nothing.\n\n"
    "Then press “Calibrate now”. Afterwards ChromIQ reads once more and shows "
    "you the number that came back, so there is a record of it.\n\n"
    "⚠ It cannot check that you pointed it at the right thing. A black "
    "calibration DEFINES what zero means, so whatever the instrument was "
    "looking at becomes the new zero and reads as nothing a moment later. "
    "Measured on a real unit: calibrated against white paper, it read back "
    "0.004 %. Getting this step right is your eyes, not ours.\n\n"
    "If you would rather not, press “Skip this step”. Your white calibration "
    "still stands and the measurement goes ahead with the dark reference the "
    "instrument already had.\n\n"
    "If you have changed your mind about measuring at all, press “Cancel the "
    "measurement”. Nothing has been measured yet and nothing on disk changes, "
    "so the only thing you lose is the white calibration you have just taken, "
    "and you can take that again in a few seconds whenever you like.",
    approved=False)


# --- PROPOSED: the instrument went away mid-measurement --------------------
#: #159, and the fault the owner hit twice on 2026-08-28: he unplugged the
#: CR30 mid-session and the app said nothing at all, then froze for three
#: minutes when he tried to stop. ChromIQ now knows the difference between an
#: instrument that has not been pressed yet — the normal state of this
#: workflow, for minutes at a time — and one that has GONE. This is what it
#: says about the second. {reason} is the underlying failure, verbatim.
#:
#: It deliberately does NOT say "press the button again": that is the advice
#: for a refused reading, and it is the wrong advice for an instrument that is
#: not there. Nothing is lost, and the message says so, because the helper
#: writes the measurement file after every single patch.
M_CR30_INSTRUMENT_GONE = _m(
    "M-CR30-INSTRUMENT-GONE",
    "The instrument stopped answering",
    "ChromIQ has lost contact with your CR30 while measuring patch {loc}.\n\n"
    "This is not something you did wrong, and nothing you have measured is "
    "lost — every patch you have already read is written to your measurement "
    "file as it is read, so all of it is safe on disk.\n\n"
    "The usual causes, in the order worth checking:\n\n"
    "•  The USB cable came out, or the instrument was switched off.\n"
    "•  Over Bluetooth, the instrument moved out of range or its battery "
    "ran down.\n"
    "•  Something else took the instrument — the phone app holds it "
    "exclusively while it is connected.\n\n"
    "Plug it back in or switch it on, then press “Carry on measuring” and "
    "ChromIQ will pick up from the patch you were on. If it is still not "
    "there, you will simply land back here.\n\n"
    "If you would rather stop, press “Stop the measurement”. Everything you "
    "have read is saved either way, and you can come back to the rest later "
    "by starting the measurement again with “Refine / resume existing "
    "measurement (-r)” ticked — ChromIQ will then offer you only the patches "
    "that are still missing.\n\n"
    "What went wrong: {reason}",
    approved=False)


# --- PROPOSED: one patch could not be read, again and again ----------------
#: #159. A reading can be refused for good reasons — the magnetic cap left on
#: (the instrument's resting state, and the likeliest first-run mistake), the
#: instrument lifted before it finished, a reading identical to the last one.
#: ChromIQ re-arms and lets the user simply press again, so a refusal is no
#: longer the end of the session. This is the message for when that has been
#: tried several times over and is still not working, so the user is not left
#: pressing a button for ever with nothing on screen changing.
M_CR30_PATCH_GAVE_UP = _m(
    "M-CR30-PATCH-GAVE-UP",
    "That patch could not be read",
    "ChromIQ has tried several times to read patch {loc} and each attempt was "
    "refused, so it has stopped asking rather than leave you pressing the "
    "button with nothing changing on screen.\n\n"
    "Everything you have already measured is safe on disk.\n\n"
    "The two things that cause this, and both are quick to check:\n\n"
    "•  The magnetic cap is still on the instrument. That is where the cap "
    "lives when the CR30 is not in use, so it is an easy one to miss — and "
    "with a magnet at the opening the instrument stops measuring and hands "
    "back its own white-tile value instead, which ChromIQ refuses. Take the "
    "cap right off and put it aside.\n"
    "•  The instrument was lifted before it had finished. Hold it flat on the "
    "patch until it has beeped.\n\n"
    "When you have checked those, end this session with “Save and stop” and "
    "start it again with “Refine / resume existing measurement (-r)” ticked "
    "— you "
    "will be offered only the patches that are still missing.\n\n"
    "What the instrument reported: {reason}",
    approved=False)


# --- PROPOSED: how to measure, for a reader ChromIQ drives itself ---------
#: #159. Every other instrument reaches its "how to measure" window through
#: `calibration_done` (`tab_measure._on_calibration_done`), which is the ONLY
#: route to `patch_measurement_instructions_html`. Under `-x` the helper opens
#: no instrument, `cq_handle_calibrate` is inside `if (xtern == 0)`, and that
#: signal can never fire — so a CR30 user was given a spot session with no
#: on-screen instruction at all. This window replaces it, and it says the two
#: things a CR30 user needs that no other instrument's user does: take the cap
#: OFF, and nothing on screen has to be pressed. {how} is the instrument's own
#: steps from `ui.ti2_loader.patch_measurement_instructions_html`.
M_CR30_HOW_TO_MEASURE = _m(
    "M-CR30-HOW-TO-MEASURE",
    "Ready to measure, patch by patch",
    "ChromIQ reads your CR30 itself, so the measurement is driven from here "
    "rather than by ArgyllCMS.\n\n"
    "{how}\n\n"
    "The patch to read is highlighted in the preview, and the highlight moves "
    "on by itself as each reading arrives. You can click any patch in the "
    "preview to jump to it, and ChromIQ keeps every reading as it is taken, so "
    "you can stop and continue later without losing anything.\n\n"
    "You can also press the SPACE BAR, or Enter, to take the reading from "
    "here without touching the instrument. That keeps it perfectly still, "
    "and a reading taken that way is steadier than one taken by pressing the "
    "instrument's own button — pressing it moves the instrument slightly, by "
    "about ten times its own measurement noise. ChromIQ offers this once it "
    "has learned what your instrument's white tile looks like, which it asks "
    "about after calibrating.",
    approved=False)


# --- PROPOSED: teaching this unit its own white-tile value -----------------
#: #159. The magnet guard compares a reading against the instrument's stored
#: tile value, and until now that value was HARD-CODED from one unit. The only
#: other CR30 in evidence reads up to 4.69 %R lower -- 94x the tolerance -- so
#: on anyone else's instrument the guard matched nothing and its owner had no
#: protection at all: a gated reading is the stored constant, which looks like
#: an ordinary patch colour and goes straight into the profile.
#:
#: The value cannot be read from the calibration: after a white calibration the
#: instrument's stored slot is ZERO-FILLED. It comes from a capped press, which
#: is safe to ask for -- measured across three experiments on 2026-08-30, a
#: capped press does not damage the white reference.
M_CR30_LEARN_TILE = _m(
    "M-CR30-LEARN-TILE",
    "Teach ChromIQ your instrument's white tile",
    # TWO presses: the Bluetooth body. `count_key` picks `body_one` when
    # the caller renders with presses=1, so the tab passes the number and
    # writes no prose of its own.
    "This is a one-off, and it makes every measurement afterwards safer.\n\n"
    "If anything magnetic touches the measuring opening, such as a laptop "
    "lid under your paper, a magnetic desk mat, or the instrument's own "
    "cap, the CR30 stops measuring and hands back the value of its white "
    "tile instead. That value looks like a perfectly ordinary patch "
    "colour, so without knowing what it is, ChromIQ cannot tell it from "
    "a real reading.\n\n"
    "Every instrument's tile value is slightly different, so ChromIQ has "
    "to learn yours from your own device.\n\n"
    "LEAVE THE CAP ON, exactly as it is now, and press the button on the "
    "instrument TWICE. This window closes as soon as ChromIQ has both "
    "readings.\n\n"
    "Two presses are needed over Bluetooth, because the instrument does "
    "not tell ChromIQ that the opening was covered. ChromIQ accepts the "
    "value only when two readings come back identical, which real "
    "measurements never do. Over USB the instrument does say, and one "
    "press is enough there.\n\n"
    "The reading is not part of your measurement and nothing is written "
    "to your chart.\n\n"
    "This does not change your calibration. A press with the cap on "
    "reads the tile that is already the instrument's reference, so there "
    "is nothing for it to spoil.\n\n"
    "You can press “Not now” and carry on measuring as usual. Everything "
    "works exactly as before, and ChromIQ will offer this again next time.",
    approved=False,
    count_key="presses",
    body_one=
    "This is a one-off, and it makes every measurement afterwards safer.\n\n"
    "If anything magnetic touches the measuring opening, such as a laptop "
    "lid under your paper, a magnetic desk mat, or the instrument's own "
    "cap, the CR30 stops measuring and hands back the value of its white "
    "tile instead. That value looks like a perfectly ordinary patch "
    "colour, so without knowing what it is, ChromIQ cannot tell it from "
    "a real reading.\n\n"
    "Every instrument's tile value is slightly different, so ChromIQ has "
    "to learn yours from your own device.\n\n"
    "LEAVE THE CAP ON, exactly as it is now, and press the button on the "
    "instrument ONCE. This window closes as soon as ChromIQ has the "
    "reading.\n\n"
    "One press is enough over USB, because the instrument itself tells "
    "ChromIQ that the opening was covered, so a single reading proves "
    "what it is looking at. Over Bluetooth the instrument does not say, "
    "and ChromIQ has to ask for two.\n\n"
    "The reading is not part of your measurement and nothing is written "
    "to your chart.\n\n"
    "This does not change your calibration. A press with the cap on "
    "reads the tile that is already the instrument's reference, so there "
    "is nothing for it to spoil.\n\n"
    "You can press “Not now” and carry on measuring as usual. Everything "
    "works exactly as before, and ChromIQ will offer this again next time.")


# --- PROPOSED: the keyboard trigger, on an instrument not yet learned ------
#: #159. Pressing the instrument's own button shifts the reading by ~0.5 %R,
#: ten times its own repeat noise of 0.05 %R (EXP-TILE-003/004), so taking the
#: reading from the keyboard is measurably steadier. But a host-triggered reply
#: cannot report the magnet gate -- byte 58 marks it solicited and the flag at
#: offset 24 is meaningful only in an unsolicited header -- so the learned tile
#: signature is what replaces the flag. Without one there is no replacement,
#: and the trigger is refused rather than made silently unsafe.
M_CR30_TRIGGER_NOT_ARMED = _m(
    "M-CR30-TRIGGER-NOT-ARMED",
    "Measuring from the keyboard needs one quick setup step",
    "ChromIQ can take each reading for you when you press the space bar, so "
    "the instrument never moves between patches — that makes readings about "
    "ten times steadier than pressing its own button.\n\n"
    "To do that safely, ChromIQ first needs to know what your instrument's "
    "white tile looks like, so it can tell a real patch from a covered "
    "opening. That takes one press: after calibrating, leave the cap on and "
    "press the instrument's button once when ChromIQ asks.\n\n"
    "Until then, keep using the button on the instrument — every reading "
    "still works exactly as before.",
    approved=False)

# --- PROPOSED: the Konica Minolta FD-9 (PR #213, a Beta) --------------------
#: FD-9 support was written and contributed by lessbones. It is a Beta behind
#: Preferences > Beta ("Konica Minolta FD-9 support (beta)"), and ChromIQ
#: drives the FD-9 itself over Ethernet, so these windows are ChromIQ's own and
#: not a tool's error. Shown by `ui.fd9_measurement.FD9MeasureMixin`.
#: {reason} is the driver's own English sentence, kept for diagnosis.

#: An FD-9 chart is loaded while FD-9 support is off (a shared project, or the
#: option switched off later). Raised at Start, in the place 4.3.21 already
#: reads the chart's TARGET_INSTRUMENT; nothing is started.
M_FD9_SUPPORT_OFF = _m(
    "M-FD9-SUPPORT-OFF",
    "Turn on FD-9 support to measure this chart",
    "This chart was made for the Konica Minolta FD-9, an automatic chart "
    "reader that ChromIQ talks to over the network with its own driver. FD-9 "
    "support is a beta, and it is switched off at the moment, so ChromIQ "
    "cannot measure this chart.\n\n"
    "To measure it, open Preferences, go to the Beta tab, tick “Konica "
    "Minolta FD-9 support (beta)” and restart ChromIQ. Then press Start "
    "again.\n\n"
    "Nothing is wrong with the chart, and nothing you have already measured "
    "is changed.",
    approved=False)

#: Start pressed on an X-Rite i1iO table chart while i1iO support (Beta) is
#: on, and the table cannot drive it: since 4.3.45 START drives the table
#: (`_started_the_table_drive`) for every chart that has its ChromIQ side
#: file `<stem>.i1io.json` (the positions of the patches and the marks), so
#: the chart that still gets here is one without it (copied without it, or
#: the file cannot be read). Rewritten for 4.3.47: it used to say the table
#: could not be driven yet. Shown by `_i1io_not_yet_window`; nothing is
#: started, archived or written.
_I1IO_NO_SIDE_FILE = (
    "This chart was made for the X-Rite i1iO scanning table, but ChromIQ "
    "cannot drive the table with it. To guide the arm, ChromIQ has to know "
    "exactly where every patch and every aiming mark lies on the sheet. "
    "When ChromIQ makes a chart for the table, it writes these positions "
    "into a small file of its own beside the chart, with the chart's name "
    "and the ending “.i1io.json”. This chart has no such file beside it, or "
    "ChromIQ cannot read it, for example because only the chart file was "
    "copied from another folder or another computer. Nothing is wrong with "
    "the patches themselves.")
M_I1IO_NOT_YET = _m(
    "M-I1IO-NOT-YET",
    "The i1iO table cannot measure this chart",
    _I1IO_NO_SIDE_FILE + "\n\n"
    "To measure these patches with the table, make the chart for the table "
    "again in ChromIQ. On the Create Chart tab, choose “i1iO 2 + i1Pro 2” "
    "as the instrument. To keep the patches of this chart, press “Load "
    "patch set” at the top of that tab and choose this chart's patch set, "
    "the file with the chart's name and the ending “.ti1”: ChromIQ lays "
    "these patches out again for the table. For new patches, press "
    "Generate Chart instead. Then print the new chart on the Print Chart "
    "tab and press Start Measurement on this tab: the table measures "
    "it.\n\n"
    "You can also measure the patches by hand, without the table: the i1Pro "
    "2 from the table's arm measures by hand too, and ChromIQ reads it that "
    "way. Make the chart in the same way, but choose “i1Pro / i1Pro 2 / "
    "i1Pro 3” as the instrument, then print it and measure it by hand on this "
    "tab. This sheet itself is laid out for the table, so ChromIQ does not "
    "read it by hand.",
    approved=False)

#: The same for a VERIFICATION or CALIBRATION chart made for the table
#: (2026-11-13, the owner: those run types make i1iO charts as they do for
#: other instruments). Its first paragraph is M-I1IO-NOT-YET's; these charts
#: are made from the run's profile or the inks, not from a patch set, so the
#: way offered is to create the chart again, for the table or for the i1Pro
#: 2 by hand.
M_I1IO_NOT_YET_BY_HAND = _m(
    "M-I1IO-NOT-YET-BY-HAND",
    "The i1iO table cannot measure this chart",
    _I1IO_NO_SIDE_FILE + "\n\n"
    "To measure it with the table, make this chart again in ChromIQ. On "
    "the Create Chart tab, choose “i1iO 2 + i1Pro 2” as the instrument for "
    "this chart and create it again. Then print it on the Print Chart tab "
    "and press Start Measurement on this tab: the table measures it.\n\n"
    "You can also measure it by hand, without the table: the i1Pro 2 from "
    "the table's arm measures by hand too, and ChromIQ reads it that way. "
    "On the Create Chart tab, choose “i1Pro / i1Pro 2 / i1Pro 3” as the "
    "instrument for this chart and create it again. Then print it on the "
    "Print Chart tab as usual and measure it by hand on this tab. This "
    "sheet itself is laid out for the table, so ChromIQ does not read it by "
    "hand.",
    approved=False)

#: 4.3.50: the same two windows when the chart's side file IS beside it and
#: readable, but START still did not hand the chart to the table (the
#: chart lies outside a project's run, calibration or verification folder,
#: or its side file names another table or instrument): the first
#: paragraph of M-I1IO-NOT-YET said "This chart has no such file beside it,
#: or ChromIQ cannot read it", which is not true then. The rest is the same.
_I1IO_SIDE_FILE_NOT_USED = (
    "This chart was made for the X-Rite i1iO scanning table, and the small "
    "file ChromIQ guides the arm by is beside it: the file with the chart's "
    "name and the ending “.i1io.json”. Even so, ChromIQ cannot drive the "
    "table with this chart here. It drives the table only for a chart that "
    "lies in a project, in the folder of a profile run, of its calibration "
    "or of a verification, and that was made for an i1iO 2 with an i1Pro 2. "
    "This chart was probably copied to another folder, or it was made for "
    "another table or instrument. Nothing is wrong with the patches "
    "themselves.")
M_I1IO_NOT_YET_SIDE_FILE = _m(
    "M-I1IO-NOT-YET-SIDE-FILE",
    "The i1iO table cannot measure this chart",
    _I1IO_SIDE_FILE_NOT_USED + "\n\n"
    "To measure these patches with the table, make the chart for the table "
    "again in ChromIQ. On the Create Chart tab, choose “i1iO 2 + i1Pro 2” "
    "as the instrument. To keep the patches of this chart, press “Load "
    "patch set” at the top of that tab and choose this chart's patch set, "
    "the file with the chart's name and the ending “.ti1”: ChromIQ lays "
    "these patches out again for the table. For new patches, press "
    "Generate Chart instead. Then print the new chart on the Print Chart "
    "tab and press Start Measurement on this tab: the table measures "
    "it.\n\n"
    "You can also measure the patches by hand, without the table: the i1Pro "
    "2 from the table's arm measures by hand too, and ChromIQ reads it that "
    "way. Make the chart in the same way, but choose “i1Pro / i1Pro 2 / "
    "i1Pro 3” as the instrument, then print it and measure it by hand on this "
    "tab. This sheet itself is laid out for the table, so ChromIQ does not "
    "read it by hand.",
    approved=False)

M_I1IO_NOT_YET_SIDE_FILE_BY_HAND = _m(
    "M-I1IO-NOT-YET-SIDE-FILE-BY-HAND",
    "The i1iO table cannot measure this chart",
    _I1IO_SIDE_FILE_NOT_USED + "\n\n"
    "To measure it with the table, make this chart again in ChromIQ. On "
    "the Create Chart tab, choose “i1iO 2 + i1Pro 2” as the instrument for "
    "this chart and create it again. Then print it on the Print Chart tab "
    "and press Start Measurement on this tab: the table measures it.\n\n"
    "You can also measure it by hand, without the table: the i1Pro 2 from "
    "the table's arm measures by hand too, and ChromIQ reads it that way. "
    "On the Create Chart tab, choose “i1Pro / i1Pro 2 / i1Pro 3” as the "
    "instrument for this chart and create it again. Then print it on the "
    "Print Chart tab as usual and measure it by hand on this tab. This "
    "sheet itself is laid out for the table, so ChromIQ does not read it by "
    "hand.",
    approved=False)

#: What to aim at on an i1iO chart, by what the chart records
#: (`workflow.i1io.chart.aim_details`, 2026-11-13: the owner's aiming option;
#: since 1 Dec 2026 "Aiming marks": Corner brackets or No aiming marks).
#: Appended as their last paragraph to M-I1IO-NOT-YET and
#: M-I1IO-NOT-YET-BY-HAND; the title names the paragraph in the catalogue
#: and is not shown. X-Rite's manuals align every page again, because each
#: sheet is laid down by hand, so every page has its own three points.
#: {pages}: one line per page, from M-I1IO-AIM-PAGE-PARTS.
M_I1IO_AIM_CORNERS = _m(
    "M-I1IO-AIM-CORNERS",
    "What to aim at on this i1iO chart: the corner patches",
    "Good to know for later: this chart was made without aiming marks. "
    "When the table measures it, you lay "
    "each sheet on the table as the preview shows it, a quarter turn "
    "clockwise from how it was printed, and show the table where it lies by "
    "aiming at three corner patches instead: push the arm until the cross "
    "hair of its sight sits on the centre of the top-left patch, then on "
    "the centre of the bottom-left patch, then on the centre of the "
    "bottom-right patch. Every sheet is laid down by hand, so every page is "
    "aimed at on its own. On this chart that means:\n{pages}\n"
    "ChromIQ has put clearly visible patches into those corners, so they "
    "are easy to find. From these three points the table works out where "
    "every patch is.",
    approved=False)

#: The same when the chart prints no strip letters or patch numbers, so its
#: patches have no names on the sheet: position words only.
M_I1IO_AIM_CORNERS_UNLABELLED = _m(
    "M-I1IO-AIM-CORNERS-UNLABELLED",
    "What to aim at on this i1iO chart: the corner patches, unlabelled",
    "Good to know for later: this chart was made without aiming marks. "
    "When the table measures it, you lay "
    "each sheet on the table as the preview shows it, a quarter turn "
    "clockwise from how it was printed, and show the table where it lies by "
    "aiming at three corner patches instead: push the arm until the cross "
    "hair of its sight sits on the centre of the patch in the top-left "
    "corner of the block of patches, then on the centre of the one in the "
    "bottom-left corner, then on the centre of the one in the bottom-right "
    "corner. The strip letters and patch numbers are not printed on this "
    "chart, so go by the corners. ChromIQ has put clearly visible patches "
    "there, so they are easy to find. Every sheet is laid down by hand, so "
    "every page is aimed at on its own, at its own three corners.",
    approved=False)

M_I1IO_AIM_UNKNOWN = _m(
    "M-I1IO-AIM-UNKNOWN",
    "What to aim at on this i1iO chart: not recorded",
    "Good to know for later: this chart does not record what to aim at, "
    "because it was made by an earlier version of ChromIQ. When the table "
    "measures it, you lay each sheet on the table as the preview shows it, "
    "a quarter turn clockwise from how it was printed, and show the table "
    "where it lies at three points. If the sheet has three small numbered "
    "crosses in its corners, the table cannot measure it any more: please "
    "make the chart again on the Create Chart tab and print it. If it has no "
    "crosses, aim at the centre of the top-left patch (on page 1 that is "
    "patch A1, the first patch of strip A), then of the bottom-left patch "
    "(the first patch of the last strip), then of the bottom-right patch "
    "(the last patch of the last strip) instead. Every sheet is laid down "
    "by hand, so every page is aimed at on its own.",
    approved=False)

#: The lines of M-I1IO-AIM-CORNERS's {pages}: a page aimed at its corner
#: patches (named as printed), and a page that has its corner brackets
#: (`workflow.i1io.chart.page_brackets`: one strip, no visible corner, ...).
_I1IO_AIM_PAGE_PATCHES = ("Page {page}: patch {first} (top-left corner), "
                          "then patch {second} (bottom-left corner), then "
                          "patch {third} (bottom-right corner).")
_I1IO_AIM_PAGE_BRACKETS = ("Page {page}: this page has three thin corner "
                           "brackets, because its corner patches cannot be "
                           "aimed at safely. Aim at the corners of the "
                           "brackets there: top left, bottom left, bottom "
                           "right.")
M_I1IO_AIM_PAGE_PARTS = _m(
    "M-I1IO-AIM-PAGE-PARTS",
    "What to aim at on this i1iO chart: the lines per page",
    "\n".join((_I1IO_AIM_PAGE_PATCHES, _I1IO_AIM_PAGE_BRACKETS)),
    approved=False)


def i1io_aim_text(details: dict, aim_at: "str | None" = None) -> str:
    """The paragraph of M-I1IO-AIM-* for a chart's aiming record
    (`workflow.i1io.chart.aim_details`), rendered and translated. *aim_at* (the Measure tab's
    "Aim at", the i1iO table Beta; None: no such choice on screen): "corners" gives the outer
    corner wording, "centres" adds the sentence about the other way."""
    aim = details.get("aim")
    if aim == "crosses":
        # a chart printed with crosses by 4.3.79 or earlier: the table refuses it
        return M_I1IO_CHART_HAS_CROSSES.render()[1]
    if aim == "corner brackets":
        # aimed at its corner brackets (no Aim at choice there)
        return M_I1IO_AIM_BRACKETS.render()[1]
    if aim == "corner patches":
        text = _i1io_corner_aim_text(details, aim_at == "corners")
        if aim_at == "centres":
            text += "\n\n" + M_I1IO_AIM_CORNERS_CHOICE.render()[1]
        return text
    return M_I1IO_AIM_UNKNOWN.render()[1]


def _i1io_corner_aim_text(details: dict, outer: bool) -> str:
    """M-I1IO-AIM-CORNERS (-UNLABELLED), or its outer-corner twin."""
    if not details.get("labels", True):
        return (M_I1IO_AIM_CORNERS_OUTER_UNLABELLED if outer
                else M_I1IO_AIM_CORNERS_UNLABELLED).render()[1]
    lines = []
    for page in details.get("pages") or []:
        names = list(page.get("patches") or [])
        if page.get("aim") in ("crosses", "corner brackets") or len(names) < 3:
            lines.append(tr(_I1IO_AIM_PAGE_BRACKETS).format(
                page=page.get("page")))
        else:
            lines.append(tr(_I1IO_AIM_PAGE_PATCHES).format(
                page=page.get("page"), first=names[0], second=names[1],
                third=names[2]))
    if not lines:
        return (M_I1IO_AIM_CORNERS_OUTER_UNLABELLED if outer
                else M_I1IO_AIM_CORNERS_UNLABELLED).render()[1]
    return (M_I1IO_AIM_CORNERS_OUTER if outer else M_I1IO_AIM_CORNERS).render(
        pages="\n".join("  \u2022  " + ln for ln in lines))[1]


#: Start pressed on an X-Rite i1iO table chart while i1iO support is off.
M_I1IO_SUPPORT_OFF = _m(
    "M-I1IO-SUPPORT-OFF",
    "Turn on i1iO support to see what you can do with this chart",
    "This chart was made for the X-Rite i1iO scanning table. i1iO support "
    "is a beta, and it is switched off at the moment, so ChromIQ does not "
    "measure this chart.\n\n"
    "To find out what you can do with it, open Preferences, go to the Beta "
    "tab, tick “X-Rite i1iO support (beta)” and restart ChromIQ. Then press "
    "Start again.\n\n"
    "Nothing is wrong with the chart, and nothing you have already measured "
    "is changed.",
    approved=False)

# --- PROPOSED: an i1Profiler "Measure Chart" measurement of ChromIQ's own
#: i1iO sheet (the i1iO Beta, one page; design 2026-11-14 with its challenge).
#: The Start window of an i1iO chart of ONE page, while the Beta is on, offers
#: it as the first way: the steps with the chart's own numbers
#: (`workflow.i1io.measure_chart.instruction_numbers`). {lay} and {aim} are
#: parts of M-I1IO-MEASURE-CHART-PARTS (the patches by their printed names, or
#: by position when the chart prints no names). The menu path in i1Profiler is
#: not named: it is not proved by any screenshot yet.
_I1IO_MC_LAY_NAMED = (
    "Lay the sheet on the table as the preview shows it, a quarter turn "
    "clockwise from how it was printed, so that the strips run from left to "
    "right, with patch {p1} at the top left, patch {p2} at the bottom left "
    "and patch {p3} at the bottom right of the block of patches.")
_I1IO_MC_LAY_UNNAMED = (
    "Lay the sheet on the table as the preview shows it, a quarter turn "
    "clockwise from how it was printed, so that the strips run from left to "
    "right.")
_I1IO_MC_AIM_NAMED = (
    "When i1Profiler asks for the corners, push the arm until the cross hair "
    "of its sight sits on the centre of patch {p1} at the top left, then on "
    "the centre of patch {p2} at the bottom left, then on the centre of "
    "patch {p3} at the bottom right, in that order, and press the button on "
    "the i1Pro each time. Aim at these three patches even if one of them is "
    "white.")
_I1IO_MC_AIM_UNNAMED = (
    "When i1Profiler asks for the corners, push the arm until the cross hair "
    "of its sight sits on the centre of the patch in the top-left corner of "
    "the block of patches, then on the centre of the one in the bottom-left "
    "corner, then on the centre of the one in the bottom-right corner, in "
    "that order, and press the button on the i1Pro each time. The patches "
    "have no printed names on this chart, so go by the corners.")
#: M3 of the challenge: on a chart WITH crosses this replaces the aiming
#: paragraph (M-I1IO-AIM-*), which would tell the person to aim at the crosses.
_I1IO_MC_CROSSES = (
    "About the three small numbered crosses on this sheet: they are for "
    "measuring with the table in ChromIQ itself, on a chart that ChromIQ "
    "drives the table with. Do not aim at them for i1Profiler: they sit 10 "
    "to 15 mm outside the patches, and i1Profiler needs the centres of the "
    "three corner patches of step 4.")
#: A VERIFICATION chart of several pages (2026-11-16: a profiling chart of
#: several pages gets M-I1IO-MEASURE-CHART-PAGES): the Measure Chart way is
#: not offered; this note is added to M-I1IO-NOT-YET-BY-HAND instead.
_I1IO_MC_PAGES = (
    "This verification chart has {pages} pages. ChromIQ brings back "
    "i1Profiler measurements of several sheets only for a profiling run, so "
    "far; for a verification chart of several pages that needs a later "
    "version.")
M_I1IO_MEASURE_CHART_PARTS = _m(
    "M-I1IO-MEASURE-CHART-PARTS",
    "Measure this i1iO chart with i1Profiler: the parts",
    "\n".join((_I1IO_MC_LAY_NAMED, _I1IO_MC_LAY_UNNAMED, _I1IO_MC_AIM_NAMED,
               _I1IO_MC_AIM_UNNAMED, _I1IO_MC_CROSSES, _I1IO_MC_PAGES)),
    approved=False)

#: Rewritten for 4.3.49: it said ChromIQ could not drive the table yet,
#: untrue since 4.3.45. START drives the table for every chart with a
#: readable side file in a run, calibration or verification folder
#: (`_started_the_table_drive`, `drivable_sheet`), so this window is shown
#: only for an i1iO chart the table is not driven with (for example one
#: opened from another folder): it says so, how to get a chart ChromIQ
#: drives the table with, and the i1Profiler way. Same for -PAGES and the
#: two crosses paragraphs.
M_I1IO_MEASURE_CHART = _m(
    "M-I1IO-MEASURE-CHART",
    "Measure this i1iO chart with i1Profiler",
    "This chart was made for the X-Rite i1iO scanning table. ChromIQ can "
    "drive the table itself (a Beta), but not with this chart. It drives the "
    "table only with a chart it made for the table in a project, kept in the "
    "project's own folders, with the file ChromIQ wrote beside it (the "
    "chart's name with the ending “.i1io.json”). This chart is not such a "
    "chart, for example because it was opened from another folder. To "
    "measure it with the table through ChromIQ, make the chart again in your "
    "project: on the Create Chart tab, choose “i1iO 2 + i1Pro 2” as the "
    "instrument and create it. Then print it on the Print Chart tab and "
    "press Start Measurement on this tab: the table measures it.\n\n"
    "You can also measure this chart on the table with X-Rite's i1Profiler "
    "and bring the measurement back here. ChromIQ then puts every reading on "
    "its own patch and checks from the colours that the sheet lay the right "
    "way. Nothing is wrong with the chart. Please keep in mind that the "
    "layout may still change once more i1iO owners have tested it, so a "
    "later version may ask you to print the chart again.\n\n"
    "1. {lay}\n"
    "2. In i1Profiler, start the chart measurement for the i1iO that asks "
    "only for the number of columns and rows (X-Rite calls it \"Measure "
    "Chart\"), and choose \"Single scan\".\n"
    "3. When i1Profiler asks for the size of the chart, set it to {cols} "
    "columns and {rows} rows. Columns are the patches along one strip, rows "
    "are the strips.\n"
    "4. {aim} Then check the corners i1Profiler shows and confirm them.\n"
    "5. When the scan has finished, save the measurement as a .cmxf file "
    "(\"Measurement only\"). A text export is not enough, because only the "
    ".cmxf file says where on the sheet each reading was taken.\n"
    "6. Back in ChromIQ, press the green folder button under Import "
    "Measurement on this tab, choose that file and press Import "
    "Measurement.\n\n"
    "The words in quotation marks are i1Profiler's own, as the English "
    "i1Profiler shows them. If your i1Profiler runs in another language, it "
    "shows them in that language, in the same places.",
    approved=False)

#: The other way, after the steps above (profiling charts): M-I1IO-NOT-YET's
#: second paragraph, offered second now.
_I1IO_OTHER_WAY_PATCH_SETS = (
    "Another way, if you still have i1Profiler 3.8.6 or an older version and "
    "your printer uses RGB or CMYK: when the chart was made, ChromIQ also "
    "saved its patches as i1Profiler patch-set files in the “exports” folder "
    "beside the chart. Open one of them in i1Profiler, print the chart that "
    "i1Profiler lays out for the table from it, and measure that chart there "
    "with the table. Save the measurement as an .mxf file, or as a CGATS "
    "text export that includes the RGB or CMYK values, so that ChromIQ can "
    "tell which reading belongs to which patch. Then bring it in with Tools "
    "→ “Convert i1Profiler → TI3”, and build the profile as usual.")
#: …and for a verification or calibration chart: M-I1IO-NOT-YET-BY-HAND's.
_I1IO_OTHER_WAY_BY_HAND = (
    "Another way: the i1Pro 2 from your table's arm also measures by hand, "
    "and ChromIQ reads it that way. On the Create Chart tab, choose “i1Pro / "
    "i1Pro 2 / i1Pro 3” as the instrument for this chart and create it "
    "again. Then print it on the Print Chart tab as usual and measure it by "
    "hand on this tab.")
M_I1IO_MEASURE_CHART_OTHER_WAY = _m(
    "M-I1IO-MEASURE-CHART-OTHER-WAY",
    "Measure this i1iO chart with i1Profiler: the other way",
    "\n".join((_I1IO_OTHER_WAY_PATCH_SETS, _I1IO_OTHER_WAY_BY_HAND)),
    approved=False)


def i1io_measure_chart_window(nums: dict, by_hand: bool
                              ) -> "tuple[str, str]":
    """(title, body) of the i1iO Start window with the Measure Chart way, for
    a chart of one page (*nums*: `measure_chart.instruction_numbers`)."""
    named = bool(nums.get("labelled", True))
    kw = dict(p1=nums.get("p1", ""), p2=nums.get("p2", ""),
              p3=nums.get("p3", ""))
    lay = tr(_I1IO_MC_LAY_NAMED if named else _I1IO_MC_LAY_UNNAMED
             ).format(**kw)
    aim = tr(_I1IO_MC_AIM_NAMED if named else _I1IO_MC_AIM_UNNAMED
             ).format(**kw)
    title, body = M_I1IO_MEASURE_CHART.render(
        lay=lay, aim=aim, cols=nums.get("cols", "?"),
        rows=nums.get("rows", "?"))
    if nums.get("crosses"):
        body += "\n\n" + tr(_I1IO_MC_CROSSES)
    body += "\n\n" + tr(_I1IO_OTHER_WAY_BY_HAND if by_hand
                        else _I1IO_OTHER_WAY_PATCH_SETS)
    return title, body


def i1io_pages_note(pages: int) -> str:
    """The note M-I1IO-NOT-YET gets for an i1iO chart of several pages."""
    return tr(_I1IO_MC_PAGES).format(pages=pages)


#: Why an i1Profiler Measure Chart measurement of an i1iO chart is refused
#: (`workflow.i1io.measure_chart.assess_file`), the {reason} of the import's
#: refusal window. {aim}: one of the two aim parts below.
_I1IO_IMPORT_AIM_NAMED = (
    "aim at the centre of patch {p1} first, then of patch {p2}, then of "
    "patch {p3}")
_I1IO_IMPORT_AIM_UNNAMED = (
    "aim at the centre of the top-left corner patch of the block of patches "
    "first, then of the bottom-left one, then of the bottom-right one")
_I1IO_IMPORT_GRID = (
    "i1Profiler measured this sheet as a grid of {got_cols} columns and "
    "{got_rows} rows, but this chart needs {cols} columns and {rows} rows "
    "({cols} patches along each strip, and {rows} strips). With other "
    "numbers i1Profiler spreads its grid over other places on the sheet, so "
    "the readings are not readings of this chart's patches. Measure the "
    "sheet again and set the size of the chart to {cols} columns and {rows} "
    "rows when i1Profiler asks for it")
_I1IO_IMPORT_COUNT = (
    "this file holds {got} readings in its grid, and this chart's page has "
    "{total} places. Some readings are missing or appear twice, so ChromIQ "
    "cannot tell which reading belongs to which patch. Measure the whole "
    "sheet again and save the measurement once the scan has finished")
_I1IO_IMPORT_PLACES = (
    "the places i1Profiler wrote into this file for its readings do not "
    "agree with its own list of patches, so ChromIQ cannot tell where on the "
    "sheet each reading was taken. Save the measurement again in i1Profiler "
    "as a .cmxf file (\"Measurement only\") and import that file, or measure the "
    "sheet again")
_I1IO_IMPORT_PAGES = (
    "this file says it holds {pages} pages in one, and ChromIQ brings back "
    "an i1Profiler \"Measure Chart\" measurement one sheet per file. Measure "
    "each sheet on its own and save each one as its own .cmxf file; the "
    "measurement itself may well be fine, so keep the file")
_I1IO_IMPORT_SIDE = (
    "the table layout file saved with this chart ({side}) does not belong to "
    "this chart any more, so ChromIQ does not know where each patch sat on "
    "the sheet. Make the chart again on the Create Chart tab, print it again "
    "and measure the new sheet")
_I1IO_IMPORT_TURNED = (
    "the measured colours fit this chart much better if the sheet is taken "
    "as turned half round than as it was recorded. The sheet probably lay "
    "the wrong way round on the table. Lay it on the table as the preview "
    "shows it, a quarter turn clockwise from how it was printed, {aim}, and "
    "measure again")
_I1IO_IMPORT_AIMED = (
    "the measured colours fit this chart better with the readings in another "
    "order ({how}). The three corner patches were probably aimed at in "
    "another order, or one patch or one strip away from them. Lay the sheet "
    "on the table as the preview shows it, {aim}, and measure again")
_I1IO_IMPORT_UNSURE = (
    "the measured colours fit this chart only partly, so ChromIQ cannot be "
    "sure that every reading was taken on its own patch, and it files such a "
    "measurement only when the colours show that clearly. Most often one of "
    "the three corner patches was aimed at a little off, or the sheet moved "
    "during the scan. Check that the sheet lies flat and straight, {aim}, "
    "and measure again")
_I1IO_IMPORT_STRIP = (
    "strip {strip} does not fit its own patches: its readings look like the "
    "patches next to them. The table may have read that strip a little out "
    "of place, or the sheet moved during the scan. Check that the sheet lies "
    "flat and straight and cannot move, and measure again")
_I1IO_IMPORT_STRIP_UNNAMED = (
    "one strip (number {number}, counted from the top of the sheet as it "
    "lies on the table) does not fit its own patches: its readings look like "
    "the patches next to them. The table may have read that strip a little "
    "out of place, or the sheet moved during the scan. Check that the sheet "
    "lies flat and straight and cannot move, and measure again")
_I1IO_IMPORT_OTHER_CHART = (
    "the measured colours do not look like this chart's colours at all. "
    "Either this is a measurement of another sheet (for example one printed "
    "from an earlier version of this chart), or the three corner patches "
    "were aimed at in the wrong order. Check that you measured the sheet of "
    "this run's chart, lay it on the table as the preview shows it, {aim}, "
    "and measure again")
_I1IO_IMPORT_PAPER = (
    "many readings in this file look like blank paper, more than this chart "
    "has white patches. The table read paper where patches should be: the "
    "three points were probably aimed at the brackets or beside the patches, "
    "not at the centres of the corner patches. Lay the sheet on the table as "
    "the preview shows it, {aim}, and measure again")
_I1IO_IMPORT_BESIDE = (
    "the readings of strip {strip} carry part of the colour of the strip "
    "next to it. That happens when a corner patch is aimed a little beside "
    "its centre, across the strips, so that the table reads along the edge "
    "between two strips. Lay the sheet on the table as the preview shows "
    "it, {aim}, taking care to hit the centres, and measure again")
_I1IO_IMPORT_BESIDE_UNNAMED = (
    "the readings of one strip (number {number}, counted from the top of the "
    "sheet as it lies on the table) carry part of the colour of the strip "
    "next to it. That happens when a corner patch is aimed a little beside "
    "its centre, across the strips, so that the table reads along the edge "
    "between two strips. Lay the sheet on the table as the preview shows "
    "it, {aim}, taking care to hit the centres, and measure again")
#: S3: a text export of an i1iO chart without device values, or with one
#: value for every patch (Measure Chart's placeholders).
_I1IO_IMPORT_TEXT = (
    "this is a text export without this chart's colours, and for an i1iO "
    "chart measured with i1Profiler's \"Measure Chart\" ChromIQ needs the "
    ".cmxf file, because only that file says where on the sheet each "
    "reading was taken. In i1Profiler, save the measurement again as a "
    ".cmxf file (\"Measurement only\") and import that file")
#: The other import doors (Build Profile tab): one sentence that sends a
#: Measure Chart measurement to the Measure tab.
_I1IO_IMPORT_OTHER_DOOR = (
    "this looks like an i1Profiler \"Measure Chart\" measurement of this i1iO "
    "chart, which carries no colours of its own for the patches. Bring it "
    "in with Import Measurement on the Measure tab: only there ChromIQ reads "
    "where on the sheet each reading was taken")
#: {how}: the arrangement that fits better, in a few words.
_I1IO_HOW_MIRRORED_ALONG = "mirrored along the strips"
_I1IO_HOW_MIRRORED_STRIPS = "mirrored across the strips"
_I1IO_HOW_SWAPPED = "rows and columns swapped"
_I1IO_HOW_ALONG = "one patch along the strips"
_I1IO_HOW_ACROSS = "one strip across"
_I1IO_HOW_ONE = "shifted by one reading"
_I1IO_HOW_TWO = "shifted by two readings"
_I1IO_HOW_TURNED = "turned half round"
M_IMPORT_I1IO_REASONS = _m(
    "M-IMPORT-I1IO-REASONS",
    "An i1Profiler \"Measure Chart\" measurement of an i1iO chart: the reasons",
    "\n".join((_I1IO_IMPORT_GRID, _I1IO_IMPORT_COUNT, _I1IO_IMPORT_PLACES,
               _I1IO_IMPORT_PAGES, _I1IO_IMPORT_SIDE, _I1IO_IMPORT_TURNED,
               _I1IO_IMPORT_AIMED, _I1IO_IMPORT_UNSURE, _I1IO_IMPORT_STRIP,
               _I1IO_IMPORT_STRIP_UNNAMED, _I1IO_IMPORT_OTHER_CHART,
               _I1IO_IMPORT_PAPER, _I1IO_IMPORT_BESIDE,
               _I1IO_IMPORT_BESIDE_UNNAMED, _I1IO_IMPORT_TEXT,
               _I1IO_IMPORT_OTHER_DOOR, _I1IO_IMPORT_AIM_NAMED,
               _I1IO_IMPORT_AIM_UNNAMED, _I1IO_HOW_MIRRORED_ALONG,
               _I1IO_HOW_MIRRORED_STRIPS, _I1IO_HOW_SWAPPED, _I1IO_HOW_ALONG,
               _I1IO_HOW_ACROSS, _I1IO_HOW_ONE, _I1IO_HOW_TWO,
               _I1IO_HOW_TURNED)),
    approved=False)
_I1IO_HOW_TEXT = {
    "mirrored-along": _I1IO_HOW_MIRRORED_ALONG,
    "mirrored-strips": _I1IO_HOW_MIRRORED_STRIPS,
    "rows-and-columns-swapped": _I1IO_HOW_SWAPPED,
    "along+1": _I1IO_HOW_ALONG, "along-1": _I1IO_HOW_ALONG,
    "strip+1": _I1IO_HOW_ACROSS, "strip-1": _I1IO_HOW_ACROSS,
    "entries+1": _I1IO_HOW_ONE, "entries-1": _I1IO_HOW_ONE,
    "entries+2": _I1IO_HOW_TWO, "entries-2": _I1IO_HOW_TWO,
    "half-turn": _I1IO_HOW_TURNED,
}


def i1io_import_reason(code: str, **kw) -> str:
    """The {reason} of a refused Measure Chart import, by the net's *code*
    (`workflow.i1io.measure_chart`)."""
    named = bool(kw.get("labelled", True))
    p = dict(p1=kw.get("p1", ""), p2=kw.get("p2", ""), p3=kw.get("p3", ""))
    aim = tr(_I1IO_IMPORT_AIM_NAMED if named else _I1IO_IMPORT_AIM_UNNAMED
             ).format(**p)
    number = kw.get("number", "")
    if code == "grid":
        return tr(_I1IO_IMPORT_GRID).format(
            got_cols=kw.get("got_cols", 0), got_rows=kw.get("got_rows", 0),
            cols=kw.get("cols", 0), rows=kw.get("rows", 0))
    if code == "count":
        return tr(_I1IO_IMPORT_COUNT).format(got=kw.get("got", 0),
                                             total=kw.get("total", 0))
    if code == "places":
        return tr(_I1IO_IMPORT_PLACES)
    if code == "pages":
        return tr(_I1IO_IMPORT_PAGES).format(pages=kw.get("pages", 0))
    if code == "side":
        return tr(_I1IO_IMPORT_SIDE).format(side=kw.get("side", ""))
    if code == "turned":
        return tr(_I1IO_IMPORT_TURNED).format(aim=aim)
    if code == "aimed":
        how = _I1IO_HOW_TEXT.get(kw.get("how") or "")
        if not how:
            return tr(_I1IO_IMPORT_UNSURE).format(aim=aim)
        return tr(_I1IO_IMPORT_AIMED).format(how=tr(how), aim=aim)
    if code == "strip":
        if named and kw.get("strip"):
            return tr(_I1IO_IMPORT_STRIP).format(strip=kw.get("strip", ""))
        return tr(_I1IO_IMPORT_STRIP_UNNAMED).format(number=number)
    if code == "beside":
        if named and kw.get("strip"):
            return tr(_I1IO_IMPORT_BESIDE).format(strip=kw.get("strip", ""),
                                                  aim=aim)
        return tr(_I1IO_IMPORT_BESIDE_UNNAMED).format(number=number, aim=aim)
    if code == "paper":
        return tr(_I1IO_IMPORT_PAPER).format(aim=aim)
    if code == "text":
        return tr(_I1IO_IMPORT_TEXT)
    if code == "other-door":
        return tr(_I1IO_IMPORT_OTHER_DOOR)
    return tr(_I1IO_IMPORT_OTHER_CHART).format(aim=aim)


#: The window of a refused Measure Chart import, both doors (review
#: 2026-11-15, m3): a title that does not say "another chart" when the reason
#: says the sheet lay turned or was aimed off. {reason}: one of
#: M-IMPORT-I1IO-REASONS.
M_IMPORT_I1IO_REFUSED = _m(
    "M-IMPORT-I1IO-REFUSED",
    "This measurement does not fit the chart as it was measured",
    "Before filing anything, ChromIQ checks an i1Profiler measurement of an "
    "i1iO chart against the chart, and this one was not filed:\n\n"
    "{reason}.\n\n"
    "Nothing has been imported and nothing has been changed. Your file is "
    "untouched where it is.",
    approved=False)

#: The question when the chart's colours cannot tell (M1/M2 of the
#: challenge: asked only for these reasons, and only after the checks by fit,
#: by paper and by blend found nothing). Cancel is the default. {why}: one of
#: the parts below; {aim}: as in M-IMPORT-I1IO-REASONS.
_I1IO_WHY_SIMILAR = "many of its patches are very similar"
_I1IO_WHY_NEIGHBOURS = "its colours run in order along the strips"
_I1IO_WHY_FEW = "it has only a few patches"
_I1IO_WHY_SHORT = "its strips are very short"
_I1IO_WHY_NO_COLOURS = ("ChromIQ cannot work out which colours this chart "
                        "should have")
M_IMPORT_I1IO_CANNOT_CHECK = _m(
    "M-IMPORT-I1IO-CANNOT-CHECK",
    "ChromIQ cannot check this sheet from its colours",
    "This is an i1Profiler \"Measure Chart\" measurement of this chart's sheet. "
    "ChromIQ puts every reading on the patch at its place in i1Profiler's "
    "grid, and before it does, it normally checks from the colours that the "
    "sheet lay the right way and that the three corner patches were aimed "
    "at correctly. On this chart the colours cannot show that, because "
    "{why}.\n\n"
    "ChromIQ has checked what it can: the grid, the number of readings, and "
    "that the readings do not fit a turned, mirrored or shifted sheet "
    "clearly better. The import is right only if you laid the sheet on the "
    "table as the preview shows it and, when i1Profiler asked for the "
    "corners, you did {aim}, in that order.\n\n"
    "Import the measurement?",
    approved=False)
M_IMPORT_I1IO_CANNOT_CHECK_PARTS = _m(
    "M-IMPORT-I1IO-CANNOT-CHECK-PARTS",
    "ChromIQ cannot check this sheet from its colours: the reasons",
    "\n".join((_I1IO_WHY_SIMILAR, _I1IO_WHY_NEIGHBOURS, _I1IO_WHY_FEW,
               _I1IO_WHY_SHORT, _I1IO_WHY_NO_COLOURS)),
    approved=False)
_I1IO_WHY_TEXT = {"similar": _I1IO_WHY_SIMILAR,
                  "neighbours": _I1IO_WHY_NEIGHBOURS,
                  "few-patches": _I1IO_WHY_FEW,
                  "short-strips": _I1IO_WHY_SHORT,
                  "no-colours": _I1IO_WHY_NO_COLOURS}


def i1io_cannot_check_kw(why: str, nums: dict) -> dict:
    """The placeholders of M-IMPORT-I1IO-CANNOT-CHECK."""
    named = bool(nums.get("labelled", True))
    aim = tr(_I1IO_IMPORT_AIM_NAMED if named else _I1IO_IMPORT_AIM_UNNAMED
             ).format(p1=nums.get("p1", ""), p2=nums.get("p2", ""),
                      p3=nums.get("p3", ""))
    return dict(why=tr(_I1IO_WHY_TEXT.get(why, _I1IO_WHY_NO_COLOURS)),
                aim=aim)


#: The log line of a filed Measure Chart measurement. The "[OK]" prefix stays
#: English as in every log line.
_I1IO_FILED_AGREE = (
    "[OK] This is an i1Profiler \"Measure Chart\" measurement of this chart's "
    "sheet, so ChromIQ put each of its {count} readings on the patch at its "
    "place in the grid ({cols} columns, {rows} rows). The colours agree with "
    "the chart (agreement {score} on a scale where 1 is a perfect match).")
_I1IO_FILED_ASKED = (
    "[OK] This is an i1Profiler \"Measure Chart\" measurement of this chart's "
    "sheet, so ChromIQ put each of its {count} readings on the patch at its "
    "place in the grid ({cols} columns, {rows} rows). You confirmed that the "
    "sheet lay the right way; the colours of this chart could not show it.")
M_IMPORT_I1IO_FILED = _m(
    "M-IMPORT-I1IO-FILED",
    "An i1Profiler \"Measure Chart\" measurement was filed: the log line",
    "\n".join((_I1IO_FILED_AGREE, _I1IO_FILED_ASKED)),
    approved=False)


def i1io_filed_line(count: int, cols: int, rows: int, score: float,
                    asked: bool) -> str:
    from core.i18n import decimal_text
    if asked or score != score:
        return tr(_I1IO_FILED_ASKED).format(count=count, cols=cols, rows=rows)
    return tr(_I1IO_FILED_AGREE).format(count=count, cols=cols, rows=rows,
                                        score=decimal_text(score, 2))


#: After filing, on a chart too small or too uniform for the checks to prove
#: the aim (4.3.39 integration): the chart could not tell (the question was
#: answered with Import), or it has so few strips that the neighbour check
#: has little to compare (§I.17 point 9: the two-strip verification chart).
#: Said in the log and in the "done" window, below its approved text, so
#: nothing is presented as checked when it was not. {why}: one line of
#: M-IMPORT-I1IO-CANNOT-CHECK-PARTS, or the few-strips line below; {aim}: an
#: aim part of M-IMPORT-I1IO-REASONS.
_I1IO_WHY_FEW_STRIPS = ("it has too few strips for ChromIQ to compare them "
                        "with each other")
M_IMPORT_I1IO_AIM_UNCHECKED = _m(
    "M-IMPORT-I1IO-AIM-UNCHECKED",
    "ChromIQ could not check the aim on this chart",
    "The measurement was filed, but ChromIQ could not check that the three "
    "corner patches were aimed at correctly, because {why}. Nothing in this "
    "import proves the aim, so the measurement is right only if you aimed "
    "at the corners as i1Profiler asked.\n\n"
    "To be sure, you can:\n"
    "•  measure the sheet again in i1Profiler and aim carefully at the "
    "three corner patches: when i1Profiler asks for the corners, {aim}. "
    "Then import that measurement instead;\n"
    "•  compare a few patches by eye: look at some patches in the preview "
    "and check that each shows the colour of the patch at the same place on "
    "your printed sheet.",
    approved=False)
_I1IO_AIM_WHY_TEXT = dict(_I1IO_WHY_TEXT, **{"few-strips":
                                             _I1IO_WHY_FEW_STRIPS})


def i1io_aim_unchecked_text(why: str, nums: dict) -> "tuple[str, str]":
    """(title, body) of M-IMPORT-I1IO-AIM-UNCHECKED for the reason *why*
    (`workflow.i1io.measure_chart.aim_unchecked_why`)."""
    kw = i1io_cannot_check_kw(why, nums)
    kw["why"] = tr(_I1IO_AIM_WHY_TEXT.get(why, _I1IO_WHY_NO_COLOURS))
    return M_IMPORT_I1IO_AIM_UNCHECKED.render(**kw)


# --- PROPOSED: an i1iO chart of SEVERAL pages, measured with i1Profiler's
#: "Measure Chart" one sheet at a time (the i1iO Beta, 2026-11-16, design
#: `ChromIQ-work/2026-11-16_i1io_multipage_import/`). One file per sheet; the
#: page of each file is worked out from its grid and its colours
#: (`workflow.i1io.pages`), never typed.
#:
#: The Start window of a profiling chart of several pages. {sheets}: one line
#: per page (M-I1IO-MEASURE-CHART-PAGES-PARTS); {lay}: the lay part of
#: M-I1IO-MEASURE-CHART-PARTS without names.
M_I1IO_MEASURE_CHART_PAGES = _m(
    "M-I1IO-MEASURE-CHART-PAGES",
    "Measure this i1iO chart with i1Profiler, one sheet at a time",
    "This chart was made for the X-Rite i1iO scanning table, and it has "
    "{pages} pages. ChromIQ can drive the table itself (a Beta), but not "
    "with this chart. It drives the table only with a chart it made for the "
    "table in a project, kept in the project's own folders, with the file "
    "ChromIQ wrote beside it (the chart's name with the ending "
    "“.i1io.json”). This chart is not such a chart, for example because it "
    "was opened from another folder. To measure it with the table through "
    "ChromIQ, make the chart again in your project: on the Create Chart tab, "
    "choose “i1iO 2 + i1Pro 2” as the instrument and create it. Then print "
    "it on the Print Chart tab and press Start Measurement on this tab: the "
    "table measures it.\n\n"
    "You can also measure the sheets on the table with X-Rite's i1Profiler, "
    "one sheet at a time, and bring the measurements back here. ChromIQ then "
    "works out which page each file belongs to, puts every reading on its "
    "own patch and checks from the colours that the sheet lay the right way. "
    "Nothing is wrong with the chart. Please keep in mind that the layout "
    "may still change once more i1iO owners have tested it, so a later "
    "version may ask you to print the chart again.\n\n"
    "For every sheet:\n"
    "1. {lay}\n"
    "2. In i1Profiler, start the chart measurement for the i1iO that asks "
    "only for the number of columns and rows (X-Rite calls it \"Measure "
    "Chart\"), and choose \"Single scan\".\n"
    "3. When i1Profiler asks for the size of the chart, set it to the "
    "columns and rows of this sheet in the list below. Columns are the "
    "patches along one strip, rows are the strips. The last sheet often has "
    "fewer rows than the others.\n"
    "4. When i1Profiler asks for the corners, push the arm until the cross "
    "hair of its sight sits on the centre of this sheet's top-left corner "
    "patch, then of its bottom-left one, then of its bottom-right one, in "
    "that order, and press the button on the i1Pro each time. The list below "
    "names these patches where the chart prints names. Then check the "
    "corners i1Profiler shows and confirm them.\n"
    "5. When the scan has finished, save the measurement as a .cmxf file "
    "(\"Measurement only\"), one file for each sheet. A text export is not "
    "enough, because only the .cmxf file says where on the sheet each "
    "reading was taken.\n\n"
    "The sheets:\n{sheets}\n\n"
    "Back in ChromIQ, press the green folder button under Import "
    "Measurement on this tab, choose the files and press Import "
    "Measurement. You can import them one at a time, in any order, or "
    "choose several at once. ChromIQ works out from the grid and the colours "
    "which page each file is, and asks you when it cannot tell. Once every "
    "page is in, the measurement is complete and you can build the profile. "
    "Measure all sheets with the same instrument and the same setting.\n\n"
    "Good to know: on a chart whose patch order is not randomised, the last "
    "sheet can end in patches that look alike, so ChromIQ may refuse it even "
    "when it was measured correctly; if that happens, make the chart again in "
    "Create Chart with “Randomise patch order” ticked.\n\n"
    "Bringing back several sheets is new: so far it has been tried with one "
    "real measurement of a single sheet and with measurement files that "
    "ChromIQ's own tests make up, not yet with a real measurement of several "
    "sheets.\n\n"
    "The words in quotation marks are i1Profiler's own, as the English "
    "i1Profiler shows them. If your i1Profiler runs in another language, it "
    "shows them in that language, in the same places.",
    approved=False)
_I1IO_SHEET_NAMED = (
    "•  page {page} (marked {page}/{pages} on the sheet): {cols} columns and "
    "{rows} rows; corner patches {p1}, {p2} and {p3}")
_I1IO_SHEET_UNNAMED = (
    "•  page {page} (marked {page}/{pages} on the sheet): {cols} columns and "
    "{rows} rows")
M_I1IO_MEASURE_CHART_PAGES_PARTS = _m(
    "M-I1IO-MEASURE-CHART-PAGES-PARTS",
    "Measure this i1iO chart with i1Profiler, one sheet at a time: the parts",
    "\n".join((_I1IO_SHEET_NAMED, _I1IO_SHEET_UNNAMED)),
    approved=False)


def i1io_measure_chart_pages_window(sheets: "list[dict]", crosses: bool,
                                    by_hand: bool) -> "tuple[str, str]":
    """(title, body) of the Start window of a profiling i1iO chart of
    several pages; *sheets*: `workflow.i1io.pages.page_names` per page."""
    lines = []
    for s in sheets:
        part = _I1IO_SHEET_NAMED if s.get("labelled", True) \
            else _I1IO_SHEET_UNNAMED
        lines.append(tr(part).format(
            page=s.get("page", ""), pages=s.get("pages", ""),
            cols=s.get("cols", "?"), rows=s.get("rows", "?"),
            p1=s.get("p1", ""), p2=s.get("p2", ""), p3=s.get("p3", "")))
    title, body = M_I1IO_MEASURE_CHART_PAGES.render(
        pages=len(sheets), lay=tr(_I1IO_MC_LAY_UNNAMED),
        sheets="\n".join(lines))
    if crosses:
        body += "\n\n" + tr(_I1IO_MC_CROSSES_PAGES)
    body += "\n\n" + tr(_I1IO_OTHER_WAY_BY_HAND if by_hand
                        else _I1IO_OTHER_WAY_PATCH_SETS)
    return title, body


#: On a chart with crosses: the crosses paragraph of the one-page window,
#: without its "of step 4" (the steps differ here).
_I1IO_MC_CROSSES_PAGES = (
    "About the three small numbered crosses on these sheets: they are for "
    "measuring with the table in ChromIQ itself, on a chart that ChromIQ "
    "drives the table with. Do not aim at them for i1Profiler: they sit 10 "
    "to 15 mm outside the patches, and i1Profiler needs the centres of the "
    "three corner patches.")

#: Why a file of a chart of several pages is refused (`pages.match_file`),
#: the {reason} of M-IMPORT-I1IO-REFUSED. {grids}: page grids joined by
#: "; " (the grid part); {pages}: page numbers joined by ", ".
_I1IO_PAGES_NO_GRID = (
    "i1Profiler measured this sheet as a grid of {got_cols} columns and "
    "{got_rows} rows, and no page of this chart has that grid ({grids}). "
    "With other numbers i1Profiler spreads its grid over other places on the "
    "sheet, so the readings are not readings of this chart's patches. "
    "Measure the sheet again and set the size of the chart to the columns "
    "and rows of its page, as the Start window of this chart lists them")
_I1IO_PAGES_GRID_PART = "page {page}: {cols} columns and {rows} rows"
_I1IO_PAGES_ON_PAGE = (
    "this file has the grid of page {page} of this chart, and checked "
    "against that page: {reason}")
_I1IO_PAGES_NONE = (
    "this file has the grid of more than one page of this chart (pages "
    "{pages}), and its colours fit none of them. Either it is a measurement "
    "of another sheet, or the sheet lay turned or its three corner patches "
    "were aimed at in another order. Check that you measured a sheet of this "
    "run's chart, lay it on the table as the preview shows it, aim at its "
    "three corner patches as the Start window of this chart lists them, and "
    "measure again")
_I1IO_PAGES_CONDITION = (
    "this file holds readings in the measurement condition {got}, and the "
    "pages already imported into this run were measured in {want}. One "
    "measurement must not mix conditions, so ChromIQ does not file it. "
    "Import this sheet in {want}: if the file holds both, choose {want} when "
    "ChromIQ asks; otherwise measure the sheet again in i1Profiler with the "
    "same setting as the other sheets")
_I1IO_PAGES_INSTRUMENT = (
    "this file was measured with another instrument ({got}) than the pages "
    "already imported into this run ({want}). One measurement must not mix "
    "instruments, because no two instruments read quite alike, so ChromIQ "
    "does not file it. Measure this sheet with the same instrument as the "
    "other sheets")
_I1IO_PAGES_UNIT = (
    "this file was measured with another instrument of the same kind "
    "({got}) than the pages already imported into this run: its serial "
    "number is not theirs. One measurement must not mix instruments, because "
    "no two instruments read quite alike, so ChromIQ does not file it. "
    "Measure this sheet with the same instrument as the other sheets")
_I1IO_PAGES_TWICE = (
    "you chose {first} and {second} together, and both are measurements of "
    "page {page}. ChromIQ files one measurement for each page, so it has "
    "filed neither of them, nor any other file you chose with them. Choose "
    "one file for each page and import again")
#: Several files chosen at once, and one of them is not a Measure Chart
#: measurement (a .ti3, a text export, a measurement with its own device
#: values): it is judged on its own, by the ordinary import.
_I1IO_PAGES_NOT_MC = (
    "{name} is not an i1Profiler \"Measure Chart\" measurement of one sheet "
    "of this chart, so ChromIQ cannot import it together with the sheets. "
    "Nothing has been filed from any of the files you chose. Choose that file "
    "on its own to import it, and the sheets' .cmxf files together")
#: A verification chart of several pages (the Measure tab's verification
#: door), replacing M-IMPORT-I1IO-REASONS' "pages" line there.
_I1IO_PAGES_VERIFY = (
    "this verification chart has {pages} pages, and ChromIQ brings back "
    "i1Profiler measurements of several sheets only for a profiling run, so "
    "far. For a verification chart that needs a later version; the "
    "measurement itself may well be fine, so keep the file")
M_IMPORT_I1IO_PAGES_REASONS = _m(
    "M-IMPORT-I1IO-PAGES-REASONS",
    "An i1Profiler \"Measure Chart\" measurement of one sheet of an i1iO "
    "chart of several pages: the reasons",
    "\n".join((_I1IO_PAGES_NO_GRID, _I1IO_PAGES_GRID_PART,
               _I1IO_PAGES_ON_PAGE, _I1IO_PAGES_NONE, _I1IO_PAGES_CONDITION,
               _I1IO_PAGES_INSTRUMENT, _I1IO_PAGES_UNIT, _I1IO_PAGES_TWICE,
               _I1IO_PAGES_NOT_MC, _I1IO_PAGES_VERIFY)),
    approved=False)


def i1io_pages_reason(code: str, **kw) -> str:
    """The {reason} of a refused file of a chart of several pages."""
    if code == "no-grid":
        grids = "; ".join(tr(_I1IO_PAGES_GRID_PART).format(
            page=p, cols=c, rows=r) for p, c, r in kw.get("grids", ()))
        return tr(_I1IO_PAGES_NO_GRID).format(
            got_cols=kw.get("got_cols", 0), got_rows=kw.get("got_rows", 0),
            grids=grids)
    if code == "on-page":
        return tr(_I1IO_PAGES_ON_PAGE).format(page=kw.get("page", ""),
                                              reason=kw.get("reason", ""))
    if code == "none":
        return tr(_I1IO_PAGES_NONE).format(
            pages=", ".join(str(p) for p in kw.get("pages", ())))
    if code == "condition":
        return tr(_I1IO_PAGES_CONDITION).format(got=kw.get("got", ""),
                                                want=kw.get("want", ""))
    if code == "instrument":
        return tr(_I1IO_PAGES_INSTRUMENT).format(got=kw.get("got", ""),
                                                 want=kw.get("want", ""))
    if code == "unit":
        return tr(_I1IO_PAGES_UNIT).format(got=kw.get("got", ""))
    if code == "twice":
        return tr(_I1IO_PAGES_TWICE).format(
            first=kw.get("first", ""), second=kw.get("second", ""),
            page=kw.get("page", ""))
    if code == "not-mc":
        return tr(_I1IO_PAGES_NOT_MC).format(name=kw.get("name", ""))
    if code == "verify":
        return tr(_I1IO_PAGES_VERIFY).format(pages=kw.get("pages", ""))
    return tr(_I1IO_PAGES_NONE).format(pages="")


#: Several pages pass the checks for one file (identical grids, colours that
#: cannot tell them apart): the person picks the page. Buttons: one "Page
#: {page}" per page that passed, and Cancel (the default, nothing changes).
#: {pages}: one line per page (the sheet parts above); {name}: the file.
M_IMPORT_I1IO_WHICH_PAGE = _m(
    "M-IMPORT-I1IO-WHICH-PAGE",
    "Which page of the chart is this?",
    "{name} is an i1Profiler \"Measure Chart\" measurement of a sheet of "
    "this chart, and its colours cannot show for certain which of the "
    "chart's pages it is. ChromIQ puts every reading on the patch at its "
    "place on the page you choose and then checks the file against that "
    "page, so choose the page of the sheet you measured. Each sheet shows "
    "its page number beside the chart's name, and its corner patches are "
    "listed here:\n\n{pages}\n\n"
    "If you are not sure, press Cancel: nothing is imported, and you can "
    "look at the sheet first.",
    approved=False)
_I1IO_PAGE_BUTTON = "Page {page}"

#: A file for a page the run already holds. Buttons "Replace page" and
#: Cancel (the default).
M_IMPORT_I1IO_PAGE_REPLACE = _m(
    "M-IMPORT-I1IO-PAGE-REPLACE",
    "Page {page} is already imported",
    "This run already holds a measurement of page {page} of the chart, "
    "imported from {old}. {name} is a measurement of the same page.\n\n"
    "Replace the page with the new file? The measurement of the page "
    "imported before is moved to the run's \"old\" folder, not deleted. "
    "Nothing else changes.",
    approved=False)
_I1IO_REPLACE_BUTTON = "Replace page"

#: The very same file (same checksum) for a page the run already holds.
M_IMPORT_I1IO_PAGE_SAME = _m(
    "M-IMPORT-I1IO-PAGE-SAME",
    "This page is already imported",
    "{name} is the very file that was imported for page {page} before, so "
    "there is nothing new in it. Nothing has been changed.",
    approved=False)

#: After an import that left pages missing. {done}: the first part,
#: {missing}: the second (one page or several).
_I1IO_DONE_ONE = ("Page {page} of {pages} is now stored in this run: ChromIQ "
                  "put each of its readings on its own patch.")
_I1IO_DONE_MANY = ("Pages {list} of {pages} are now stored in this run: "
                   "ChromIQ put each of their readings on its own patch.")
_I1IO_MISSING_ONE = "Still to import: page {list}."
_I1IO_MISSING_MANY = "Still to import: pages {list}."
M_IMPORT_I1IO_PAGE_FILED = _m(
    "M-IMPORT-I1IO-PAGE-FILED",
    "Part of the measurement is imported",
    "{done}\n\n"
    "{missing}\n\n"
    "Measure the sheets still missing the same way, with the same "
    "instrument and the same setting, and import their files here. You can close ChromIQ in "
    "between: the pages already imported stay in the run. Until every page "
    "is in, the run has no measurement yet, so a profile cannot be built "
    "from it.",
    approved=False)
M_IMPORT_I1IO_PAGE_FILED_PARTS = _m(
    "M-IMPORT-I1IO-PAGE-FILED-PARTS",
    "Part of the measurement is imported: the parts",
    "\n".join((_I1IO_DONE_ONE, _I1IO_DONE_MANY, _I1IO_MISSING_ONE,
               _I1IO_MISSING_MANY)),
    approved=False)


def _page_list(pages) -> str:
    return ", ".join(str(p) for p in pages)


def i1io_missing_text(missing) -> str:
    missing = list(missing)
    return tr(_I1IO_MISSING_ONE if len(missing) == 1 else _I1IO_MISSING_MANY
              ).format(list=_page_list(missing))


def i1io_page_filed_window(filed, total: int, missing
                           ) -> "tuple[str, str]":
    filed = list(filed)
    done = (tr(_I1IO_DONE_ONE).format(page=filed[0], pages=total)
            if len(filed) == 1 else
            tr(_I1IO_DONE_MANY).format(list=_page_list(filed), pages=total))
    return M_IMPORT_I1IO_PAGE_FILED.render(done=done,
                                           missing=i1io_missing_text(missing))


#: Build Profile while the bar's run holds some pages and no measurement.
M_PROFILE_I1IO_PAGES_MISSING = _m(
    "M-PROFILE-I1IO-PAGES-MISSING",
    "The measurement of this run is not complete yet",
    "This run's chart has {pages} pages, measured one sheet at a time, and "
    "not every page is imported yet. {missing}\n\n"
    "A profile built from some of the pages would describe only part of the "
    "chart, so ChromIQ does not build one yet. Import the missing pages on "
    "the Measure tab with Import Measurement. Once every page is in, the "
    "measurement is complete and you can build the profile here.",
    approved=False)

#: The import panel (Measure tab) and the log lines of a chart of several
#: pages. The "[OK]" prefix stays English as in every log line.
_I1IO_PANEL_PAGES = (
    "This chart has {pages} pages, measured one sheet at a time, one file "
    "for each sheet. ChromIQ works out which page each file is.")
_I1IO_PANEL_NONE_YET = "No page is imported yet."
_I1IO_PANEL_HAVE_ONE = "Imported so far: page {list}."
_I1IO_PANEL_HAVE_MANY = "Imported so far: pages {list}."
_I1IO_PANEL_COMPLETE = (
    "Every page is imported, and the run holds the whole measurement.")
_I1IO_LOG_STORED = (
    "[OK] Stored as page {page} of {pages} of this run: {path}")
_I1IO_LOG_MERGED = (
    "[OK] Every page is in: ChromIQ joined the {pages} pages into one "
    "measurement of {count} readings.")
#: Create Chart over a run holding some pages and no measurement yet
#: (M-CHART-PROFILING's {items}; the challenge of 2026-11-16, M1).
_I1IO_CHART_ITEM_PAGES_ONE = (
    "•  the measurement of one sheet imported so far (one of this chart's "
    "{pages} pages)")
_I1IO_CHART_ITEM_PAGES = (
    "•  the measurements of {n} sheets imported so far (of this chart's "
    "{pages} pages)")
M_I1IO_PAGES_PANEL = _m(
    "M-I1IO-PAGES-PANEL",
    "An i1iO chart of several pages: the import panel and the log",
    "\n".join((_I1IO_PANEL_PAGES, _I1IO_PANEL_NONE_YET, _I1IO_PANEL_HAVE_ONE,
               _I1IO_PANEL_HAVE_MANY,
               _I1IO_PANEL_COMPLETE, _I1IO_LOG_STORED, _I1IO_LOG_MERGED,
               _I1IO_CHART_ITEM_PAGES_ONE, _I1IO_CHART_ITEM_PAGES)),
    approved=False)


def i1io_pages_panel_text(total: int, filled, missing,
                          complete: bool) -> str:
    """The import panel's lines for a chart of several pages."""
    parts = [tr(_I1IO_PANEL_PAGES).format(pages=total)]
    if complete:
        parts.append(tr(_I1IO_PANEL_COMPLETE))
        return " ".join(parts)
    filled = list(filled)
    parts.append(tr(_I1IO_PANEL_HAVE_ONE if len(filled) == 1
                    else _I1IO_PANEL_HAVE_MANY).format(list=_page_list(filled))
                 if filled else tr(_I1IO_PANEL_NONE_YET))
    parts.append(i1io_missing_text(missing))
    return " ".join(parts)


#: G1 of the design (the i1iSis Beta, one page): the device values agree with
#: the chart's i1Profiler test chart on every patch, and the colours clearly
#: show that the readings are not of their own patches ("cannot tell" files,
#: review m5).
_ISIS_IMPORT_COLOURS = (
    "the device values in this file agree with this chart's i1Profiler test "
    "chart, but the measured colours do not fit the chart's patches in that "
    "order. The device values only prove which test chart i1Profiler used, "
    "not how the sheet went through the instrument, so the sheet was "
    "probably fed the wrong way round, or another printout was measured. "
    "Feed the sheet as the Start window of this chart describes, bar end "
    "first against the left guide, and measure again")
M_IMPORT_ISIS_COLOURS = _m(
    "M-IMPORT-ISIS-COLOURS",
    "An i1iSis measurement whose colours do not fit the chart",
    _ISIS_IMPORT_COLOURS,
    approved=False)


def isis_colours_reason() -> str:
    return tr(_ISIS_IMPORT_COLOURS)


#: An i1iSis chart whose side file (and order file) is missing: nothing says
#: how many pages it has and on which grid it lies (item 63).
_ISIS_IMPORT_FILES = (
    "the file {side} beside this chart is missing or does not belong to it. "
    "ChromIQ needs it to check that an i1iSis measurement was read from the "
    "right sheet, the right way round. Import the measurement into the run "
    "the chart was made in, or make the chart again, print it and measure it")
M_IMPORT_ISIS_FILES = _m(
    "M-IMPORT-ISIS-FILES",
    "An i1iSis measurement of a chart whose own files are missing",
    _ISIS_IMPORT_FILES,
    approved=False)


def isis_files_missing_reason(side: str) -> str:
    return tr(_ISIS_IMPORT_FILES).format(side=side)


#: An i1iSis file that does not hold every patch of the chart (review 63, S3):
#: the turned chart's sentence said before it was never true of an i1iSis.
_ISIS_IMPORT_PARTIAL = (
    "this file holds {got} of the {total} patches of this i1iSis chart, and "
    "ChromIQ can only bring an i1iSis measurement back when every patch has "
    "been measured. Measure the chart again in i1Profiler, save the whole "
    "measurement and import that file")
M_IMPORT_ISIS_PARTIAL = _m(
    "M-IMPORT-ISIS-PARTIAL",
    "An i1iSis measurement that does not hold every patch",
    _ISIS_IMPORT_PARTIAL,
    approved=False)


def isis_partial_reason(got: int, total: int) -> str:
    return tr(_ISIS_IMPORT_PARTIAL).format(got=got, total=total)


#: A randomised i1iSis chart that repeats its colours so that the readings fit
#: its patches in more than one order (one colour above all): refused, as the
#: turned chart's measurement is, with a sentence that is true of an i1iSis
#: (review of part 1 of the pieces work, S3). One page and several.
_ISIS_IMPORT_ORDER_UNKNOWN = (
    "some patches of this i1iSis chart have the same colour as others, so "
    "the readings fit them in more than one order, and the chart was laid out "
    "with “Randomise patch order”, so ChromIQ cannot tell which patch each "
    "reading belongs to. Nothing has been filed. For a chart like this (an "
    "evenness chart, say), switch “Randomise patch order” off, make the chart "
    "again, print it and measure it: then ChromIQ can bring the measurement "
    "back")
M_IMPORT_ISIS_ORDER_UNKNOWN = _m(
    "M-IMPORT-ISIS-ORDER-UNKNOWN",
    "An i1iSis measurement whose readings fit more than one order",
    _ISIS_IMPORT_ORDER_UNKNOWN,
    approved=False)


def isis_order_unknown_reason() -> str:
    return tr(_ISIS_IMPORT_ORDER_UNKNOWN)


# ---- an i1iSis measurement of a chart of several pages (part 1 of the i1iSis
# pieces work, `workflow.isis.import_pages`) ---------------------------------

#: Whole pages are missing: they are named. {missing}: "2" or "2 and 3".
_ISIS_IMPORT_PAGES_MISSING_ONE = (
    "this file holds the readings of {have} of the {pages} pages of this "
    "i1iSis chart: page {missing} is not in it. Nothing has been filed. "
    "ChromIQ can only bring an "
    "i1iSis measurement back when every page has been measured. Measure all "
    "pages in i1Profiler, save them as one measurement and import that file")
_ISIS_IMPORT_PAGES_MISSING_MANY = (
    "this file holds the readings of {have} of the {pages} pages of this "
    "i1iSis chart: pages {missing} are not in it. Nothing has been filed. "
    "ChromIQ can only bring an "
    "i1iSis measurement back when every page has been measured. Measure all "
    "pages in i1Profiler, save them as one measurement and import that file")
M_IMPORT_ISIS_PAGES_MISSING = _m(
    "M-IMPORT-ISIS-PAGES-MISSING",
    "An i1iSis measurement that lacks whole pages",
    _ISIS_IMPORT_PAGES_MISSING_ONE + "\n" + _ISIS_IMPORT_PAGES_MISSING_MANY,
    approved=False)


def _and_list(numbers) -> str:
    numbers = [str(n) for n in numbers]
    if len(numbers) == 1:
        return numbers[0]
    return tr("{first} and {last}").format(first=", ".join(numbers[:-1]),
                                            last=numbers[-1])


def isis_pages_missing_reason(have: int, pages: int, missing) -> str:
    missing = list(missing)
    text = (_ISIS_IMPORT_PAGES_MISSING_ONE if len(missing) == 1
            else _ISIS_IMPORT_PAGES_MISSING_MANY)
    return tr(text).format(have=have, pages=pages,
                           missing=_and_list(missing))


#: A page holds the readings of another page (pages swapped, one page fed
#: twice, the pages in another order).
_ISIS_IMPORT_PAGES_MIXED = (
    "the readings of page {page} in this file fit the patches of page "
    "{other} of this i1iSis chart, not its own. Nothing has been filed. The "
    "pages probably went through the i1iSis in another order, or one page "
    "went through twice. Feed every page once, in the order of their page "
    "numbers, bar end first "
    "against the left guide, and measure again")
M_IMPORT_ISIS_PAGES_MIXED = _m(
    "M-IMPORT-ISIS-PAGES-MIXED",
    "An i1iSis measurement whose pages are mixed up",
    _ISIS_IMPORT_PAGES_MIXED,
    approved=False)


def isis_pages_mixed_reason(page: int, other: int) -> str:
    return tr(_ISIS_IMPORT_PAGES_MIXED).format(page=page, other=other)


#: A form of i1Profiler's several-page file other than those ChromIQ's own
#: .txf predicts (none is on record yet): the patches numbered again on every
#: page, or places of another kind whose colours do not clear every page.
_ISIS_IMPORT_PAGES_FORM = (
    "this file is a measurement of an i1iSis chart with {pages} pages, but "
    "it records the pages in a way ChromIQ has not seen from i1Profiler yet, "
    "so ChromIQ cannot be sure which page each reading belongs to. Nothing "
    "has been filed. Please send us this file on GitHub, so that ChromIQ can "
    "learn to read it")
M_IMPORT_ISIS_PAGES_FORM = _m(
    "M-IMPORT-ISIS-PAGES-FORM",
    "An i1iSis measurement of several pages in a form not seen yet",
    _ISIS_IMPORT_PAGES_FORM,
    approved=False)


def isis_pages_form_reason(pages: int) -> str:
    return tr(_ISIS_IMPORT_PAGES_FORM).format(pages=pages)


#: i1Profiler laid the chart out on another grid than its test chart asks.
_ISIS_IMPORT_PAGES_GRID = (
    "i1Profiler laid this chart out as {got_cols} columns and {got_rows} "
    "rows on {got_pages} pages, but the chart's i1Profiler test chart asks "
    "for {cols} columns and {rows} rows on {pages} pages, so the readings "
    "would sit on other patches. Nothing has been filed. Load the test chart "
    "again, change nothing "
    "on i1Profiler's Test Chart page, measure and import the new file")
#: ...when the file does not say how many pages (NumberPatchPages "0").
_ISIS_IMPORT_PAGES_GRID_NO_PAGES = (
    "i1Profiler laid this chart out as {got_cols} columns and {got_rows} "
    "rows a page, but the chart's i1Profiler test chart asks for {cols} "
    "columns and {rows} rows a page, so the readings would sit on other "
    "patches. Nothing has been filed. Load the test chart again, change "
    "nothing on "
    "i1Profiler's Test Chart page, measure and import the new file")
M_IMPORT_ISIS_PAGES_GRID = _m(
    "M-IMPORT-ISIS-PAGES-GRID",
    "An i1iSis measurement of several pages on another grid",
    _ISIS_IMPORT_PAGES_GRID + "\n" + _ISIS_IMPORT_PAGES_GRID_NO_PAGES,
    approved=False)


def isis_pages_grid_reason(cols, rows, pages, got_cols, got_rows,
                           got_pages) -> str:
    text = (_ISIS_IMPORT_PAGES_GRID if got_pages
            else _ISIS_IMPORT_PAGES_GRID_NO_PAGES)
    return tr(text).format(cols=cols, rows=rows, pages=pages,
                           got_cols=got_cols, got_rows=got_rows,
                           got_pages=got_pages)


#: The question when the pages of a measurement cannot be told apart by
#: their colours. Cancel is the default.
M_IMPORT_ISIS_PAGES_CANNOT_CHECK = _m(
    "M-IMPORT-ISIS-PAGES-CANNOT-CHECK",
    "ChromIQ cannot tell the pages of this measurement apart",
    "i1Profiler copies the device values of its test chart into the "
    "measurement, so they do not show in which order the pages went through "
    "the i1iSis. ChromIQ normally sees that from the measured colours, but "
    "the pages of this chart look so much alike that the readings of one "
    "page could also belong to another.\n\n"
    "ChromIQ has checked what it can: the test chart, the number of "
    "readings, i1Profiler's grid if the file records it, and each page by "
    "itself. The import is right only if every page went in once, in the "
    "order of their page numbers, bar end first against the left guide.\n\n"
    "Import the measurement?",
    approved=False)


#: The question when an i1iSis chart is not randomised and its colours cannot
#: show how the sheet was fed (item 63, `workflow.isis.import_check`). Cancel
#: is the default. {why}: one of the parts below.
M_IMPORT_ISIS_CANNOT_CHECK = _m(
    "M-IMPORT-ISIS-CANNOT-CHECK",
    "ChromIQ cannot check this sheet from its colours",
    "i1Profiler copies the device values of its test chart into the "
    "measurement, so they do not show how the sheet went through the i1iSis. "
    "ChromIQ normally sees that from the measured colours. This chart was "
    "laid out without “Randomise patch order”, and here the colours cannot "
    "show it, because {why}.\n\n"
    "ChromIQ has checked what it can: the test chart, the number of "
    "readings, i1Profiler's grid if the file records it, and that the "
    "readings do not clearly fit better another way of feeding the sheet. "
    "The import is right only if the sheet went in as the Start window of "
    "this chart describes: bar end first, against the left guide.\n\n"
    "Tip: if you lay out your next chart with “Randomise patch order” on, "
    "ChromIQ can usually check this by itself.\n\n"
    "Import the measurement?",
    approved=False)
_ISIS_WHY_WAY = ("its patches repeat or change so regularly that the "
                 "readings could also belong to neighbouring patches")
_ISIS_WHY_WHOLE = ("the readings follow the colours this chart should have "
                   "only loosely")
M_IMPORT_ISIS_CANNOT_CHECK_PARTS = _m(
    "M-IMPORT-ISIS-CANNOT-CHECK-PARTS",
    "ChromIQ cannot check this sheet from its colours: the reasons (i1iSis)",
    "\n".join((_ISIS_WHY_WAY, _ISIS_WHY_WHOLE)),
    approved=False)


def isis_question(why: str) -> "tuple":
    """(message, placeholders) of the question an i1iSis import asks for
    *why* (`ImportVerdict.isis_ask_why`): M-IMPORT-ISIS-PAGES-CANNOT-CHECK
    when the pages cannot be told apart, else M-IMPORT-ISIS-CANNOT-CHECK."""
    if why == "pages":
        return M_IMPORT_ISIS_PAGES_CANNOT_CHECK, {}
    return M_IMPORT_ISIS_CANNOT_CHECK, isis_cannot_check_kw(why)


def isis_cannot_check_kw(why: str) -> dict:
    """The placeholder of M-IMPORT-ISIS-CANNOT-CHECK; the other reasons are
    the i1iO's own (M-IMPORT-I1IO-CANNOT-CHECK-PARTS)."""
    return dict(why=tr({"few": _I1IO_WHY_FEW, "similar": _I1IO_WHY_SIMILAR,
                        "way": _ISIS_WHY_WAY, "whole": _ISIS_WHY_WHOLE,
                        }.get(why, _I1IO_WHY_NO_COLOURS)))

#: Start pressed on an X-Rite i1iSis chart while the Beta "X-Rite i1iSis
#: charts" is on: ChromIQ cannot talk to the instrument, the chart is
#: measured in i1Profiler (PROPOSAL v2 §10). {cut_or_not} is
#: `workflow.isis.chart.cut_instruction`, {multipage_note} empty or
#: M_ISIS_MULTIPAGE_NOTE.
_ISIS_NOT_YET_BODY = (
    "ChromIQ cannot talk to the X-Rite i1iSis family, so this chart is "
    "measured in X-Rite's i1Profiler and the measurement is brought back "
    "here. Nothing is wrong with the chart.\n\n"
    "1. {cut_or_not}\n"
    "2. In i1Profiler choose Advanced mode, then Printer > Profiling. Go to "
    "the Test Chart page, click Load and pick {txf} from this run's exports "
    "folder. Answer No when i1Profiler asks to copy it.\n"
    "3. Check that i1Profiler shows {cols} columns, {rows} rows and {pages} "
    "pages. Change nothing on that page and do not go back to the Patch "
    "Set page: any change makes i1Profiler expect a different sheet.\n"
    "4. On the next page choose Single scan (M2), or Dual scan if you want "
    "M0 for brightener (FWA) compensation (and M1 on an i1iSis 2). Measure, "
    "feeding the sheet bar end first against the left guide.\n"
    "5. Save the measurement (as .mxf for Dual scan; .txt works for Single "
    "scan). You do not need to build a profile in i1Profiler.\n"
    "6. Back in ChromIQ, use Import Measurement on this run.\n"
    "{multipage_note}\n"
    "This chart has not yet been read by a real i1iSis. If i1Profiler or the "
    "instrument refuses it, please tell us on GitHub.")
M_ISIS_NOT_YET = _m(
    "M-ISIS-NOT-YET",
    "Measuring with an i1iSis happens in i1Profiler",
    _ISIS_NOT_YET_BODY,
    approved=False,
    # one page said in the singular (house rule: no "page(s)")
    body_one=_ISIS_NOT_YET_BODY.replace(
        "{rows} rows and {pages} pages.", "{rows} rows and 1 page."),
    count_key="pages")

#: Start pressed on an i1iSis chart that is not an RGB chart: no i1Profiler
#: test chart could be written for it in this version.
M_ISIS_NO_TXF = _m(
    "M-ISIS-NO-TXF",
    "This i1iSis chart has no i1Profiler test chart",
    "ChromIQ cannot talk to the X-Rite i1iSis family, so an i1iSis chart is "
    "measured in X-Rite's i1Profiler. For that, ChromIQ saves an i1Profiler "
    "test chart (.txf) beside the chart, which makes i1Profiler expect "
    "exactly this sheet. In this version that file is written for RGB "
    "charts only, and this chart uses other inks, so there is none, and "
    "i1Profiler would expect a sheet of its own instead of this one.\n\n"
    "What you can do: make the chart again as an RGB chart if your printer "
    "takes RGB, or wait for a later version. Nothing is wrong with the chart "
    "itself.",
    approved=False)

#: "Show row indicators" is on for an i1iSis chart, but the row numbers could
#: not be drawn: they go right of the right diamonds, inside the outline, and
#: the chart already fills the width it may take on this paper, even with the
#: numbers at their smallest size (4.3.39 integration). The Create Chart log
#: line, and a note on the panel's "i1iSis chart (Beta)" group. What makes
#: room was measured on the layout (A4 / Letter with tight margins: off,
#: wider side margins or A3 each leave room).
M_ISIS_ROW_NUMBERS_NO_ROOM = _m(
    "M-ISIS-ROW-NUMBERS-NO-ROOM",
    "No room for the row numbers on this sheet",
    "“Show row indicators” is on, but the row numbers were left off this "
    "sheet: they print to the right of the chart, inside its dashed outline, "
    "and on this paper the chart already takes all the width it may, even "
    "with the numbers set at their smallest size. To make room, switch off "
    "“Tight margins” if it is on, set wider left and right page margins (the "
    "chart then gets fewer columns and the numbers fit beside it), or use "
    "wider paper. The chart can be printed and measured as it is.",
    approved=False)


def isis_row_numbers_no_room_text() -> str:
    """The body of M-ISIS-ROW-NUMBERS-NO-ROOM (the log line, the panel
    note)."""
    return M_ISIS_ROW_NUMBERS_NO_ROOM.render()[1]

#: Generate in Guided, with the run's own patch set bound, when that set
#: laid out with the settings on screen takes another number of pages than
#: "Number of pages" asks for (the owner, 2026-11-15). {set_pages} and
#: {asked} are "1 page" / "{n} pages" phrases; {n} and {cap} patch counts.
M_GUIDED_SET_PAGES = _m(
    "M-GUIDED-SET-PAGES",
    "Your own patch set does not fit the pages you chose",
    "This run uses its own patch set of {n} patches, one you made, "
    "edited or loaded. With the settings on screen it takes "
    "{set_pages}, but “Number of pages” asks for {asked}.\n\nMake a new "
    "patch set: ChromIQ makes a new set of {cap} patches that fills "
    "{asked}, as Guided does for a new chart. Your own patch set is "
    "then replaced in this run.\n\nKeep my patches and lay them out "
    "again: the same patches are laid out again on {set_pages}. On a "
    "randomised chart, as Guided makes them, their order is shuffled "
    "again, so the chart you get is a new one to print.\n\nDo not "
    "generate: nothing is changed. Choose this if the chart is already "
    "printed and you want to measure the sheets you have.\n\nIf the run "
    "already has a measurement, ChromIQ has asked you about it just "
    "before this question, as always. It is only moved aside if you "
    "generate a chart.",
    approved=False)

#: The Create Chart log line for an i1iSis chart that is not RGB.
_ISIS_NO_TXF_LOG = ("[WARNING] No i1Profiler test chart (.txf) was written "
                   "for this i1iSis chart: in this version it is written for "
                   "RGB charts only, so this chart cannot be measured in "
                   "i1Profiler as it is printed. Make it as an RGB chart to "
                   "measure it with an i1iSis.")

#: {multipage_note} of M-ISIS-NOT-YET for a chart of several pages (stage 1).
M_ISIS_MULTIPAGE_NOTE = ("This chart has {pages} pages. Measure all of "
                         "them in one go in i1Profiler, in the order of their "
                         "page numbers, and save them as one measurement: "
                         "that one file is what ChromIQ brings back.\n")

#: Start pressed on an X-Rite i1iSis chart while the Beta is off.
_ISIS_SUPPORT_OFF_TEXT = (
    "This chart was made for the X-Rite i1iSis with the Beta option "
    "“X-Rite i1iSis charts”. Switch it on in Preferences > Beta to work "
    "with this chart.")
M_ISIS_SUPPORT_OFF = _m(
    "M-ISIS-SUPPORT-OFF",
    "Turn on i1iSis charts to work with this chart",
    _ISIS_SUPPORT_OFF_TEXT + "\n\n"
    "Nothing is wrong with the chart, and nothing you have already measured "
    "is changed.",
    approved=False)

#: A layout no i1iSis can read even when the sheet is cut along its outline
#: (`workflow.isis.chart.IsisSheetRefused`): {reason} is the refusal's own
#: words.
M_ISIS_SHEET_CHECK = _m(
    "M-ISIS-SHEET-CHECK",
    "An i1iSis cannot read this chart",
    "This chart cannot be read by an {model}: {reason}. {what_to_do}",
    approved=False)
_ISIS_WHAT_TO_DO = ("Choose a larger page, smaller margins or a smaller "
                    "patch size, or the XL models if you have one.")


def isis_sheet_check_text(reason: str, recipe=None) -> str:
    """M-ISIS-SHEET-CHECK's body for a refusal *reason*."""
    from workflow.isis.support import device_name
    model = device_name(getattr(recipe, "isis_model", "") if recipe else "")
    return M_ISIS_SHEET_CHECK.render(model=model, reason=reason,
                                     what_to_do=tr(_ISIS_WHAT_TO_DO))[1]


#: The Print tab's note for a loaded i1iSis chart (M-ISIS-CUT in it when the
#: sheet must be cut).
M_ISIS_PRINT_NOTE = ("Feed this sheet into the i1iSis bar end first, against the left guide. "
                     "{cut_or_not}")

# ---- i1iSis charts in pieces (a Beta, `workflow.isis.pieces`) ------------

#: Behind the (i) of the pieces line in Create Chart: what is printed, cut
#: and fed. {sheets} "1 sheet" / "{n} sheets", {pieces} "{n} pieces",
#: {patches} a number, {piece} "210 x 297 mm".
_ISIS_PIECES_INFO = (
    "{sheets}, {pieces}, {patches} patches. This paper is wider or longer "
    "than the chosen i1iSis model takes, so the chart is printed on the "
    "whole sheet and cut into pieces of {piece}. Cut along the thin grey "
    "lines, not more than 2 mm off, then feed each piece by itself, bar end "
    "first, against the left guide. Every piece is a page of the chart with "
    "its own page number, and i1Profiler measures the pages one after the "
    "other. The preview here shows the pieces; the Print Chart tab shows the "
    "whole sheets. A paper the model takes as it is stays one chart, as "
    "before. A PDF of a chart in pieces has one page for every piece. For a "
    "CMYK chart no i1Profiler test chart (.txf) is written in this version, "
    "in pieces or not. Nobody has read a sheet in pieces with a real i1iSis "
    "yet.")
#: The chart's own record of its pieces cannot be trusted (damaged, or it
#: contradicts the recipe kept with it): nothing is drawn or moved aside.
_ISIS_PIECES_RECORD_BAD = (
    "This chart's own record of how its sheet is cut into pieces cannot be "
    "trusted: it is damaged, or it does not agree with the chart's other "
    "files. ChromIQ draws nothing from it, so that no sheet is printed that "
    "differs from the one this chart describes. Nothing was changed and "
    "nothing was moved aside. To go on, make a new chart on today's layout.")
#: A chart of an earlier version of the Beta on a paper that today is cut
#: into pieces or laid out upright.
_ISIS_PIECES_EARLIER = (
    "This chart was made by an earlier version of the i1iSis Beta, which "
    "laid it out as one chart on this paper. Today this paper is cut into "
    "pieces or laid out upright, so the chart cannot be drawn again as it "
    "was printed. Nothing was changed and nothing was moved aside. A sheet "
    "you printed before can still be measured and imported. To print again, "
    "make a new chart on today's layout.")
#: A chart whose record of its pieces is of a newer ChromIQ.
_ISIS_PIECES_NEWER = (
    "This chart was made by a newer ChromIQ, whose record of the pieces this "
    "version does not know. Nothing was drawn, changed or moved aside. Use "
    "that newer ChromIQ for this chart, or make a new chart on today's "
    "layout.")
#: A page size typed in pixels on a paper that is cut into pieces.
_ISIS_PIECES_PIXELS = (
    "This paper is cut into pieces for the i1iSis, and a page size typed in "
    "pixels cannot be cut into pieces exactly. Type the page size in "
    "millimetres or inches.")
#: The window before a Generate that would be refused for the reasons above,
#: and its way out.
_ISIS_PIECES_REFUSED_TITLE = "This chart cannot be drawn again as it is"
_ISIS_PIECES_NEW_LAYOUT = "Make a new chart on today's layout"
#: {cut_or_not} of a chart in pieces (`workflow.isis.chart.cut_instruction`).
_ISIS_CUT_PIECES = (
    "Cut the sheet along the thin grey lines into its pieces, not more than "
    "2 mm off, and feed the pieces one by one in page order, bar end first, "
    "against the left guide.")
_ISIS_CUT_PIECES_OUTLINE = (
    "Cut the sheet along the thin grey lines into its pieces, then cut each "
    "piece along its dashed outline before feeding it: as it is cut from the "
    "sheet, a piece would not sit where the i1iSis looks for it. Then feed the "
    "pieces one by one in page order, bar end first, against the left guide.")
#: The Print tab's note for a sheet of pieces: {n} pieces on the sheet shown,
#: {example} a page number as printed on a piece ("2/4").
_ISIS_PRINT_PIECES = (
    "This sheet holds {n} pieces of the chart. Print it at 100 %, without "
    "scaling, then cut along the thin grey lines, not more than 2 mm off. "
    "Every piece is a page of its own, with its page number on it, for "
    "example {example}: feed the pieces into the i1iSis one after the other, "
    "bar end first, against the left guide.")
_ISIS_PRINT_PIECES_ONE = (
    "This sheet holds one piece of the chart. Print it at 100 %, without "
    "scaling, cut along the thin grey line, not more than 2 mm off, and feed "
    "the piece into the i1iSis bar end first, against the left guide.")
#: The printer-edge note on a printed sheet of i1iSis pieces, after its
#: advice: what the margins are on such a sheet.
_ISIS_EDGE_PIECES = (
    "This sheet is cut into pieces, and the margins are each piece's own: "
    "what falls into the printer's edge lies on the pieces at the sheet's "
    "outer sides, and larger margins move it inward on every piece. The grey "
    "cut lines may be left off at the edge; they are not needed there.")
M_ISIS_PIECES_INFO = _m(
    "M-ISIS-PIECES-INFO", "A sheet that is cut into pieces",
    _ISIS_PIECES_INFO, approved=False)
M_ISIS_PIECES_REFUSED = _m(
    "M-ISIS-PIECES-REFUSED", _ISIS_PIECES_REFUSED_TITLE,
    "\n".join((_ISIS_PIECES_RECORD_BAD, _ISIS_PIECES_EARLIER,
               _ISIS_PIECES_NEWER, _ISIS_PIECES_PIXELS,
               _ISIS_PIECES_NEW_LAYOUT)), approved=False)
M_ISIS_PRINT_PIECES = _m(
    "M-ISIS-PRINT-PIECES", "Printing and cutting a sheet of i1iSis pieces",
    "\n".join((_ISIS_CUT_PIECES, _ISIS_CUT_PIECES_OUTLINE, _ISIS_PRINT_PIECES,
               _ISIS_PRINT_PIECES_ONE, _ISIS_EDGE_PIECES)), approved=False)


# ---- Barbieri Spectro 100xy charts (a Beta, `workflow.barbieri`) ----------

#: Start pressed on a Barbieri Spectro 100xy chart while the Beta "Barbieri
#: Spectro 100xy" is on: ChromIQ cannot talk to the instrument yet, so the
#: chart is measured in Barbieri's own program. Filled from the chart's side
#: file: {mode} the Spectro32 command of the opening (MR, MT, M5) and
#: {opening} its words, {grid_lines} one line per page with the numbers,
#: {aim} the upper-right patch, {first} the first patch read, {minutes} the
#: estimated reading time, {gateway_lines} the same grid in Gateway's
#: numbers, {side} the side file's name.
_BARBIERI_STEPS_BODY = (
    "ChromIQ cannot talk to the Barbieri Spectro 100xy yet, so this chart is "
    "measured in Barbieri's own program, Spectro32. Nothing is wrong with "
    "the chart. Here is how, step by step:\n\n"
    "1. {orient} A reflective sheet needs free paper on its left (the "
    "datasheets ask for 15 mm or 35 mm).\n"
    "2. In Spectro32 choose the measuring mode {mode} ({opening}).\n"
    "3. Enter the grid. The two spans run from the centre of the first patch "
    "to the centre of the last one, across and down, in 0.1 mm; then come "
    "the columns and the rows:\n{grid_lines}\n"
    "4. Aim the head at the centre of the upper-right patch, {aim}. "
    "{aim_hint} Save that position as the starting point.\n"
    "5. Start the reading. The table reads row by row from the top, each row "
    "from the left: {first} first, then the patch to its right, and so on. "
    "At the datasheet's pace this takes about {minutes} min.\n"
    "6. Save the files Spectro32 writes, and keep them unchanged.\n\n"
    "If you use Barbieri Gateway instead, enter these numbers and aim at the "
    "corners of the patch area it asks for:\n{gateway_lines}\n\n"
    "To bring the measurement back, choose IMPORT on this tab and pick the "
    "file Spectro32 saved (its name ends in “_measurements.txt”; one file "
    "for each page). ChromIQ finds every patch by the order the table read "
    "them, using this chart's side file ({side}), so keep that file beside "
    "the chart.\n\n"
    "This chart has not yet been read on a real Spectro 100xy. If Spectro32 "
    "or the instrument refuses it, please tell us on GitHub.")
#: {orient} of M-BARBIERI-STEPS, by what the first page really carries
#: (the side file's `marks` record): the bold corner and the start square,
#: the bold corner only, or neither (marks off, or margins too narrow).
_BARBIERI_ORIENT_MARKS_SQUARE = (
    "Lay the printed sheet or film on the table the right way up: the bold "
    "corner mark is at the upper right, and the small black square sits left "
    "of the first patch, {first}.")
_BARBIERI_ORIENT_MARKS = (
    "Lay the printed sheet or film on the table the right way up: the bold "
    "corner mark is at the upper right, and the first patch, {first}, is the "
    "top left one.")
_BARBIERI_ORIENT_SQUARE = (
    "Lay the printed sheet or film on the table the right way up: the small "
    "black square sits left of the first patch, {first}, at the top left.")
_BARBIERI_ORIENT_PLAIN = (
    "Lay the printed sheet or film on the table the right way up: the first "
    "patch, {first}, goes at the top left. The chart has no mark that shows "
    "which way it lies, so compare it with the chart preview in ChromIQ: the "
    "preview's top row of patches must be at the top.")
#: added after {orient} when page 1 has no bold corner but has the check
#: patches: the darkest patch sits at the first place
_BARBIERI_ORIENT_DARKEST = (
    "{first} is the darkest patch of the chart, which makes it easy to find.")
#: added after {orient} when another page carries other marks than page 1
_BARBIERI_ORIENT_PAGES_DIFFER = (
    "Not every page carries the same marks as page 1: lay each page the same "
    "way, with its first patch at the top left.")
#: {aim_hint}: the two aim ticks are printed, or they are not.
_BARBIERI_AIM_TICKS = "The two thin ticks in the margin cross there."
_BARBIERI_AIM_EYE = "Aim at the middle of that patch by eye."

M_BARBIERI_STEPS = _m(
    "M-BARBIERI-STEPS",
    "Measuring with the Barbieri Spectro 100xy happens in Spectro32",
    _BARBIERI_STEPS_BODY,
    approved=False)

#: One page's line of {grid_lines} and {gateway_lines} (M-BARBIERI-STEPS).
_BARBIERI_STEPS_GRID_LINE = (
    "Page {page}: {r}  (columns: {cols}, rows: {rows}; aim at {aim})")
_BARBIERI_STEPS_GATEWAY_LINE = (
    "Page {page}: patches across: {cols}, down: {rows}, target size "
    "{gx} x {gy} mm")
#: Added to a Gateway line when count x pitch is not a whole millimetre.
_BARBIERI_STEPS_GATEWAY_INEXACT = (
    " (columns x pitch and rows x pitch come to {ex} x {ey} mm: Gateway "
    "takes whole millimetres, so its far patches may lie a little off)")

#: Start pressed on a Barbieri chart while the Beta is off.
_BARBIERI_SUPPORT_OFF_TEXT = (
    "This chart was made for the Barbieri Spectro 100xy with the Beta "
    "option “Barbieri Spectro 100xy”. Switch it on in Preferences > Beta "
    "to work with this chart.")
M_BARBIERI_SUPPORT_OFF = _m(
    "M-BARBIERI-SUPPORT-OFF",
    "Turn on Barbieri charts to work with this chart",
    _BARBIERI_SUPPORT_OFF_TEXT + "\n\n"
    "Nothing is wrong with the chart, and nothing you have already measured "
    "is changed.",
    approved=False)

#: Create Chart log lines and warnings of a Barbieri chart.
_BARBIERI_ROUNDED = (
    "{asked} mm was rounded to {got} mm: the Spectro 100xy moves in steps of "
    "0.1 mm, and Spectro32 takes the grid in 0.1 mm, so every patch size and "
    "gap is a whole number of 0.1 mm steps.")
_BARBIERI_ROW_CAP = (
    "Rows that would fit down this page: {rows}. Barbieri Gateway reads at "
    "most {cap} patches down, so the chart has {cap} rows and the rest of "
    "the height stays empty. Choose larger patches or a smaller page to use "
    "it.")
_BARBIERI_COLUMN_CAP = (
    "{cols} columns would fit across this page, but Barbieri Gateway reads at "
    "most {cap} patches across, so the chart has {cap} columns and the rest "
    "of the width stays empty. Choose larger patches or a smaller page to "
    "use it.")
_BARBIERI_PATCH_SMALL = (
    "The patches ({patch} mm) are smaller than the measuring opening "
    "({opening} mm) with 0.25 mm of room on each side ({need} mm). The head "
    "may then read part of a neighbouring patch. The chart is made as you "
    "asked; choose larger patches if the readings look mixed.")
_BARBIERI_MARKS_LEFT_OUT = (
    "Some margins are too narrow for the corner marks, so the marks were "
    "left out on these sides: {sides}. Make those margins a little wider "
    "(about 1 mm is enough) to have them printed.")
_BARBIERI_LOG_CHART = (
    "Barbieri Spectro 100xy chart (Beta): opening {opening} (Spectro32 "
    "{code}), pitch {px} x {py} mm, pages: {pages}.")
_BARBIERI_LOG_PAGE = (
    "Barbieri page {page}: grid {cols} x {rows}; Spectro32 {r}; Gateway "
    "{cols} x {rows} in {gx} x {gy} mm; aim at {aim}, first patch read "
    "{first}.")
_BARBIERI_LOG_TIME = (
    "Barbieri: patches to read: {cells}; at the datasheet's pace about "
    "{minutes} min.")

#: The Print tab's note for a loaded Barbieri chart.
M_BARBIERI_PRINT_NOTE = (
    "Print this chart at 100 % without scaling: Spectro32 and Gateway are "
    "told the patch positions in millimetres, so the printed size must be "
    "exact.")

# ---- the Spectro32 import of a Barbieri chart (the Beta, step 2,
# `workflow.barbieri.spectro32_import`) ------------------------------------

#: The {reason} of M-IMPORT-BARBIERI-REFUSED, one per refusal code. Each is a
#: whole paragraph ending in a full stop.
_BARB_IMPORT_NOT_S32 = (
    "{name} does not look like a measurement file from Spectro32. ChromIQ "
    "reads the file Spectro32 saves with “_measurements.txt” at the end of "
    "its name, or its “_VAL.txt” or “_spectrum.txt” file: one line for "
    "every patch, with 41 spectral values from 380 to 780 nm. Choose one of "
    "those files.")
_BARB_IMPORT_COLOURS_ONLY = (
    "{name} holds colour values only (XYZ, Lab or densities), and no "
    "spectra. ChromIQ builds the profile from the spectra, so choose the "
    "file of the same measurement whose name ends in “_measurements.txt” "
    "(or “_VAL.txt” or “_spectrum.txt”). ChromIQ then finds this file "
    "beside it by itself and uses it to double-check the colours.")
_BARB_IMPORT_EMPTY = (
    "{name} holds no readings. Choose the file Spectro32 saved after the "
    "whole chart had been read.")
_BARB_IMPORT_BANDS = (
    "{name} holds {count} spectral values for each reading, but a Spectro "
    "100xy reading has 41 values, from 380 to 780 nm in steps of 10 nm. The "
    "file may have been changed or may come from another program. Choose "
    "the file exactly as Spectro32 saved it.")
_BARB_IMPORT_ROW = (
    "Line {line} of {name} does not have the same number of values as the "
    "lines above it, so ChromIQ cannot tell which value is which. The file "
    "may have been cut short or edited. Choose the file exactly as Spectro32 "
    "saved it.")
_BARB_IMPORT_FAILED = (
    "Reading {reading} in {name} has no valid number: in the column "
    "“{column}” it says “{text}”. Spectro32 writes text like this when a "
    "reading failed, for example when the head was not over the chart. "
    "ChromIQ never fills in a failed reading, so please measure the chart "
    "again and import the new file.")
_BARB_IMPORT_NUMBERS = (
    "The readings in {name} are not numbered 1, 2, 3 and so on without a "
    "gap: after reading {previous} comes reading {reading}. ChromIQ finds "
    "each patch by the order of the readings, so it cannot use a file with "
    "readings missing, repeated or moved. Choose the file exactly as "
    "Spectro32 saved it.")
_BARB_IMPORT_SCALE = (
    "The spectral values in {name} go up to {top}. Spectro32 writes them as "
    "fractions from 0 to 1 (a white paper reads about 0.9), so these numbers "
    "are on another scale, perhaps percent. ChromIQ does not guess a scale. "
    "Choose the file exactly as Spectro32 saved it.")
_BARB_IMPORT_NEGATIVE = (
    "Reading {reading} in {name} has a spectral value of {value}, far below "
    "zero. Spectro32 writes values from 0 to 1, so this reading failed or "
    "the file was changed. Please measure the chart again and import the "
    "new file.")
_BARB_IMPORT_COUNT = (
    "Page {page} of this chart has {cells} patches ({cols} across and {rows} "
    "down), and Spectro32 saves one line for every patch it reads, but "
    "{name} holds {got} readings. Fewer readings mean the reading stopped "
    "part way; more mean the file holds another chart, or two runs one "
    "after the other. ChromIQ finds each patch by the order of the "
    "readings, so it cannot tell which reading belongs to which patch. "
    "Please measure the whole page again in one run, with the grid numbers "
    "that Start Measurement shows for this chart.")
_BARB_IMPORT_PAGES_ONE = (
    "This chart has {pages} pages, and Spectro32 saves one file for each "
    "page, so ChromIQ needs the files of all {pages} pages together, but you "
    "chose one file. Press the green folder button again and choose the "
    "files of every page at once (hold down Cmd or Ctrl to choose several).")
_BARB_IMPORT_PAGES_MANY = (
    "This chart has {pages} pages, and Spectro32 saves one file for each "
    "page, so ChromIQ needs exactly {pages} files, one for every page, but "
    "you chose {files}. Press the green folder button again and choose the "
    "file of every page once.")
_BARB_IMPORT_ONE_PAGE = (
    "This chart has one page, so its measurement is one Spectro32 file, but "
    "you chose {files} files. Choose only the file of this measurement.")
_BARB_IMPORT_WHICH_PAGE = (
    "ChromIQ could not tell which page of this chart {name} belongs to: its "
    "readings fit no page clearly better than another. Check that the file "
    "is a measurement of this chart.")
_BARB_IMPORT_SAME_PAGE = (
    "{name} and {other} both look like measurements of page {page}. Every "
    "page is measured once, so choose one file for each page.")
_BARB_IMPORT_SIDE = (
    "This chart's side file ({side}) is missing, or it was written for "
    "another version of the chart (the chart was made again or changed "
    "after it). The side file says which patch the table reads first and in "
    "which order it reads the rest, so ChromIQ cannot pair the readings "
    "without it. Make the chart again with Generate Chart, which writes "
    "both files, then print, measure and import that one.")
_BARB_IMPORT_OTHER_CHART = (
    "The readings in {name} do not fit this chart's colours, neither with "
    "the sheet lying as it should nor turned, mirrored or shifted. The file "
    "most likely belongs to another chart or to another page. Check that "
    "you chose the measurement of this chart.")
_BARB_IMPORT_ARRANGED = (
    "The readings in {name} fit this chart only if the sheet lay on the "
    "table {how}. ChromIQ never moves readings around to make them fit, "
    "because a reading put on the wrong patch cannot be noticed later. "
    "Please lay the sheet or film on the table as Start Measurement "
    "describes, with the first patch, {first}, at the top left, aim at the "
    "centre of {aim} again and measure again.")
_BARB_IMPORT_AIMED = (
    "The readings in {name} fit this chart only if the head was aimed {where} "
    "instead of at the centre of {aim}, so every reading belongs to the "
    "patch next to the one it was taken for. ChromIQ never moves readings "
    "around to make them fit. Please aim at the centre of {aim} again, save "
    "that position as the starting point and measure again.")
#: {how} of _BARB_IMPORT_ARRANGED
_BARB_HOW_MIRRORED = ("mirrored, with its left and right sides swapped (a "
                      "film laid with the wrong side up does this)")
_BARB_HOW_UPSIDE_DOWN = "upside down, with its top and bottom swapped"
_BARB_HOW_TURNED = "turned half round"
#: {where} of _BARB_IMPORT_AIMED
_BARB_WHERE_RIGHT = "one patch to the right of {aim}"
_BARB_WHERE_LEFT = "one patch to the left of {aim}"
_BARB_WHERE_UP = "one patch above {aim}"
_BARB_WHERE_DOWN = "one patch below {aim}"

M_IMPORT_BARBIERI_REASONS = _m(
    "M-IMPORT-BARBIERI-REASONS",
    "A Spectro32 measurement of a Barbieri chart: the reasons",
    "\n".join((_BARB_IMPORT_NOT_S32, _BARB_IMPORT_COLOURS_ONLY,
               _BARB_IMPORT_EMPTY, _BARB_IMPORT_BANDS, _BARB_IMPORT_ROW,
               _BARB_IMPORT_FAILED, _BARB_IMPORT_NUMBERS, _BARB_IMPORT_SCALE,
               _BARB_IMPORT_NEGATIVE, _BARB_IMPORT_COUNT,
               _BARB_IMPORT_PAGES_ONE, _BARB_IMPORT_PAGES_MANY,
               _BARB_IMPORT_ONE_PAGE, _BARB_IMPORT_WHICH_PAGE,
               _BARB_IMPORT_SAME_PAGE, _BARB_IMPORT_SIDE,
               _BARB_IMPORT_OTHER_CHART, _BARB_IMPORT_ARRANGED,
               _BARB_IMPORT_AIMED, _BARB_HOW_MIRRORED, _BARB_HOW_UPSIDE_DOWN,
               _BARB_HOW_TURNED, _BARB_WHERE_RIGHT, _BARB_WHERE_LEFT,
               _BARB_WHERE_UP, _BARB_WHERE_DOWN)),
    approved=False)

_BARB_REASON_TEXT = {
    "not-spectro32": _BARB_IMPORT_NOT_S32,
    "colours-only": _BARB_IMPORT_COLOURS_ONLY,
    "empty": _BARB_IMPORT_EMPTY,
    "bands": _BARB_IMPORT_BANDS,
    "row-shape": _BARB_IMPORT_ROW,
    "failed-value": _BARB_IMPORT_FAILED,
    "numbering": _BARB_IMPORT_NUMBERS,
    "scale": _BARB_IMPORT_SCALE,
    "negative": _BARB_IMPORT_NEGATIVE,
    "count": _BARB_IMPORT_COUNT,
    "pages-one": _BARB_IMPORT_PAGES_ONE,
    "pages-many": _BARB_IMPORT_PAGES_MANY,
    "one-page": _BARB_IMPORT_ONE_PAGE,
    "which-page": _BARB_IMPORT_WHICH_PAGE,
    "same-page": _BARB_IMPORT_SAME_PAGE,
    "side": _BARB_IMPORT_SIDE,
    "other-chart": _BARB_IMPORT_OTHER_CHART,
}
_BARB_HOW_TEXT = {"mirrored": _BARB_HOW_MIRRORED,
                  "upside-down": _BARB_HOW_UPSIDE_DOWN,
                  "turned": _BARB_HOW_TURNED}
_BARB_WHERE_TEXT = {"right": _BARB_WHERE_RIGHT, "left": _BARB_WHERE_LEFT,
                    "up": _BARB_WHERE_UP, "down": _BARB_WHERE_DOWN}


class _Blank(dict):
    def __missing__(self, key):
        return ""


def barbieri_import_reason(code: str, **kw) -> str:
    """The {reason} of M-IMPORT-BARBIERI-REFUSED for a refusal *code* of
    `workflow.barbieri.spectro32_import` (translated, filled)."""
    if code.startswith("arranged-"):
        how = tr(_BARB_HOW_TEXT.get(code[len("arranged-"):],
                                    _BARB_HOW_TURNED))
        return tr(_BARB_IMPORT_ARRANGED).format_map(_Blank(kw, how=how))
    if code.startswith("aimed-"):
        where = tr(_BARB_WHERE_TEXT.get(code[len("aimed-"):],
                                        _BARB_WHERE_RIGHT)
                   ).format(aim=kw.get("aim", ""))
        return tr(_BARB_IMPORT_AIMED).format_map(_Blank(kw, where=where))
    text = _BARB_REASON_TEXT.get(code, _BARB_IMPORT_NOT_S32)
    return tr(text).format_map(_Blank(kw))


#: The window of a refused Spectro32 import, both doors of the Measure tab.
#: {reason}: one of M-IMPORT-BARBIERI-REASONS.
M_IMPORT_BARBIERI_REFUSED = _m(
    "M-IMPORT-BARBIERI-REFUSED",
    "This Spectro32 measurement was not imported",
    "Before filing anything, ChromIQ checks a Spectro32 measurement of a "
    "Barbieri chart against the chart, and this one was not filed:\n\n"
    "{reason}\n\n"
    "Nothing has been imported and nothing has been changed. Your files are "
    "untouched where they are.",
    approved=False)

#: The chart's colours cannot tell whether the sheet lay the right way:
#: Import / Cancel (Cancel the default). {why}: one of the parts below.
_BARB_WHY_NO_CHECKS = "the check patches are switched off for this chart"
_BARB_WHY_SIMILAR = ("many of its patches are very similar, or its colours "
                     "run in order across the sheet")
_BARB_WHY_NO_COLOURS = ("ChromIQ cannot work out which colours this chart "
                        "should have")
_BARB_WHY_FEW = "it has only a few patches"
#: review 2026-11-24 (A): a small chart, fitted by a straight line only
_BARB_WHY_LOOSE = (
    "on a chart this small its readings fit the chart's expected colours "
    "only loosely, which strong colour changes in the print can cause, but "
    "so can a measurement of another chart")
#: review 2026-11-24 (B): only the check patches point at another way
_BARB_WHY_CHECKS_ARRANGED = (
    "its check patches at the corners fit better if the sheet lay on the "
    "table {how}")
_BARB_WHY_CHECKS_AIMED = (
    "its check patches at the corners fit better if the head was aimed "
    "{where}")
M_IMPORT_BARBIERI_CANNOT_CHECK = _m(
    "M-IMPORT-BARBIERI-CANNOT-CHECK",
    "ChromIQ cannot check this sheet from its colours",
    "ChromIQ puts every Spectro32 reading on its patch by the order the "
    "table reads them: {first} first, then the rest of the top row from the "
    "left, then row by row. Before it does, it normally checks from the "
    "colours that the sheet lay the right way and that the head was aimed "
    "at the right patch. On this chart the colours cannot show that, "
    "because {why}.\n\n"
    "ChromIQ has checked what it can: every value in the file, the number of "
    "readings, and that the readings do not fit a mirrored, upside-down, "
    "turned or shifted sheet clearly better. The import is right only if the "
    "sheet lay on the table as Start Measurement describes, with {first} at "
    "the top left, and the head was aimed at the centre of {aim}.\n\n"
    "Import the measurement?",
    approved=False)
M_IMPORT_BARBIERI_CANNOT_CHECK_PARTS = _m(
    "M-IMPORT-BARBIERI-CANNOT-CHECK-PARTS",
    "ChromIQ cannot check this sheet from its colours: the reasons",
    "\n".join((_BARB_WHY_NO_CHECKS, _BARB_WHY_SIMILAR, _BARB_WHY_NO_COLOURS,
               _BARB_WHY_FEW, _BARB_WHY_LOOSE, _BARB_WHY_CHECKS_ARRANGED,
               _BARB_WHY_CHECKS_AIMED)),
    approved=False)
_BARB_WHY_TEXT = {"no-checks": _BARB_WHY_NO_CHECKS,
                  "similar": _BARB_WHY_SIMILAR,
                  "no-colours": _BARB_WHY_NO_COLOURS,
                  "few": _BARB_WHY_FEW,
                  "loose": _BARB_WHY_LOOSE}


def barbieri_why(why: str, aim: str = "") -> str:
    """The {why} of M-IMPORT-BARBIERI-CANNOT-CHECK (translated); *aim* the
    aim patch, for a "checks-..." reason that names where the head was."""
    if why.startswith("checks-"):
        how = why[len("checks-"):]
        if how in _BARB_WHERE_TEXT:
            where = tr(_BARB_WHERE_TEXT[how]).format(aim=aim)
            return tr(_BARB_WHY_CHECKS_AIMED).format(where=where)
        return tr(_BARB_WHY_CHECKS_ARRANGED).format(
            how=tr(_BARB_HOW_TEXT.get(how, _BARB_HOW_TURNED)))
    return tr(_BARB_WHY_TEXT.get(why, _BARB_WHY_SIMILAR))


#: Spectro32's own colour values disagree with its spectra and no usual
#: Spectro32 setting explains it: Import / Cancel (Cancel the default).
M_IMPORT_BARBIERI_COLOURS_DIFFER = _m(
    "M-IMPORT-BARBIERI-COLOURS-DIFFER",
    "Spectro32's colour values do not match its spectra",
    "ChromIQ works out the colour of every patch from the spectra in the "
    "file, the way ArgyllCMS does (D50, 2 degree observer), and compares it "
    "with the colour values Spectro32 saved beside them. Normally the two "
    "agree to a few hundredths of a ΔE. In {name} they differ by {median} ΔE "
    "on average and by up to {largest} ΔE, and no usual Spectro32 setting "
    "explains that.\n\n"
    "It can mean that the file was edited, or that its spectra are not in "
    "the order ChromIQ expects (380 to 780 nm in steps of 10 nm). A profile "
    "built from shifted spectra would be wrong in every colour.\n\n"
    "Import the measurement anyway? ChromIQ would use the spectra, not "
    "Spectro32's colour values.",
    approved=False)

#: The notes under the "done" window of a Spectro32 import (and in the log).
_BARB_NOTE_TRANSMISSION = (
    "This chart was measured in transmission ({opening}). ChromIQ filed the "
    "readings the way ArgyllCMS files a transmission measurement, and on the "
    "Build Profile tab, in Manual, “Media Type (-Z t)” is now set to "
    "“Transparent”, which marks the profile as one for film. You can change "
    "it there; for a negative film, also set “Media Polarity (-Z n)” to "
    "“Negative”. No "
    "transmission measurement from a real Spectro 100xy has reached ChromIQ "
    "yet, so please tell us on GitHub how it went.")
_BARB_NOTE_SETTING = (
    "Spectro32 was set to {setting} when it saved its own colour values. "
    "That does not matter: ChromIQ works out the colours from the spectra "
    "itself, for D50 and the 2 degree observer as ArgyllCMS does, and Build "
    "Profile can use another illuminant from the same spectra.")
_BARB_SETTING_FORMAT = "{illuminant} with the {observer} degree observer"
_BARB_NOTE_UNCHECKED = (
    "ChromIQ could not check from the colours that this sheet lay the right "
    "way, because {why}. If the profile looks wrong, compare the sheet with "
    "the chart preview and measure again.")
_BARB_NOTE_COLOURS_DIFFER = (
    "Spectro32's own colour values did not match its spectra ({median} ΔE on "
    "average), and you chose to import the measurement anyway. ChromIQ used "
    "the spectra.")
M_IMPORT_BARBIERI_NOTES = _m(
    "M-IMPORT-BARBIERI-NOTES",
    "Notes on a Spectro32 import",
    "\n".join((_BARB_NOTE_TRANSMISSION, _BARB_NOTE_SETTING,
               _BARB_SETTING_FORMAT, _BARB_NOTE_UNCHECKED,
               _BARB_NOTE_COLOURS_DIFFER)),
    approved=False)

#: The Measure tab's log line of a filed Spectro32 import.
_BARB_LOG_FILED = (
    "[OK] ChromIQ put each of the {count} Spectro32 readings on its patch of "
    "{chart} by the order the table read them ({first} first, then row by "
    "row), checked them, and worked out their colours from the spectra "
    "(D50, 2 degree observer, as ArgyllCMS does).")


def barbieri_notes(verdict, *, colours_differ_imported: bool = False
                   ) -> "list[str]":
    """The notes of a filed Spectro32 import (translated), for the "done"
    window and the log; empty when there is nothing to add."""
    out = []
    if verdict.mode == "transmission":
        from workflow.barbieri import chart, chart_facts as F
        head = F.HEADS.get(verdict.head)
        out.append(tr(_BARB_NOTE_TRANSMISSION).format(
            opening=chart.head_label(head) if head else verdict.head))
    for illum, obs in verdict.settings_noted:
        setting = tr(_BARB_SETTING_FORMAT).format(illuminant=illum,
                                                   observer=obs)
        out.append(tr(_BARB_NOTE_SETTING).format(setting=setting))
    if verdict.ask_why:
        out.append(tr(_BARB_NOTE_UNCHECKED).format(
            why=barbieri_why(verdict.ask_why, verdict.aim)))
    if colours_differ_imported and verdict.xyz_ask is not None:
        out.append(tr(_BARB_NOTE_COLOURS_DIFFER).format(
            median=f"{verdict.xyz_ask.median:.2f}"))
    return out

#: Start pressed and no address has been entered in "FD-9 setup…".
M_FD9_NO_ADDRESS = _m(
    "M-FD9-NO-ADDRESS",
    "ChromIQ needs the FD-9's network address",
    "ChromIQ measures with the FD-9 by connecting to it over your network, "
    "so it needs to know the FD-9's address there. No address has been "
    "entered yet.\n\n"
    "Choose “FD-9 setup…” beside the measurement condition, type the "
    "address the FD-9 has on your network (an IP address such as "
    "192.168.1.50), and press Start again.",
    approved=False)

#: The FD-9 shows its insertion screen and waits for the sheet. Not modal:
#: it closes by itself once the FD-9 has the sheet, or when the run ends.
M_FD9_INSERT_SHEET = _m(
    "M-FD9-INSERT-SHEET",
    "Insert the chart into the FD-9",
    "The FD-9 is ready for the sheet. Insert the printed chart now:\n\n"
    "  •  the end with the arrow goes in first;\n"
    "  •  the printed side faces up.\n\n"
    "The FD-9 pulls the sheet in, looks for the four small black squares "
    "around the patch area, and then measures the chart row by row. This "
    "window closes "
    "by itself as soon as the FD-9 has the sheet. ChromIQ waits for up to an "
    "hour; press Stop if you want to give up.\n\n"
    "The FD-9 itself cannot tell a sheet that is turned round, or a "
    "different sheet with the same grid, from the right one. ChromIQ "
    "compares the readings with the chart afterwards and stops before saving "
    "them if they clearly belong to another sheet, but it cannot always "
    "tell. Please make sure it is the right sheet, the right way round.",
    approved=False)


#: 4.3.24, review of #214 (M4). After a sheet is read, its lightness pattern
#: fits the expected page turned round clearly better than the page the
#: right way round (`workflow.fd9.page_check`). Nothing of that sheet is
#: filed; pages measured before it are kept for the shared ending question.
M_FD9_SHEET_TURNED = _m(
    "M-FD9-SHEET-TURNED",
    "The sheet seems to be the wrong way round",
    "After each sheet, ChromIQ compares the readings with the colours this "
    "chart should have. The readings from the sheet just measured match page "
    "{page} of {pages} turned round, and not page {page} the right way round. "
    "So the sheet probably went into the FD-9 with the arrow at the back.\n\n"
    "ChromIQ has not saved these readings, so nothing wrong has been filed. "
    "Any pages you measured before this one are kept.\n\n"
    "Take the sheet out of the FD-9 (with the FD-9's own controls if it does "
    "not come out by itself). Then measure page {page} again, with the end "
    "with the arrow going in first and the printed side facing up. If you "
    "keep the pages measured before it, tick “Resume” and ChromIQ carries on "
    "from this page.\n\n"
    "The technical reason was: {reason}",
    # A chart of one sheet has no other pages and no "page 1 of 1" (review
    # r1 L6).
    count_key="pages",
    body_one=(
        "After the sheet was read, ChromIQ compared the readings with the "
        "colours this chart should have. They match the chart turned round, "
        "and not the chart the right way round. So the sheet probably went "
        "into the FD-9 with the arrow at the back.\n\n"
        "ChromIQ has not saved these readings, so nothing wrong has been "
        "filed.\n\n"
        "Take the sheet out of the FD-9 (with the FD-9's own controls if it "
        "does not come out by itself). Then press Start again and insert the "
        "sheet with the end with the arrow going in first and the printed "
        "side facing up.\n\n"
        "The technical reason was: {reason}"),
    approved=False)

#: 4.3.24, review of #214 (M4). The readings fit ANOTHER page of the chart
#: (either way round) clearly better than the page that was asked for.
M_FD9_WRONG_SHEET = _m(
    "M-FD9-WRONG-SHEET",
    "This looks like a different page of the chart",
    "After each sheet, ChromIQ compares the readings with the colours this "
    "chart should have. ChromIQ asked for page {page} of {pages}, but the "
    "readings from the sheet just measured match page {found} much better. "
    "So a different page probably went into the FD-9.\n\n"
    "ChromIQ has not saved these readings, so nothing wrong has been filed. "
    "Any pages you measured before this one are kept.\n\n"
    "Take the sheet out of the FD-9 (with the FD-9's own controls if it does "
    "not come out by itself). Then put page {page} in, with the end with the "
    "arrow going in first and the printed side facing up, and measure it. If "
    "you keep the pages measured before it, tick “Resume” and ChromIQ "
    "carries on from page {page}.\n\n"
    "The technical reason was: {reason}",
    approved=False)

#: 4.3.25 (F7). The sheet check ASKS, as the strip check does
#: (M-STRIP-READ-TWICE), instead of ending the measurement with one OK: the
#: FD-9 worker pauses until one of the buttons below is pressed. Closing the
#: window is "measure again". The PARTIAL variants are for a sheet not
#: measured completely in one go, which is never refiled.
_FD9_ASK_AGAIN = "Measure page {page} again"
_FD9_ASK_AGAIN_ONE = "Measure the sheet again"
_FD9_ASK_SAVE_TURNED = "Save it turned round"
_FD9_ASK_KEEP_READ = "Keep it as read"
_FD9_ASK_WAS_PAGE = "It was page {found}: save it as page {found}"
_FD9_ASK_KEEP_PAGE = "Keep it as page {page}"
M_FD9_SHEET_TURNED_ASK = _m(
    "M-FD9-SHEET-TURNED-ASK",
    "The sheet seems to be the wrong way round",
    "After each sheet, ChromIQ compares the readings with the colours this chart should have. The readings from the sheet just measured match page {page} of {pages} turned round, and not page {page} the right way round. So the sheet probably went into the FD-9 with the arrow at the back.\n\nNothing of this sheet has been saved yet, and the pages measured before it are kept. What would you like to do?\n\n•  Measure page {page} again: these readings are set aside. Take the sheet out of the FD-9 (with its own controls if it does not come out by itself), turn it so that the end with the arrow goes in first, printed side up, and insert it when the FD-9 is ready. This is the safe choice, and closing this window does the same.\n\n•  Save it turned round: each reading is saved under the patch that was really under the FD-9's head, just as if the sheet had gone in the right way, and measuring goes on with the next page. Choose this when you are sure the sheet was only turned round. The measurement notes that this page was saved turned round.\n\n•  Keep it as read: the readings are saved exactly as the FD-9 read them, as page {page} the right way round. Choose this only when you are sure the sheet did go in the right way, for example when the chart's colours look almost the same both ways round.\n\nThe technical reason was: {reason}",
    count_key="pages",
    body_one="After the sheet was read, ChromIQ compared the readings with the colours this chart should have. They match the chart turned round, and not the chart the right way round. So the sheet probably went into the FD-9 with the arrow at the back.\n\nNothing of this sheet has been saved yet. What would you like to do?\n\n•  Measure the sheet again: these readings are set aside. Take the sheet out of the FD-9 (with its own controls if it does not come out by itself), turn it so that the end with the arrow goes in first, printed side up, and insert it when the FD-9 is ready. This is the safe choice, and closing this window does the same.\n\n•  Save it turned round: each reading is saved under the patch that was really under the FD-9's head, just as if the sheet had gone in the right way. Choose this when you are sure the sheet was only turned round. The measurement notes that the sheet was saved turned round.\n\n•  Keep it as read: the readings are saved exactly as the FD-9 read them, as the chart the right way round. Choose this only when you are sure the sheet did go in the right way, for example when the chart's colours look almost the same both ways round.\n\nThe technical reason was: {reason}",
    approved=False)
M_FD9_SHEET_TURNED_ASK_PARTIAL = _m(
    "M-FD9-SHEET-TURNED-ASK-PARTIAL",
    "The sheet seems to be the wrong way round",
    "After each sheet, ChromIQ compares the readings with the colours this chart should have. The readings from the sheet just measured match page {page} of {pages} turned round, and not page {page} the right way round. So the sheet probably went into the FD-9 with the arrow at the back.\n\nThe FD-9 measured {measured} of the {total} patches of this sheet. A sheet is saved turned round only when all of its patches were measured in one go, so that no reading can end up on the wrong patch; that is why this choice is not offered here.\n\nNothing of this sheet has been saved yet, and the pages measured before it are kept. What would you like to do?\n\n•  Measure page {page} again: these readings are set aside. Take the sheet out of the FD-9 (with its own controls if it does not come out by itself), turn it so that the end with the arrow goes in first, printed side up, and insert it when the FD-9 is ready. This is the safe choice, and closing this window does the same.\n\n•  Keep it as read: the readings are saved exactly as the FD-9 read them, as page {page} the right way round. Choose this only when you are sure the sheet did go in the right way, for example when the chart's colours look almost the same both ways round.\n\nThe technical reason was: {reason}",
    count_key="pages",
    body_one="After the sheet was read, ChromIQ compared the readings with the colours this chart should have. They match the chart turned round, and not the chart the right way round. So the sheet probably went into the FD-9 with the arrow at the back.\n\nThe FD-9 measured {measured} of the {total} patches of this sheet. A sheet is saved turned round only when all of its patches were measured in one go, so that no reading can end up on the wrong patch; that is why this choice is not offered here.\n\nNothing of this sheet has been saved yet. What would you like to do?\n\n•  Measure the sheet again: these readings are set aside. Take the sheet out of the FD-9 (with its own controls if it does not come out by itself), turn it so that the end with the arrow goes in first, printed side up, and insert it when the FD-9 is ready. This is the safe choice, and closing this window does the same.\n\n•  Keep it as read: the readings are saved exactly as the FD-9 read them, as the chart the right way round. Choose this only when you are sure the sheet did go in the right way, for example when the chart's colours look almost the same both ways round.\n\nThe technical reason was: {reason}",
    approved=False)
M_FD9_WRONG_SHEET_ASK = _m(
    "M-FD9-WRONG-SHEET-ASK",
    "This looks like a different page of the chart",
    'After each sheet, ChromIQ compares the readings with the colours this chart should have. ChromIQ asked for page {page} of {pages}, but the readings from the sheet just measured match page {found} much better. So page {found} probably went into the FD-9 instead of page {page}.\n\nNothing of this sheet has been saved yet, and the pages measured before it are kept. What would you like to do?\n\n•  Measure page {page} again: these readings are set aside. Take the sheet out of the FD-9 (with its own controls if it does not come out by itself), then insert page {page}, arrow first and printed side up, when the FD-9 is ready. This is the safe choice, and closing this window does the same.\n\n•  It was page {found}: save it as page {found}: the readings are saved as page {found}, each under the patch of page {found} it belongs to, even if the sheet went in turned round. If page {found} was measured before, these readings replace its earlier ones. Then ChromIQ asks for page {page} again, because it still has to be measured.\n\n•  Keep it as page {page}: the readings are saved as page {page}, exactly as read. Choose this only when you are sure this sheet was page {page}.\n\nThe technical reason was: {reason}',
    approved=False)
M_FD9_WRONG_SHEET_ASK_PARTIAL = _m(
    "M-FD9-WRONG-SHEET-ASK-PARTIAL",
    "This looks like a different page of the chart",
    'After each sheet, ChromIQ compares the readings with the colours this chart should have. ChromIQ asked for page {page} of {pages}, but the readings from the sheet just measured match page {found} much better. So page {found} probably went into the FD-9 instead of page {page}.\n\nThe FD-9 measured {measured} of the {total} patches of this sheet. A sheet is saved as another page only when all of its patches were measured in one go, so that no reading can end up on the wrong patch; that is why that choice is not offered here.\n\nNothing of this sheet has been saved yet, and the pages measured before it are kept. What would you like to do?\n\n•  Measure page {page} again: these readings are set aside. Take the sheet out of the FD-9 (with its own controls if it does not come out by itself), then insert page {page}, arrow first and printed side up, when the FD-9 is ready. This is the safe choice, and closing this window does the same.\n\n•  Keep it as page {page}: the readings are saved as page {page}, exactly as read. Choose this only when you are sure this sheet was page {page}.\n\nThe technical reason was: {reason}',
    approved=False)


#: Between the sheets of a multi-page FD-9 chart (lessbones, #214). Shown in
#: the Measure tab's page-pause panel without a Continue button: the FD-9
#: shows its own insertion screen once its paper sensor is clear, and the
#: panel closes when it does. Stop ends the run with the shared ending
#: question. 4.3.24: rewritten to say what happens and what to do, and the
#: sheet check (`workflow/fd9/page_check.py`) instead of "the four marks
#: check geometry only".
M_FD9_NEXT_PAGE = _m(
    "M-FD9-NEXT-PAGE",
    "Prepare page {page} of {pages}",
    "ChromIQ is ready for the next sheet of this chart: page {page} of "
    "{pages}.\n\n"
    "If a sheet is still in the FD-9 or lying in its exit, take it out "
    "completely. As soon as the FD-9's paper sensor is clear, the FD-9 shows "
    "its insertion screen by itself, so normally you do not need to press "
    "anything here. If that takes longer than a minute, this note changes "
    "and tells you what you can do.\n\n"
    "Then insert page {page}: the end with the arrow goes in first, and the "
    "printed side faces up.\n\n"
    "The pages you have already measured are kept. After each sheet, ChromIQ "
    "compares the readings with the colours the chart should have, and stops "
    "before saving them if they clearly belong to another page or to a sheet "
    "that is turned round. It cannot always tell, so please check the page "
    "number printed on the sheet. Press Stop if you want to end here; "
    "ChromIQ then asks what to do with the pages already measured.",
    approved=False)

#: 4.3.24, review r1 M2. The page-pause panel of M-FD9-NEXT-PAGE after about
#: a minute with no insertion screen (`FD9MeasureMixin._fd9_still_waiting`).
#: ChromIQ goes on waiting; no device command is added. The FD-9 shows its
#: insertion screen once it reports its paper sensor clear, and whether it
#: reports that on a new connection when the sheet was taken out early is a
#: question for the device (lessbones). Stop, keep, Resume always works.
M_FD9_STILL_WAITING = _m(
    "M-FD9-STILL-WAITING",
    "Still waiting for the FD-9 to take page {page} of {pages}",
    "ChromIQ is still waiting for the FD-9 to report that its paper sensor "
    "is clear. Only then does the FD-9 show its insertion screen for page "
    "{page}. This has now taken more than a minute.\n\n"
    "If a sheet is still in the FD-9 or lying in its exit, take it out "
    "completely. The FD-9 then goes on by itself.\n\n"
    "If the sheet is already out and the FD-9 still does not show its "
    "insertion screen, press Stop. The pages you have finished are kept: "
    "when ChromIQ asks what to do with them, keep them. Then tick “Resume” "
    "and press Start, and ChromIQ carries on with page {page}.",
    approved=False)

#: The connection to the FD-9 could not be made or was lost.
M_FD9_NO_CONNECTION = _m(
    "M-FD9-NO-CONNECTION",
    "ChromIQ could not reach the FD-9",
    "ChromIQ tried to talk to the FD-9 at {address}, and the connection could "
    "not be made or was lost.\n\n"
    "Please check that:\n"
    "  •  the FD-9 is switched on and has finished starting up;\n"
    "  •  it is connected to the same network as this computer;\n"
    "  •  the address in “FD-9 setup…” is the FD-9's address now (it can "
    "change when a router hands out the addresses);\n"
    "  •  no other program is connected to the FD-9 at the same time.\n\n"
    "Your previous measurement is unchanged. If a sheet is in the FD-9, take "
    "it out with the FD-9's own controls before you try again.\n\n"
    "The technical reason was: {reason}",
    approved=False)

#: The FD-9's measuring sensor reports a version other than 1.0.0.2; refused
#: before anything moves. It is the SENSOR's version (command 0x216) that the
#: driver checks, not the FD-9's main firmware (driver audit, section 4), so
#: the window says so. The id keeps its first name.
M_FD9_WRONG_FIRMWARE = _m(
    "M-FD9-WRONG-FIRMWARE",
    "This FD-9's sensor version is not supported yet",
    "ChromIQ works out the M0, M1 and M2 values from data stored in the "
    "FD-9's measuring sensor, and it knows how that data is laid out only for "
    "the sensor version 1.0.0.2. The sensor in this FD-9 reports a different "
    "version, so ChromIQ stopped before the FD-9 moved anything, rather than "
    "risk wrong colours.\n\n"
    "This is the version of the measuring sensor inside the FD-9, not the "
    "FD-9's own firmware version, so it can differ from the version number "
    "the FD-9 or Konica Minolta's software shows you.\n\n"
    "Nothing was measured and nothing on the FD-9 was changed. If you would "
    "like this FD-9 to be supported, please tell us, and include the "
    "technical reason below.\n\n"
    "The technical reason was: {reason}",
    approved=False)

#: The pre-scan did not find the four marks around the patch area, or they did
#: not form the chart's rectangle.
M_FD9_MARKS_NOT_FOUND = _m(
    "M-FD9-MARKS-NOT-FOUND",
    "The FD-9 could not find the chart on the sheet",
    "The FD-9 looked at the sheet but could not find the four small black "
    "squares around the patch area, or they did not form a straight "
    "rectangle. "
    "That happens when the sheet went in crooked or printed side down, or "
    "when it is not a chart made for the FD-9.\n\n"
    "Take the sheet out of the FD-9 (with the FD-9's own controls if it does "
    "not come out by itself), check that it is the right chart, insert it "
    "straight, arrow first and printed side up, and press Start again.\n\n"
    "Nothing from this attempt was saved, and your previous measurement is "
    "unchanged.\n\n"
    "The technical reason was: {reason}",
    approved=False)

#: The run ended (Stop, a fault) after the FD-9 had taken the sheet in and
#: before it said the measurement was complete.
M_FD9_SHEET_STILL_INSIDE = _m(
    "M-FD9-SHEET-STILL-INSIDE",
    "The sheet may still be in the FD-9",
    "The measurement ended before the FD-9 had finished with the sheet, so "
    "the sheet may still be inside. ChromIQ does not move the sheet after a "
    "stop or a fault.\n\n"
    "If the sheet is still in the FD-9, take it out with the FD-9's own "
    "controls, and take it out completely before you start the next "
    "measurement.",
    approved=False)

#: "Resume" was ticked, and the measurement to continue does not belong with
#: this chart, condition or FD-9.
M_FD9_RESUME_REFUSED = _m(
    "M-FD9-RESUME-REFUSED",
    "This measurement cannot be continued",
    "“Resume” continues a measurement from the first row the FD-9 has not "
    "measured yet. ChromIQ only does that when everything about it is the "
    "same as before: the same chart, the same measurement condition (M0, M1 "
    "or M2) and the same FD-9. Here something is different, so the new "
    "readings would not belong with the ones already there.\n\n"
    "Untick “Resume” to measure the whole chart again (your current "
    "measurement is then moved to the run's old folder, not deleted), or set "
    "things back to how they were.\n\n"
    "The technical reason was: {reason}",
    approved=False)

#: Any other fault in an FD-9 run.
M_FD9_FAILED = _m(
    "M-FD9-FAILED",
    "The FD-9 measurement stopped",
    "The measurement stopped because of a problem it could not get past.\n\n"
    "Your previous measurement is unchanged. Everything the FD-9 sent is kept "
    "in the run's fd9-sessions folder, so the problem can be looked into. If "
    "the sheet is still in the FD-9, take it out with the FD-9's own controls "
    "before you start again.\n\n"
    "The technical reason was: {reason}",
    approved=False)



# --- PROPOSED: two windows reaching for one instrument ---------------------
#: #159, 2026-09-02. Tools ▸ "Read single patches" can now drive the CR30 with
#: ChromIQ's own reader, and that reader is not a process: every "is something
#: measuring?" guard in the app answers from `ArgyllRunner.is_running`, which
#: is process state, so nothing already in the app could see it. Over Bluetooth
#: a CR30 accepts one connection and stops advertising once it is taken; over
#: USB two openers interleave their bytes. The instrument holds its last
#: reading indefinitely, so the failure is not an error, it is a plausible
#: wrong colour recorded under the other window's name.
M_INSTRUMENT_BUSY = _m(
    "M-INSTRUMENT-BUSY",
    "Your instrument is already in use",
    "ChromIQ is measuring in {where}, and your instrument can only answer one "
    "window at a time.\n\n"
    "Finish or stop that measurement, then start this one again.\n\n"
    "Nothing has been changed and nothing has been measured.",
    approved=False)


# --- PROPOSED: the dated report after a measurement could not be written ---
M_REPORT_NOT_SAVED = _m(
    "M-REPORT-NOT-SAVED",
    "The measurement report could not be created",
    "Your measurement is safe. It was read, checked and written to disk "
    "exactly as it always is, and nothing about it has changed. This is only "
    "the dated accuracy report ChromIQ normally saves beside it, and nothing "
    "in your chart, your measurement or your profile depends on that "
    "report.\n\n"
    "What did not happen: ChromIQ was not able to work out and save this "
    "measurement's report just now, so there is no new dated entry for it in "
    "the run's reports folder.\n\n"
    "You do not need to measure anything again. The report is worked out "
    "from the measurement file itself, so you can open it whenever you like "
    "with the Measurement report button, and save it from there.\n\n"
    "If you would like to look into it, the technical detail is on the line "
    "below this message and in ChromIQ's log file. The usual reasons are a "
    "run folder that has been moved, renamed or deleted since the "
    "measurement began, a disk with no room left on it, or a folder ChromIQ "
    "is not allowed to write into. If this keeps happening and you would "
    "rather not be asked about it, you can switch the automatic report off "
    "in Preferences, under Reports.",
    approved=True)


# ---------------------------------------------------------------------------
# §5 — starting a measurement over an existing one
# ---------------------------------------------------------------------------
M_REPLACE_PARTIAL = _m(
    "M-REPLACE-PARTIAL",
    "This run already holds part of a measurement",
    "{c} of the chart's {a} patches have been read. Starting now without "
    "“Refine / resume existing measurement (-r)” replaces them.\n\n"
    "Tick that option to keep what you have and read only the patches that are "
    "still missing. The existing measurement is moved to the run's “old” "
    "folder either way, so nothing is lost.\n\n"
    "The measurement file is:\n{path}",
    count_key="c",
    body_one=
    "One of the chart's {a} patches has been read. Starting now without "
    "“Refine / resume existing measurement (-r)” replaces it.\n\n"
    "Tick that option to keep what you have and read only the patches that are "
    "still missing. The existing measurement is moved to the run's “old” "
    "folder either way, so nothing is lost.\n\n"
    "The measurement file is:\n{path}")

M_REPLACE_COMPLETE = _m(
    "M-REPLACE-COMPLETE",
    "This chart is fully measured",
    "All {a} patches have been read, and this run's profile was built from "
    "that measurement.\n\n"
    "Starting a new measurement replaces it. The finished measurement is moved "
    "to the run's “old” folder and nothing is deleted — but the profile in this "
    "run will no longer match the measurement beside it until you build it "
    "again.\n\n"
    "Refine / resume is left exactly as you set it before pressing Start; this "
    "window does not change your choice.\n\n"
    "The measurement file is:\n{path}",
    # ONE AND TWO ARE SENTENCES OF THEIR OWN (4.3.11, Basti's count rule): a
    # chart of one or two patches is rare, and "All 2 patches" is still wrong.
    count_key="a",
    body_one=
    "The chart's one patch has been read, and this run's profile was built "
    "from that measurement.\n\n"
    "Starting a new measurement replaces it. The finished measurement is moved "
    "to the run's “old” folder and nothing is deleted, but the profile in this "
    "run will no longer match the measurement beside it until you build it "
    "again.\n\n"
    "Refine / resume is left exactly as you set it before pressing Start; this "
    "window does not change your choice.\n\n"
    "The measurement file is:\n{path}",
    body_two=
    "Both of the chart's patches have been read, and this run's profile was "
    "built from that measurement.\n\n"
    "Starting a new measurement replaces it. The finished measurement is moved "
    "to the run's “old” folder and nothing is deleted, but the profile in this "
    "run will no longer match the measurement beside it until you build it "
    "again.\n\n"
    "Refine / resume is left exactly as you set it before pressing Start; this "
    "window does not change your choice.\n\n"
    "The measurement file is:\n{path}")

M_TI3_MISMATCH = _m(
    "M-TI3-MISMATCH",
    "This run's measurement and its chart do not match",
    "The measurement file holds {c} readings, and the chart ({stem}.ti2) "
    "describes {a} patches. {extra}\n\n"
    "ChromIQ cannot tell which of the two is the wrong one. A measurement can "
    "be cut short by an interrupted session, and a chart can be replaced or "
    "edited outside ChromIQ — both look the same from here.\n\n"
    "What each button does:\n\n"
    "•  Measure anyway — starts a fresh measurement. The safe choice if this "
    "chart is the one you printed: the existing measurement is moved to the run's “old” folder "
    "and nothing is lost.\n\n"
    "•  Cancel — stops here so you can look at the files first. The run is at {path}. This run's "
    "“chart” folder holds the copy of the chart that was stored when it was "
    "last measured, and “Restore Used Chart” puts that copy back. There is "
    "exactly one; ChromIQ does not keep earlier versions of a chart.\n\n"
    "Resuming is not offered here, because resuming into a mismatch would "
    "write readings against patch positions that may not be the ones on your "
    "paper.",
    count_key="c",
    body_one=
    "The measurement file holds one reading, and the chart ({stem}.ti2) "
    "describes {a} patches. {extra}\n\n"
    "ChromIQ cannot tell which of the two is the wrong one. A measurement can "
    "be cut short by an interrupted session, and a chart can be replaced or "
    "edited outside ChromIQ — both look the same from here.\n\n"
    "What each button does:\n\n"
    "•  Measure anyway — starts a fresh measurement. The safe choice if this "
    "chart is the one you printed: the existing measurement is moved to the run's “old” folder "
    "and nothing is lost.\n\n"
    "•  Cancel — stops here so you can look at the files first. The run is at {path}. This run's "
    "“chart” folder holds the copy of the chart that was stored when it was "
    "last measured, and “Restore Used Chart” puts that copy back. There is "
    "exactly one; ChromIQ does not keep earlier versions of a chart.\n\n"
    "Resuming is not offered here, because resuming into a mismatch would "
    "write readings against patch positions that may not be the ones on your "
    "paper.")

#: The trailing sentence of M-TI3-MISMATCH, only when the file also disagrees
#: with itself (§3a's ``B ≠ C``).
M_TI3_MISMATCH_EXTRA = (
    "The file's own header claims {b} readings, which does not match the {c} "
    "it contains — so this file may be damaged as well as mismatched.")

# --- PROPOSED: cases the reviewed model does not cover yet ------------------
M_REPLACE_UNCOUNTABLE = _m(
    "M-REPLACE-UNCOUNTABLE",
    "This run already holds a measurement file",
    "ChromIQ cannot tell how many readings it contains — the file is there, "
    "but it holds no readable measurement data. That usually means a session "
    "ended before the first patch was read, or the file was changed outside "
    "ChromIQ.\n\n"
    "Starting now writes a new measurement in its place. The file you have is "
    "moved to the run's “old” folder and nothing is deleted, so you can always "
    "look at it afterwards.\n\n"
    "Refine / resume is not offered for this file, because there is nothing in "
    "it to resume from.\n\n"
    "The measurement file is:\n{path}")      # approved by Knut, 2026-08-04

#: **Removed 2026-08-04.** There was a proposed M-REPLACE-NO-CHART for
#: "readings, but no chart beside them to count against". Knut asked whether
#: that condition can arise at all — *"Can a chart read at all be initiated if
#: a ti2 file does not exist? I thought it could not."* Measured: Start
#: Measurement **was** offered without a `.ti2`, because the Measure tab can be
#: loaded from the `.ti1`. That was a bug, not a case needing a message, and it
#: is fixed in `TabMeasure.set_ti1_path`. With Start unavailable the condition
#: cannot occur, so the message is gone rather than unused.
# ---------------------------------------------------------------------------
# §4 — chart integrity
# ---------------------------------------------------------------------------
# --- PROPOSED: the layout engine could not draw the chart's pages ---------
#: 4.3.24, review of #214 (Q4). Any exception out of the ChromIQ layout
#: engine's build (`ChartCreator._run_engine`) other than a printer
#: calibration for other inks (which has its own words) used to end in one
#: log line and an empty preview, with no window at all: an FD-9 chart whose
#: gap made the fixed patch count need a second sheet in 4.3.23 was the case
#: found. {reason} is the engine's own English sentence, kept for diagnosis.
M_CHART_ENGINE_FAILED = _m(
    "M-CHART-ENGINE-FAILED",
    "The chart's pages could not be drawn",
    "ChromIQ has the colour patches for this chart, but its layout engine "
    "could not place them on the pages. So no printable pages were made, and "
    "the preview stays empty.\n\n"
    "This usually comes from a layout setting that the paper or the "
    "instrument cannot take: patches, gaps or margins too large for the "
    "chosen paper, or a size the instrument cannot read. The technical "
    "reason below names what was refused.\n\n"
    "Change that setting and press “Generate Chart” again. Nothing has been "
    "printed.\n\n"
    "The technical reason was: {reason}",
    approved=False)


#: 4.3.25 (F4, review M3). Before an FD-9 chart is saved, every page goes
#: through the FD-9's own mark detector on a synthetic pre-scan at two scan
#: scales (`workflow.fd9.sheet_check`). Shown when something ChromIQ added
#: to the sheet would stop the FD-9 finding it; the page is checked again
#: without the page number and without the clip border, and the window names
#: what is in the way: the clip border (this one), the page number alone
#: (-LABEL) or only the two together (-BOTH). {reason} is ChromIQ's own
#: English sentence, kept for diagnosis.
M_FD9_CHART_UNDETECTABLE = _m(
    "M-FD9-CHART-UNDETECTABLE",
    "The FD-9 would not find this chart",
    "Before a new FD-9 chart is saved, ChromIQ checks every page the way the FD-9 will see it: the FD-9 first looks for the four small black squares around the patches, and only measures once it has found exactly those four. On page {page} of {pages}, the FD-9 clip border got in the way: with it, the check no longer found the four squares as it should. So ChromIQ has not made the chart. Nothing has been printed, and the chart you had before is unchanged.\n\nThis happens when the clip border's content has dark areas the size of one of those squares, which the FD-9 could take for one of them (an imported image, for example). What you can do: choose the Notes box as the clip border's content, or switch the clip border off (“Clip border” in Manual's layout settings), and press “Generate Chart” again. If it still happens with the Notes box, please tell us and include the technical reason below.\n\nThe technical reason was: {reason}",
    count_key="pages",
    body_one="Before a new FD-9 chart is saved, ChromIQ checks the sheet the way the FD-9 will see it: the FD-9 first looks for the four small black squares around the patches, and only measures once it has found exactly those four. On this sheet, the FD-9 clip border got in the way: with it, the check no longer found the four squares as it should. So ChromIQ has not made the chart. Nothing has been printed, and the chart you had before is unchanged.\n\nThis happens when the clip border's content has dark areas the size of one of those squares, which the FD-9 could take for one of them (an imported image, for example). What you can do: choose the Notes box as the clip border's content, or switch the clip border off (“Clip border” in Manual's layout settings), and press “Generate Chart” again. If it still happens with the Notes box, please tell us and include the technical reason below.\n\nThe technical reason was: {reason}",
    approved=False)
M_FD9_CHART_UNDETECTABLE_LABEL = _m(
    "M-FD9-CHART-UNDETECTABLE-LABEL",
    "The FD-9 would not find this chart",
    'Before a new FD-9 chart is saved, ChromIQ checks every page the way the FD-9 will see it: the FD-9 first looks for the four small black squares around the patches, and only measures once it has found exactly those four. On page {page} of {pages}, the small page number ChromIQ prints at the top of the sheet got in the way: with it, the check no longer found the four squares as it should. So ChromIQ has not made the chart. Nothing has been printed, and the chart you had before is unchanged.\n\nThis should not happen, and it is not caused by anything you set: the page number is always printed on a chart of several sheets. What you can do: choose a different patch size or paper, which moves the squares and the patches, and press “Generate Chart” again. Please also tell us about it, with the technical reason below, so that we can fix it.\n\nThe technical reason was: {reason}',
    approved=False)
M_FD9_CHART_UNDETECTABLE_BOTH = _m(
    "M-FD9-CHART-UNDETECTABLE-BOTH",
    "The FD-9 would not find this chart",
    "Before a new FD-9 chart is saved, ChromIQ checks every page the way the FD-9 will see it: the FD-9 first looks for the four small black squares around the patches, and only measures once it has found exactly those four. On page {page} of {pages}, the FD-9 clip border and the small page number together got in the way: with both of them, the check no longer found the four squares as it should, although it does with either one alone. So ChromIQ has not made the chart. Nothing has been printed, and the chart you had before is unchanged.\n\nThis happens when the clip border's content has dark areas the size of one of those squares, which the FD-9 could take for one of them (an imported image, for example). What you can do: choose the Notes box as the clip border's content, or switch the clip border off (“Clip border” in Manual's layout settings), and press “Generate Chart” again. If it still happens with the Notes box, please tell us and include the technical reason below.\n\nThe technical reason was: {reason}",
    approved=False)


#: Review round 2 (N1): EACH of the two is in the way on its own (the page
#: fails with only the page number and with only the clip border, and
#: passes without both), so switching the clip border off is not enough.
M_FD9_CHART_UNDETECTABLE_EACH = _m(
    "M-FD9-CHART-UNDETECTABLE-EACH",
    "The FD-9 would not find this chart",
    'Before a new FD-9 chart is saved, ChromIQ checks every page the way the FD-9 will see it: the FD-9 first looks for the four small black squares around the patches, and only measures once it has found exactly those four. On page {page} of {pages}, the FD-9 clip border and the small page number each got in the way on their own: with either one of them on the sheet, the check no longer found the four squares as it should, and only without both did it find them. So ChromIQ has not made the chart. Nothing has been printed, and the chart you had before is unchanged.\n\nSwitching the clip border off is not enough here, because the page number alone is already in the way. The page number is always printed on a chart of several sheets, so this is not caused by anything you set. What you can do: choose a different patch size or paper, which moves the squares and the patches, and press “Generate Chart” again; if the clip border is still in the way then, choose the Notes box as its content or switch it off. Please also tell us about it, with the technical reason below, so that we can fix it.\n\nThe technical reason was: {reason}',
    approved=False)


#: The same failure while ChromIQ draws the pages of a chart that already
#: exists again (a restored or stored chart: `ChartParams.chart_date` set),
#: where "change that setting and press Generate Chart" does not fit. Keeps
#: the "Restore Used Chart" hint the unmatched-failure window carried for it
#: before (final review of 4.3.24, item 4).
M_CHART_ENGINE_REDRAW_FAILED = _m(
    "M-CHART-ENGINE-REDRAW-FAILED",
    "The chart's pages could not be drawn again",
    "ChromIQ could not draw the printable pages of this chart again, so the "
    "preview stays empty. The chart itself is not changed: its patches, its "
    "layout and any measurement in this run are untouched. Only its "
    "printable pages are missing.\n\n"
    "If this happened just after “Restore Used Chart”, the chart itself is "
    "safely back. You can still measure a sheet you have already printed, "
    "and when you need to print the chart again, you can create it again in "
    "this tab.\n\n"
    "The technical reason was: {reason}",
    approved=False)


M_CHART_PROFILING = _m(
    "M-CHART-PROFILING",
    "This run already holds work made with the chart you are about to replace",
    "Replacing the chart in this run means what is here no longer describes "
    "it:\n\n{items}\n\n"
    "Everything is moved to the run's “old” folder and nothing is deleted — "
    "but this run would no longer hold a matching set of files.\n\n"
    "Duplicate the run and make the new chart in the copy if you want a "
    "different chart while keeping this run's work.\n\n"
    "The “old” folder is here:\n{folder}")

#: The {items} of M-CHART-PROFILING. §M: *"{items} lists only what is actually
#: present"*.
M_CHART_ITEM_MEASUREMENT = "•  a measurement of {c} patches"
M_CHART_ITEM_MEASUREMENT_ONE = "•  a measurement of one patch"
M_CHART_ITEM_PROFILE = "•  the profile built from it"
#: PROPOSED — the model's list has no entry for a measurement file with
#: nothing readable in it. Knut, 2026-08-04: *"If the {c}-value is equal to
#: zero … then why not just say the ti3 file is corrupt or empty."* Quite so.
M_CHART_ITEM_MEASUREMENT_UNCOUNTABLE = (
    "•  a measurement file that is corrupt or empty")

# --- PROPOSED: the corrupt-or-empty measurement, and what it costs ---------
M_CHART_CORRUPT = _m(
    "M-CHART-CORRUPT",
    "The measurement file in this run cannot be read",
    "It has no readable measurement data in it — no readings, or a structure "
    "ChromIQ cannot make sense of. That can happen when a session ended before "
    "the first patch was read, or when the file was changed outside "
    "ChromIQ.\n\n"
    # No Markdown here: these windows show plain text, so a **bold** span
    # would reach the screen as asterisks. The document may set the same
    # sentence in bold; the string the user reads may not.
    "It is moved to the run's “old” folder rather than deleted. Look at it "
    "there before you measure again — ChromIQ cannot tell whether it holds "
    "anything you would want to keep, and only you can judge that.")
    # Approved by Knut, 2026-08-04: "Message M-CHART-CORRUPT is accepted. move
    # into model."

#: Appended to M-CHART-CORRUPT when the run also holds a profile. Knut,
#: 2026-08-04: *"the connection between chart and profile built is broken and
#: new measurements may be only way to rebuild the continuity of information."*
M_CHART_CORRUPT_WITH_PROFILE = (
    "\n\nThe profile in this run moves to the “old” folder with it. That "
    "profile was built from a measurement, and the measurement file that "
    "should describe it can no longer be read — so nothing on disk now "
    "connects the profile to the chart it came from. ChromIQ cannot tell "
    "whether the file was always like this or became so later, and it cannot "
    "repair it. Measuring the chart again is the way to get a run whose chart, "
    "measurement and profile describe each other once more.")


M_CHART_W4 = _m(
    "M-CHART-W4",
    "This would undo the whole run, not just its chart",
    "Replacing this run's chart breaks the chain three links deep:\n\n"
    "•  the measurement of {c} patches no longer describes the chart in this "
    "run;\n"
    "•  the profile built from that measurement no longer describes anything "
    "on disk;\n"
    "•  and the {v} dated verification runs under this run were printed "
    "through that profile, so they stop describing a profile that exists.\n\n"
    "Everything is kept in the run's “old” folder and nothing is deleted — but "
    "the run would no longer hold a set of files that belong together, and its "
    "verification history could not be continued.\n\n"
    "Duplicate the run and change the chart in the copy if you want a "
    "different chart while keeping this one's work and its history.\n\n"
    "The “old” folder is here:\n{folder}",
    count_key="v",
    body_one=
    "Replacing this run's chart breaks the chain three links deep:\n\n"
    "•  the measurement of {c} patches no longer describes the chart in this "
    "run;\n"
    "•  the profile built from that measurement no longer describes anything "
    "on disk;\n"
    "•  and the one dated verification run under this run was printed "
    "through that profile, so it stops describing a profile that exists.\n\n"
    "Everything is kept in the run's “old” folder and nothing is deleted — but "
    "the run would no longer hold a set of files that belong together, and its "
    "verification history could not be continued.\n\n"
    "Duplicate the run and change the chart in the copy if you want a "
    "different chart while keeping this one's work and its history.\n\n"
    "The “old” folder is here:\n{folder}")

# Reworked after the 2026-08-10 hardware session (Sebastian): the old text
# claimed the displaced measurements would "no longer have the chart they were
# made with" — untrue since every measured date snapshots its chart — and its
# Duplicate advice contradicted its own "no measurement is touched".
M_CHART_VERIFY = _m(
    "M-CHART-VERIFY",
    "The verification measurements already made in this run used the chart "
    "you are about to replace",
    "The {v} dated verification measurements in this run were made with this "
    "verification chart. Replacing it does not make them wrong — each date "
    "keeps its own stored copy of the chart it was measured with, so every "
    "result stays readable, and “Restore Used Chart” can bring a date's "
    "chart back on screen.\n\n"
    "One thing to keep in mind: a trend across the change compares two "
    "different charts, which is not the same measurement made twice.\n\n"
    "The chart itself moves to the “old” folder inside “verifications”; no "
    "measurement is touched and nothing is deleted. If you would rather keep "
    "measuring the current chart, duplicate the run first — it lives on in "
    "the copy.",
    count_key="v",
    approved=False,
    body_one=
    "The one dated verification measurement in this run was made with this "
    "verification chart. Replacing it does not make it wrong — the date "
    "keeps its own stored copy of the chart it was measured with, so the "
    "result stays readable, and “Restore Used Chart” can bring that chart "
    "back on screen.\n\n"
    "One thing to keep in mind: a trend across the change compares two "
    "different charts, which is not the same measurement made twice.\n\n"
    "The chart itself moves to the “old” folder inside “verifications”; no "
    "measurement is touched and nothing is deleted. If you would rather keep "
    "measuring the current chart, duplicate the run first — it lives on in "
    "the copy.")

M_CHART_NOPAGES = _m(
    "M-CHART-NOPAGES",
    "This chart's printed pages cannot be recreated",
    "This chart has no layout recipe (.channels.json), so ChromIQ cannot "
    "redraw its pages. {pages}\n\n"
    "If you have the printed sheets, keep them — they are the only copy. "
    "Everything is moved to the run's “old” folder rather than deleted.")

M_CHART_NOPAGES_SOME = "The {n} page images in this run are the only ones there will be."
M_CHART_NOPAGES_ONE = "The one page image in this run is the only one there will be."
M_CHART_NOPAGES_NONE = "This run has no page images to lose."

# --- PROPOSED --------------------------------------------------------------
M_PREVIEW_PAUSED = _m(
    "M-PREVIEW-PAUSED",
    "The live preview is not being re-drawn",
    "This run already holds work made with the chart the preview would "
    "replace, so the preview is left as it is rather than re-drawn over it.\n\n"
    "Press “Generate Chart” when you want the new layout. You will be told "
    "exactly what moves to the run's “old” folder first, and nothing is "
    "deleted.\n\n"
    "This window appears once each time you switch “Auto-update preview” on. "
    "While it stays on, the same note goes to the log instead, so your layout "
    "work is not interrupted.")      # approved by Knut, 2026-08-04


# ---------------------------------------------------------------------------
# §6 — rebuilding the profile under existing verification measurements
# ---------------------------------------------------------------------------
# PROPOSED revision (#182, Knut 5964076758 Q4 and 5964384250 Q1): a rebuild
# now archives the profile ONLY, so "Build here anyway" no longer moves the
# dated verifications, and "Each was printed through the profile" was untrue
# for raw and FROM PROFILE GAMUT sheets. "Each was checked against the profile
# this run had at the time" is true for all three, and after a "Keep them".
M_PROFILE_VERIFY = _m(
    "M-PROFILE-VERIFY",
    "This run already has verification measurements",
    "This run holds {n} dated verification measurements, going back to "
    "{date}. Each was checked against the profile this run had at the time.\n\n"
    "Building a new profile here deletes nothing, and the measurements stay "
    "correct readings of their sheets. But they would then belong to an "
    "earlier profile, and comparing them with verification measurements made "
    "afterwards would mean comparing two different profiles.\n\n"
    "What each button does:\n\n"
    "•  Duplicate the run and build there (recommended): copies this run's "
    "chart, measurement and profile into a new run and builds there. This run "
    "keeps its profile, its verification measurements and their reports "
    "exactly as they are.\n\n"
    "•  Build here anyway: replaces this run's profile. The current profile "
    "is moved to the run's “old” folder. The verification measurements, their "
    "reports and the verification chart stay where they are. When you next "
    "choose Verification, ChromIQ offers to move the measurements to the "
    "“old” folder inside “verifications”. Nothing is deleted.\n\n"
    "•  Cancel: changes nothing.{blocked}",
    approved=False,
    count_key="n",
    title_one="This run already has a verification measurement",
    body_one=
    "This run holds one dated verification measurement, made on {date}. It "
    "was checked against the profile this run had at the time.\n\n"
    "Building a new profile here deletes nothing, and the measurement stays a "
    "correct reading of its sheet. But it would then belong to an earlier "
    "profile, and comparing it with verification measurements made afterwards "
    "would mean comparing two different profiles.\n\n"
    "What each button does:\n\n"
    "•  Duplicate the run and build there (recommended): copies this run's "
    "chart, measurement and profile into a new run and builds there. This run "
    "keeps its profile, its verification measurement and its reports exactly "
    "as they are.\n\n"
    "•  Build here anyway: replaces this run's profile. The current profile "
    "is moved to the run's “old” folder. The verification measurement, its "
    "reports and the verification chart stay where they are. When you next "
    "choose Verification, ChromIQ offers to move the measurement to the "
    "“old” folder inside “verifications”. Nothing is deleted.\n\n"
    "•  Cancel: changes nothing.{blocked}")


# ---------------------------------------------------------------------------
# §6f — choosing Verification for a run whose profile was replaced
# ---------------------------------------------------------------------------
# PROPOSED (#182). The behaviour is Knut's: 5964076758, 5964384250 Q1/Q2 and
# 5965626117 (an ordinary chart opens Create Chart too; "Keep" asks again
# after a restart). The wording is ours. One window, three texts, no sound.
# {profile_when} is the current profile's header time, {date} the oldest
# measurement it names (YYYY-MM-DD).

#: A: old measurements, and a FROM PROFILE GAMUT chart from the earlier profile.
M_VERIFY_EARLIER_PROFILE = _m(
    "M-VERIFY-EARLIER-PROFILE",
    "The verification measurements in this run were made with an earlier "
    "profile",
    "This run's profile was replaced on {profile_when}. The {n} dated "
    "verification measurements going back to {date} were made with the "
    "earlier profile, and so was the FROM PROFILE GAMUT verification chart. A "
    "sheet printed from that chart would test the earlier profile, not the "
    "current one.\n\n"
    "What each button does:\n\n"
    "•  Archive them and make a new chart from the current profile "
    "(recommended): moves the {n} measurements and their reports to the "
    "“old” folder inside “verifications”. Nothing is deleted. Create Chart "
    "then opens on FROM PROFILE GAMUT with this run's last settings. When you "
    "press Generate Chart, the old chart is moved to “old” too. Then print the "
    "new chart and measure it.\n\n"
    "•  Keep them: changes nothing. You can look at them, move them or delete "
    "them yourself. ChromIQ asks again the next time you start it.",
    approved=False,
    count_key="n",
    title_one="The verification measurement in this run was made with an "
    "earlier profile",
    body_one=
    "This run's profile was replaced on {profile_when}. The dated "
    "verification measurement from {date} was made with the earlier profile, "
    "and so was the FROM PROFILE GAMUT verification chart. A sheet printed "
    "from that chart would test the earlier profile, not the current one.\n\n"
    "What each button does:\n\n"
    "•  Archive it and make a new chart from the current profile "
    "(recommended): moves the measurement and its reports to the “old” folder "
    "inside “verifications”. Nothing is deleted. Create Chart then opens on "
    "FROM PROFILE GAMUT with this run's last settings. When you press "
    "Generate Chart, the old chart is moved to “old” too. Then print the new "
    "chart and measure it.\n\n"
    "•  Keep it: changes nothing. You can look at it, move it or delete it "
    "yourself. ChromIQ asks again the next time you start it.")

#: B: old measurements, and a chart that can be used as it is.
M_VERIFY_EARLIER_PROFILE_KEEP_CHART = _m(
    "M-VERIFY-EARLIER-PROFILE-KEEP-CHART",
    "The verification measurements in this run were made with an earlier "
    "profile",
    "This run's profile was replaced on {profile_when}. The {n} dated "
    "verification measurements going back to {date} were made with the "
    "earlier profile. The verification chart itself can still be used: print "
    "it again and measure the new sheet.\n\n"
    "What each button does:\n\n"
    "•  Archive them (recommended): moves the {n} measurements and their "
    "reports to the “old” folder inside “verifications”. Nothing is deleted, "
    "and the chart stays. Create Chart then opens on this chart, so you can "
    "check that it is the one you want before you print it.\n\n"
    "•  Keep them: changes nothing. You can look at them, move them or delete "
    "them yourself. ChromIQ asks again the next time you start it.",
    approved=False,
    count_key="n",
    title_one="The verification measurement in this run was made with an "
    "earlier profile",
    body_one=
    "This run's profile was replaced on {profile_when}. The dated "
    "verification measurement from {date} was made with the earlier profile. "
    "The verification chart itself can still be used: print it again and "
    "measure the new sheet.\n\n"
    "What each button does:\n\n"
    "•  Archive it (recommended): moves the measurement and its reports to "
    "the “old” folder inside “verifications”. Nothing is deleted, and the "
    "chart stays. Create Chart then opens on this chart, so you can check "
    "that it is the one you want before you print it.\n\n"
    "•  Keep it: changes nothing. You can look at it, move it or delete it "
    "yourself. ChromIQ asks again the next time you start it.")

#: B without a chart: old measurements, and no verification chart at all (it
#: was deleted or moved by hand). Text B's "The verification chart itself can
#: still be used" and "the chart stays. Create Chart then opens on this chart"
#: would be untrue, so they are left out; nothing else differs.
M_VERIFY_EARLIER_PROFILE_NO_CHART = _m(
    "M-VERIFY-EARLIER-PROFILE-NO-CHART",
    "The verification measurements in this run were made with an earlier "
    "profile",
    "This run's profile was replaced on {profile_when}. The {n} dated "
    "verification measurements going back to {date} were made with the "
    "earlier profile.\n\n"
    "What each button does:\n\n"
    "•  Archive them (recommended): moves the {n} measurements and their "
    "reports to the “old” folder inside “verifications”. Nothing is deleted. "
    "Create Chart then opens.\n\n"
    "•  Keep them: changes nothing. You can look at them, move them or delete "
    "them yourself. ChromIQ asks again the next time you start it.",
    approved=False,
    count_key="n",
    title_one="The verification measurement in this run was made with an "
    "earlier profile",
    body_one=
    "This run's profile was replaced on {profile_when}. The dated "
    "verification measurement from {date} was made with the earlier "
    "profile.\n\n"
    "What each button does:\n\n"
    "•  Archive it (recommended): moves the measurement and its reports to "
    "the “old” folder inside “verifications”. Nothing is deleted. Create "
    "Chart then opens.\n\n"
    "•  Keep it: changes nothing. You can look at it, move it or delete it "
    "yourself. ChromIQ asks again the next time you start it.")

#: C: only the FROM PROFILE GAMUT chart is from the earlier profile.
M_VERIFY_CHART_EARLIER_PROFILE = _m(
    "M-VERIFY-CHART-EARLIER-PROFILE",
    "The verification chart in this run was made from an earlier profile",
    "This run's profile was replaced on {profile_when}, after this FROM "
    "PROFILE GAMUT chart was made from the earlier profile. A sheet printed "
    "from it would test the earlier profile, not the current one.\n\n"
    "What each button does:\n\n"
    "•  Make a new chart from the current profile (recommended): Create Chart "
    "opens on FROM PROFILE GAMUT with this run's last settings. Nothing "
    "changes until you press Generate Chart, which moves the old chart to the "
    "“old” folder inside “verifications”.\n\n"
    "•  Keep it: changes nothing. ChromIQ asks again the next time you start "
    "it.",
    approved=False)

#: The log line after A or B, in the manner of M-CAL-ARCHIVED-HERE.
M_VERIFY_EARLIER_ARCHIVED_HERE = _m(
    "M-VERIFY-EARLIER-ARCHIVED-HERE",
    "The verification measurements made with the earlier profile have moved "
    "to this folder, and nothing in them was deleted:",
    "{folder}",
    approved=False,
    count_key="n",
    title_one="The verification measurement made with the earlier profile "
    "has moved to this folder, and nothing in it was deleted:")

#: The window's buttons. The first is the default; Escape is "Keep".
M_EARLIER_ARCHIVE_NEW_CHART = \
    "Archive them and make a new chart from the current profile"
M_EARLIER_ARCHIVE_NEW_CHART_ONE = \
    "Archive it and make a new chart from the current profile"
M_EARLIER_ARCHIVE = "Archive them"
M_EARLIER_ARCHIVE_ONE = "Archive it"
M_EARLIER_NEW_CHART = "Make a new chart from the current profile"
M_EARLIER_KEEP = "Keep them"
M_EARLIER_KEEP_ONE = "Keep it"
#: The log line when not everything could be moved.
M_EARLIER_NOT_ALL_MOVED = (
    "[WARNING] Not everything made with the earlier profile could be moved: "
    "{error}. What did move is in: {folder}")

# --- PROPOSED revisions: the two verification guards, §S1.2 and §S1.3 ------
# The wording Knut approved on 2026-08-04 instructed "(with colour management
# on)" — a setting ChromIQ deliberately locks OFF on every print path
# (postscript_generator, cups_printer, native_print_macos), so the approved
# text told the user to do something the app prevents. Feature A (#130,
# verification_printing_and_target.md §5 A0.1) gives the instruction a real
# control to name: the Print Chart tab's "Colour" row. The revised step is
# proposed in §M-PROPOSED and awaits approval; only that one step changed.
M_VERIFY_NO_PROFILE = _m(
    "M-VERIFY-NO-PROFILE",
    "This run has no profile to verify yet",
    "A verification checks a finished profile — but this profile run doesn't "
    "have a built profile yet.\n\n"
    "To build the profile first:\n"
    "  1. Set “Run type” to “Profiling”.\n"
    "  2. Create, print and measure the profiling chart as normal — its "
    "measurement is stored in the run folder.\n"
    "  3. Build the profile on the Build Profile tab (this makes the profile's "
    ".icc / .icm file).\n\n"
    "Once the profile exists, you can verify it:\n"
    "  4. Set “Run type” back to “Verification”.\n"
    "  5. Create a verification chart in the Create Chart tab.\n"
    "  6. Print that chart from the Print Chart tab with “Colour” set to "
    "“Through the profile” — ChromIQ applies the profile for you and "
    "keeps the printer's own colour management off.\n"
    "  7. Measure it here with “Run type” = “Verification” — the result is "
    "kept in a dated folder under this run's “verifications” folder.",
    approved=False)

M_VERIFY_NO_CHART = _m(
    "M-VERIFY-NO-CHART",
    "No verification chart for this run yet",
    "This run has a finished profile, but you haven't created its "
    "verification chart.\n\n"
    "  1. Go to the Create Chart tab and, with “Run type” = “Verification”, "
    "create the verification chart (a smaller chart is fine).\n"
    "  2. Print it from the Print Chart tab with “Colour” set to "
    "“Through the profile” — ChromIQ applies the profile for you and keeps "
    "the printer's own colour management off.\n"
    "  3. Come back here with “Run type” = “Verification” and measure it — the "
    "result is stored in a dated folder under this run's “verifications” "
    "folder.",
    approved=False)

# --- PROPOSED: building from a measurement that is not in the selected run --
# Knut, beta.132, Demo-08 step 10: *"going to run 5, Build Profile tab. The
# measurement data field does not have the file pre-selected for that run, it
# has a file with path to run 6 … Pressing Build Profile starts building
# without any warning. The icc file was then placed in the run6 folder. What
# happened here? I created a profile for run 6 via standing in run 5. A guard
# for this should be made."* His wording for what it must say is followed
# closely: where the profile will go, that it is not the selected run, and the
# two buttons.
M_BUILD_ELSEWHERE = _m(
    "M-BUILD-ELSEWHERE",
    "This measurement is not in the run you have selected",
    "The bar shows {run}, but the measurement loaded here comes from:\n"
    "{folder}\n\n"
    "A profile is always built beside the measurement it is built from, so "
    "pressing Build Profile now writes the profile into that folder — not into "
    "{run}. The run you have selected would be left exactly as it is.\n\n"
    "What each button does:\n\n"
    "•  Build anyway — builds from this measurement and puts the profile beside "
    "it. Choose this when you meant to work on that run.\n\n"
    "•  Cancel — changes nothing. To build into {run}, load that run's own "
    "measurement first: switching “Profile run” in the bar loads it for you "
    "when the run has one.")
    # Approved by Knut, 2026-08-04: "Message M-BUILD-ELSEWHERE accepted".

#: The checkbox on M-PROFILE-VERIFY (§6d) and its tooltip. In the catalogue
#: because it is text the window shows, and the window shows nothing that is
#: not here.
M_SILENCE_LABEL = "Don't show this again for this run"
M_SILENCE_TOOLTIP = (
    "Only for this one run, and only until you close ChromIQ. Every other run "
    "keeps asking, and so does this one the next time you start the program.")

M_DUPLICATE_BLOCKED = (
    "\n\nDuplicating this run is not offered right now: a duplicate carries "
    "the run's own chart along, and this run's chart files are not complete "
    "on disk (missing: {missing}).")


# --- PROPOSED: feature B (#133), the From-profile-gamut module -------------
# Both texts were agreed VERBATIM with Sebastian on #133 (2026-08-02), before
# the §M-PROPOSED governance existed — they are listed here so the formal
# record is complete, not because the wording is in doubt.
M_VERIFY_CREATE_NO_PROFILE = _m(
    "M-VERIFY-CREATE-NO-PROFILE",
    "There's no finished profile in this run yet",
    "You can go ahead and create the chart — the files will be ready and "
    "waiting for you. Printing and measuring it will have to wait for the "
    "profile, though: a verification chart is printed through your finished "
    "profile, and that's the whole point of it. Measuring one without a "
    "profile is turned off for the same reason.\n\n"
    "To get there: set Run type to Profiling, then create, print and measure "
    "the profiling chart as usual and build the profile on the Build Profile "
    "tab. Come back here afterwards and everything will be ready for you.",
    approved=False)

M_GAMUT_NO_PROFILE = _m(
    "M-GAMUT-NO-PROFILE",
    "This run needs a finished profile first",
    "This way of making a chart asks your profile which colours it believes "
    "your printer can produce, and then tests exactly those. {run} doesn't "
    "have a profile yet, so there's nothing to ask.\n\n"
    "How to get one:\n"
    "  1. Set Run type to Profiling.\n"
    "  2. Create, print and measure the profiling chart as usual.\n"
    "  3. Build the profile on the Build Profile tab.\n"
    "  4. Come back here and set Run type to Verification again.\n\n"
    "GUIDED and MANUAL can still build you a chart in the meantime, so the "
    "files are ready. Printing and measuring any verification chart waits for "
    "the profile either way.",
    approved=True)  # Knut, 2026-10-13 (#182 6152691121)

# --- PROPOSED: the two Create Chart patch-set endings ----------------------
# Both existed as SILENCE. When the loaded patch set had gone from disk the app
# wrote one line to the log and built a different chart; when the user edited
# the recipe under "Edit patch recipe (override preset)" it said nothing at all
# — three assignments and a fall-through. Knut reported the resulting surprise
# against 4.1.3-beta.13; Basti approved adding both, 2026-08-25.
M_PATCHSET_MISSING = _m(
    "M-PATCHSET-MISSING",
    "The patch set you loaded is no longer there",
    "ChromIQ was going to lay out the patch set you opened earlier, but that "
    "file cannot be found any more — it may have been moved, renamed or "
    "deleted since you loaded it:\n\n"
    "{path}\n\n"
    "Nothing has been changed. The chart already in this run is untouched, "
    "and no new chart has been made.\n\n"
    "To carry on, choose one of these:\n"
    "  \u2022  Open the patch set again with the patch-grid icon at the top "
    "right of this tab, and pick the file from wherever it is now.\n"
    "  \u2022  Choose a ready-made patch set from the \u201cPresets\u201d list.\n"
    "  \u2022  Or let ChromIQ work out a fresh set of colour patches for you: "
    "tick \u201cEdit patch recipe (override preset)\u201d and click "
    "\u201cGenerate Chart\u201d.",
    approved=False)

# --- PROPOSED: an older chart keeps its patch set, unchecked (B8-1460) -----
# A chart made before its sidecar recorded whether its patch set was given
# (beta 44 and earlier) is judged from its files when it is shown again: targen
# is asked whether the settings on screen make exactly its patches. When targen
# cannot be asked (not installed, a failure, a file it needs is gone), nothing
# can tell, so the chart keeps its own patches rather than Generate replacing
# them in silence, and this says so in Create Chart's log.
M_PATCHSET_KEPT_UNCHECKED = _m(
    "M-PATCHSET-KEPT-UNCHECKED",
    "This chart keeps its own patch set",
    "This chart was made by an earlier version of ChromIQ, which did not "
    "record where its patches came from, and ChromIQ could not check whether "
    "the settings on screen make the same patches. So that a sheet you have "
    "already printed still matches, \u201cGenerate Chart\u201d lays out this "
    "chart\u2019s own patches again.\n\n"
    "To make a new set of patches from your settings instead, tick "
    "\u201cEdit patch recipe (override preset)\u201d and change a setting of "
    "the patch recipe. The next \u201cGenerate Chart\u201d then makes a new "
    "set.",
    approved=False)

# --- PROPOSED: a verification chart that cannot carry a control strip ------
# #182, beta 22. ChromIQ now writes a control-strip declaration beside every
# verification chart it creates (`workflow/control_strip.py`), which is what
# makes the three control-strip rows of the Measurement Report computable at
# all. A chart whose patches cannot fill eight rungs of the ladder gets no
# declaration, and Knut asked for that to be said out loud rather than
# discovered later in a report: *"notify the user if a selected/loaded/created
# chart ... does not fulfil the requirements to be able to create the
# control-strip declaration ... The warning must specify what is required when
# selecting a chart for the control-strip declaration to be created, and also
# refer to the button function in Create Chart mentioned above for help in
# selecting a compatible chart."*
#
# {n} is how many of the 29 rungs the chart filled. {button} is the Create
# Chart control that lists the patch sets which can carry a strip: it is a
# placeholder and not a literal precisely because that control is being built
# alongside this message, so the name is settled in ONE place
# (`control_strip.ELIGIBILITY_CONTROL`) rather than transcribed here.
M_VERIFY_NO_CONTROL_STRIP = _m(
    "M-VERIFY-NO-CONTROL-STRIP",
    "This chart cannot carry a control strip",
    "ChromIQ has saved it as this run's verification chart and it is ready to "
    "print. What it cannot do is carry a control strip, so the three "
    "control-strip rows of the Measurement Report will read \u201cthis chart "
    "declares no control strip\u201d for every measurement made on it.\n\n"
    "A control strip is the short run of patches a print is checked on, and "
    "ChromIQ builds one out of the chart's own patches: the bare paper, the "
    "composite black, the cyan, magenta and yellow solids, the red, green and "
    "blue overprints, a 25 %, 50 % and 75 % step of each of those six colours, "
    "and a 25 %, 50 % and 75 % neutral grey. That is 29 patches in all, and a "
    "patch of your chart counts for one of them when its red, green and blue "
    "values are each within 12 units of it.\n\n"
    "This chart supplied {n} of the 29. At least 8 are needed before the "
    "average and the largest patch can be reported, and 20 before the 95th "
    "percentile can.\n\n"
    "What to do: build the verification chart from a patch set with more "
    "patches, or one spread more evenly over the colour cube. "
    "\u201c{button}\u201d on this tab lists every chart preset against the "
    "rows a Measurement Report judges, so you can choose a patch set that "
    "answers more of them.\n\n"
    "Nothing is wrong with the chart itself and nothing has been changed. "
    "Every other row of the Measurement Report is unaffected.",
    approved=True)   # Knut, 2026-09-19: "Yes, message text approved."


# --- PROPOSED: the verification pre-flight, before a single patch is read --
#: #182, Knut, 2026-09-21. Arriving on the Measure tab with a verification run
#: whose chart is built and whose measurement has not started, the reader is
#: told what the Measurement Report will be able to judge on THIS chart, while
#: changing the chart still costs nothing. His words: *"The user is thus
#: informed of both the existence of the measurement report and important info
#: for a verification chart, as well as the need for the 'From Profile Gamut'
#: feature and how to see which profiles are usable for verification with the
#: 'Which presets can be used for verification?' feature, before any
#: verification is started, so that the user can make an informed decision and
#: make changes to the chart before measurement is started."*
#:
#: **WHAT IS AND IS NOT IN THIS BODY.** The list of metrics is NOT: it is
#: built for the chart in front of the reader by
#: `ui.dialogs.preset_verification_dialog.summary_lines`, which is the same
#: function the presets window's own pane uses, because Knut asked for *"the
#: same detailed information"* and two copies of that answer is exactly the
#: fault this project keeps finding. This body is the frame around it.
#:
#: He asked for the wording to be shipped so he can review it as a working
#: example, so it goes in a window while it waits: see the log-rule amendment
#: in §M-PROPOSED.
M_VERIFY_PREFLIGHT = _m(
    "M-VERIFY-PREFLIGHT",
    "Before you measure this verification chart",
    "This run is a verification, so what you read here will be judged by the "
    "Measurement Report. That report checks the print against a set of "
    "metrics, and each metric has a limit the measurement has to stay "
    "inside.\n\n"
    # **"LEFT OUT OF THE REPORT" WAS AN ABSOLUTE AND IT IS NOT TRUE OF EVERY
    # SET** (adversary round 40b, F1 and F2, driven end to end). Whether such a
    # row is left out or shown reading N-A is decided by the limit set: on the
    # five ChromIQ sets those rows carry no limit and really are left out, on
    # the two ISO-derived ones they are shown. The sentence said one of the two
    # everywhere, and the paragraph added below it on 2026-09-22 said the other,
    # six lines apart in one popup that always shows both.
    "Not every chart can answer every metric. Which ones this chart can is "
    "listed below, worked out from its patch set before anything is printed, "
    "so you can still change the chart. A metric the chart cannot supply is "
    "not judged and nothing else is affected, so falling short does not make "
    "the chart wrong.\n\n"
    "To compare patch sets before you settle on one, open “Which presets "
    "can be used for verification” under the preset pulldown in Create "
    "Chart. It judges every preset ChromIQ ships and every one of your own "
    "against these same metrics, and its first line is the chart you have "
    "now.\n\n"
    "For the verification workflow end to end, see the help card “Check a "
    "finished profile (verification run)” behind the question mark at the "
    "top right of the window.",
    approved=True)

#: The paragraph M-VERIFY-PREFLIGHT carries only when a metric is missing that
#: nothing but FROM PROFILE GAMUT can supply. Knut asked the reader to be
#: *"instructed that some of the metrics' requirements can only be met using
#: the 'From Profile Gamut' feature on a chart in Create Chart tab"* and, in
#: the same breath, said he was *"not sure about all the required conditions
#: for 'From Profile Gamut' feature to be visible"*. They were measured for
#: B8-613 and this says what they are.
#:
#: **ITS FIRST PARAGRAPH IS A REVISION KNUT ACCEPTED (B8-1374, #182
#: 5848287278: "Accepted.").** It said the metrics "are judged against a
#: colorimetric reference, and ChromIQ writes one only beside a chart built
#: with FROM PROFILE GAMUT", which K49 and K51 made untrue: the two solid rows
#: are compared with the profile's prediction, and a raw print answers them.
#: What really withholds them from a verification is that it is printed
#: through its profile, which converts the solid patches. His words, verbatim;
#: the second paragraph is the one he approved in 5816565326, unchanged.
M_VERIFY_PREFLIGHT_GAMUT = (
    "Some of the metrics listed above can be answered by a verification in "
    "only one way: its solid patches must be printed as they are, and a chart "
    "printed through its profile converts them. A chart built with FROM "
    "PROFILE GAMUT in the Create Chart tab prints them as they are.\n\n"
    "That button sits beside GUIDED and MANUAL whenever Run type is "
    "Verification. Before it can choose any colours the run must already hold "
    "a built profile, and it lays the sheet out again from scratch.")


# --- APPROVED: why a chart cannot answer the two solid rows (challenge 8,
# C5; B8-1373; Knut, #182 5848287278: "Approved.") -------------------------
#: The reason line under "Maximum ΔE00, solid colours" and "Maximum ΔH*ab,
#: cyan, magenta and yellow solids", in the presets window and in the Measure
#: tab's pre-flight (M-VERIFY-PREFLIGHT's metric list). Only the BODY is
#: shown; the title is its name in the review queue.
#:
#: It said "This chart carries no colorimetric reference.", which K49 and K51
#: made untrue as a reason: those two rows are compared with the profile's
#: prediction, not with a reference file, and a sheet printed raw is judged
#: on them (Knut, #182 5846167083, K50-1). What really withholds them is how
#: a verification is printed: through its profile, which converts the solid
#: patches. Neither window can know yet how the sheet will be printed, so
#: the line says both cases.
M_VERIFY_SOLIDS_REASON = _m(
    "M-VERIFY-SOLIDS-REASON",
    "Why this chart cannot answer the solid colour metrics",
    "Printed through its profile, as a verification normally is, the chart's "
    "solid patches become other ink amounts, not the printer's own solids, so "
    "the report cannot judge them. Printed without a profile, its solids are "
    "judged against the profile and its other metrics are shown for "
    "information only.",
    # Knut, #182 5848287278, 2026-09-26: "Regarding 'For your approval
    # (M-VERIFY-SOLIDS-REASON)' Answer: Approved."
    approved=True)


#: The one line the PRE-FLIGHT carries, where the full paragraph below is what
#: the presets window shows. Knut asked for both windows to say this; he also
#: asked, in the same specification, that this popup not *"become too long"*,
#: and the two requirements collided.
#:
#: **MEASURED ON SCREEN** by adversary round 40b, the real popup, before and
#: after the paragraph was appended: English frame 826 to 986 px, German 826 to
#: 1002, with `minimumHeight()` 798 to 974. A `QMessageBox` has no scroll area
#: and that height is a hard minimum, so on a 13-inch MacBook Air (usable about
#: 918 px) the OK button and Knut's "do not show this again" tick fall off the
#: bottom of the screen. This line is about a fifth of the paragraph's length
#: and leaves the popup inside that budget, and it points at the window that
#: carries the rest, which this popup already sends the reader to by name.
M_VERIFY_PREFLIGHT_UNCHECKED = (
    "A metric this chart cannot answer is never judged and can never make the "
    "report fail. Whether it is shown at all is decided by the limit set, and "
    "the window named above says how to change that.")


# --- PROPOSED: a metric the chart cannot answer, and the lever for it ------
# Knut, 2026-09-22, on #182: a report that judges metrics the chart cannot
# calculate carries a warning for each of them, and he asked that the reader
# be told, before printing, that those metrics can be turned off in Report
# limits by setting the threshold to "-", so that what is handed to a customer
# holds only the metrics that were actually checked.
#
# **THIS IS NOT REPORT TEXT, WHICH IS WHY IT MAY NAME A CONTROL.** His other
# ruling of the same day is that no report text explains how to use ChromIQ.
# This paragraph is shown in the pre-flight popup and in the "Which presets can
# be used for verification" window, both of which exist to help somebody decide
# what to print, so naming the lever is the whole point of them.
#
# **AND THE TWO OUTCOMES ARE NOT THE SAME, WHICH THE FIRST DRAFT PROMISED THEY
# WERE.** Measured, on the real `row_verdict`, both states of one row:
#
#   chart cannot answer it,  threshold 1.5  ->  N-A  (row drawn, with a note)
#   chart cannot answer it,  threshold "-"  ->  no word at all, row not drawn
#   chart CAN answer it,     threshold "-"  ->  INFO (row drawn, not graded)
#
# So "-" removes the row only in the case Knut is asking about, and shows it
# ungraded in the other. A sentence promising it disappears either way would be
# false on half the rows the reader might try it on, so the text says both.
# **THE FIRST VERSION OF THIS WAS FALSE IN MOST STATES**, and adversary round
# 40b measured every one of them by driving the app. It said a metric the chart
# cannot supply "is listed in the report all the same, reading N-A with a
# numbered note", and that the threshold is set to "-". Four separate things
# were wrong:
#
#  * **the set decides, not ChromIQ.** Only the two ISO-derived sets put a real
#    limit on those rows; the five ChromIQ sets put none, so the rows are left
#    out and the sentence described 2 of 7 selectable sets. On the other five
#    the remedy was also a no-op, because the threshold is already "no limit".
#  * **the report TYPE decides too.** Measured on one run, four buildable
#    types: the numbered note exists on T2 only (T4 is ungraded, so
#    `_note_the_absences` returns early), T3 does not carry those rows at all,
#    and T1 carries no metric rows. The pre-flight cannot know the type, so an
#    unconditional sentence about notes was wrong on three of the four.
#  * **you cannot type "-" into the box.** One row, both states: typing it
#    leaves `hasAcceptableInput()` False and the cell silently reverts on
#    focus-out. The gesture is setting the spin box to ZERO, which it displays
#    as "–" via `setSpecialValueText`. The message also spelled that mark as a
#    hyphen while the app writes an en dash everywhere.
#  * **the lever is often not there.** The two ISO columns are read-only in
#    every state. (Until K31 a locked run's column was read-only too; the
#    lock is gone and the lever is now the REPORT's own column.)
#
# So this says what is invariant, names what decides the rest, and qualifies
# the instruction rather than promising it works everywhere.
M_VERIFY_UNCHECKED_METRICS = _m(
    "M-VERIFY-UNCHECKED-METRICS",
    "What the report does with a metric this chart cannot answer",
    "It is never judged, and it can never make the report fail.\n\n"
    "Whether it appears at all is decided by the limit set the report is "
    "judged against. Where the set puts a real limit on the metric, the "
    "metric is shown reading N-A, and on a report type that carries notes it "
    "also carries one saying what it needed. Where the set puts no limit on "
    "it, the metric is left out; that is what ChromIQ's own sets do with the "
    "metrics above.\n\n"
    "To leave a metric out yourself, set its threshold to zero in the "
    "report's own limits, the first column of Edit limits… in the "
    "Measurement Report window. The box shows zero as “–”.",
    approved=False)


# --- PROPOSED: one report, sheets with different numbers of patches --------
# Knut, 2026-09-22, on #182. Not an error and it must not read as one: a
# report is allowed to hold measurements of charts with different patch
# counts, and the only honest thing to say is that a metric worked out over
# more patches is not worked out over quite the same population as the same
# metric over fewer, so small differences between the columns, and steps in
# the trend graphs, can come from the charts rather than from the printer.
# **IT SAYS "READINGS", BECAUSE READINGS ARE WHAT IS COUNTED.** The first
# version was headed "taken from charts with different numbers of patches", and
# `report_scope` counts `r["patches"]`, which is `data.n_patches`: the number of
# readings in the `.ti3`, not the chart's patch count. Adversary round 40b drove
# the difference on one variable, twelve measurements of ONE chart: with the
# twelfth read in full the note stayed silent, and with the same read ended
# early at 168 of 210 patches the report printed "taken from charts with
# different numbers of patches (210, 167)" directly under a Report Scope block
# naming one chart and twelve runs. Ending a measurement early is a supported
# ending (`save_partial_and_quit`), so that is not an exotic state.
#
# Saying "readings" makes the sentence true in both cases, and the second
# paragraph names both causes, so the note stays useful exactly where it was
# lying: a metric over 167 readings really is not over the same colours as the
# same metric over 210.
M_REPORT_PATCH_COUNTS_DIFFER = _m(
    "M-REPORT-PATCH-COUNTS-DIFFER",
    "These measurements do not all hold the same number of readings",
    "The sheets in this report do not all carry the same number of measured "
    "patches ({counts}). Every metric is worked out over the patches a sheet "
    "actually holds, so a figure taken over more of them is not measured over "
    "quite the same set of colours as the same figure taken over fewer, and "
    "the two can differ a little for that reason alone. It shows in the trend "
    "graphs as well as in the table.\n\n"
    "That can be because the charts differ, or because a measurement was ended "
    "before its last strip. Either way it is not a fault and nothing here is "
    "wrong, but a small change between such sheets is not necessarily a "
    "change in the printer.",
    approved=True)


# --- PROPOSED: the how-was-this-sheet-printed question ---------------------
# Asked once, at measure time, ONLY for a verification sheet that has no
# print record — i.e. a sheet ChromIQ did not print itself. The answer decides
# which yardstick the report may fairly use, and is stored with the dated
# measurement (pairing 3; Knut/Sebastian, 2026-08-10).
M_HOW_PRINTED = _m(
    "M-HOW-PRINTED",
    "How was this sheet printed?",
    "ChromIQ did not print this sheet itself, so it does not know whether a "
    "profile took part — and the measurement report needs to know, because "
    "the two kinds of sheet are judged differently.\n\n"
    "Raw — no profile: the chart's own numbers went straight to the printer, "
    "with every colour setting off. Measuring it checks the printer, not a "
    "profile.\n\n"
    "With colour management: the sheet was printed from another application "
    "(for example Photoshop) with this run's profile applied. Measuring it "
    "checks your whole everyday printing chain, and the report judges it "
    "relative to the sheet's own paper white — so the paper is not counted "
    "against the profile.\n\n"
    "Not sure is always safe: the report simply notes that the printing "
    "method is not recorded, and judges the colours as they are. Your answer "
    "is stored with this measurement only — it changes nothing else.",
    approved=False)

# --- PROPOSED: the verification-saved window offers both doors -------------
# Proposed by Basti during the 2026-08-10 hardware session: the completion
# window promised "colour accuracy" but only offered the inspector — the
# accuracy analysis lives in the measurement report. Both doors, explained.
M_VERIFY_SAVED = _m(
    "M-VERIFY-SAVED",
    "Verification Measurement Saved",
    "Your verification measurement has been saved as {name}, in its own "
    "dated folder.\n\n"
    "This file checks a print against a profile — do not build a profile "
    "from it. Two ways to look at it:\n\n"
    "Measurement report — the colour-accuracy analysis: how close each "
    "printed colour landed to what the profile expected, the worst patches, "
    "your printer's reach at the cube corners, and — once you have several "
    "dated verifications — how the profile holds up over time.\n\n"
    "Measurement inspector — the physical portrait of this one print: paper "
    "white, contrast, grey cast, and how it behaves under different light.",
    approved=True)   # Sebastian, 2026-08-10: "if you think the text ... is
                     # correct, friendly, extensive and easy to understand
                     # then use it"

# --- PROPOSED: the Measure tab's IMPORT module (verification runs) ---------
# A measurement made in i1Profiler enters the run through the same doors a
# native measurement uses; these are the three windows that flow can show.
M_IMPORT_MISMATCH = _m(
    "M-IMPORT-MISMATCH",
    "This file does not match the verification chart",
    "Before filing anything, ChromIQ checks that the measurement really "
    "belongs to this run's verification chart — and this one does not:\n\n"
    "{reason}\n\n"
    "Nothing has been imported and nothing has been changed.\n\n"
    "The two usual causes: the file belongs to a different chart, or the "
    "patches came back in a different order than they were sent — that can "
    "happen when the shuffled i1Profiler export was used for measuring. Use "
    "the chart's normal export (the file without “shuffled” in its name), "
    "measure again, and import that.",
    approved=False)

# --- PROPOSED (4.3.19, Basti 2026-10-27: "if it is a bug fix it"): a
#: measurement of the turned i1Profiler chart that i1Profiler laid out on
#: another grid than the order file names (§I.14). Its device values still
#: repeat the patch list, so they cannot show it; the grid and the Location
#: tags of an .mxf can (`i1profiler_turned.grid_mismatch`). Two {reason}
#: fragments, each followed by the same advice, for the windows that show an
#: import refusal ("The reason: {reason}."), so no full stop at the end.
#: {cols} and {rows} are the order's grid (step 5 of the how-to note);
#: {got_cols}, {got_rows}, {got_pages} the file's; {count} of {total} the
#: patches the file does not put in the turned chart's cell.
#: {got_rows} is i1Profiler's NumberPatchRows, the rows of its FIRST page, so
#: on more than one page it is named that way (review 4.3.19 r1, SF-1).
#: A file that only differs in its PAGES (the columns are the note's) is NOT
#: another grid (4.3.21, jctay's forum report): i1Profiler counts its rows on
#: from page to page ("Measuring row 11 on page 2"), so its pages together are
#: the note's grid, and such a file is filed when every patch's Location,
#: counted on over the pages, is the turned chart's cell. 4.3.19's reason for
#: it said i1Profiler "numbered its rows page by page, starting again at row
#: 1 on each page", which his screenshots show to be false; it is gone. Only
#: such a file with patches OUTSIDE their cell (or without Locations) is
#: refused, with the reason of its own below (_TURNED_GRID_PAGED_CELLS).
#: 4.3.29 (jctay's forum report, 2026-11-09): the two reasons below used to
#: end "Its rows therefore did not line up with the strips on your sheet, so
#: the readings were taken on other patches". That is not always true: two of
#: his files on other grids (4 x 9 on 18 pages, 3 x 4 on 52) were his
#: 6-page measurement saved again after he changed i1Profiler's page
#: settings, readings and device values identical to the byte, and only the
#: grid and the Locations re-laid. The file cannot tell that from a chart
#: measured on the other grid, so the import still refuses it; the reason now
#: states only what the file says, and _TURNED_GRID_TWO_WAYS (after either)
#: names both causes and the way out of the first.
_TURNED_GRID_DIFFERS = (
    "this file is a measurement of the turned i1Profiler chart (the "
    "i1Profiler test chart that matches your printed sheet turned a quarter "
    "turn), but i1Profiler laid that chart out on a different grid (a "
    "different number of columns and rows of patches) from the one the "
    "how-to note for this chart asks for. The note asks for this grid in "
    "step 5: columns: {cols}, rows: {rows}, pages: 1, so that every row in "
    "i1Profiler is exactly one strip of your printed sheet. The file names "
    "this grid: columns: {got_cols}, rows: {got_rows}, pages: {got_pages}.")
_TURNED_GRID_DIFFERS_PAGED = (
    "this file is a measurement of the turned i1Profiler chart (the "
    "i1Profiler test chart that matches your printed sheet turned a quarter "
    "turn), but i1Profiler laid that chart out on a different grid (a "
    "different number of columns and rows of patches) from the one the "
    "how-to note for this chart asks for. The note asks for this grid in "
    "step 5: columns: {cols}, rows: {rows}, pages: 1, so that every row in "
    "i1Profiler is exactly one strip of your printed sheet. The file names "
    "this grid: columns: {got_cols}, pages: {got_pages}, rows on its first "
    "page: {got_rows}.")
#: The way out of the first cause was checked in i1Profiler 3.8.8 (4.3.29,
#: `ChromIQ-work/2026-11-09_jctay/impl/i1p_shots`): jctay's 18-page file
#: loaded on the Measurement page, its paper width set back from 78.7 to
#: 154.3 mm on the Test Chart page, saved again: 12 columns on 6 pages, every
#: reading and device value unchanged, filed by the import with every patch
#: in its cell. i1Profiler also switched the condition it marks as chosen
#: from M1 to M0 while doing so, hence the last sentence.
_TURNED_GRID_TWO_WAYS = (
    "This can happen in two ways, and the file itself cannot show which one "
    "it was. The first way: the chart was measured on the grid the note asks "
    "for, and afterwards the page settings in i1Profiler (Page setup on the "
    "Test Chart page, such as the paper size) were changed. i1Profiler then "
    "rearranges the measurements it already has to fit the new page, so "
    "every measurement still belongs to its own patch, but the file no "
    "longer shows the grid you measured on. The second way: the chart was "
    "measured on the other grid. Then the rows i1Profiler asked you to read "
    "did not match the strips on your printed sheet, and the measurements "
    "were taken on other patches than the ones they are recorded for. The "
    "RGB values (the colour numbers) in the file cannot tell the two apart "
    "either, because i1Profiler copies the RGB values of its test-chart file "
    "into every measurement, whatever the instrument actually read. So "
    "ChromIQ does not file this measurement, to keep wrong measurements out "
    "of your profile. If you are sure that i1Profiler showed the grid of "
    "step 5 while you measured, and that the page settings were changed "
    "only afterwards, you do not need to measure again: open the saved "
    "measurement in i1Profiler (Load under Page Data on the Measurement "
    "page), go back to the Test Chart page and set Page setup back to the "
    "paper size you measured with, until i1Profiler shows the grid of step 5 "
    "again, then save the measurement as an .mxf file once more (Save under "
    "Page Data on the Measurement page) and import that file. Your "
    "measurements stay exactly as they were; i1Profiler only arranges them "
    "on its pages again. When ChromIQ then asks which measurement condition "
    "to import, check that the one you want is selected, because i1Profiler "
    "may have changed the one it marks as chosen.")
_TURNED_GRID_CELLS_DIFFER = (
    "this file is a measurement of the turned i1Profiler chart, and its grid "
    "is the one the how-to note for this chart names (columns: {cols}, rows: "
    "{rows}, pages: 1), but the file does not give {count} of its {total} "
    "patches the place on that grid that the turned chart has for them. "
    "Those readings were therefore taken on other patches than the ones they "
    "are recorded for. The RGB values in the file cannot show this, because "
    "i1Profiler writes the RGB values "
    "of its test-chart file into every measurement, whatever the instrument "
    "read.")
_TURNED_GRID_PAGED_CELLS = (
    "this file is a measurement of the turned i1Profiler chart, and "
    "i1Profiler kept the {cols} columns that the how-to note for this chart "
    "names but cut the chart over {got_pages} pages, with {got_rows} rows on "
    "its first page. That on its own is fine: i1Profiler carries on counting "
    "its rows from one page to the next (when page 1 holds rows 1 to 10, "
    "page 2 starts with row 11), so its pages together make the grid that the "
    "note names "
    "(columns: {cols}, rows: {rows}), and every row is still one strip of "
    "your printed sheet. But the file does not give {count} of its {total} "
    "patches the place on that grid that the turned chart has for them, "
    "counting the rows on from page to page. ChromIQ therefore cannot tell "
    "whether those readings were taken on the patches they are recorded for, "
    "so it does not file this measurement. The RGB values in the file cannot "
    "show this, because i1Profiler writes the RGB values of its test-chart "
    "file into every measurement, whatever the instrument read.")
#: The same paged file when it records no place (no Location) for any patch
#: (review 4.3.21 r1): on more than one page only the Locations say where each
#: patch was, so it is refused, and said in a clause of its own rather than
#: as "does not give 600 of its 600 patches the place".
_TURNED_GRID_PAGED_NO_PLACE = (
    "this file is a measurement of the turned i1Profiler chart, and "
    "i1Profiler kept the {cols} columns that the how-to note for this chart "
    "names but cut the chart over {got_pages} pages, with {got_rows} rows on "
    "its first page. That on its own is fine: i1Profiler carries on counting "
    "its rows from one page to the next (when page 1 holds rows 1 to 10, "
    "page 2 starts with row 11), so its pages together make the grid that the "
    "note names (columns: {cols}, rows: {rows}), and every row is still one "
    "strip of your printed sheet. But the file records no place on those "
    "pages for any of its patches, and on more than one page that record is "
    "the only way to check where each patch was. ChromIQ therefore cannot "
    "tell whether the readings were taken on the patches they are recorded "
    "for, so it does not file this measurement. The RGB values in the file "
    "cannot show this, because i1Profiler writes the RGB values of its "
    "test-chart file into every measurement, whatever the instrument read.")
#: The way out leads with what puts the grid right, loading the .txf again
#: and checking step 5's grid; Default display device comes second (review
#: 4.3.19 r2, N-b: in i1Profiler 3.8.6 either family laid both files out
#: exactly).
_TURNED_GRID_WHAT_TO_DO = (
    "To measure the sheet again: in i1Profiler, load the turned test-chart "
    "file (.txf) for the instrument you measure with again on the Test Chart "
    "page (step 4 of the how-to note, the file ending in "
    "-i1profiler-turned-how-to.txt beside the turned test-chart files), and "
    "check that i1Profiler now shows exactly the grid that step 5 names. "
    "Also check that Default display device is set to the family of that "
    "instrument (step 3). Then measure every row again, save the measurement "
    "as an .mxf file and import that file")
#: 4.3.32 (jctay, forum 2026-11-10; option 2 of `ChromIQ-work/2026-11-10_
#: jctay/analysis.md`): a turned measurement on another grid is no longer
#: refused without a look. ChromIQ compares the measured colours with the
#: colours the chart expects for each patch (`workflow/turned_colour_check.
#: py`); when they agree clearly it is filed (M-IMPORT-TURNED-GRID-COLOURS
#: says so), otherwise it is refused, and the reason then says which of the
#: two it was. _TURNED_GRID_TWO_WAYS above stays for a door that cannot ask
#: the chart (none does since 4.3.32; kept for `grid_mismatch` without one).
_TURNED_GRID_TWO_WAYS_CHECKED = (
    "This can happen in two ways. The first way: the chart was measured on "
    "the grid the note asks for, and afterwards the page settings in "
    "i1Profiler (Page setup on the Test Chart page, such as the paper size) "
    "were changed. i1Profiler then rearranges the measurements it already "
    "has to fit the new page, so every measurement still belongs to its own "
    "patch, but the file no longer shows the grid you measured on. The "
    "second way: the chart was measured on the other grid. Then the rows "
    "i1Profiler asked you to read did not match the strips on your printed "
    "sheet, and the measurements were taken on other patches than the ones "
    "they are recorded for. The file itself cannot show which way it was, "
    "and neither can the RGB values (the colour numbers) in it, because "
    "i1Profiler copies the RGB values of its test-chart file into every "
    "measurement, whatever the instrument actually read. So ChromIQ compared "
    "the colours the instrument measured with the colours your chart should "
    "have on each patch: in the first way they match closely, patch by "
    "patch, and in the second way most measurements belong to other patches "
    "and do not match.")
#: The verdict, one of these after the paragraph above. {score} and {need}
#: are the rank agreement (1 is a perfect match) and ACCEPT_FROM, {row} the
#: i1Profiler row (1-based), {n} the patch count.
_TURNED_GRID_COLOURS_DISAGREE = (
    "Here they do not match: the measured colours do not follow the colours "
    "the patches should have (agreement {score} on a scale where 1 is a "
    "perfect match, and ChromIQ needs at least {need}). The measurements "
    "were most likely taken on other patches, so ChromIQ does not file this "
    "measurement, to keep wrong measurements out of your profile.")
_TURNED_GRID_COLOURS_OTHER_ARRANGEMENT = (
    "Here they do not match: the measured colours fit the patches better "
    "when they are moved to other places on the chart (shifted, mirrored or "
    "turned round) than where the file records them. The measurements were "
    "most likely taken on other patches, so ChromIQ does not file this "
    "measurement, to keep wrong measurements out of your profile.")
_TURNED_GRID_COLOURS_STRIP_WRONG = (
    "Here most measurements match their patches, but those in row {row} of "
    "the grid in step 5 (one strip of your printed sheet) match the "
    "neighbouring "
    "patches better than their own, as if that strip had been read one "
    "patch out of place. ChromIQ does not file this measurement, to keep "
    "wrong measurements out of your profile.")
_TURNED_GRID_COLOURS_UNSURE = {
    "no-colours": (
        "Here the colours cannot settle it, because ChromIQ could not work "
        "out from the chart files which colour each patch should have, or "
        "could not read a measured colour for every patch."),
    "few-patches": (
        "Here the colours cannot settle it, because the chart has too few "
        "patches ({n}) to tell rearranged measurements from misplaced ones "
        "with confidence."),
    "similar": (
        "Here the colours cannot settle it, because the patches of this "
        "chart are too similar in colour (or too few of them differ clearly) "
        "for a measurement taken on the wrong patch to stand out."),
    "neighbours": (
        "Here the colours cannot settle it, because on this chart "
        "neighbouring patches have colours close to each other (as on a "
        "chart sorted by colour), so a measurement taken one patch away "
        "would look almost as right as one taken on its own patch."),
    "short-strips": (
        "Here the colours cannot settle it, because the strips of this chart "
        "are too short to check one by one."),
    "between": (
        "Here the colours cannot settle it: they match better than "
        "misplaced measurements usually do, but not as closely as "
        "measurements on their own patches usually do (agreement {score} on "
        "a scale where 1 is a perfect match, and ChromIQ needs at least "
        "{need})."),
    "other-arrangement": (
        "Here the colours cannot settle it: they match their own patches, "
        "but they match the patches almost as well when they are moved to "
        "other places on the chart (shifted, mirrored or turned round)."),
    "strip-unclear": (
        "Here the colours cannot settle it: most measurements match their "
        "patches, but in row {row} of the grid in step 5 (one strip of your "
        "printed sheet) the measurements match their own patches hardly "
        "better than "
        "the neighbouring ones."),
}
_TURNED_GRID_COLOURS_UNSURE_TAIL = (
    "ChromIQ files a measurement of the turned chart on another grid only "
    "when the colours show clearly that every measurement belongs to its "
    "own patch, so it does not file this one.")
#: The way out of the first cause, after a "cannot tell" (after a clear
#: disagreement it would only hide the problem, so it is not offered there).
_TURNED_GRID_WAY_BACK = (
    "If you are sure that i1Profiler showed the grid of step 5 while you "
    "measured, and that the page settings were changed only afterwards, you "
    "do not need to measure again: open the saved measurement in i1Profiler "
    "(Load under Page Data on the Measurement page), go back to the Test "
    "Chart page and set Page setup back to the paper size you measured "
    "with, until i1Profiler shows the grid of step 5 again, then save the "
    "measurement as an .mxf file once more (Save under Page Data on the "
    "Measurement page) and import that file. Your measurements stay exactly "
    "as they were; i1Profiler only arranges them on its pages again. When "
    "ChromIQ then asks which measurement condition to import, check that "
    "the one you want is selected, because i1Profiler may have changed the "
    "one it marks as chosen.")


M_IMPORT_TURNED_GRID = _m(
    "M-IMPORT-TURNED-GRID",
    "A measurement of the turned i1Profiler chart on another grid: the reasons",
    "\n".join((_TURNED_GRID_DIFFERS, _TURNED_GRID_DIFFERS_PAGED,
               _TURNED_GRID_TWO_WAYS, _TURNED_GRID_TWO_WAYS_CHECKED,
               _TURNED_GRID_COLOURS_DISAGREE,
               _TURNED_GRID_COLOURS_OTHER_ARRANGEMENT,
               _TURNED_GRID_COLOURS_STRIP_WRONG,
               *(_TURNED_GRID_COLOURS_UNSURE[k] for k in (
                   "no-colours", "few-patches", "similar", "neighbours",
                   "short-strips", "between", "other-arrangement",
                   "strip-unclear")),
               _TURNED_GRID_COLOURS_UNSURE_TAIL, _TURNED_GRID_WAY_BACK,
               _TURNED_GRID_CELLS_DIFFER,
               _TURNED_GRID_PAGED_CELLS,
               _TURNED_GRID_PAGED_NO_PLACE, _TURNED_GRID_WHAT_TO_DO)),
    approved=False)


def turned_grid_differs_reason(cols: int, rows: int, got_cols: int,
                               got_rows: int, got_pages: int,
                               colour=None) -> str:
    """{reason}: i1Profiler made another grid than the order names.

    On one page {got_rows} is all of i1Profiler's rows; on more than one it is
    the rows of the first page. A file with the note's columns on more than
    one page is not another grid (4.3.21): `grid_mismatch` judges it by its
    Locations and gives `turned_grid_paged_cells_reason` when it refuses it.

    *colour* (a `turned_colour_check.ColourJudgement`, 4.3.32) is what the
    colours said when they did not clear the file: the reason then says that
    they were checked and which way it went. Without it the reason is the
    4.3.29 one."""
    if got_pages > 1:
        text = tr(_TURNED_GRID_DIFFERS_PAGED)
    else:
        text = tr(_TURNED_GRID_DIFFERS)
    head = text.format(cols=cols, rows=rows, got_cols=got_cols,
                       got_rows=got_rows, got_pages=got_pages)
    if colour is None:
        return (head + " " + tr(_TURNED_GRID_TWO_WAYS) + " "
                + tr(_TURNED_GRID_WHAT_TO_DO))
    return (head + " " + tr(_TURNED_GRID_TWO_WAYS_CHECKED) + " "
            + turned_grid_colour_verdict(colour) + " "
            + tr(_TURNED_GRID_WHAT_TO_DO))


def turned_grid_colour_verdict(colour) -> str:
    """The sentences that say what the colours said, for a refusal: the
    clear disagreement, or the "cannot tell" with its tail and the way back
    of the first cause."""
    from core.i18n import decimal_text
    from workflow.turned_colour_check import ACCEPT_FROM, DISAGREE
    score = (decimal_text(colour.score, 2)
             if colour.score == colour.score else "")
    kw = dict(score=score, need=decimal_text(ACCEPT_FROM, 2),
              row=(colour.strip or 0) + 1, n=colour.patches)
    if colour.verdict == DISAGREE:
        text = {"other-arrangement": _TURNED_GRID_COLOURS_OTHER_ARRANGEMENT,
                "strip-wrong": _TURNED_GRID_COLOURS_STRIP_WRONG
                }.get(colour.why, _TURNED_GRID_COLOURS_DISAGREE)
        return tr(text).format(**kw)
    text = _TURNED_GRID_COLOURS_UNSURE.get(
        colour.why, _TURNED_GRID_COLOURS_UNSURE["between"])
    return (tr(text).format(**kw) + " " + tr(_TURNED_GRID_COLOURS_UNSURE_TAIL)
            + " " + tr(_TURNED_GRID_WAY_BACK))


#: 4.3.32: the window after a turned measurement on another grid was FILED
#: because its colours agree with the chart (`turned_colour_check`). Shown
#: once, by `ui.measurement_filing.say_what_was_filed`, from the keyword the
#: pairing step writes into the filed copy. {cols}/{rows}: the note's grid;
#: {got_cols}/{got_rows}/{got_pages}: the file's ({got_rows} the rows of the
#: first page when there is more than one); {score}/{need} as above.
M_IMPORT_TURNED_GRID_COLOURS = _m(
    "M-IMPORT-TURNED-GRID-COLOURS",
    "Filed: the grid in i1Profiler had changed, and the colours were checked",
    "This measurement of the turned i1Profiler chart was saved on a "
    "different grid from the one the how-to note for this chart asks for "
    "(the note asks for columns: {cols}, rows: {rows}, pages: 1; the file "
    "names columns: {got_cols}, rows on its first page: {got_rows}, pages: "
    "{got_pages}). That "
    "usually means the page settings in i1Profiler were changed after "
    "measuring, which rearranges the finished measurements but keeps each "
    "of them on its own patch. It could also mean that the chart was "
    "measured on the other grid, with the measurements taken on the wrong "
    "patches.\n\n"
    "To tell the two apart, ChromIQ compared the colour the instrument "
    "measured on every patch with the colour your chart should have there. "
    "They agree clearly (agreement {score} on a scale where 1 is a perfect "
    "match, and ChromIQ needs at least {need}), none of the other "
    "arrangements ChromIQ tried (the measurements shifted, mirrored or "
    "turned round, or laid out on the grid in the file) fits nearly as "
    "well, and every strip fits its own patches clearly better than the "
    "patches one place along it. So ChromIQ has filed the measurements on "
    "the patches the file records them for, exactly as if the file had "
    "kept the grid you measured on.\n\n"
    "Nothing else is needed. Next time, it helps to leave the page settings "
    "in i1Profiler as they were while measuring until the measurement is "
    "saved, so that the file shows the grid you measured on.",
    approved=False)


def turned_grid_colours_filed(fields: "dict[str, str]") -> "tuple[str, str]":
    """(title, body) of M-IMPORT-TURNED-GRID-COLOURS from the keyword the
    pairing step wrote (`i1profiler_turned.COLOUR_CHECK_KEYWORD`)."""
    from core.i18n import decimal_text
    from workflow.turned_colour_check import ACCEPT_FROM

    def _f(k: str, d: float = 0.0) -> float:
        try:
            return float(fields.get(k, d))
        except ValueError:
            return d
    return M_IMPORT_TURNED_GRID_COLOURS.render(
        cols=int(_f("asked_columns")), rows=int(_f("asked_rows")),
        got_cols=int(_f("columns")), got_rows=int(_f("rows")),
        got_pages=int(_f("pages", 1)),
        score=decimal_text(_f("score"), 2), need=decimal_text(ACCEPT_FROM, 2))


def turned_grid_cells_differ_reason(cols: int, rows: int, count: int,
                                    total: int) -> str:
    """{reason}: the grid is the order's, but patches sit in other cells."""
    return (tr(_TURNED_GRID_CELLS_DIFFER).format(
        cols=cols, rows=rows, count=count, total=total)
        + " " + tr(_TURNED_GRID_WHAT_TO_DO))


def turned_grid_paged_cells_reason(cols: int, rows: int, got_rows: int,
                                   got_pages: int, count: int,
                                   total: int) -> str:
    """{reason}: the note's columns cut over several pages (which is fine on
    its own, 4.3.21), but patches sit outside the turned chart's cell when
    the rows are counted on over the pages, or carry no Location."""
    return (tr(_TURNED_GRID_PAGED_CELLS).format(
        cols=cols, rows=rows, got_rows=got_rows, got_pages=got_pages,
        count=count, total=total)
        + " " + tr(_TURNED_GRID_WHAT_TO_DO))


def turned_grid_paged_no_place_reason(cols: int, rows: int, got_rows: int,
                                      got_pages: int) -> str:
    """{reason}: the note's columns cut over several pages, and no patch
    carries a Location, so nothing shows where each one was (4.3.21 r1)."""
    return (tr(_TURNED_GRID_PAGED_NO_PLACE).format(
        cols=cols, rows=rows, got_rows=got_rows, got_pages=got_pages)
        + " " + tr(_TURNED_GRID_WHAT_TO_DO))


# --- PROPOSED: values outside 0..100 in a loaded patch set ------------------
#: 4.3.26 (jctay, printerknowledge forum, 2026-11-07). A patch set made by
#: another program carried a red of -23.1373 and a value of 104. printtarg
#: printed -23.14 % as 196 of 255 and 104 % as 10 (measured, Argyll 3.5), colprof took it as it was, and the layout
#: engine and the exports clamped it to 0, so they disagreed about the very
#: patch on the sheet. The run's copy is now held inside 0..100
#: (`workflow/device_range.py`) and the person is told which values changed.
#: {file}: the name of the loaded file; {changes}: one line per value, "Patch
#: 13 (C1): red −23.1373 → 0", at most 40 lines and then "and N more values".
M_CHART_DEVICE_VALUES_CLAMPED = _m(
    "M-CHART-DEVICE-VALUES-CLAMPED",
    "Some values in this patch set were outside 0 to 100",
    "A printer prints every colour from 0 % to 100 %, but {count} values in "
    "{file} lie outside that range. ChromIQ has set each of them to the "
    "nearest value that can be printed, 0 or 100, in this run's copy of the "
    "patch set. Your own file has not been changed.\n\n"
    "{changes}\n\n"
    "Why this matters: ArgyllCMS would have printed such values as quite "
    "different colours (−23 % comes out as 196 of 255, a light shade instead "
    "of none at all, and 104 % as 10 of 255, almost none instead of all), "
    "while the profile would have been built as if each patch held the value "
    "in the file. With the values set to 0 and "
    "100, the printed chart, the chart files, the exports for other programs "
    "and the profile all agree on what each patch is.\n\n"
    "If you did not expect values outside 0 to 100, it is worth checking the "
    "program that made the patch set.",
    approved=False, count_key="count",
    body_one=(
        "A printer prints every colour from 0 % to 100 %, but one value in "
        "{file} lies outside that range. ChromIQ has set it to the nearest "
        "value that can be printed, 0 or 100, in this run's copy of the patch "
        "set. Your own file has not been changed.\n\n"
        "{changes}\n\n"
        "Why this matters: ArgyllCMS would have printed such a value as a "
        "quite different colour (−23 % comes out as 196 of 255, a light shade "
        "instead of none at all, and 104 % as 10 of 255, almost none instead "
        "of all), while the profile would have been built as if the patch "
        "held the value in the file. With the value set to 0 or "
        "100, the printed chart, the chart files, the exports for other "
        "programs and the profile all agree on what the patch is.\n\n"
        "If you did not expect a value outside 0 to 100, it is worth checking "
        "the program that made the patch set."),
    title_one="A value in this patch set was outside 0 to 100")


# --- PROPOSED: a patch-set line that does not match its format -------------
#: 4.3.26 (review r1 L6). Load patch set reads every data line value by value
#: to hold device values inside 0..100; a line with more or fewer values than
#: the format names cannot be read that way, and was passed on unclamped. It
#: is refused before anything is bound or asked. {file}: the loaded file's
#: name; {reason}: `device_range.UnreadablePatchLine`'s sentence, which opens
#: in lower case and has no closing full stop.
M_CHART_PATCH_LINE_UNREADABLE = _m(
    "M-CHART-PATCH-LINE-UNREADABLE",
    "Couldn't read that patch set",
    "ChromIQ could not read {file}: {reason}.\n\nNothing has been laid out "
    "and your file has not been changed. Open it in a text editor and check "
    "that line: each line between BEGIN_DATA and END_DATA needs exactly one "
    "value for every name between BEGIN_DATA_FORMAT and END_DATA_FORMAT, in "
    "the same order.",
    approved=False)


# --- PROPOSED: the measured colours do not follow the chart: the reason ----
#: 4.3.26. The ``{reason}`` of every import door's refusal window ("The
#: reason: {reason}.") when the device values in a measurement do not agree
#: with the chart's patches (`measurement_report.verify_patch_identity`), so
#: each fragment opens in lower case and the last carries no closing full
#: stop. Until 4.3.26 it was the first sentence alone, in English in every
#: language.
#:
#: THE WAY OUT (jctay, printerknowledge forum, 2026-11-07): he put a chart's
#: patches in another order with another program before measuring them in
#: i1Profiler. The refusal is right, because ChromIQ never pairs readings
#: with patches by their colours (§I.9), but it did not say what to do
#: instead.
_IDENTITY_ALL = (
    "{bad} of {total} patches do not hold the colour the chart asked for, so "
    "the readings may not line up with the chart")
_IDENTITY_ONE = (
    "1 of {total} patches does not hold the colour the chart asked for, so "
    "the readings may not line up with the chart")
_IDENTITY_ONLY = (
    "the one patch in this file does not hold the colour the chart asked "
    "for, so the reading may not belong to the chart")
_IDENTITY_REORDERED = (
    "If the patches were put in another order for i1Profiler by another "
    "program, ChromIQ cannot bring the readings back to the chart, because "
    "it never guesses which reading belongs to which patch from their "
    "colours. Measure with ChromIQ's own i1Profiler export instead: the "
    "normal export keeps the chart's order, and the turned export, which "
    "ChromIQ writes for a chart created while “Also write an i1Profiler "
    "chart that matches the printed ChromIQ sheet” is on (Preferences, "
    "Beta), uses an order of its own that ChromIQ knows and maps back to the "
    "chart by itself")
M_IMPORT_IDENTITY_REASON = _m(
    "M-IMPORT-IDENTITY-REASON",
    "The measured colours do not follow the chart: the reason",
    "\n".join((_IDENTITY_ALL, _IDENTITY_ONE, _IDENTITY_ONLY,
               _IDENTITY_REORDERED)),
    approved=False)


def identity_mismatch_reason(bad: int, total: int) -> str:
    """{reason}: *bad* of the *total* compared patches hold another colour
    than the chart asked for. A real singular, never "patch(es)"."""
    if total == 1:
        first = tr(_IDENTITY_ONLY)
    elif bad == 1:
        first = tr(_IDENTITY_ONE).format(total=total)
    else:
        first = tr(_IDENTITY_ALL).format(bad=bad, total=total)
    return first + ". " + tr(_IDENTITY_REORDERED)


# --- PROPOSED: Tools > Verify against reference, a reference FILE (4.3.30) --
#: Until 4.3.30 "Load from file…" put the chosen file into the paste box,
#: whose parser reads number triples only, so a measurement (.ti3) chosen as
#: the reference ended in "Line 1 doesn't have three numbers: 'CTI3'"
#: although the help promised "a reference measurement file". A CGATS file
#: (.ti3 or any table with L*a*b*, XYZ or spectral columns) is now handed to
#: colverify as it is. colverify pairs the two files by SAMPLE_ID and
#: compares whatever it is given, so a reference of ANOTHER chart produced
#: numbers for pairs of different colours (measured 2026-11-11: the same
#: readings with their patch numbers moved on by six gave average ΔE00 18.0
#: instead of 0.2). These are checked first; {reason} is one of the
#: fragments below, lower case and without a closing full stop.
_REF_COUNT = (
    "the reference file and your measurement do not hold the same number of "
    "patches (reference file: {ref_n}, measurement: {meas_n})")
_REF_IDS = (
    "some patch numbers of your measurement do not appear in the reference "
    "file at all (for example {ids})")
_REF_DEVICE = (
    "the device values of paired patches disagree, so the same patch number "
    "stands for a different colour in each file ({bad} of {total} pairs; "
    "patch {sid}, for example, is {ref_dev} in the reference file and "
    "{meas_dev} in your measurement)")
M_VERIFY_REFERENCE_MISMATCH = _m(
    "M-VERIFY-REFERENCE-MISMATCH",
    "The reference file holds a different chart",
    "ChromIQ pairs every patch of your measurement with its partner in "
    "{file} and compares the two: the patch with the same patch number, or, "
    "where the reference has no patch numbers, the patch in the same place "
    "in the list. That only gives true results when both hold the same "
    "chart, and these two do not: {reason}.\n\n"
    "Nothing has been compared, because the numbers would describe pairs of "
    "different colours. Your files have not been changed.\n\n"
    "Choose a reference that was measured from the same chart as your "
    "measurement, or paste the expected values instead, one patch per line "
    "in chart order.",
    approved=False)

#: The chosen chart definition (optional, used only to check the patch
#: count) and the reference disagree. Either may be the wrong file, so this
#: is its own message, not a {reason} of the one above, whose advice is to
#: choose another reference (review of 2dd09fc23, 4.3.30). The field has a
#: Clear button since the same review.
M_VERIFY_REFERENCE_CHART = _m(
    "M-VERIFY-REFERENCE-CHART",
    "The reference and the chart definition do not match",
    "The reference ({file}) and the chart definition you chose do not hold "
    "the same number of patches (reference: {ref_n}, chart definition: "
    "{chart_n}). ChromIQ uses the chart definition only to check that "
    "number, so one of the two is probably not the file you meant.\n\n"
    "Nothing has been compared. Your files have not been changed.\n\n"
    "If the chart definition is the wrong one, choose the right one with "
    "Browse… beside it, or press Clear beside it to verify without it. If "
    "the reference is the wrong one, choose the reference that was measured "
    "from the same chart as your measurement.",
    approved=False)

_REF_NO_TABLE = (
    "it looks like a CGATS file, but ChromIQ found no table of patches in it "
    "(the lines between BEGIN_DATA and END_DATA)")
_REF_NO_COLOUR = (
    "it holds no L*a*b*, XYZ or spectral values, so there is nothing to "
    "compare your measurement with")
_REF_UNREADABLE = "the file could not be read ({error})"
M_VERIFY_REFERENCE_UNUSABLE = _m(
    "M-VERIFY-REFERENCE-UNUSABLE",
    "This file cannot be used as the reference",
    "ChromIQ could not use {file} as the reference: {reason}.\n\n"
    "Nothing has been compared and the file has not been changed.\n\n"
    "A reference can be a measurement (.ti3) of the same chart, any CGATS "
    "file that holds L*a*b*, XYZ or spectral values for each patch, or a "
    "plain list of expected values, one patch per line in chart order.",
    approved=False)


def reference_count_reason(ref_n: int, meas_n: int) -> str:
    """{reason} of M-VERIFY-REFERENCE-MISMATCH: the patch counts differ."""
    return tr(_REF_COUNT).format(ref_n=ref_n, meas_n=meas_n)


def reference_ids_reason(ids: "list[str]") -> str:
    """{reason}: measured patch numbers the reference does not have."""
    return tr(_REF_IDS).format(ids=", ".join(ids))


def reference_device_reason(bad: int, total: int, sid: str,
                            ref_dev: str, meas_dev: str) -> str:
    """{reason}: paired patches carry different device values."""
    return tr(_REF_DEVICE).format(bad=bad, total=total, sid=sid,
                                  ref_dev=ref_dev, meas_dev=meas_dev)


def reference_unusable_reason(kind: str, error: str = "") -> str:
    """{reason} of M-VERIFY-REFERENCE-UNUSABLE: ``"no-table"``,
    ``"no-colour"`` or ``"unreadable"`` (with *error*)."""
    if kind == "no-table":
        return tr(_REF_NO_TABLE)
    if kind == "no-colour":
        return tr(_REF_NO_COLOUR)
    return tr(_REF_UNREADABLE).format(error=error)


# --- PROPOSED (4.3.32, jctay; Basti 2026-11-11 "do both"): Tools > Inspect a
#: measurement compares the measurement with ANOTHER READING OF THE SAME
#: CHART (`workflow/reading_compare.py`). Before any number is shown the two
#: are paired and checked by the rule Verify against reference uses (4.3.30):
#: the same number of patches, the patch numbers, and the device values of
#: every pair within PATCH_IDENTITY_TOL; where the patch numbers do not pair,
#: by the device values when each names exactly one patch. A pair of files
#: that fails is refused with this message, in the tool's result area.
#: {file} is the second reading's file name; {reason} one of the fragments
#: below, lower case and without a closing full stop.
_READINGS_COUNT = (
    "the two files do not hold the same number of patches (your "
    "measurement: {a_n}, the second reading: {b_n})")
_READINGS_IDS = (
    "some patch numbers of your measurement do not appear in the second "
    "reading at all (for example {ids}), and the device values (the colour "
    "numbers each patch was printed with) cannot pair the patches either")
_READINGS_DEVICE_DIFFER = (
    "patches with the same patch number hold different device values (the "
    "colour numbers each patch was printed with) in the two files ({bad} of "
    "{total} pairs; patch {sid}, for example, is {a_dev} in your measurement "
    "and {b_dev} in the second reading), and some device values of one file "
    "do not appear in the other at all")
_READINGS_DEVICE_REPEATS = (
    "patches with the same patch number hold different device values (the "
    "colour numbers each patch was printed with) in the two files ({bad} of "
    "{total} pairs; patch {sid}, for example, is {a_dev} in your measurement "
    "and {b_dev} in the second reading). ChromIQ cannot pair the patches by "
    "their device values instead, because some device values belong to more "
    "than one patch of the chart, so it could not tell which of those "
    "patches is which")
#: 4.3.32 review: one file holds no device values, so only the patch
#: numbers could pair them, and the other was paired through the turned
#: i1Profiler chart, whose own files number the patches in another order
#: (an i1Profiler export without RGB values beside the imported measurement
#: compared patch by wrong patch: average dE00 37 instead of 0).
_READINGS_TURNED_NO_DEVICE = (
    "one of the two files holds no device values (the colour numbers each "
    "patch was printed with), so only the patch numbers could pair them, "
    "and the other is a measurement of the turned i1Profiler chart. A file "
    "saved by i1Profiler numbers the patches of that chart in another order "
    "than ChromIQ does, so the same patch number names different patches in "
    "the two files")
M_READINGS_NOT_SAME_CHART = _m(
    "M-READINGS-NOT-SAME-CHART",
    "These two readings cannot be paired patch by patch",
    "To compare two readings, ChromIQ pairs every patch of your measurement "
    "with the same patch in {file}: the patch with the same patch number, "
    "or, when the patch numbers do not line up, the patch with the same "
    "device values (the colour numbers each patch was printed with). That "
    "only gives true results when both files are readings of the same "
    "chart, and ChromIQ cannot pair these two: {reason}.\n\n"
    "Nothing has been compared, because the numbers would describe pairs of "
    "different patches. Your files have not been changed.\n\n"
    "Choose a second reading that was measured from a print of the same "
    "chart. If both really are readings of the same chart, import both into "
    "the same ChromIQ project first (on the Measure tab: IMPORT, then Import "
    "Measurement), so "
    "that both carry the chart's own patch numbers, and compare the "
    "imported files.",
    approved=False)

_READINGS_NO_COLOUR = (
    "it holds no XYZ or L*a*b* values for its patches, so there is nothing "
    "to compare your measurement with")
_READINGS_UNREADABLE = "the file could not be read ({error})"
#: 4.3.32 review: the same reading counted twice outvotes the others. Three
#: readings of which two are one file (or the measurement itself again) made
#: the GOOD reading "stand apart" and called the bad one "agrees".
_READINGS_DUPLICATE = (
    "it holds exactly the same values on every patch as {other}, so it is "
    "the same reading again. Counted twice, one reading would outvote the "
    "others and make a different reading look like the one that is off")
M_READINGS_UNUSABLE = _m(
    "M-READINGS-UNUSABLE",
    "This file cannot be used as a second reading",
    "ChromIQ could not use {file} as a second reading of your chart: "
    "{reason}.\n\n"
    "Nothing has been compared and the file has not been changed.\n\n"
    "A second reading can be a measurement file (.ti3), a CGATS text file "
    "with XYZ or L*a*b* values for every patch, or an i1Profiler "
    "measurement (.mxf or .cxf).",
    approved=False)


def readings_count_reason(a_n: int, b_n: int) -> str:
    """{reason} of M-READINGS-NOT-SAME-CHART: the patch counts differ."""
    return tr(_READINGS_COUNT).format(a_n=a_n, b_n=b_n)


def readings_ids_reason(ids: "list[str]") -> str:
    """{reason}: patch numbers the second reading does not have, and no
    pairing by device values either."""
    return tr(_READINGS_IDS).format(ids=", ".join(ids))


def readings_device_reason(bad: int, total: int, sid: str, a_dev: str,
                           b_dev: str, why: str) -> str:
    """{reason}: same-numbered patches carry different device values, and
    *why* (``"repeats"`` or ``"differ"``) the device values cannot pair
    them instead."""
    text = (_READINGS_DEVICE_REPEATS if why == "repeats"
            else _READINGS_DEVICE_DIFFER)
    return tr(text).format(bad=bad, total=total, sid=sid, a_dev=a_dev,
                           b_dev=b_dev)


def readings_turned_no_device_reason() -> str:
    """{reason}: one file has no device values and the other was paired
    through the turned order, so the patch numbers cannot pair them."""
    return tr(_READINGS_TURNED_NO_DEVICE)


def readings_duplicate_reason(other: str) -> str:
    """{reason} of M-READINGS-UNUSABLE: the reading is one already compared
    (*other*: its file name)."""
    return tr(_READINGS_DUPLICATE).format(other=other)


def readings_unusable_reason(kind: str, error: str = "") -> str:
    """{reason} of M-READINGS-UNUSABLE: ``"no-colour"`` or
    ``"unreadable"`` (with *error*)."""
    if kind == "no-colour":
        return tr(_READINGS_NO_COLOUR)
    return tr(_READINGS_UNREADABLE).format(error=error)


M_IMPORT_DATE_TAKEN = _m(
    "M-IMPORT-DATE-TAKEN",
    "This verification already holds a measurement",
    "The verification from {when} already has its measurement, and importing "
    "over it would replace a result you may still need.\n\n"
    "Nothing has been imported and nothing has been changed.\n\n"
    "To file this measurement as a new check, set the “Verification” field "
    "in the bar above to “New verification” and press Import Measurement "
    "again — it gets its own dated folder, and the earlier result stays "
    "exactly as it is.",
    approved=False)

M_IMPORT_DONE = _m(
    "M-IMPORT-DONE",
    "The measurement was imported",
    "It is filed as this run's verification from {when}, in its own dated "
    "folder:\n{folder}\n\n"
    "A copy of the chart it was measured against is stored with it, so the "
    "result stays interpretable even if the chart is replaced later.\n\n"
    "To see the colour-accuracy figures, open Tools ▸ “Measurement report” — "
    "the imported measurement is already in place there.",
    approved=True)   # Sebastian, 2026-08-10: seen live, "messages were good"

# --- PROPOSED: the import has to take the device values from the chart -----
# A measurement made in i1Profiler's measure tool, on a chart i1Profiler did
# not generate, carries the colour of every patch and no device values at all:
# the tool has no colour space to express them in and will not let you ask for
# them. ChromIQ pairs such a file with the chart by the patch NAME each reading
# carries and takes the device values from the chart, which is what chartread
# does. What it cannot then do is check that this is a measurement of THIS
# chart, because that check compares device values, and the file has none. So
# the person is told exactly that, and decides.
M_IMPORT_DEVICE_FROM_CHART = _m(
    "M-IMPORT-DEVICE-FROM-CHART",
    "Only you can confirm this is a measurement of this chart",
    "This file holds the colour of every patch and no record of the ink that "
    "made it. i1Profiler writes it that way when it measures a chart it did "
    "not generate itself: there is no colour space for it to put device "
    "values in, so it puts none.\n\n"
    "ChromIQ can still file it. All {count} readings name a patch of "
    "{chart}, and the chart knows what was printed at each of those names, so "
    "the chart supplies the device values, exactly as it does for a "
    "measurement made here.\n\n"
    "What ChromIQ cannot do is check the file against the chart. That check "
    "compares the device values in the measurement with the chart's, and this "
    "file has none. The names all belong to this chart, which is as far as "
    "names can go: another chart laid out the same way carries the same "
    "names.\n\n"
    "Import it only if this is the measurement of the sheet printed from "
    "{chart}. Cancel changes nothing.",
    body_one=(
        "This file holds the colour of its patch and no record of the ink "
        "that made it. i1Profiler writes it that way when it measures a chart "
        "it did not generate itself: there is no colour space for it to put "
        "device values in, so it puts none.\n\n"
        "ChromIQ can still file it. Its one reading names a patch of "
        "{chart}, and the chart knows what was printed at that name, so the "
        "chart supplies the device values, exactly as it does for a "
        "measurement made here.\n\n"
        "What ChromIQ cannot do is check the file against the chart. That "
        "check compares the device values in the measurement with the "
        "chart's, and this file has none. The name belongs to this chart, "
        "which is as far as a name can go: another chart laid out the same "
        "way carries the same names.\n\n"
        "Import it only if this is the measurement of the sheet "
        "printed from {chart}. Cancel changes nothing."),
    body_two=(
        "This file holds the colour of both its patches and no record of the "
        "ink that made them. i1Profiler writes it that way when it measures a "
        "chart it did not generate itself: there is no colour space for it to "
        "put device values in, so it puts none.\n\n"
        "ChromIQ can still file it. Both readings name a patch of {chart}, and "
        "the chart knows what was printed at each of those names, so the chart "
        "supplies the device values, exactly as it does for a measurement made "
        "here.\n\n"
        "What ChromIQ cannot do is check the file against the chart. That check "
        "compares the device values in the measurement with the chart's, and "
        "this file has none. Both names belong to this chart, which is as far "
        "as names can go: another chart laid out the same way carries the same "
        "names.\n\n"
        "Import it only if this is the measurement of the sheet printed from "
        "{chart}. Cancel changes nothing."),
    count_key="count",
    approved=False)

M_IMPORT_DONE_PROFILING = _m(
    "M-IMPORT-DONE-PROFILING",
    "The measurement was imported",
    "It is filed as the measurement of {run}, in:\n{folder}\n\n"
    "A copy of the chart it was measured against is stored with the run, so "
    "the result stays interpretable even if the chart is replaced later.\n\n"
    "You can build a profile from it now on the Build Profile tab, or "
    "open Tools \u25b8 \u201cMeasurement report (accuracy & trends)\u201d "
    "first to see the "
    "colour-accuracy figures.",
    approved=False)

# --- PROPOSED: feature A, printing a verification chart through its profile -
# The two failure windows of the print-time conversion (#130,
# verification_printing_and_target.md §3.2 rows A10/A11 and §6 S9/S10). Both
# await review in §M-PROPOSED. They exist for the same reason
# M_REPLACE_UNCOUNTABLE did: the alternative is a window that prints a raw
# tool error, which for a beginner is indistinguishable from a broken app.
M_CM_NO_CCTIFF = _m(
    "M-CM-NO-CCTIFF",
    "ChromIQ cannot find the tool that applies your profile",
    "To print this chart through your profile, ChromIQ uses a program called "
    "cctiff, which comes with ArgyllCMS. It is not in the ArgyllCMS folder "
    "ChromIQ is set to use.\n\n"
    "You can still print this sheet raw — choose “Raw — no profile” above "
    "— but measuring it will tell you about your printer rather than "
    "about your profile.\n\n"
    "To fix it: open Preferences and check that the ArgyllCMS folder is the "
    "one you installed, then come back to this tab.",
    approved=False)

M_CM_PROFCHECK_CONVERTED = _m(
    "M-CM-PROFCHECK-CONVERTED",
    "This measurement came from a sheet printed through the profile",
    "This check pushes the chart's own numbers through the profile and "
    "compares the answer with what you measured. That only means something "
    "when the chart's numbers are what was actually sent to the printer.\n\n"
    "This sheet was printed with “Colour” = “Through the profile”, so "
    "ChromIQ converted the numbers before printing — the chart file still "
    "holds the unconverted ones. The check would run without complaint and "
    "produce confident figures, but they would not describe your profile or "
    "your printer.\n\n"
    "To judge this measurement, use the Measurement Report instead — it "
    "compares against the right reference. To use this check, print the "
    "verification chart raw and measure that sheet.\n\n"
    "What each button does:\n\n"
    "•  Run the check anyway — runs the check on these files unchanged.\n\n"
    "•  Cancel — changes nothing.",
    approved=False)

M_CM_CONVERT_FAILED = _m(
    "M-CM-CONVERT-FAILED",
    "This sheet could not be prepared",
    "ChromIQ was working out the ink amounts your profile predicts for page "
    "{n} of {total}, and that did not finish. Nothing has been printed and "
    "nothing has been changed.\n\n"
    "The most common reason is that the profile file is damaged or is not a "
    "printer profile. Rebuilding the profile on the Build Profile tab usually "
    "fixes it.\n\n"
    "Details: {reason}",
    approved=False)

# ---------------------------------------------------------------------------
#: B7 / C1 (#182 5958466861, behaviour approved by Sebastian in 5959070209):
#: the printer calibration a chart was printed with. PROPOSED wording.
M_CM_K_CHART_THROUGH = _m(
    "M-CM-K-CHART-THROUGH",
    "This chart cannot be printed through the profile",
    "This verification chart was made with the printer calibration applied "
    "(-K), so its pages already hold calibrated ink amounts instead of the "
    "colours the chart describes. Printing it through the profile would read "
    "those ink amounts as colours and calibrate them a second time, and the "
    "measurement would not describe your profile. Nothing has been printed."
    "\n\n"
    "To check the profile: make the verification chart again with the "
    "printer calibration set to None or to embed only (-I), and print it "
    "through the profile. When the run's own chart was printed with the "
    "calibration applied, ChromIQ applies that calibration itself as it "
    "prints through the profile.\n\n"
    "To check the printer instead: choose “Raw” in the Colour row above and "
    "print this chart as it is.",
    approved=False)

M_CM_RAW_UNCALIBRATED = _m(
    "M-CM-RAW-UNCALIBRATED",
    "This sheet will print without the printer calibration",
    "This run's chart was printed with the printer calibration applied (-K), "
    "so its profile describes your printer with that calibration in front of "
    "it. Printed raw, this verification chart goes to the printer without the "
    "calibration, and its measurement describes a printer the profile was not "
    "made for.\n\n"
    "To check the profile, choose “Through the profile” in the Colour row "
    "above: ChromIQ then applies the profile and the run's calibration. To "
    "check the printer exactly as the run's chart was printed, make the "
    "verification chart again with the calibration applied (-K) and print "
    "that raw.",
    approved=False)

M_CAL_APPLIED_TWICE = _m(
    "M-CAL-APPLIED-TWICE",
    "The calibration would be applied twice",
    "This profile was built from a chart that an earlier version of "
    "ChromIQ's layout engine made with the printer calibration applied (-K). "
    "That version also wrote the calibrated values into the chart file, so "
    "the profile already describes your printer without the calibration. "
    "Applying the calibration to it now would apply it a second time, and "
    "prints made with the result would be wrong. Nothing has been changed "
    "yet.\n\n"
    "Use this profile as it is, without the calibration. To work with the "
    "calibration, build the chart again with this version of ChromIQ, then "
    "print and measure it again.",
    approved=False)

M_CAL_CALIBRATED_TWICE = _m(
    "M-CAL-CALIBRATED-TWICE",
    "This calibrated profile applies the calibration twice",
    "This calibrated profile was made from a profile whose chart an earlier "
    "version of ChromIQ's layout engine built with the printer calibration "
    "applied (-K). That profile already describes your printer without the "
    "calibration, so this file applies the calibration a second time, and "
    "checking it measures that mistake rather than your profile.\n\n"
    "Check the run's own profile instead, without the calibration. To work "
    "with the calibration, build the chart again with this version of "
    "ChromIQ, then print and measure it again.",
    approved=False)


# --- PROPOSED: the check is set to other colour settings than the profile -
#: Issue 217 (2026-11-21, approved as a behaviour by Basti: "yes build it as
#: you recommend"). Check & Refine, Guided and Manual, before profcheck runs,
#: when the profile records the observer / illuminant / FWA compensation it
#: was built with and the check's own controls say something else, for a
#: measurement with spectral readings. {built} and {check} are one line each
#: (`workflow.check_colorimetry.describe`). Buttons: "Use the profile's
#: settings" (the default), "Check with my settings", Cancel.
M_CR_COLOUR_SETTINGS_DIFFER = _m(
    "M-CR-COLOUR-SETTINGS-DIFFER",
    "The check is set to other colour settings than the profile was built with",
    "This profile was built with:\n{built}\n\n"
    "The check is set to:\n{check}\n\n"
    "To check a profile, the colours of your measurement are worked out "
    "again from its spectral readings with these settings, and compared with "
    "what the profile predicts. With other settings than the profile was "
    "built with, the check compares two different calculations of the same "
    "colours. The numbers then look worse than the profile really is, and "
    "strips that are perfectly fine may be suggested for re-reading.\n\n"
    "\"Use the profile's settings\" checks the profile the way it was built "
    "and sets this tab to those settings. \"Check with my settings\" runs "
    "the check as it is set now, and the result then says that the settings "
    "differ.",
    approved=False)

#: Issue 217: the line the result window and the saved Quality_Check report
#: carry after "Check with my settings" (M-CR-COLOUR-SETTINGS-DIFFER), above
#: the strips to re-read, so a refine plan from such a check never passes for
#: an ordinary one.
M_CR_COLOUR_SETTINGS_INSISTED = _m(
    "M-CR-COLOUR-SETTINGS-INSISTED",
    "Checked with other colour settings than the profile was built with",
    "This check used {check}. The profile was built with {built}. The numbers "
    "include the difference between the two calculations, so the profile "
    "looks worse than it really is, and the strips listed may not need "
    "re-reading. To see how well the profile really fits, check it again "
    "with the profile's settings.",
    approved=False)


# --- PROPOSED: a measurement's damaged calibration table, put back ---------
#: Beta 7, the CMYK/CR30 forum report (2026-10-03). ChromIQ's measuring engine
#: wrote the printer calibration into every -K/-I measurement as nan, so
#: colprof refused the file. Basti ruled that existing measurements are
#: repaired in place from their chart, the original kept in old/ and the
#: yellow confirmed marks kept (workflow/cal_repair.py). Shown once per
#: action, however many files it repaired. {folder} is the old/<date-time>
#: folder, {files} one CAL_REPAIRED_LINE per file.
M_CAL_TABLE_REPAIRED = _m(
    "M-CAL-TABLE-REPAIRED",
    "ChromIQ repaired these measurement files",
    "These measurements carry a copy of the printer calibration their chart "
    "was made with. An earlier version of ChromIQ wrote that copy damaged, so "
    "ArgyllCMS could not read them:\n\n{files}\n\n"
    "ChromIQ has put the calibration back from the chart, which holds it "
    "intact. The readings themselves were not changed, and patches you "
    "confirmed stay confirmed. You do not need to measure again.",
    body_one=(
        "The measurement {file} carries a copy of the printer calibration its "
        "chart was made with. An earlier version of ChromIQ wrote that copy "
        "damaged, so ArgyllCMS could not read the file.\n\n"
        "ChromIQ has put the calibration back from the chart, which holds it "
        "intact. The readings themselves were not changed, and patches you "
        "confirmed stay confirmed. You do not need to measure again.\n\n"
        "The file as it was is kept in:\n{folder}"),
    count_key="count",
    title_one="ChromIQ repaired a measurement file",
    approved=False)

#: One line of M-CAL-TABLE-REPAIRED's {files}.
CAL_REPAIRED_LINE = "•  {file}  (as it was: {folder})"


def cal_table_repaired_texts(repairs) -> "tuple[str, str]":
    """(title, body) of M-CAL-TABLE-REPAIRED for one or more
    :class:`workflow.cal_repair.CalRepair`. Paths are shown from the project
    folder down when the file is in a project, else in full."""
    def shown(p) -> str:
        from pathlib import Path as _P
        p = _P(p)
        for d in p.parents:
            if (d / "project.json").is_file():
                return str(p.relative_to(d.parent))
        return str(p)

    reps = list(repairs)
    if len(reps) == 1:
        r = reps[0]
        return M_CAL_TABLE_REPAIRED.render(
            count=1, file=shown(r.ti3), folder=shown(r.archive.parent),
            files="")
    files = "\n".join(
        tr(CAL_REPAIRED_LINE).format(file=shown(r.ti3),
                                     folder=shown(r.archive.parent))
        for r in reps)
    return M_CAL_TABLE_REPAIRED.render(count=len(reps), files=files,
                                       file="", folder="")


#: The build-failed window, when what colprof could not read is that table
#: and no chart could be proved to be the one measured, so nothing was
#: repaired. It replaces "Make sure the file isn't open in another app,
#: hasn't been edited by hand" for this one cause: ChromIQ wrote the file.
M_CAL_TABLE_DAMAGED = _m(
    "M-CAL-TABLE-DAMAGED",
    "The measurement's copy of the calibration is damaged",
    "ArgyllCMS could not read {file}: the copy of the printer calibration "
    "inside it is damaged. An earlier version of ChromIQ's measuring engine "
    "wrote it that way. Nothing you did caused it, and the readings in the "
    "file are fine.\n\n"
    "ChromIQ puts that copy back from the chart before it builds, but it could "
    "not find the chart this measurement was made with: a .ti2 with the same "
    "patches and the same device values, and a calibration table of the same "
    "size, in the run folder. Put that chart back "
    "into the run folder and build again, or print and measure the chart "
    "again with this version of ChromIQ.",
    approved=False)


# --- PROPOSED: a bound patch set the printer calibration does not fit ------
#: Beta 7, the CMYK/CR30 forum report (2026-10-03). A preset or loaded patch
#: set carries its own inks (every built-in is RGB), and a calibration for
#: other inks cannot be applied to or embedded in it. The older refusal told
#: the person to "set Device Type", which the preset's locked targen panel
#: does not allow; the way there is the override box. Asked before anything
#: is built, so nothing has moved. {source} is the preset's name or the
#: patch-set file's, {chart_space} and {cal_space} colour_space_name()s.
M_PATCHSET_CAL_INKS = _m(
    "M-PATCHSET-CAL-INKS",
    "This patch set does not fit the printer calibration",
    "The patch set of “{source}” is {chart_space}, but the printer "
    "calibration was made for a {cal_space} chart. A calibration can only be "
    "applied to (-K) or embedded in (-I) a chart with the same inks, so the "
    "chart was not built.\n\n"
    "To build a {cal_space} chart with this layout, tick “Edit patch recipe "
    "(override preset)”, set “Device Type” to {cal_space} and press Generate "
    "Chart. ChromIQ then makes a new {cal_space} patch set with targen.\n\n"
    "To use the {chart_space} patch set of “{source}” as it is, set the "
    "printer calibration to “None”.",
    approved=False)


# --- PROPOSED: a view that reads RGB measurements only -------------------------
#: Beta 7, the CMYK/CR30 forum report (2026-10-03). CMYK and multi-ink charts
#: are measured, imported and profiled, but the Measurement Report, its
#: patch-identity check and the measurement details read RGB device values
#: only. They said "No device RGB columns", "carries no device values" or
#: nothing at all; this is the one line every such view shows instead.
#: {space} is colour_space_name() of the measurement's COLOR_REP.
M_VIEW_RGB_ONLY = _m(
    "M-VIEW-RGB-ONLY",
    "This view supports RGB charts only for now",
    "This is a {space} measurement. ChromIQ measures, imports and builds "
    "profiles from {space} and other multi-ink charts, but this view supports "
    "RGB charts only for now. Nothing is wrong with the measurement.",
    approved=False)


# --- PROPOSED: the colour range on a flagged patch's card (#182 k10) --------
#: The rule was approved (Knut 5961180259, Sebastian, on 5961078418): a red
#: patch may only turn yellow from confirmed patches of its own colour range,
#: once that range has three of them. Beta 9 (Knut 5979886227, awaiting
#: confirmation): similar patches read in other strips confirm each other too,
#: and the ΔE 6 spacing between the three is gone. The post
#: gave one line of card text ("Blue: 2 of 3 spaced confirmations so far");
#: the lines below are that line split so the range name stands on its own
#: (a nominative line, which every language can say), plus the sentences the
#: yellow and red cards need. No sentence counts anything but the fixed 3, so
#: no language needs plural forms. The card (ui/tiff_preview.py) breaks its
#: lines by hand, which is why each is a line of its own.
_CARD_RANGE = "Colour range: {range}"
_CARD_RANGE_SO_FAR = "{k} of 3 confirmations so far"
#: 4.3.5 beta 8 (Knut, #182 6191537939: "Card text: change "Confirmed: A1,
#: A22" to "Patches of this range confirmed so far: A1, A22."?" "Answer:
#: approved"). He had read "Confirmed: A1, A22" on C27's RED card as C27
#: being confirmed by A1 and A22; the line is the range's count.
_CARD_RANGE_SAME = "Patches of this range confirmed so far: {locs}."
_CARD_RANGE_LEARNED_1 = "Its range has learned: three patches"
_CARD_RANGE_LEARNED_2 = "of it were confirmed."
_CARD_RANGE_LEARNED_3 = "This one is off in the same way,"
_CARD_RANGE_LEARNED_4 = "so patch {loc} is taken as real too."
_CARD_RANGE_RED_LEARNED_1 = "This range has learned, but this"
_CARD_RANGE_RED_LEARNED_2 = "one is off in a different way."
_CARD_RANGE_CONFIRMED_LEARNED = "This range has learned."
#: Beta 10 (Knut, #182 5982206917, answer 1 of 5982058944): a red patch of a
#: LEARNED range says WHICH test ruled it out against the confirmed patches of
#: its range, with the numbers, instead of "one is off in a different way"
#: (kept only for a card that has no numbers to show). The first reason
#: finishes _CARD_RANGE_RED_LEARNED_1's sentence ("...but this one's error is
#: smaller:"); a further reason, when one test does not rule out every
#: confirmed patch, starts a sentence of its own. {own} and {ref} are ΔE
#: values or _CARD_DE_SPAN; "some of" is said when that test ruled out only
#: some of the confirmed patches (another reason on the card rules out the
#: rest). Knut kept the size test, waived when the reading lands within
#: ΔE 15 of a confirmed patch's reading (5982600086, approving 5982339631),
#: so the "smaller" reason goes on to say that it did not land there: {own}
#: in _CARD_MISFIT_LANDED_DE is how far its reading is from theirs, {tol}
#: workflow.patch_flags.LANDING_DE.
_CARD_MISFIT_SMALLER = "one's error is smaller: ΔE {own} here,"
_CARD_MISFIT_SMALLER_NEXT = "Its error is also smaller: ΔE {own} here,"
_CARD_MISFIT_SMALLER_LIMIT = "(at most ΔE {tol} smaller allowed),"
_CARD_MISFIT_LANDED = "and its reading did not land near theirs"
_CARD_MISFIT_LANDED_DE = "(ΔE {own} away, at most ΔE {tol})."
_CARD_MISFIT_SIDEWAYS = "one's error points another way:"
_CARD_MISFIT_SIDEWAYS_NEXT = "Its error also points another way:"
_CARD_MISFIT_SIDEWAYS_DE = "ΔE {own} sideways"
_CARD_MISFIT_SIDEWAYS_LIMIT = "(at most ΔE {tol} allowed)."
_CARD_MISFIT_STANDOUT = "one stands out from its strip more:"
_CARD_MISFIT_STANDOUT_NEXT = "Patch {loc} also stands out more:"
_CARD_MISFIT_STANDOUT_DE = "ΔE {own} above its strip,"
_CARD_MISFIT_STANDOUT_LIMIT = "(at most ΔE {tol} more allowed)."
_CARD_MISFIT_REFS = "ΔE {ref} on its confirmed patches"
_CARD_MISFIT_REFS_SOME = "ΔE {ref} on some of its confirmed patches"
_CARD_DE_SPAN = "{lo} to {hi}"
#: The same ruling, on a yellow card: a patch judged like a confirmed patch
#: only because the size test was waived says why (between the range's
#: "...of it were confirmed." and "This one is off in the same way,").
_CARD_RANGE_LANDED_1 = "Its reading landed where its"
_CARD_RANGE_LANDED_2 = "confirmed patches' readings did."
#: A VERIFICATION judged against the run profile's prediction (Knut, #203
#: 5982702169; proposed in 5982715730, these ten lines APPROVED by Knut in
#: 5982788316, the message as a whole stays proposed): a large difference there does not
#: mean a colour the printer cannot reach, it means the profile is inaccurate
#: there (or the printer has changed), and a verification never goes into the
#: profile. These replace the profiling card's "this printer and paper cannot
#: reach" and "keep it for the profile" lines on such a card; the profiling
#: cards are unchanged.
_CARD_VERIFY_RED_1 = "Far from what the profile predicts."
_CARD_VERIFY_RED_2 = "Either a misread, or a place where"
_CARD_VERIFY_RED_3 = "the profile is inaccurate."
_CARD_VERIFY_SAME_1 = "it is real, and counts against"
_CARD_VERIFY_SAME_2 = "the profile's accuracy."
_CARD_VERIFY_YELLOW_1 = "A real difference, not a misread:"
_CARD_VERIFY_YELLOW_2 = "the profile does not predict this"
_CARD_VERIFY_YELLOW_3 = "colour well here (or the printer has"
_CARD_VERIFY_YELLOW_4 = "changed since the profile was made)."
_CARD_VERIFY_LEARNED = "The profile is off in the same way here,"
#: A VERIFICATION whose profile was made after the sheet was printed, so the
#: card compares with the chart's own estimate instead of the profile's
#: prediction (workflow/verify_expected.py, ``profile_newer``). The first six
#: lines are Knut's sentence, APPROVED in #182 5983480953, broken for the
#: card; they replace "Either a misread, or a colour / this printer and paper
#: cannot reach." and "Read it again to find out." on a red card. The last
#: four are ours and wait: two after "Same value after a re-read:" instead of
#: "it is real, keep it for the profile.", two on a yellow card instead of
#: "A real difference this printer and / paper cannot reach, not a
#: misread." and "Keep it for the profile.".
_CARD_LATER_PROFILE_1 = "Far from the chart's estimate."
_CARD_LATER_PROFILE_2 = "The profile was made after this"
_CARD_LATER_PROFILE_3 = "sheet was printed, so its"
_CARD_LATER_PROFILE_4 = "prediction is not used."
_CARD_LATER_PROFILE_5 = "Either a misread, or a real difference:"
_CARD_LATER_PROFILE_6 = "read patch {loc} again to find out."
_CARD_LATER_PROFILE_SAME_1 = "it is real: the print differs from"
_CARD_LATER_PROFILE_SAME_2 = "the chart's estimate here."
_CARD_LATER_PROFILE_YELLOW_1 = "A real difference from the chart's"
_CARD_LATER_PROFILE_YELLOW_2 = "estimate, not a misread."
#: Beta 9 (Knut, #182 5979886227): a flagged patch confirmed by flagged
#: patches of other strips that were expected nearly the same colour and are
#: off in the same way. The card's counterpart of "Yellow outline: confirmed
#: by a re-read". (Beta 8's three "Patches closer than ΔE 6 ..." lines are
#: gone with the spacing they explained.)
_CARD_PEER_1 = "Yellow outline: confirmed by similar patches"
#: 4.3.5 beta 8 (the approved "two tests, one outline", #182 6196599132,
#: text N7 of 6188067361, its words awaiting confirmation): the rule now
#: compares the errors, so "read alike" became "off in the same way". One
#: patch, or more (Knut 6191537939 asked for no "(s)").
_CARD_PEER_2 = "Off in the same way, read in other strips: {locs}."
_CARD_PEER_2_ONE = "Off in the same way, read in another strip: {locs}."
#: Knut, #182 5980576263: every card says what to do. A red card tells the
#: user to read the patch again; every yellow card (re-read, similar patches,
#: learned) that there is no need to.
_CARD_RED_READ_AGAIN = "Read patch {loc} again to find out."
_CARD_YELLOW_NO_NEED = "No need to read patch {loc} again."
#: The twelve ranges' names, as the post named them (purple/violet was
#: merged into blue in beta 11, Knut #182 5983470377; since 4.3.5 the merged
#: range is named for both, "blue/purple", as the other merged ranges are,
#: Knut #182 6103148331).
_RANGE_GREY_DARK = "dark grey"
_RANGE_GREY_MID = "mid grey"
_RANGE_GREY_LIGHT = "light grey"
_RANGE_PINK = "pink/rose"
_RANGE_RED = "red"
_RANGE_ORANGE = "orange/brown"
_RANGE_YELLOW = "yellow"
_RANGE_YELLOW_GREEN = "yellow-green"
_RANGE_GREEN = "green"
_RANGE_CYAN = "cyan/turquoise"
_RANGE_BLUE = "blue/purple"
_RANGE_MAGENTA = "magenta"
#: workflow.patch_flags.RANGES -> the name the card shows (through tr()).
RANGE_NAMES = {
    "grey_dark": _RANGE_GREY_DARK, "grey_mid": _RANGE_GREY_MID,
    "grey_light": _RANGE_GREY_LIGHT, "pink": _RANGE_PINK, "red": _RANGE_RED,
    "orange": _RANGE_ORANGE, "yellow": _RANGE_YELLOW,
    "yellow_green": _RANGE_YELLOW_GREEN, "green": _RANGE_GREEN,
    "cyan": _RANGE_CYAN, "blue": _RANGE_BLUE,
    "magenta": _RANGE_MAGENTA,
}
M_PATCH_COLOUR_RANGE = _m(
    "M-PATCH-COLOUR-RANGE",
    _CARD_RANGE,
    "\n".join((_CARD_RANGE_SO_FAR, _CARD_RANGE_SAME,
               _CARD_RANGE_LEARNED_1, _CARD_RANGE_LEARNED_2,
               _CARD_RANGE_LEARNED_3, _CARD_RANGE_LEARNED_4,
               _CARD_RANGE_RED_LEARNED_1, _CARD_RANGE_RED_LEARNED_2,
               _CARD_RANGE_CONFIRMED_LEARNED, _CARD_PEER_1, _CARD_PEER_2,
               _CARD_PEER_2_ONE,
               _CARD_RED_READ_AGAIN, _CARD_YELLOW_NO_NEED,
               _CARD_MISFIT_SMALLER, _CARD_MISFIT_SMALLER_NEXT,
               _CARD_MISFIT_SMALLER_LIMIT, _CARD_MISFIT_SIDEWAYS,
               _CARD_MISFIT_SIDEWAYS_NEXT, _CARD_MISFIT_SIDEWAYS_DE,
               _CARD_MISFIT_SIDEWAYS_LIMIT,
               _CARD_MISFIT_STANDOUT, _CARD_MISFIT_STANDOUT_NEXT,
               _CARD_MISFIT_STANDOUT_DE, _CARD_MISFIT_STANDOUT_LIMIT,
               _CARD_MISFIT_REFS, _CARD_MISFIT_REFS_SOME, _CARD_DE_SPAN,
               _CARD_MISFIT_LANDED, _CARD_MISFIT_LANDED_DE,
               _CARD_RANGE_LANDED_1, _CARD_RANGE_LANDED_2,
               _CARD_VERIFY_RED_1, _CARD_VERIFY_RED_2, _CARD_VERIFY_RED_3,
               _CARD_VERIFY_SAME_1, _CARD_VERIFY_SAME_2,
               _CARD_VERIFY_YELLOW_1, _CARD_VERIFY_YELLOW_2,
               _CARD_VERIFY_YELLOW_3, _CARD_VERIFY_YELLOW_4,
               _CARD_VERIFY_LEARNED,
               _CARD_LATER_PROFILE_1, _CARD_LATER_PROFILE_2,
               _CARD_LATER_PROFILE_3, _CARD_LATER_PROFILE_4,
               _CARD_LATER_PROFILE_5, _CARD_LATER_PROFILE_6,
               _CARD_LATER_PROFILE_SAME_1, _CARD_LATER_PROFILE_SAME_2,
               _CARD_LATER_PROFILE_YELLOW_1, _CARD_LATER_PROFILE_YELLOW_2)),
    approved=False)

# --- PROPOSED: the expected colour is the profile's prediction --------------
#: #182, 2026-10-03. Knut approved the idea in 5964173774 (answer 4: Show
#: "expected: profile prediction" on the patch hover card for these charts?
#: "Yes."); the exact words wait here. The card's "Expected" label becomes
#: this line on a verification chart judged against the run profile's
#: prediction (workflow/verify_expected.py). One line, so the body is the
#: headline itself.
_CARD_EXPECTED_PREDICTED = "Expected: profile prediction"
M_PATCH_EXPECTED_PREDICTED = _m(
    "M-PATCH-EXPECTED-PREDICTED",
    _CARD_EXPECTED_PREDICTED,
    _CARD_EXPECTED_PREDICTED,
    approved=True)

# --- APPROVED: the neighbour check on a patch's hover card (beta 17) -------
#: Knut's four steps (#182 6071673457, adopted in 6078174421) and his card
#: wording, 6078174421 ("This should be clear enough"), drawn in the k56
#: mock-ups and approved in 6084176226 (Question 5, "Are these the cards you
#: want?" "Yes, good."). Whole sentences: the card wraps them to its width
#: (``ui.tiff_preview.card_wrap``), so a translation is one sentence too.
#: {d}: ΔE*ab, one decimal, never negative (the sign is the word: further /
#: closer; at 0.0 no value is shown); {n}: 2 to 4, never fewer (a patch with
#: fewer neighbours is not judged), so no language needs a singular form;
#: {limit}: the Neighbour limit of the chart type, one decimal.
#:
#: Line 1, 2 or 3 stand on EVERY card of a patch with at least 2 neighbours,
#: under "Measured". The headline is the red card's, under the separator,
#: followed by the two re-read lines and "Same value after a re-read:". Line 4
#: replaces "ΔE*ab ... reached the patch error limit ..." on the yellow card
#: of a patch its re-read confirmed. Lines 7 and 8 (strips) or 7b and 8
#: (patch by patch) end EVERY card (Knut 6071004702, 6082015002).
_CARD_NB_RED_S = ("Red outline: ΔE {d} further from its expected colour than "
                  "the {n} patches nearest in colour (median), passing the "
                  "neighbour limit ({limit}).")
#: The red card's second sentence, on a line of its own as in the mock-up.
_CARD_NB_MISREAD_S = "Probably a misread: read patch {loc} again."
_CARD_NBC_FURTHER_S = ("This patch is ΔE {d} further from its expected colour "
                       "than the {n} patches nearest in colour (median).")
_CARD_NBC_CLOSER_S = ("This patch is ΔE {d} closer to its expected colour "
                      "than the {n} patches nearest in colour (median).")
_CARD_NBC_EQUAL_S = ("This patch has equal distance from its expected colour "
                     "as the {n} patches nearest in colour (median).")
_CARD_NB_YELLOW_S = ("Red before: ΔE {d} further from its expected colour "
                     "than the {n} patches nearest in colour (median), passing "
                     "the neighbour limit ({limit}).")
#: The two lines "Only its own re-read can turn patch {loc} yellow, / not
#: similar patches or its colour range." (Knut 5984174575) are gone in 4.3.5
#: beta 8: similar patches confirm the neighbour check too (6196599132), and
#: N2 of M-PATCH-SIMILAR says so instead.
_CARD_LATER_STRIP_S = ("Checked again after each strip is read: a patch can "
                       "turn red later, when patches near it in colour are "
                       "read.")
_CARD_LATER_PATCH_S = ("Checked again after each patch is read: a patch can "
                       "turn red later, when patches near it in colour are "
                       "read.")
_CARD_SEE_PREFS_S = "See Preferences ▸ Measurement for threshold values."
#: The headline names the block in the model; the card never shows it.
_CARD_NB_HEADLINE = "Neighbour check on the patch card"
M_PATCH_NEIGHBOUR = _m(
    "M-PATCH-NEIGHBOUR",
    _CARD_NB_HEADLINE,
    "\n".join((_CARD_NB_RED_S, _CARD_NB_MISREAD_S, _CARD_NBC_FURTHER_S, _CARD_NBC_CLOSER_S,
               _CARD_NBC_EQUAL_S,
               _CARD_NB_YELLOW_S,
               _CARD_LATER_STRIP_S, _CARD_LATER_PATCH_S, _CARD_SEE_PREFS_S)),
    approved=True)

# --- PROPOSED: the neighbour check's lines the mock-ups did not show -------
#: Beta 17, ours. Text approved by Basti, 2026-10-10; waiting for Knut,
#: so still PROPOSED. Line 1 (the headline): a patch past the patch
#: error limit that ALSO fails the neighbour check, after the limit's lines.
#: Line 2: a patch with fewer than 2 read patches within the colour-neighbour
#: radius, instead of line 1, 2 or 3 of M-PATCH-NEIGHBOUR.
_CARD_NB_ALSO_S = ("It is also ΔE {d} further from its expected colour than "
                   "the {n} patches nearest in colour (median), passing the "
                   "neighbour limit ({limit}).")
_CARD_NBC_FEW_S = ("Not compared with the patches nearest in colour yet: "
                   "fewer than 2 within the colour-neighbour radius are read.")
_CARD_NB_VARIANTS_HEADLINE = "Neighbour check on the patch card, two more lines"
M_PATCH_NEIGHBOUR_VARIANTS = _m(
    "M-PATCH-NEIGHBOUR-VARIANTS",
    _CARD_NB_VARIANTS_HEADLINE,
    "\n".join((_CARD_NB_ALSO_S, _CARD_NBC_FEW_S)),
    approved=False)

# --- PROPOSED: similar patches confirm each test (4.3.5 beta 8) ------------
#: Knut, #182 6196599132: "I confirm all the cases and approve the solution
#: you recommend", to the draft "two tests, one outline" (6188067361) whose
#: table names these texts N1 to N8. The BEHAVIOUR is confirmed; these words
#: are drafts and wait for his review (shown from this beta on, Knut
#: 6166519230). N5 has no words of its own (both yellow sentences), N6 is
#: _CARD_RANGE_SAME (approved, 6191537939) and N7 _CARD_PEER_2. The patch is
#: named "patch {loc}" wherever a sentence means it (Knut 6167582807), so N3
#: and N4 say "patch {loc}" where the draft said "Its" / "It". {locs}: the
#: similar patches, the first three then "…"; one patch has its own form.
#: N1: under "Yellow outline: confirmed by similar patches", the neighbour
#: check's similar patches.
_CARDS_NB_PEER = ("Stand out from their neighbours in the same way, read in "
                  "other strips: {locs}.")
_CARDS_NB_PEER_ONE = ("Stands out from its neighbours in the same way, read "
                      "in another strip: {locs}.")
#: N2: a red card of the neighbour check, instead of the two "only its own
#: re-read" lines.
_CARDS_NB_REREAD = ("Read patch {loc} again to find out. Similar patches read "
                    "in other strips that stand out in the same way can also "
                    "confirm patch {loc}.")
#: N2 without its first sentence: on the red cards that end with the red
#: ending, which says "Read patch {loc} again to find out." itself (10.12.5
#: rows 12, 21 and 22), so the card says it once. Basti, 2026-10-16 (item 10
#: of the beta 8 review: "i would agree to drop as you recommended").
_CARDS_NB_REREAD_OTHERS = ("Similar patches read in other strips that stand "
                           "out in the same way can also confirm patch {loc}.")
#: N3: red, the patch error limit's part confirmed by similar patches (or
#: judged like a patch of its learned range), the neighbour check's not.
_CARDS_PE_PEER_NB_RED = ("Similar patches ({locs}) confirm the difference of "
                         "patch {loc} from its expected colour. But patch "
                         "{loc} still stands out from the patches most "
                         "similar in colour, so its outline stays red.")
_CARDS_PE_PEER_NB_RED_ONE = ("A similar patch ({locs}) confirms the "
                             "difference of patch {loc} from its expected "
                             "colour. But patch {loc} still stands out from "
                             "the patches most similar in colour, so its "
                             "outline stays red.")
_CARDS_PE_LEARNED_NB_RED = ("The difference of patch {loc} from its expected "
                            "colour is like that of patch {like} of its "
                            "colour range. But patch {loc} still stands out "
                            "from the patches most similar in colour, so its "
                            "outline stays red.")
#: N4: red, the neighbour check's part confirmed by similar patches, the
#: patch error limit's not.
_CARDS_NB_PEER_PE_RED = ("Patch {loc} stands out from its neighbours in the "
                         "same way as {locs}, so the neighbour check's part is "
                         "confirmed. But "
                         "patch {loc} is still too far off its expected "
                         "colour, so its outline stays red.")
#: N8: yellow by the neighbour check's similar patches after a re-read
#: corrected what the patch error limit flagged.
_CARDS_PE_CORRECTED = ("The earlier reading past the patch error limit was "
                       "corrected by the re-read.")
_CARDS_HEADLINE = "Similar patches confirm each test on the patch card"
M_PATCH_SIMILAR = _m(
    "M-PATCH-SIMILAR",
    _CARDS_HEADLINE,
    "\n".join((_CARDS_NB_PEER, _CARDS_NB_PEER_ONE, _CARDS_NB_REREAD,
               _CARDS_NB_REREAD_OTHERS, _CARDS_PE_PEER_NB_RED, _CARDS_PE_PEER_NB_RED_ONE,
               _CARDS_PE_LEARNED_NB_RED, _CARDS_NB_PEER_PE_RED,
               _CARDS_PE_CORRECTED)),
    approved=False)

# --- APPROVED: the patch error limit on a patch's hover card (beta 17) -----
#: The k56 mock-ups card_red_patch_error_limit and card_red_verification_limit,
#: approved by Knut in #182 6084176226 ("Yes, good."): the limit is named by
#: its proper name, with its value and the chart type it belongs to, and the
#: strip test by its name. {de}: the patch's ΔE*ab, {limit}: the Patch error
#: limit, one decimal each; {kind}: one of the four chart-type phrases below.
#: Line 1 or 2 follows the headline; line 1 alone also stands on a yellow
#: card instead of the old "reached your limit".
_CARD_LIMIT_HEAD = "Red outline: a large difference"
_CARD_LIMIT_S = "ΔE*ab {de} reached the patch error limit ({limit}, {kind})."
_CARD_LIMIT_FENCED_S = ("ΔE*ab {de} reached the patch error limit ({limit}, "
                        "{kind}), and it stands out from its strip (strip "
                        "test).")
_CARD_KIND_ESTIMATED = "profiling charts with estimated colours"
_CARD_KIND_ACCURATE = "profiling charts made with a pre-conditioning profile"
_CARD_KIND_VERIFICATION = "verification charts"
_CARD_KIND_CALIBRATION = "calibration charts"
CARD_KIND_PHRASES = {
    "estimated": _CARD_KIND_ESTIMATED, "accurate": _CARD_KIND_ACCURATE,
    "verification": _CARD_KIND_VERIFICATION,
    "calibration": _CARD_KIND_CALIBRATION,
}
M_PATCH_LIMIT = _m(
    "M-PATCH-LIMIT",
    _CARD_LIMIT_HEAD,
    "\n".join((_CARD_LIMIT_S, _CARD_LIMIT_FENCED_S, _CARD_KIND_ESTIMATED,
               _CARD_KIND_ACCURATE, _CARD_KIND_VERIFICATION,
               _CARD_KIND_CALIBRATION)),
    approved=True)

# --- APPROVED: the green outline of a misread a re-read corrected ----------
#: Knut, #182 5984277558 ("Ok") to our 5984237879: "Green outline: corrected
#: by a re-read. The first reading (ΔE 58 off) did not fit; the new one does.
#: It replaces the misread." and "2 misreads corrected by a re-read: patches
#: Y6, AE8." Approved line by line; the card breaks its lines by hand. {de}:
#: the first reading's ΔE*ab from the expected colour, a whole number.
_CARD_GREEN_HEAD = "Green outline: corrected by a re-read"
_CARD_GREEN_1 = "The first reading (ΔE {de} off)"
_CARD_GREEN_NB = "did not fit; the new one does."
_CARD_GREEN_END = "It replaces the misread."
_SUM_CORRECTED = "{n} misreads corrected by a re-read: patches {locs}."
M_PATCH_CORRECTED = _m(
    "M-PATCH-CORRECTED",
    _CARD_GREEN_HEAD,
    "\n".join((_CARD_GREEN_1, _CARD_GREEN_NB, _CARD_GREEN_END,
               _SUM_CORRECTED)),
    approved=True)
# --- PROPOSED: its two variants -----------------------------------------------
#: Not in Knut's example, so ours and waiting: the middle line when the LIMIT
#: flagged the first reading (his line is the neighbour check's), and the
#: closing window's line for one patch.
_CARD_GREEN_LIMIT = "reached the patch error limit; the new one is below it."
_SUM_CORRECTED_ONE = "1 misread corrected by a re-read: patch {locs}."
M_PATCH_CORRECTED_VARIANTS = _m(
    "M-PATCH-CORRECTED-VARIANTS",
    _CARD_GREEN_HEAD,
    "\n".join((_CARD_GREEN_LIMIT, _SUM_CORRECTED_ONE)),
    approved=False)

# --- PROPOSED: a re-read past the limit that agrees with no earlier reading ---
#: Knut, #182 6045500910 (beta 12), answer 2: a patch red by the limit read
#: again, past the limit again and not the same as its earlier reading (more
#: than ΔE 3 apart), stays red, "and message should say that the two
#: measurements were not similar and both above error threshold, and needs
#: another measurement to confirm what is the reoccurring and correct value
#: for the patch." The rule is his and CONFIRMED (10.10a); the words are ours
#: and wait here. The card breaks its lines by hand. {de}: this reading's
#: ΔE*ab, {prevs}: the earlier readings past the limit, in the order read,
#: each with one decimal, joined by ", "; {limit}: the limit, one decimal;
#: {n}: how many readings, 3 or more (the "two" line covers 2).
_CARD_UNSETTLED_HEAD = "Red outline: the readings do not agree"
_CARD_UNSETTLED_DE = "ΔE*ab {de} now; before: {prevs}"
_CARD_UNSETTLED_TWO_1 = "The two readings are not similar,"
_CARD_UNSETTLED_TWO_2 = "and both are past the patch error limit ({limit})."
_CARD_UNSETTLED_MANY_1 = "The {n} readings are not similar,"
_CARD_UNSETTLED_MANY_2 = "and all are past the patch error limit ({limit})."
_CARD_UNSETTLED_3 = "Read patch {loc} again: a reading that matches"
_CARD_UNSETTLED_4 = "one of them shows which value is real."
# --- PROPOSED: every patch-error and neighbour-check card line, in plain words --
#: Knut, #182 6108217111 (4.3.5 beta 1): "This text is very confusing. Are you
#: saying that the reading before was 6.70 and now confirmed as dE*ab 8.07?
#: Then you say 'Red before: dE 6.44 ...' What do you mean? ... Also, which
#: unit is 6.70, it is dE or dE*ab? All the hover-text messages for the patch
#: error test and neighbour limit check must be reworded in an understandable
#: text that clearly explains what is meant and what is seen." Ours, and
#: hidden until approved: while this message is not approved the card shows
#: the texts above, unchanged (``ui.tiff_preview.PatchInfoCard.set_content``).
#: Every number says what it is ("colour error": ΔE*ab between the reading
#: and the patch's expected colour), its unit and what it is compared with.
#: {de}, {prev}, {own}, {median}, {d}, {limit}, {de00}: two decimals, the
#: figures the tests compare; {kind}: one of M-PATCH-LIMIT's chart-type
#: phrases; {n}: 2 to 4; {prevs}: the earlier readings' colour errors,
#: joined by ", ". Whole sentences: the card wraps them to its width.
#: Basti, 2026-10-13: correct but too technical. Each line leads with what it
#: means in plain words, then the numbers; one thought per sentence; the
#: technical names (ΔE*ab, ΔE00, median, the tests' names) in brackets at the
#: end; and it says what it means for the user ("probably a misread",
#: "probably real"). Every sentence is true on every card that shows it:
#: line 9 and 13 are also shown on yellow cards confirmed by similar patches
#: or judged like a patch of their range, where no re-read happened, so they
#: say "that confirmation" (the headline above names it), not "the re-read".
#: Knut, #182 6134781112 (4.3.5 beta 2): every number carries its unit,
#: written right before it ("ΔE*ab 7.71", "ΔE00 6.41"), never a bare number;
#: the units are defined ONCE per card, at the bottom, above "See Preferences
#: ▸ Measurement" (_CARDP_UNITS), so no line carries a
#: bracketed definition of its own; every sentence ends with its full stop.
#: The unit is not in these texts: every placeholder below that holds a
#: ΔE ({de}, {de00}, {prev}, {prevs}, {own}, {median}, {d}, {limit}) is
#: formatted by the card with its unit in front ("ΔE*ab 8.07"), so no
#: translation can drop it. {prevs}: each earlier reading so, joined by ", ".
#: THE DIFFERENCE BELONGS TO THE PAIR (Knut's question: why does the
#: Measured section have a ΔE*ab and the Expected section not?). It sat
#: under "Measured", so it read as the measured colour's own figure. It is
#: now a section of its own after both colours, under a heading that says
#: what it is, with both formulas on one line (the line the card builds,
#: "ΔE*ab 8.07   ΔE00 6.46", no words to translate), what the expected colour
#: is based on (one of the three _CARDP_BASIS_ lines, by where the card's
#: expected colour came from) and the Measurement Report's formula. Shown in
#: every view mode: the difference is the patch's whether one or both of its
#: colours are drawn. Line 2 does not say the report SHOWS this figure: it
#: compares a From Profile Gamut chart with the chart's design, which can
#: differ from the profile's prediction near the edge of the gamut (up to
#: ΔE*ab 2.96 on Knut's run 2 chart).
_CARDP_DIFF_HEAD = "Difference between the two colours"
_CARDP_DE00 = ("The Measurement Report uses ΔE00. It is closer to how the eye "
               "sees colour differences.")
#: What the expected colour is based on (Knut's question: do these numbers
#: depend on the profile's colour space, Adobe RGB or sRGB?). The difference
#: itself is worked out between two L*a*b* D50 colours, so no RGB working
#: space enters it; what does is how the expected colour was made.
#: PREDICTED: a verification ChromIQ printed, judged against the run
#: profile's prediction of the values sent (raw: the chart's own; through
#: the profile: the sRGB source colours as converted at print time).
#: ACCURATE: a chart made with a pre-conditioning profile (targen -c), whose
#: prediction the chart carries. ESTIMATE: every other chart, its RGB values
#: read as sRGB (targen's estimate without a profile).
_CARDP_BASIS_PREDICTED = ("The expected colour is what the run's profile "
                          "predicts for the values sent to the printer.")
_CARDP_BASIS_ACCURATE = ("The expected colour is what the profile this chart "
                         "was made with predicts for this patch.")
_CARDP_BASIS_ESTIMATE = ("The expected colour is an estimate: the patch's RGB "
                         "values read as sRGB.")
#: The units, once per card, above "See Preferences ▸ Measurement" (Knut's
#: own form). Both on L*a*b* D50, the space the card's Lab lines are in.
#: Symbols and names only, the same in every language, so a tuple: not a
#: catalogue key (i18n_extract takes the module's str constants).
_CARDP_UNITS = ("ΔE00 = CIEDE2000, L*a*b* D50", "ΔE*ab = CIE76, L*a*b* D50")
#: Lines 3 to 6: the neighbour comparison on every card it judges.
#: 4.3.5 beta 5 (Knut, #182 6167582807): "On every patch hover card, wherever
#: 'it' refers to the patch being judged, replace it by 'patch <ID>'". {loc}
#: is that patch's location ("B3"), the same as the card's first line
#: "Patch B3". Changed at Knut's request 2026-10-14, the exact wording awaits
#: his confirmation (§M M-PATCH-CARD-PLAIN and the entries it names). "it"
#: that means a reading, a value or a range is left as it was.
_CARDP_NBC_FURTHER = ("The {n} patches most similar to patch {loc} are about "
                      "{median} off their expected colours. At {own}, this "
                      "one stands out by {d}. (Neighbour check, median of "
                      "the {n}.)")
_CARDP_NBC_CLOSER = ("The {n} patches most similar to patch {loc} are about {median} "
                     "off their expected colours. At {own}, this one is {d} "
                     "closer to its expected colour than they are. "
                     "(Neighbour check, median of the {n}.)")
_CARDP_NBC_EQUAL = ("The {n} patches most similar to patch {loc} are about as "
                    "far off their expected colours as this one, at {own}. "
                    "Patch {loc} does not stand out from them. (Neighbour check, median of "
                    "the {n}.)")
#: Combined review of beta 2: "yet" dropped. On a chart read to the end no
#: further patch will come, and the line is shown there too.
_CARDP_NBC_FEW = ("Not compared with similar patches: fewer than 2 "
                  "patches with a similar expected colour have been read. "
                  "(Neighbour check, colour-neighbour radius.)")
#: Lines 7 to 9: why the outline is red, or would be without the re-read.
_CARDP_NB_RED = ("Red outline: patch {loc} stands out by {d} from the "
                 "patches most similar in colour. That is more than the neighbour "
                 "limit of {limit} for {kind}. (Neighbour check.)")
_CARDP_NB_ALSO = ("Patch {loc} also stands out by {d} from the patches most "
                  "similar in colour. That is more than the neighbour limit of {limit} for "
                  "{kind}. (Neighbour check.)")
_CARDP_NB_YELLOW = ("Without that confirmation, patch {loc} would be red "
                    "for standing out by {d} from the patches most similar "
                    "in colour, more than the neighbour limit of {limit} for {kind}. "
                    "(Neighbour check.)")
#: Lines 10 to 13: the patch error limit. The headline is drawn bold, so it
#: reads as the heading of the lines under it, not as a sentence that runs on.
_CARDP_LIMIT_HEAD = "Red outline: too far off its expected colour"
_CARDP_LIMIT = ("This patch is {de} off its expected colour. That is more "
                "than the patch error limit of {limit} for {kind}.")
_CARDP_LIMIT_FENCED = ("This patch is {de} off its expected colour. That is "
                       "more than the patch error limit of {limit} for "
                       "{kind}. Patch {loc} also stands out from the other "
                       "patches of its strip. (Strip test.)")
_CARDP_LIMIT_YELLOW = ("Without that confirmation, patch {loc} would be red "
                       "for being {de} off its expected colour, more than the patch error "
                       "limit of {limit} for {kind}.")
#: Line 14: the yellow card of a patch its re-read confirmed, under its
#: headline "Yellow outline: confirmed by a re-read" (unchanged). {prev}: the
#: earlier reading the re-read agreed with.
_CARDP_CONFIRMED = ("You read this patch again, and the new reading agrees "
                    "with an earlier one. So it is probably not a misread. "
                    "Patch {loc} is {de} off its expected colour now, and was {prev} "
                    "off at that earlier reading. (The two readings are "
                    "within the same-reading tolerance.)")
#: Lines 15 to 18: the red card of readings that do not agree (10.10a),
#: under its headline "Red outline: the readings do not agree" (unchanged).
#: Combined review of beta 2: {prevs} and {n} count only the earlier readings
#: that were red AND past the limit (``patch_flags``: ``unsettled``), not every
#: reading of the patch, and this reading is compared with the earlier red
#: ones only. "the earlier reading", "The two readings", "You have read this
#: patch {n} times" and "agrees with none of the earlier ones" were untrue
#: for a patch with an earlier reading under the limit; reworded to say only
#: what is counted. Merged with Knut's v3 (6134781112): no bracketed unit,
#: the card puts the unit in front of each figure.
_CARDP_UNSETTLED_DE_ONE = ("Patch {loc} is {de} off its expected colour now. An "
                           "earlier reading was {prevs} off.")
_CARDP_UNSETTLED_DE = ("Patch {loc} is {de} off its expected colour now. Earlier "
                       "readings were {prevs} off.")
_CARDP_UNSETTLED_TWO = ("This reading and an earlier one are both further "
                        "off than the patch error limit of {limit} for "
                        "{kind}, and they do not agree with each other. So "
                        "it is not clear yet which one is right. (They "
                        "differ by more than the same-reading tolerance.)")
_CARDP_UNSETTLED_MANY = ("{n} readings of this patch are further off than "
                         "the patch error limit of {limit} for {kind}, and "
                         "this one agrees with none of the others. So it is "
                         "not clear yet which one is right. (Same-reading "
                         "tolerance.)")
#: Lines 19 and 20: the green card, under its headline "Green outline:
#: corrected by a re-read" and above "It replaces the misread." (unchanged).
_CARDP_GREEN_NB = ("The earlier, red reading was {de} off its expected "
                   "colour and stood out from the patches most similar to "
                   "patch {loc}. The new reading does not stand out more than the "
                   "neighbour limit allows. (Neighbour check.)")
_CARDP_GREEN_LIMIT = ("The earlier, red reading was {de} off its expected "
                      "colour, more than the patch error limit. The new "
                      "reading is within the limit.")
_CARDP_HEADLINE = "Patch error limit and neighbour check on the patch card, in plain words"
M_PATCH_CARD_PLAIN = _m(
    "M-PATCH-CARD-PLAIN",
    _CARDP_HEADLINE,
    "\n".join((_CARDP_DIFF_HEAD, _CARDP_BASIS_PREDICTED,
               _CARDP_BASIS_ACCURATE, _CARDP_BASIS_ESTIMATE, _CARDP_DE00,
               _CARDP_NBC_FURTHER, _CARDP_NBC_CLOSER,
               _CARDP_NBC_EQUAL, _CARDP_NBC_FEW, _CARDP_NB_RED,
               _CARDP_NB_ALSO, _CARDP_NB_YELLOW, _CARDP_LIMIT_HEAD,
               _CARDP_LIMIT, _CARDP_LIMIT_FENCED, _CARDP_LIMIT_YELLOW,
               _CARDP_CONFIRMED, _CARDP_UNSETTLED_DE_ONE,
               _CARDP_UNSETTLED_DE, _CARDP_UNSETTLED_TWO,
               _CARDP_UNSETTLED_MANY, _CARDP_GREEN_NB, _CARDP_GREEN_LIMIT,
               *_CARDP_UNITS)),
    approved=True)

M_PATCH_UNSETTLED = _m(
    "M-PATCH-UNSETTLED",
    _CARD_UNSETTLED_HEAD,
    "\n".join((_CARD_UNSETTLED_DE, _CARD_UNSETTLED_TWO_1,
               _CARD_UNSETTLED_TWO_2, _CARD_UNSETTLED_MANY_1,
               _CARD_UNSETTLED_MANY_2, _CARD_UNSETTLED_3,
               _CARD_UNSETTLED_4)),
    approved=False)

# --- PROPOSED: the misread summary in the window that closes a measurement --
#: #182 beta 11, Knut 5983470377 answer 5: "The Measurement Completed window,
#: which today has a summary of some things (like the reading speeds) should
#: also hold a short summary of the detected suspected misreads from the
#: neighbour-test method and (if active) the strip misreading test." Shown
#: under the reading-time summary, on every profiling and calibration
#: measurement's closing window, never on a verification's. The neighbour
#: lines only where the check applies (a profiling chart with estimated
#: expected colours); the strip lines only when "Was a strip read twice?" ran
#: (strips read with ChromIQ's engine, outside guided refinement). {locs}:
#: the patches in chart order, the first ten and then "…". {list}: the
#: strips, each with its item line.
#: The headline names the block in the model; the window shows its lines
#: under the reading-time summary without it.
_SUM_HEADLINE = "Suspected misreads"
_SUM_NB_NONE = "Neighbour check: no suspected misreads."
_SUM_NB_RED_ONE = ("Neighbour check: 1 suspected misread, patch {locs}. "
                   "Read it again before you build the profile.")
_SUM_NB_RED = ("Neighbour check: {n} suspected misreads, patches {locs}. "
               "Read them again before you build the profile.")
_SUM_NB_KEPT_ONE = ("1 patch it flagged was read again with the same "
                    "result, so it is taken as real.")
_SUM_NB_KEPT = ("{n} patches it flagged were read again with the same "
                "result, so they are taken as real.")
#: Instead of "no suspected misreads" when not one patch could be checked (a
#: small chart, or one read only in part): nothing was found because nothing
#: could be looked at (review of beta 11).
_SUM_NB_NONE_CHECKED = ("Neighbour check: none of the {total} patches had "
                        "enough patches near in colour to be checked.")
_SUM_NB_PARTLY = ("{checked} of {total} patches had enough patches near in "
                  "colour to be checked.")
#: 4.3.5 (Knut, #182 6103148331): "Strip read twice: none found" read as
#: wrong after he had read several strips again on purpose. That check looks
#: only for a reading that looks like ANOTHER strip ("Was a strip read
#: twice?"), so its lines now say so, and the strips read again on purpose
#: get a line of their own.
_SUM_TWICE_NONE = "Was a strip read twice? No reading looked like another strip."
_SUM_TWICE_ONE = ("Was a strip read twice? 1 reading looked like another "
                  "strip: {list}.")
_SUM_TWICE = ("Was a strip read twice? {n} readings looked like another "
              "strip: {list}.")
_SUM_READ_AGAIN_ONE = "Strip you read again: {list}."
_SUM_READ_AGAIN = "Strips you read again ({n}): {list}."
_SUM_TWICE_REREAD = "{strip} (like {like}, read again)"
_SUM_TWICE_WAS_LIKE = "{strip} (like {like}, counted as {like})"
_SUM_TWICE_KEPT = "{strip} (like {like}, kept)"
#: 4.3.5 beta 9 (k85): "I read strip {like}" answered, but the engine never
#: moved the reading (an engine built before 4.3.5, a refused move, or a
#: move still waiting for the engine's strip menu): the reading is set aside,
#: as after Re-read, so the line must not say "counted as {like}".
_SUM_TWICE_WAS_LIKE_NOT_MOVED = ("{strip} (like {like}, not moved to "
                                 "{like}, so not used)")
M_MEASURED_SUSPECTS = _m(
    "M-MEASURED-SUSPECTS",
    _SUM_HEADLINE,
    "\n".join((_SUM_NB_NONE, _SUM_NB_RED_ONE, _SUM_NB_RED, _SUM_NB_KEPT_ONE, _SUM_NB_KEPT,
               _SUM_NB_PARTLY, _SUM_NB_NONE_CHECKED, _SUM_READ_AGAIN_ONE, _SUM_READ_AGAIN,
               _SUM_TWICE_NONE, _SUM_TWICE_ONE, _SUM_TWICE,
               _SUM_TWICE_REREAD, _SUM_TWICE_WAS_LIKE, _SUM_TWICE_KEPT,
               _SUM_TWICE_WAS_LIKE_NOT_MOVED)),
    approved=False)

# --- APPROVED: the same to-do points in both Calibration Complete windows ----
#: 4.3.5 beta 4. Knut, #182 6154440320: after calibrating, the window of a
#: read started with Refine / resume ("Manual Re-measurement") lists three
#: numbered steps and the keys; the window of a fresh read ("How to
#: Measure") had the instrument's steps in a paragraph, "Then proceed strip
#: by strip until all are done." and the keys. "Verify that the same todo
#: points are on both calibration completed messages." Neither window's text
#: is in §M (they are older than the catalogue). Proposed: the fresh read's
#: window takes the same numbered frame, its three steps saying which strip,
#: how to read it (the instrument's own steps, as now) and how to finish.
#: APPROVED by Knut, 2026-10-14 (#182 6166519230, "message accepted"). The
#: Manual Re-measurement window keeps its steps; both end on the key list and
#: "These instructions are always visible in the output log below.".
_CAL_DONE_READY = "<b>Calibration complete. You are ready to start measuring.</b>"
_CAL_DONE_STEP_WHICH = ("Read the strip highlighted in the preview: the "
                        "output field below names it too.")
_CAL_DONE_STEP_FINISH = ("Repeat for each strip until all are read. Then "
                         "press <b>d</b> to finish and save.")
M_CAL_DONE_STEPS = _m(
    "M-CAL-DONE-STEPS",
    "How to measure, after the calibration",
    "\n".join((_CAL_DONE_READY, _CAL_DONE_STEP_WHICH, _CAL_DONE_STEP_FINISH)),
    approved=True)   # Knut, 2026-10-14 (#182 6166519230): "message accepted"

# --- APPROVED: the same, patch by patch -------------------------------------
#: 4.3.5 beta 5. Knut, approving M-CAL-DONE-STEPS (#182 6166519230): "same
#: message applies also to patch-by-patch mode, adapted to patch reading (not
#: strip reading)". The Calibration Complete window of a patch-by-patch read
#: takes the same numbered frame: which patch, how to read it (the
#: instrument's single-patch steps, as before) and how to finish. Its key
#: list stays the patch-by-patch one.
_CAL_DONE_READY_PATCH = ("<b>Calibration complete. You are ready to measure "
                         "patch by patch.</b>")
_CAL_DONE_STEP_WHICH_PATCH = ("Place the instrument on the patch highlighted "
                              "in the preview: the output field below names "
                              "it too.")
_CAL_DONE_STEP_FINISH_PATCH = ("Repeat for each patch until all are read: the "
                               "next patch is highlighted automatically. Then "
                               "press <b>d</b> to finish and save.")
M_CAL_DONE_STEPS_PATCH = _m(
    "M-CAL-DONE-STEPS-PATCH",
    "How to measure patch by patch, after the calibration",
    "\n".join((_CAL_DONE_READY_PATCH, _CAL_DONE_STEP_WHICH_PATCH,
               _CAL_DONE_STEP_FINISH_PATCH)),
    approved=True)   # Knut, 2026-10-15 (#182 6181524471): "All the messages are otherwise approved"

# --- PROPOSED: the same window for a SpectroScan read patch by patch ---------
#: 2026-12-01 (Knut asked for the Calibration Complete steps to fit each
#: instrument). For a SpectroScan the approved step 1 above ("Place the
#: instrument on the patch") contradicted its step 2 ("The SpectroScan
#: positions itself over each patch"), and step 2 was not true either: patch
#: by patch, ArgyllCMS's chartread (and ChromIQ's engine, which reads patch by
#: patch the same way) reads in spot mode and never moves the table to a patch
#: (ArgyllCMS 3.5.0 spectro/chartread.c, the spot loop from :1958 calls no
#: xy_position); a reading triggered from the keyboard lowers the head, reads
#: and lifts it (spectro/ss.c:1139-1171). Return is that trigger on both
#: readers (stock chartread: DUIH_TRIG; the engine: "ok" = 0x0d,
#: chromiq_json.c). Without patch by patch the SpectroScan is read as an XY
#: table, sheet by sheet ("Place Sheet on XY Table"). Proposed to Knut as a
#: replacement for the SpectroScan only; the approved step 1 stays for every
#: other instrument.
_CAL_DONE_STEP_WHICH_PATCH_SPECTROSCAN = (
    "Find the patch highlighted in the preview: the output field below "
    "names it too.")
_CAL_DONE_SPECTROSCAN_HOW = (
    "In this mode the SpectroScan does not move to the patches by itself: "
    "ChromIQ reads one patch at a time, wherever the measuring head is. "
    "Bring the head over the highlighted patch as the table's manual "
    "describes, then press <b>Return</b> here. The table lowers the head, "
    "takes the reading and lifts the head again. There is no sliding in "
    "this mode.<br><br>To let the table find and read every patch by "
    "itself, measure without patch by patch: ChromIQ then asks you to place "
    "each sheet on the table.")
M_CAL_DONE_STEPS_PATCH_SPECTROSCAN = _m(
    "M-CAL-DONE-STEPS-PATCH-SPECTROSCAN",
    "How to measure patch by patch with a SpectroScan, after the calibration",
    "\n".join((_CAL_DONE_STEP_WHICH_PATCH_SPECTROSCAN,
               _CAL_DONE_SPECTROSCAN_HOW)),
    approved=False)

# --- PROPOSED: the same window for the X-Rite i1Pro 2 dual scan -------------
#: 2026-12-01. After a dual calibration that worked (M-DUAL-CAL-DONE) the
#: window gave the one-pass strip steps. What a hand dual strip really asks
#: (docs/design/i1pro2_dual_scan.md sections 2a, 7 (c), 8, 11, 18, 21): the
#: ruler (without it only M0, `dual_needs_ruler`); pass 1 with the lamp as
#: always (press, hold, slide, let go); then the engine's `dual_pass` and
#: M-DUAL-PASS-TWO: pass 2 with the UV light over the same strip, without
#: lifting the instrument, either direction, white paper to white paper; a
#: refused pass 1 asks for one short press in place and pass 1 again
#: (M-DUAL-PASS-ONE-REFUSED). While pass 2 is due a move or a jump is held
#: and forgotten, a calibration starts after pass 2, and d, Esc and q are
#: kept until the press (M-DUAL-PASS-HELD, M-DUAL-PRESS-TO-END). Patch by
#: patch one press reads the lamp half and then the UV half of the same
#: patch (cq_dd_spot).
_CAL_DONE_DUAL_HOW = (
    "Take the i1Pro 2 off its base and put it on the <b>ruler</b> (the guide "
    "it slides along), at the <b>start of the strip</b>, on the white paper "
    "just before the first patch. Each strip is read in <b>two passes</b>, "
    "and the instrument stays on the ruler from the first press to the end "
    "of the second pass. Without the ruler only M0 is measured.<br><br>"
    "<b>Pass 1, with the lamp:</b> press and <b>hold the button</b>. Start "
    "sliding when you hear the beep, slide smoothly along the whole strip at "
    "an even speed, and let go of the button on the white paper after the "
    "last patch.<br><br>"
    "<b>Pass 2, with the UV light:</b> ChromIQ then asks for pass 2 of 2. "
    "<b>Do not lift the instrument.</b> Press and hold the button again and "
    "read the same strip once more, from the white paper at one end to the "
    "white paper at the other, at an even speed, in either direction. Then "
    "let go of the button.<br><br>"
    "If pass 1 did not read, ChromIQ does not ask for pass 2. The instrument "
    "then waits for one short press of its button: leave it where it is, "
    "press once (ChromIQ uses nothing from that press), then read pass 1 "
    "again.")
_CAL_DONE_DUAL_KEYS = (
    "<b>Between the two passes of a strip</b> only the button press goes "
    "on. f, b, n and a click in the preview do not move the reader then; a "
    "calibration (K) starts after pass 2; d, Esc and q wait for that press "
    "and then do what you asked.")
_CAL_DONE_DUAL_SPOT = (
    "<b>Dual scan:</b> each press reads the patch twice, first with the lamp "
    "and then with the UV light. Keep the instrument still until both "
    "readings are taken.")
M_CAL_DONE_DUAL_STEPS = _m(
    "M-CAL-DONE-DUAL-STEPS",
    "How to read a strip with the dual scan, after the calibration",
    "\n".join((_CAL_DONE_DUAL_HOW, _CAL_DONE_DUAL_KEYS, _CAL_DONE_DUAL_SPOT)),
    approved=False)

# --- PROPOSED: when to start sliding, for a ColorMunki ----------------------
#: 2026-12-01. The beep sentence of the strip steps (Knut, #202 5951426710)
#: said "an i1Pro first warms up its lamp" in a ColorMunki's window too. Before
#: its beep a ColorMunki / i1Studio takes a dark reading
#: (native/instlib/munki_imp.c, munki_imp_measure: the reflective
#: "on the fly black calibration", then issue_scan_ready).
_CAL_DONE_BEEP_COLORMUNKI = (
    "<b>Start sliding when you hear the beep.</b> After the press the "
    "instrument needs a moment before it starts reading (it first takes a "
    "short reading in the dark), and the reading starts with the beep, so a "
    "strip is timed from the beep, not from the press.")
M_CAL_DONE_BEEP_COLORMUNKI = _m(
    "M-CAL-DONE-BEEP-COLORMUNKI",
    "When to start sliding, with a ColorMunki",
    _CAL_DONE_BEEP_COLORMUNKI,
    approved=False)

# --- APPROVED: the neighbour check's red line on a VERIFICATION's window ------
#: 4.3.5 beta 4. Knut, #182 6154440320: the verification chart's "All Strips
#: Read" window should carry the same summary as a profiling chart's, "so
#: that I can better decide if I want to re-read patches or finish". Every
#: line of M-MEASURED-SUSPECTS fits a verification except these two, which
#: end "before you build the profile": a verification checks a profile that
#: is already built, so the choice there is to read again or to finish.
#: APPROVED by Knut, 2026-10-14 (#182 6166519230, "message accepted"): a
#: verification's summary shows every neighbour-check line, with this red
#: line, strip by strip and patch by patch.
_SUM_NB_RED_ONE_VERIFY = ("Neighbour check: 1 suspected misread, patch "
                          "{locs}. Read it again before you finish.")
_SUM_NB_RED_VERIFY = ("Neighbour check: {n} suspected misreads, patches "
                      "{locs}. Read them again before you finish.")
M_MEASURED_SUSPECTS_VERIFY = _m(
    "M-MEASURED-SUSPECTS-VERIFY",
    _SUM_HEADLINE,
    "\n".join((_SUM_NB_RED_ONE_VERIFY, _SUM_NB_RED_VERIFY)),
    approved=True)   # Knut, 2026-10-14 (#182 6166519230): "message accepted"

# --- APPROVED: the help cards' PostScript note, in the project rule's words ---
#: 4.3.5 beta 5 (left over from beta 4): the note "PostScript printers: choose
#: how you print your photos" on the help cards (``welcome_dialog.
#: _postscript_note``) said the "Print like" row "appears when the print
#: dialog opens on a PostScript printer, and ChromIQ uses your choice for this
#: run and all its verification charts". Since 4.3.5 beta 2 the choice is
#: asked after the dialog, at the project's first print to a PostScript
#: printer, and kept for the whole project (M-PRINT-PS-ASK-EXPLAINED,
#: M-PRINT-PS-FORM-HELP-PROJECT-EXPLAINED, approved). Only those two sentences
#: changed; the headline and the rest of the note are as approved on
#: 2026-10-13. {print_like}, {photoshop}, {preview}: the row's label and its
#: two choices as the Print Chart tab shows them.
_PS_NOTE_TITLE = "PostScript printers: choose how you print your photos"
M_HELP_PS_NOTE_PROJECT = _m(
    "M-HELP-PS-NOTE-PROJECT",
    _PS_NOTE_TITLE,
    "Many colour laser printers are PostScript printers: they take the page "
    "in a printer language called PostScript. Through the macOS print dialog "
    "they can receive the chart in two ways. Choose the way you print your "
    "photos. ChromIQ asks after you click Print in the print dialog, the "
    "first time a chart of this project goes to a PostScript printer, and "
    "keeps your answer for the whole project: its calibration, its runs and "
    "their verification charts. The “{print_like}” row on the Print Chart "
    "tab then shows the choice, and a change made there applies to that run "
    "and its verification charts only.\n"
    "• “{photoshop}”: choose this if you print from Photoshop with "
    "“Photoshop Manages Colors” and this profile as the printer profile. The "
    "chart's values go to the printer unchanged.\n"
    "• “{preview}”: choose this if you print from Preview or another app "
    "that leaves printing to macOS. The printer then adjusts the colours "
    "with its own settings, the same way for the chart and for your "
    "photos.\n\n"
    "A run you refine from another one starts with that run's choice. Sent "
    "straight to the printer, without the dialog, the chart always goes the "
    "Photoshop way.\n\n"
    "If the print dialog has an RGB colour setting for the printer (on an HP "
    "Color LaserJet, “RGB Color”), ChromIQ sets it to Device. Do the same "
    "for your photos.",
    approved=True)   # Knut, 2026-10-15 (#182 6181524471): "All the messages are otherwise approved"

# --- APPROVED: a verification's closing window, patch by patch ---------------
#: 4.3.5 beta 5. Knut, approving M-MEASURED-SUSPECTS-VERIFY (#182
#: 6166519230): "same message applies also to patch-by-patch mode, in the
#: 'All Patches Read' window". A verification read patch by patch closed on
#: the strip window ("All strips have been read", "Re-read Individual
#: Strips"); it now has its own, with the same summary under it. The body is
#: rich text, as the strip window's; its button is "Re-read Patches", the
#: profiling window's.
_VERIFY_ALL_PATCHES_TITLE = "Verification Measurement: All Patches Read"
_VERIFY_ALL_PATCHES_BODY = (
    "<b>All patches have been read.</b><br><br>This is a <b>verification "
    "measurement</b> of a colour-managed print, so it will be saved as a "
    "separate <b>verify</b> file and is <b>not</b> for building a "
    "profile.<br><br>Click <b>Finish</b> to save it, then open it in "
    "<b>Tools ▸ Inspect a measurement</b> to check how the profile performed. "
    "Or click <b>Re-read Patches</b> to read a patch again (<b>f</b>&nbsp;/"
    "&nbsp;<b>b</b> to move, <b>n</b> for the next unread, click a patch in "
    "the preview to jump to it, <b>d</b> when done).")
M_VERIFY_ALL_PATCHES_READ = _m(
    "M-VERIFY-ALL-PATCHES-READ",
    _VERIFY_ALL_PATCHES_TITLE,
    _VERIFY_ALL_PATCHES_BODY,
    approved=True)   # Knut, 2026-10-15 (#182 6181524471): "All the messages are otherwise approved"

# ---------------------------------------------------------------------------
#: Knut wrote this text himself (beta.150) to replace the original "No
#: Instrument Found" bullet list, and asked for the window I had added at ten
#: seconds to go: *"I prefer your more detailed message, but the original 'No
#: Instrument Found' had a few bullets to add … Then, remove the window 'Your
#: instrument is not answering' that you added after 10 seconds."* Approved by
#: authorship — the words below are his, unedited.
M_NO_INSTRUMENT = _m(
    "M-NO-INSTRUMENT",
    "No Instrument Found",
    "ChromIQ has started the measurement and asked your instrument to wake "
    "up, and it has not replied for {n} seconds. A working instrument answers "
    "almost at once, so something is in the way.\n\n"
    "This is nearly always the connection rather than anything you did. Try "
    "these in order:\n\n"
    "•  Unplug the instrument's USB cable and plug it back in.\n"
    "•  Use a different USB port, and plug straight into the computer rather "
    "than through a hub.\n"
    "•  Close anything else that may be holding the instrument: another "
    "profiling program, or a virtual machine.\n\n"
    "Nothing has been lost. The measurement you already had is put back "
    "exactly as it was if this session ends without reading anything, and you "
    "can keep waiting instead if you would rather.")

#: The same moment, but while "Faster instrument connection" is switched on.
#: Knut, 2026-08-13: his ColorMunki was found on a 2023 MacBook Pro and not on
#: a 2019 one, in every mode — turning that option off was the whole fix, and
#: he asked for the window to say so: *"Maybe the No Instrument detected
#: message could warn about this setting?"* … *"warning about this setting not
#: working on all computers, especially some older hardware, might be good.
#: And suggesting to also test connecting without that setting."* Sebastian
#: added that the window should carry the switch itself, and say where the
#: option lives for later. Knut's own text above is kept word for word; this
#: variant only adds the paragraph about the shortcut.
#: APPROVED by Knut, 2026-08-14 — *"Text approved. Make Sure to use the
#: guideline used for other messages, if relevant."* (#155). Switching to a run
#: that had never been measured showed
#: M-TI3-MISMATCH's claim — that the measurement belongs to a different chart —
#: about a file that does not exist. Stopping that false claim was the bug fix;
#: this is the window that replaces it. Approved by Knut, 2026-08-14 — *"Text
#: approved."* — together with his ruling on where such things belong: *"all
#: events shall have windows, and not hidden in a log where user will not see
#: it."*
M_OVERLAY_NO_MEASUREMENT = _m(
    "M-OVERLAY-NO-MEASUREMENT",
    "This chart has not been measured yet",
    "There is no measurement file beside this chart, so there is nothing to "
    "draw on the patches.\n\n"
    "Read the chart with your instrument and the overlay will fill in as you "
    "go, showing what you measured against the colour each patch was meant to "
    "be.")

# --- PROPOSED: was a strip read twice? (#182, the live check while measuring)
#: Knut, #182 5963903650, question 5, answered "Yes." to the check and to its
#: question as written in 5963737221: *"Strip D looks very like strip C, which
#: you already measured. Did you read strip C again?"* with the buttons
#: *Re-read strip D* / *Keep, it is strip D*. Those words are his approval's;
#: the two lines saying what each button does are ours, so the message waits
#: in §M-PROPOSED. The check: workflow/strip_read_twice.py.
_READ_TWICE_REREAD = "Re-read strip {strip}"
_READ_TWICE_KEEP = "Keep, it is strip {strip}"
#: The third answer, beta 8 (Knut, #182 5969949735: he read strip B on purpose
#: with the reader on A, and the window had no way to say so). Since 4.3.5
#: (Knut, #182 6102031563) the reading is counted and judged as strip B (the
#: engine moves it there, replacing B's earlier reading), and the reader stays
#: on A, which counts as unread until it is read.
_READ_TWICE_WAS = "I read strip {like}"
M_STRIP_READ_TWICE = _m(
    "M-STRIP-READ-TWICE",
    "Was a strip read twice?",
    "Strip {strip} looks very like strip {like}, which you already measured. "
    "Did you read strip {like} again?\n\n"
    "•  Re-read strip {strip}: the reader goes back to strip {strip}. Read it "
    "again and the new reading replaces this one.\n\n"
    "•  I read strip {like}: this reading is counted as strip {like} and "
    "replaces its earlier reading. The reader stays on strip {strip}, which "
    "still has to be measured.\n\n"
    "•  Keep, it is strip {strip}: this reading stays as strip {strip}, and "
    "measuring goes on.",
    approved=False)

#: Basti, 2026-10-21 (Knut's run 1 of 2026-10-20): when strip {strip} had a
#: valid reading before this swipe, "I read strip {like}" gives it that
#: reading back instead of leaving it unread, and the line for that button
#: says so. Shown instead of M-STRIP-READ-TWICE when
#: MeasureManager.earlier_reading_comes_back(strip) is True.
M_STRIP_READ_TWICE_EARLIER = _m(
    "M-STRIP-READ-TWICE-EARLIER",
    "Was a strip read twice?",
    "Strip {strip} looks very like strip {like}, which you already measured. "
    "Did you read strip {like} again?\n\n"
    "•  Re-read strip {strip}: the reader goes back to strip {strip}. Read it "
    "again and the new reading replaces this one.\n\n"
    "•  I read strip {like}: this reading is counted as strip {like} and "
    "replaces its earlier reading. Strip {strip} gets back the reading it "
    "had before this swipe, so nothing of it is lost and it does not have to "
    "be measured again. The reader stays on strip {strip}: to go on with "
    "another strip, click it in the chart.\n\n"
    "•  Keep, it is strip {strip}: this reading stays as strip {strip}, and "
    "measuring goes on.",
    approved=False)

# --- PROPOSED: building from a measurement with patches missing -------------
#: Basti, 2026-10-21: Knut's run 1 ended with Save partial and strip V unread,
#: and Build Profile built from 1917 of 1944 patches without a word. Before a
#: build from a measurement whose chart has patches with no reading, this
#: window names the strips and the count, with Go back and measure (the
#: default, nothing built, the Measure tab) or Build anyway.
#: workflow/incomplete_measurement.py decides; ui/tabs/tab_profile.py shows
#: it. {strips} is the list below, one line per strip.
_BUILD_INCOMPLETE_GO_BACK = "Go back and measure"
_BUILD_INCOMPLETE_STRIP_ALL = "•  Strip {strip}: none of its {total} patches has a reading"
_BUILD_INCOMPLETE_STRIP_SOME = "•  Strip {strip}: {n} of its {total} patches have no reading"
_BUILD_INCOMPLETE_STRIP_ONE = "•  Strip {strip}: 1 of its {total} patches has no reading"
_BUILD_INCOMPLETE_MORE = "•  and {n} more strips"
_BUILD_INCOMPLETE_MORE_ONE = "•  and 1 more strip"
M_BUILD_INCOMPLETE = _m(
    "M-BUILD-INCOMPLETE",
    "Some patches of this chart have no reading",
    "{missing} of the chart's {expected} patches have no reading in this "
    "measurement:\n\n{strips}\n\n"
    "A profile can be built from it, but it would know your printer only from "
    "the {read} patches that were measured. Where readings are missing it has "
    "to fill in the colours from the patches around them, so the profile can "
    "be less accurate there, and nothing would point it out to you later.\n\n"
    "What each button does:\n"
    "•  Go back and measure: nothing is built. ChromIQ takes you to the "
    "Measure tab. Tick “Refine / resume existing measurement (-r)” and press "
    "Continue Measurement: everything you have measured is kept, and you only "
    "need to read the strips listed here.\n"
    "•  Build anyway: the profile is built now from the {read} patches that "
    "have a reading.",
    body_one=(
        "One of the chart's {expected} patches has no reading in this "
        "measurement:\n\n{strips}\n\n"
        "A profile can be built from it, but it would know your printer only "
        "from the {read} patches that were measured. Where a reading is "
        "missing it has to fill in the colour from the patches around it, so "
        "the profile can be less accurate there, and nothing would point it "
        "out to you later.\n\n"
        "What each button does:\n"
        "•  Go back and measure: nothing is built. ChromIQ takes you to the "
        "Measure tab. Tick “Refine / resume existing measurement (-r)” and "
        "press Continue Measurement: everything you have measured is kept, and "
        "you only need to read the strip listed here.\n"
        "•  Build anyway: the profile is built now from the {read} patches "
        "that have a reading."),
    count_key="missing", title_one="One patch of this chart has no reading",
    approved=False)
#: The same for a calibration (Build Profile, Run type = Calibration, "Run
#: printcal"): printcal is what builds from the measurement there.
M_BUILD_INCOMPLETE_CAL = _m(
    "M-BUILD-INCOMPLETE-CAL",
    "Some patches of this chart have no reading",
    "{missing} of the calibration chart's {expected} patches have no reading "
    "in this measurement:\n\n{strips}\n\n"
    "A calibration can be made from it, but it would know your printer's "
    "inks only from the {read} patches that were measured. Where readings "
    "are missing it has to fill in the steps from the patches around them, "
    "so the calibration can be less accurate there, and nothing would point "
    "it out to you later.\n\n"
    "What each button does:\n"
    "•  Go back and measure: nothing is made. ChromIQ takes you to the "
    "Measure tab. Tick “Refine / resume existing measurement (-r)” and press "
    "Continue Measurement: everything you have measured is kept, and you only "
    "need to read the strips listed here.\n"
    "•  Build anyway: the calibration is made now from the {read} patches "
    "that have a reading.",
    body_one=(
        "One of the calibration chart's {expected} patches has no reading in "
        "this measurement:\n\n{strips}\n\n"
        "A calibration can be made from it, but it would know your printer's "
        "inks only from the {read} patches that were measured. Where a reading "
        "is missing it has to fill in the step from the patches around it, so "
        "the calibration can be less accurate there, and nothing would point "
        "it out to you later.\n\n"
        "What each button does:\n"
        "•  Go back and measure: nothing is made. ChromIQ takes you to the "
        "Measure tab. Tick “Refine / resume existing measurement (-r)” and "
        "press Continue Measurement: everything you have measured is kept, and "
        "you only need to read the strip listed here.\n"
        "•  Build anyway: the calibration is made now from the {read} patches "
        "that have a reading."),
    count_key="missing", title_one="One patch of this chart has no reading",
    approved=False)

# --- PROPOSED: the Check & Refine result window (#182, the redesign) -------
#: Knut approved the design on the pictures (#182 5963903650 on 5963737221):
#: two lists, worst first, a reason for each strip listed first, the choice
#: "strips listed first" (the default) / "all strips above your limit"; start
#: over advised only above half of all patches, refinement still offered. The
#: sentences below are the ones the pictures showed, word for word, and a few
#: the pictures needed but did not show (the singulars, a single list, no
#: patch above the limit). Shown is not approved, so they wait in §M-PROPOSED.
#: workflow/refine_plan.py decides; ui/tabs/tab_check_refine.py renders both
#: the window and the saved report from these, so the two say one thing.
_CR_NUMBERS = "Average {de} {avg:.2f}  |  Largest {de} {peak:.2f}"
_CR_OVER_ONE = "1 of {total} patches is above your limit of {de} {limit:.1f}."
_CR_OVER_MANY = ("{n} of {total} patches ({pct}%) are above your limit of "
                 "{de} {limit:.1f}.")
_CR_OVER_NONE = ("No patch is above your limit of {de} {limit:.1f}. Nothing "
                 "needs re-measuring.")
_CR_START_OVER = (
    "<b>More than half of your patches are above your limit ({n} of {total}, "
    "{pct}%).</b> Re-measuring strips is unlikely to fix all of this: printing "
    "and measuring a fresh chart is recommended. You can still re-measure the "
    "strips below first, to rule out reading mistakes. If your limit is very "
    "strict, a higher one may suit this printer better.")
_CR_FIRST_HEAD = (
    "<b>Re-measure these strips first</b> (worst first). Each has a patch that "
    "may have been misread, and a re-read shows whether it was:")
_CR_STRIP = "Strip {strip}"
_CR_WHY_OUTLIER = ("Patch {patch} ({de} {value:.2f}) stands out clearly from "
                   "the rest of this check.")
_CR_WHY_BLEND = (
    "Patch {patch} ({de} {value:.2f}) looks partly like its neighbour "
    "{neighbour}, as if the instrument was moved unevenly. Move it steadily "
    "over strip {strip}.")
_CR_N_IN_STRIP = "{n} patches in this strip are above your limit."
_CR_REST_HEAD_MORE_ONE = (
    "<b>1 more strip has at least one patch above {de} {limit:.1f}</b> "
    "(worst patch, and how many are above):")
_CR_REST_HEAD_MORE_MANY = (
    "<b>{n} more strips have patches above {de} {limit:.1f}</b> "
    "(worst first; worst patch, and how many are above):")
_CR_REST_HEAD_ONE = (
    "<b>1 strip has at least one patch above {de} {limit:.1f}</b> "
    "(worst patch, and how many are above):")
_CR_REST_HEAD_MANY = (
    "<b>{n} strips have patches above {de} {limit:.1f}</b> "
    "(worst first; worst patch, and how many are above):")
_CR_CHOICE_FIRST_ONE = "Re-measure the strip listed first"
_CR_CHOICE_FIRST_MANY = "Re-measure the {n} strips listed first"
_CR_CHOICE_ALL = "Re-measure all {n} strips above your limit"
_CR_CHOICE_BOTH = "Re-measure both strips above your limit"
_CR_ORDER = ("The guide takes you through the chosen strips in chart order "
             "(A, B, C ...), the order the instrument reads them in.")
M_CR_STRIPS = _m(
    "M-CR-STRIPS",
    "Re-measure these strips first",
    "\n".join((_CR_NUMBERS, _CR_OVER_ONE, _CR_OVER_MANY, _CR_OVER_NONE,
               _CR_FIRST_HEAD, _CR_STRIP, _CR_WHY_OUTLIER, _CR_WHY_BLEND,
               _CR_N_IN_STRIP, _CR_REST_HEAD_MORE_ONE, _CR_REST_HEAD_MORE_MANY,
               _CR_REST_HEAD_ONE, _CR_REST_HEAD_MANY, _CR_CHOICE_FIRST_ONE,
               _CR_CHOICE_FIRST_MANY,
               _CR_CHOICE_ALL, _CR_CHOICE_BOTH, _CR_ORDER)),
    approved=False)
M_CR_START_OVER = _m(
    "M-CR-START-OVER",
    "More than half of your patches are above your limit",
    _CR_START_OVER,
    approved=False)
#: Knut, 5963903650 Q6, "OK" to this text as the pictures showed it. It
#: describes what ArgyllCMS targen -c does (patches spread evenly by how
#: colours look, not aimed at the colours that measured badly), so it is never
#: "recommended" as a fix. Used by Check & Refine and by Profile Built.
_CR_PRECOND = (
    "<b>Use as pre-conditioning profile</b>: start a new chart whose patches "
    "are spread evenly by how colours look on this printer and paper, using "
    "this profile as a guide, instead of evenly by RGB numbers. This often "
    "gives a better second profile. It does not aim the new patches at the "
    "colours that measured badly here, so it does not replace re-measuring. "
    "This profile and its measurements stay in their own run folder.")
M_CR_PRECONDITIONING = _m(
    "M-CR-PRECONDITIONING",
    "Use as pre-conditioning profile",
    _CR_PRECOND,
    approved=False)

# --- PROPOSED: Check & Refine on a verification measurement (4.3.10) -------
#: Knut's report, Basti's ruling of 2026-10-22: in Run type Verification the
#: tab checks the run's profile against the dated verification measurement.
#: That is a check against an independent print, not against the profile's
#: own build data, so the result window says so first, and it offers only
#: what fits a verification: no pre-conditioning, no install, and "Guide me"
#: re-reads strips of the VERIFICATION. {guide} is that button's label.
M_CR_VERIFICATION = _m(
    "M-CR-VERIFICATION",
    "Checked against a verification print",
    "This check compares the profile with a verification measurement: a "
    "chart that was printed and measured after the profile was built, so the "
    "profile has never seen these readings. For every patch, the check takes "
    "the RGB values that were sent to the printer, works out through the "
    "profile the colour they should give, and compares it with the colour "
    "that was measured. So the figures show how well the profile describes "
    "your printer and paper on the day of this print, not how closely it "
    "fits the data it was built from. They are usually somewhat higher than "
    "a check of the profiling measurement.\n\n"
    "{guide}: takes you to the Measure tab with this verification selected "
    "and guides you through re-reading the strips listed here. The new "
    "readings replace the old ones of those strips in this verification "
    "measurement, so you can run the check again afterwards. The profile "
    "itself is not changed, and nothing is added to the profiling run.",
    approved=False)

#: The same window when the verification cannot be re-read from here: it
#: belongs to no project that is open (browsed to, or checked in place), so
#: the Measure tab cannot be pointed at it safely. {run} and {date} name it,
#: {resume} is the Measure tab's "Refine / resume" box, as it is labelled.
M_CR_VERIFICATION_BY_HAND = _m(
    "M-CR-VERIFICATION-BY-HAND",
    "Checked against a verification print",
    "This check compares the profile with a verification measurement: a "
    "chart that was printed and measured after the profile was built, so the "
    "profile has never seen these readings. For every patch, the check takes "
    "the RGB values that were sent to the printer, works out through the "
    "profile the colour they should give, and compares it with the colour "
    "that was measured. So the figures show how well the profile describes "
    "your printer and paper on the day of this print, not how closely it "
    "fits the data it was built from. They are usually somewhat higher than "
    "a check of the profiling measurement.\n\n"
    "To re-read the strips listed here, open the project this verification "
    "belongs to and choose {run}, Run type Verification and the date {date} "
    "in the bar above the tabs. Then tick \u201c{resume}\u201d on the Measure "
    "tab, start the measurement and read those strips again. The profile "
    "itself is not changed.",
    approved=False)


# --- PROPOSED: after a read, the next strip/patch is not the unread one ---
#: Knut, #182 5958921500, Q2, and the text is his: *"If strips still unread,
#: then re-reading a read strip should not jump to next unread, but instead ask
#: with a popup that appears only one time per started measurement … 'Some
#: patches / strips are still not read. What do you want to do? 1. Continue to
#: next: position to read jumps to next patch / strip from current position,
#: even if previously measured. 2. Jump to unread: position to read jumps to
#: closest unread patch / strip to complete the measurement.'"* His own words
#: went through §M-PROPOSED and were APPROVED by Knut, 2026-10-03 (5962907586).
#: Two variants because the unit differs: strip mode and patch-by-patch.
M_UNREAD_NEXT_OR_JUMP_STRIP = _m(
    "M-UNREAD-NEXT-OR-JUMP-STRIP",
    "Some patches are still not read",
    "{n} patches on this chart have no reading yet. What would you like to do "
    "next?\n\n"
    "•  Continue to next: the reader moves to the strip after the one you "
    "have just read, even if that strip was measured before.\n\n"
    "•  Jump to unread: the reader moves forward to the next strip that "
    "still has patches without a reading (after the last strip it carries "
    "on from the first), so you can complete the measurement.\n\n"
    "ChromIQ asks once. Your choice stays for the rest of this measurement, "
    "and f, b, n or a click on the preview still take you anywhere.",
    approved=True,
    count_key="n",
    title_one="One patch is still not read",
    body_one=
    "One patch on this chart has no reading yet. What would you like to do "
    "next?\n\n"
    "•  Continue to next: the reader moves to the strip after the one you "
    "have just read, even if that strip was measured before.\n\n"
    "•  Jump to unread: the reader moves forward to the strip that still "
    "has a patch without a reading (after the last strip it carries on "
    "from the first), so you can complete the measurement.\n\n"
    "ChromIQ asks once. Your choice stays for the rest of this measurement, "
    "and f, b, n or a click on the preview still take you anywhere.")

M_UNREAD_NEXT_OR_JUMP_PATCH = _m(
    "M-UNREAD-NEXT-OR-JUMP-PATCH",
    "Some patches are still not read",
    "{n} patches on this chart have no reading yet. What would you like to do "
    "next?\n\n"
    "•  Continue to next: the reader moves to the patch after the one you "
    "have just read, even if that patch was measured before.\n\n"
    "•  Jump to unread: the reader moves forward to the next patch that has "
    "no reading yet (after the last patch it carries on from the first), so "
    "you can complete the measurement.\n\n"
    "ChromIQ asks once. Your choice stays for the rest of this measurement, "
    "and f, b, n or a click on the preview still take you anywhere.",
    approved=True,
    count_key="n",
    title_one="One patch is still not read",
    body_one=
    "One patch on this chart has no reading yet. What would you like to do "
    "next?\n\n"
    "•  Continue to next: the reader moves to the patch after the one you "
    "have just read, even if that patch was measured before.\n\n"
    "•  Jump to unread: the reader moves forward to the patch that has no "
    "reading yet (after the last patch it carries on from the first), so "
    "you can complete the measurement.\n\n"
    "ChromIQ asks once. Your choice stays for the rest of this measurement, "
    "and f, b, n or a click on the preview still take you anywhere.")


#: APPROVED by Knut 2026-10-15, #182 6181524471 (#156). Knut: *"the 'All Strips Read' message comes, despite that
#: the progress percentage shows 97.1% … This message must come only when all
#: patches are read."* Suppressing the finished message while patches are
#: unread is the bug fix and is in the code; the window that says so is new
#: wording, shown while it waits in §M-PROPOSED (since 4.3.5 beta 5; before,
#: only a count went to the log).
M_ALL_STRIPS_PATCHES_LEFT = _m(
    "M-ALL-STRIPS-PATCHES-LEFT",
    # Not "Some patches are still unread" (4.3.5 beta 5 regression review):
    # one word from the approved navigation question "Some patches are still
    # not read" (M-UNREAD-NEXT-OR-JUMP-*), which asks something else. This one
    # stands in for "All Strips Read", and its headline says how it differs.
    "All strips are read, but some patches are not",
    "Every strip has been read, but {n} patches still have no reading. "
    "Everything you have read so far is safe.\n\n"
    "This usually happens when some patches were read one at a time in "
    "“Patch-by-patch mode” and a few were stepped over.\n\n"
    "To finish them, start measuring again with “Patch-by-patch mode” ticked "
    "and “Refine / resume existing measurement (-r)” ticked. ChromIQ picks up where "
    "the readings stop, so you only measure the patches that are still missing "
    "rather than the whole chart again.\n\n"
    "•  Re-read Individual Strips: stay in this session and read a strip "
    "again now. Use “f” and “b” to move between strips, “n” to jump to the next "
    "unread one, and “d” when you are done.\n\n"
    "•  Close: finish here. ChromIQ asks whether to keep what you have "
    "measured so far, so nothing is decided behind your back.",
    approved=True,   # Knut, 2026-10-15 (#182 6181524471): "All the messages are otherwise approved"
    count_key="n",
    title_one="All strips are read, but one patch is not",
    body_one=
    "Every strip has been read, but one patch still has no reading. "
    "Everything you have read so far is safe.\n\n"
    "This usually happens when some patches were read one at a time in "
    "“Patch-by-patch mode” and one was stepped over.\n\n"
    "To finish it, start measuring again with “Patch-by-patch mode” ticked "
    "and “Refine / resume existing measurement (-r)” ticked. ChromIQ picks up where "
    "the readings stop, so you only measure the patch that is still missing "
    "rather than the whole chart again.\n\n"
    "•  Re-read Individual Strips: stay in this session and read a strip "
    "again now. Use “f” and “b” to move between strips, “n” to jump to the next "
    "unread one, and “d” when you are done.\n\n"
    "•  Close: finish here. ChromIQ asks whether to keep what you have "
    "measured so far, so nothing is decided behind your back.")

#: APPROVED by Knut 2026-10-15, #182 6181524471 (4.3.5 beta 5 regression review). M-END says the session's
#: readings "are not in your measurement file yet", which is true of stock
#: chartread (it writes on a clean exit) and not of ChromIQ's engine, which
#: writes the file after every strip it accepts. Shown instead of M-END's body
#: once the session has changed the file on disk; the window, its headline
#: and its buttons are M-END's. {kept} is M-END's approved sentence about the
#: previous measurement (with its paragraph break), or nothing.
M_END_WRITTEN = _m(
    "M-END-WRITTEN",
    "Keep what you have measured so far?",
    "You have read {n} patches in this session. ChromIQ's engine has already "
    "written them into your measurement file.\n\n"
    "What each button does:\n\n"
    "•  Save and stop: keeps them in this run's measurement file and ends the "
    "session. You can carry on later with “Refine / resume existing "
    "measurement (-r)”, reading only the strips or patches that are still "
    "missing.\n\n"
    "•  Discard and stop: ends the session and keeps nothing from it. The "
    "file this session wrote is moved to an “old” folder, never "
    "deleted.{kept}\n\n"
    "•  Keep measuring: closes this window and carries on where you were.",
    approved=True,   # Knut, 2026-10-15 (#182 6181524471): "All the messages are otherwise approved"
    count_key="n",
    body_one=
    "You have read 1 patch in this session. ChromIQ's engine has already "
    "written it into your measurement file.\n\n"
    "What each button does:\n\n"
    "•  Save and stop: keeps it in this run's measurement file and ends the "
    "session. You can carry on later with “Refine / resume existing "
    "measurement (-r)”, reading only the strips or patches that are still "
    "missing.\n\n"
    "•  Discard and stop: ends the session and keeps nothing from it. The "
    "file this session wrote is moved to an “old” folder, never "
    "deleted.{kept}\n\n"
    "•  Keep measuring: closes this window and carries on where you were.")

#: PROPOSED (#148). Asked for by Knut, 2026-08-14: *"there should be a defined
#: and approved instrument error message in the design specification for this
#: error, is there not? I think there should be a warning message so the user
#: knows."* He is right that there is none — the fallback is announced only in
#: the measurement log, which is easy to miss mid-measurement.
#:
#: Revised for 4.3.5 beta 7 (Knut, #182 6181524471): the sentence about
#: doubled beeps is gone, and the window lists what does not work while stock
#: chartread measures, each point taken from the code, not assumed:
#:
#: * sounds: `core.sound.SoundManager.play` drops every per-reading sound
#:   while `_reading_engine` is False, which `TabMeasure.
#:   _silence_for_stock_chartread` sets on the fallback;
#: * reading speed: `_report_strip_pace` needs `scan_started` and
#:   `strip_measured`, which only `MeasureManager._handle_engine_line` emits;
#: * the preview's measured colours, outlines (patch error limit, neighbour
#:   check), hover values and the next patch's highlight: `_on_strip_measured`,
#:   `_on_patch_measured` and `_on_patch_ready`, the same engine-only signals;
#: * "Was a strip read twice?": `strip_read_twice`, engine only;
#: * a re-read confirming a patch (yellow): `patch_flags.FlagJudge.judge` lets only a
#:   live reading confirm, and stock chartread hands over no reading until
#:   its file is written (review of beta 7);
#: * "Continue to next / Jump to unread" (M-UNREAD-NEXT-OR-JUMP):
#:   `_after_a_read` returns at once unless the engine is active;
#:   chartread moves on by itself (review of beta 7);
#: * (not the progress: since 4.3.5 beta 7 stock chartread's accepted reads
#:   are counted too, `stock_strip_read` / `stock_patch_read`);
#: * saving after every strip: the engine's `.ti3` autosave
#:   (`readings_saved`); stock chartread writes on a clean ending only;
#: * the Wrong Strip Read and unexpected-reading windows: raised from the
#:   engine's typed events; stock chartread's own prompts reach the log only
#:   (the stock parser raises neither window; it reads "very unexpected
#:   response" only to count a strip kept there);
#: * Calibrate / K (`can_calibrate_on_request`) and a click on the preview
#:   (`_on_preview_strip_clicked`, `_on_preview_patch_clicked`): engine only.
M_ENGINE_FELL_BACK = _m(
    "M-ENGINE-FELL-BACK",
    "Measuring with ArgyllCMS instead",
    "ChromIQ's own measuring engine could not use your instrument this time, "
    "so the measurement has been started again using ArgyllCMS's chartread. "
    "Carry on measuring as you normally would: nothing you have already read "
    "is lost.\n\n"
    "Until this measurement ends, these ChromIQ features do not work:\n\n"
    "•  ChromIQ's sounds for each reading are silent. The beeps you hear come "
    "from ArgyllCMS.\n"
    "•  There is no reading speed check.\n"
    "•  The preview shows no measured colours, no red, yellow or green "
    "outlines (patch error limit and neighbour check) and no values on hover. "
    "Patch by patch, it does not highlight the next patch.\n"
    "•  “Was a strip read twice?” is not asked.\n"
    "•  A patch you read again in this measurement is not marked as "
    "confirmed (yellow), even when the reading comes back the same.\n"
    "•  After you read a strip or patch again, ChromIQ does not ask whether "
    "to carry on with the next one or jump to one that is still unread: "
    "ArgyllCMS decides where to go next.\n"
    "•  Your readings are saved only when the measurement ends, not after "
    "every strip.\n"
    "•  A wrong strip or a very unexpected reading is not shown in a window: "
    "ArgyllCMS asks about it in the output field below. Answer with the key it "
    "names there.\n"
    "•  Calibrate (the K key) and clicking a strip or patch in the preview to "
    "go to it are not available.\n\n"
    "Reason: {reason}", approved=True)   # Knut, 2026-10-15 (#182 6191537939): "message accepted"

# --- PROPOSED: a strip or patch pattern the readers cannot use -----------
#: Forum report, 2026-10-03: the strip pattern "0-9" made a 14-strip chart
#: that neither ArgyllCMS chartread nor ChromIQ's engine could read, because
#: ChromIQ printed "10", "11" ... while Argyll's "0-9" stops at 9. Create Chart
#: now refuses such a pair for a NEW layout: the box turns red, this sentence
#: stands under the preview, and Generate Chart is unavailable. {reason} is
#: one sentence from `workflow.layout_engine.alphix.check_patterns`. Not a
#: window: it changes on every keystroke.
M_CHART_PATTERN_REFUSED = _m(
    "M-CHART-PATTERN-REFUSED",
    "This strip or patch pattern cannot be used",
    "{reason} Generate Chart stays unavailable until the pattern is changed.",
    approved=False)

# --- PROPOSED: a printed chart whose locations its patterns cannot read ----
#: The same fault seen from the Measure tab, on a sheet already printed with
#: such a pair. Checked before any reader starts
#: (`alphix.chart_locations_problem`), because both readers parse the
#: locations the same way and the fallback to stock chartread could only fail
#: a second time. {detail} names the first location that does not fit.
M_CHART_LOCATIONS_UNREADABLE = _m(
    "M-CHART-LOCATIONS-UNREADABLE",
    "This chart cannot be measured",
    "This chart's patch locations do not fit its strip and patch patterns: "
    "{detail}.\n\n"
    "ArgyllCMS chartread would refuse the chart before the first patch, or "
    "file the readings under the wrong patches, and ChromIQ's own measuring "
    "engine reads it the same way. So ChromIQ has not started a measurement, "
    "and nothing has been changed.\n\n"
    "The chart was laid out with a strip or patch pattern that ArgyllCMS "
    "reads differently from the labels printed on the sheet. To measure, "
    "generate the chart again with the default patterns (A-Z, A-Z for "
    "strips and 0-9,@-9,@-9;1-999 for patches) and print it again.",
    approved=False)

# --- PROPOSED: a sheet only ChromIQ's engine can read, on stock chartread ----
#: Knut, #182 5965589190 Q2: a sheet printed with ChromIQ's labels from
#: before 4.3.3-beta.7 is read by ChromIQ's own engine as printed, and a user
#: of ArgyllCMS chartread is told plainly that chartread cannot read it.
M_CHART_LEGACY_STOCK = _m(
    "M-CHART-LEGACY-STOCK",
    "ArgyllCMS chartread cannot read this chart",
    "This chart's patch locations do not fit its strip and patch patterns: "
    "{detail}.\n\n"
    "The labels were printed by an earlier version of ChromIQ, and ArgyllCMS "
    "chartread reads them differently from the sheet, so it would refuse the "
    "chart or file the readings under the wrong patches. ChromIQ's own "
    "measuring engine reads the labels as they are printed.\n\n"
    "Right now, “ChromIQ chart-reading engine” in Preferences → Measurement "
    "is switched off, so ArgyllCMS chartread reads your charts. Switch it on "
    "and this chart measures normally. Nothing has been started or changed.",
    approved=False)

# --- PROPOSED: that sheet's engine run ended, and there is no second reader ---
M_CHART_LEGACY_ENDED = _m(
    "M-CHART-LEGACY-ENDED",
    "The measurement stopped",
    "Reading this chart has stopped before it finished.\n\n"
    "This chart's labels were printed by an earlier version of ChromIQ in a "
    "way ArgyllCMS chartread cannot read, so there is no second reader to "
    "try, and ChromIQ has not started it.\n\n"
    "Nothing you have already measured is lost: every patch that was read is "
    "on disk, and you can carry on from it by ticking “Refine / resume "
    "existing measurement (-r)” before you press Start again.\n\n"
    "What went wrong: {reason}",
    approved=False)

# --- PROPOSED: the engine could not save the readings (M3) ----------------
#: jctay's Windows log, 2026-10-20: the engine's save after an accepted strip
#: failed ({"event":"error","kind":"autosave_rename"}) and nobody was told.
#: The engine now replaces the file in one step and retries for about a
#: second; when even that fails it keeps the temporary file, which holds every
#: accepted strip, and says so. Shown in the Measure log (the session goes on,
#: so no window interrupts the reading). {name} is the measurement's file
#: name, {temp} the kept temporary file, {code} the system's error number.
M_AUTOSAVE_NOT_SAVED = _m(
    "M-AUTOSAVE-NOT-SAVED",
    "The readings could not be saved",
    "ChromIQ could not save the readings to {name} (error {code}). Nothing "
    "is lost: every strip read so far is kept in {temp}, ChromIQ tries again "
    "after the next strip, and resuming this measurement uses that file.",
    approved=False)

# --- PROPOSED: the line under the chart while a save has failed (M3) ------
#: Basti, 2026-10-21: when the engine's automatic save fails
#: (M-AUTOSAVE-NOT-SAVED, in the log), the line under the chart that says
#: "Auto-save on, every strip is written to disk the moment it is accepted"
#: is not true any more, and it is where the person is looking. It turns into
#: this warning, and goes back to the normal line after the next save that
#: works (the engine's "saved" event). The title is the line's first words,
#: for the catalogue; the line shows the body.
M_AUTOSAVE_RETRYING = _m(
    "M-AUTOSAVE-RETRYING",
    "Auto-save did not work, ChromIQ tries again",
    "⚠  Auto-save did not work: the latest readings could not be written "
    "to the measurement file. Nothing is lost. Every strip read so far is "
    "kept in a temporary file beside it, and ChromIQ tries to save again "
    "after the next strip, so you can keep measuring. If this line stays, "
    "another program (a virus scanner or a cloud sync folder, for example) "
    "may be holding the file; the log on this tab names it.",
    approved=False)

# --- PROPOSED: no instrument is connected at all -------------------------
#: Knut, #182 5969949735 (beta 7): when ChromIQ refuses to start because no
#: instrument is attached (the only serial port is the computer's own, see
#: core/instrument_port.py), the window came after about one second and still
#: said the instrument "has not replied for 5 seconds" and suggested turning
#: off "Faster instrument connection". Asked whether that case should be
#: reworded, he answered "yes". Nothing was asked of an instrument here and
#: the shortcut has nothing to do with it, so this variant says only what is
#: true: none is connected, connect it, press Start again. M-NO-INSTRUMENT and
#: M-NO-INSTRUMENT-FAST stay as they are for the case where a reader really
#: did wait for an instrument that did not answer.
M_NO_INSTRUMENT_NONE = _m(
    "M-NO-INSTRUMENT-NONE",
    "No Instrument Connected",
    "ChromIQ cannot find a measuring instrument connected to this computer, "
    "so the measurement has not started.\n\n"
    "Connect your instrument with its USB cable, give the computer a moment "
    "to recognise it, and press Start again.\n\n"
    "Nothing has been lost: any measurement you already had is kept exactly "
    "as it was.",
    # Approved in full by Knut, #182 5979780372 ("all are ok", question 1 of
    # 5979436912).
    approved=True)

M_NO_INSTRUMENT_FAST = _m(
    "M-NO-INSTRUMENT-FAST",
    "No Instrument Found",
    "ChromIQ has started the measurement and asked your instrument to wake "
    "up, and it has not replied for {n} seconds. A working instrument answers "
    "almost at once, so something is in the way.\n\n"
    "This is nearly always the connection rather than anything you did. Try "
    "these in order:\n\n"
    "•  Unplug the instrument's USB cable and plug it back in.\n"
    "•  Use a different USB port, and plug straight into the computer rather "
    "than through a hub.\n"
    "•  Close anything else that may be holding the instrument: another "
    "profiling program, or a virtual machine.\n\n"
    "One more thing is worth trying, and it is the likeliest cause on an "
    "older computer. ChromIQ is using a shortcut called “Faster instrument "
    "connection”: it skips the ports an instrument is never plugged into, so "
    "the calibration prompt appears sooner. On some computers that shortcut "
    "is what stops the instrument being found at all. The button below turns "
    "it off straight away. Start the measurement again afterwards, and "
    "your instrument will very likely be found. Nothing else about your "
    "measurements changes, and you can switch it back on whenever you like "
    "in Preferences ▸ Measurement, where it is called “Faster instrument "
    "connection”.\n\n"
    "Nothing has been lost. The measurement you already had is put back "
    "exactly as it was if this session ends without reading anything, and you "
    "can keep waiting instead if you would rather.",
    approved=False)


# --- PROPOSED: the typed project name that already exists ------------------
# Knut, 2026-08-27: *"if I name project name 'test' which also exists
# before … there is no warning message that this project already exists, with
# choice to overwrite or cancel, and message to change to a different name …
# Nothing shall ever be lost and user shall always be notified if there is a
# risk of overwriting a project."*
#
# NO SPECIFICATION COVERS THIS. §4 governs what a RUN holds; nothing governs
# which PROJECT a typed name lands on. Until now nothing did: typing the name
# of a project you already have adopted it in silence, and the build went into
# its current run. The window below is new behaviour and new text, so it waits
# here for approval — see §M-PROPOSED and §S4 in the design document.
M_PROJECT_EXISTS = _m(
    "M-PROJECT-EXISTS",
    "There is already a project called \u201c{name}\u201d",
    "ChromIQ found it here:\n{folder}\n\nThat name is already taken, so building now would carry on inside that project rather than start a new one. A project keeps its work in runs, and each run holds one finished profile. This one has {runs}.{cal}\n\nYou can choose below which run the new chart goes into. {chosen} holds:\n\n{holds}\n\nNothing has been changed yet. Choose what you would like to do:\n\n•  Continue this project: the new chart is made in the run named in the box below. Anything that chart replaces is moved to that run’s “old” folder first, with today’s date on it, so you can always get it back. Choosing a new run adds a fresh, empty one and leaves everything already in the project exactly as it is.\n\n•  Replace it: everything the project holds now is moved into its own “old” folder, with today’s date, and a new, empty project of the same name is started. Nothing is deleted, and ChromIQ asks you to confirm before it does it.\n\n•  Use a different name: nothing is touched, and ChromIQ takes you back to the name box so you can type another one.\n\n•  Cancel: stops here and changes nothing.",
    approved=False)

# --- PROPOSED (#182 K26, Knut 2026-09-23): a project whose folder is not
# called what its files are called ---------------------------------------------
#
# Knut, 5792484060 (Q5): *"If a project is opened where the root project folder
# is different than the defined name in 'Printer profile project name' field,
# then the user should be given the option, with a popup window, to rename the
# project. This interface and function should already exist and just has to
# be modified a tiny bit to allow this case."* The window is the existing
# rename chooser (`TargetChangeDialog`); its heading and introduction for this
# case are new wording and wait here. {folder} is the folder as it is on disk,
# {name} the name its files and project.json carry, {new} what the project
# becomes (the name the "Printer profile project name" field shows).
M_PROJECT_FOLDER_RENAMED = _m(
    "M-PROJECT-FOLDER-RENAMED",
    "This project's folder is called \u201c{folder}\u201d, but its files are "
    "named \u201c{name}\u201d",
    "ChromIQ finds a project's charts, measurements, profiles and reports by "
    "the name of its folder, so until the two match it finds none of them. "
    "This happens when a project folder is copied, duplicated or renamed "
    "outside ChromIQ.\n\n"
    "\u2022  Rename the project to \u201c{new}\u201d: every file that carries "
    "the name \u201c{name}\u201d is renamed to carry \u201c{new}\u201d, and "
    "the folder too when its name has a space or a character a file name "
    "cannot carry. Nothing is deleted.{built}\n\n"
    "\u2022  Choose another name: you type the name the project is to have, "
    "and its folder and files are renamed to it in the same way.\n\n"
    "\u2022  Cancel: nothing is changed, and the project is closed.",
    approved=True)

#: #182, Knut 5794078008: the window offers exactly three choices, each
#: explained by a bullet in its text, and no "Leave it as it is". ``{built}``
#: in the body is empty, or this sentence (with a space before it) when a
#: run of the project has a built profile, which is still offered the rename
#: ("Yes", same comment).
_FOLDER_RENAMED_BUILT = ("A profile already built keeps the name written "
                         "inside it, \u201c{name}\u201d, which is what "
                         "ColorSync Utility and other programs show.")
#: The three buttons, in the order the bullets name them.
_FOLDER_RENAMED_RENAME = "Rename the project to \u201c{new}\u201d"
_FOLDER_RENAMED_OTHER = "Choose another name\u2026"
_FOLDER_RENAMED_CANCEL = "Cancel"
#: The name window's line when "Choose another name" opens it (the existing
#: project-name window, `name_prompt.ask_for_project_name`).
_FOLDER_RENAMED_NAME_BODY = (
    "Type the name this project is to have. Its folder, and every file that "
    "carries the name \u201c{name}\u201d, are renamed to it.")


def folder_renamed_texts(*, folder: str, name: str, new: str,
                         built: bool) -> dict:
    """Every piece of text of the folder-renamed window, rendered (#182,
    Knut 5794078008): ``title``, ``body``, the three buttons ``rename``,
    ``other``, ``cancel``, and ``name_body`` for the name window."""
    extra = (" " + tr(_FOLDER_RENAMED_BUILT).format(name=name)) if built \
        else ""
    title, body = M_PROJECT_FOLDER_RENAMED.render(
        folder=folder, name=name, new=new, built=extra)
    return {"title": title, "body": body,
            "rename": tr(_FOLDER_RENAMED_RENAME).format(new=new),
            "other": tr(_FOLDER_RENAMED_OTHER),
            "cancel": tr(_FOLDER_RENAMED_CANCEL),
            "name_body": tr(_FOLDER_RENAMED_NAME_BODY).format(name=name)}

#: …and the window for when that rename cannot be done.
M_PROJECT_FOLDER_RENAME_FAILED = _m(
    "M-PROJECT-FOLDER-RENAME-FAILED",
    "The project could not be renamed",
    "ChromIQ could not rename the project \u201c{name}\u201d to "
    "\u201c{new}\u201d.\n\n"
    "What went wrong: {error}\n\n"
    "Nothing was changed, and the project is open as it was. Its files still "
    "carry the name \u201c{name}\u201d, so ChromIQ does not find them in the "
    "folder \u201c{folder}\u201d.",
    approved=True)

#: What M-PROJECT-FOLDER-RENAME-FAILED says went wrong, in words (#182 beta
#: 38, F6). The window printed the exception, which for the commonest cause
#: (the new name is taken) was a bare path. Each is its own module constant,
#: because the extractor resolves ``tr(NAME)`` only for those.
_RENAME_WHY_TAKEN = ("A folder called \u201c{name}\u201d is already there, "
                     "beside this one.")
_RENAME_WHY_NOT_ALLOWED = ("ChromIQ is not allowed to change this folder or "
                           "the files in it.")
_RENAME_WHY_GONE = ("A file of the project was no longer where ChromIQ "
                    "expected it.")
_RENAME_WHY_OTHER = "The system refused it ({reason})."


def rename_failure_reason(exc: BaseException) -> str:
    """The ``{error}`` of M-PROJECT-FOLDER-RENAME-FAILED for *exc*: a plain
    sentence, never a bare path (#182 beta 38, F6)."""
    from pathlib import Path as _P
    reason = getattr(exc, "reason", None)
    if isinstance(reason, str) and reason:
        return reason                        # already a sentence (tr'd)
    if isinstance(exc, FileExistsError):
        where = (getattr(exc, "filename", None)
                 or (exc.args[0] if exc.args else ""))
        name = _P(str(where)).name
        return tr(_RENAME_WHY_TAKEN).format(name=name)
    if isinstance(exc, PermissionError):
        return tr(_RENAME_WHY_NOT_ALLOWED)
    if isinstance(exc, FileNotFoundError):
        return tr(_RENAME_WHY_GONE)
    why = (getattr(exc, "strerror", None) or type(exc).__name__)
    return tr(_RENAME_WHY_OTHER).format(reason=why)

#: The one sentence M-PROJECT-EXISTS uses to say what is already in there. It
#: is a FRAGMENT of that message rather than a message of its own, and every
#: form it can take is written out in §M-PROPOSED so a reviewer sees all of
#: them. The parts live here, in the catalogue, so the tab holds no prose —
#: and each is its own module constant, because the extractor resolves
#: ``tr(NAME)`` only for those (a dict of them would ship untranslated).
_HOLDS_NOTHING = "•  nothing yet: no chart, no measurement and no profile"
_HOLDS_CHART = "a chart"
_HOLDS_MEASUREMENT = "a measurement"
_HOLDS_PROFILE = "a built profile"
_HOLDS_VERIFICATION_ONE = "one dated verification check"
_HOLDS_VERIFICATION_MANY = "{n} dated verification checks"
#: A calibration belongs to the PROJECT, not to one run — it lives in `cal/`
#: and every run shares it. A project holding only a calibration used to read
#: as empty, so no window appeared and a build could replace it in silence.
#:
#: AND IT IS NOT A LINE OF `{holds}`. Listing it under "A new run holds:" said
#: something plainly false about a run that does not exist yet. It is a fact
#: about the PROJECT, so it goes in the sentence about the project.
_ALSO_CALIBRATION = "It also has a calibration of its own, shared by every run."
#: The ``{runs}`` fragment of M-PROJECT-EXISTS, and the ``{chosen}`` one. Both
#: live here rather than in the tab, so every sentence the window can show is
#: written down in one reviewable place.
_RUNS_ONE = "one run"
_RUNS_MANY = "{n} runs"
_RUNS_MANY_SOME_USED = "{n} runs, {f} of them with work in them"
_RUNS_MANY_ONE_USED = "{n} runs, one of them with work in it"
_CHOSEN_NEW = "A new run"


def runs_phrase(total: int, finished: int) -> str:
    """The ``{runs}`` fragment: how many runs this project has, and how many of
    them hold anything. Count-aware, per the house rule."""
    if total <= 1:
        return tr(_RUNS_ONE)
    if finished == 1 and total > 1:
        return tr(_RUNS_MANY_ONE_USED).format(n=total)
    if finished and finished < total:
        return tr(_RUNS_MANY_SOME_USED).format(n=total, f=finished)
    return tr(_RUNS_MANY).format(n=total)


def chosen_phrase(run_label: "str | None") -> str:
    """The ``{chosen}`` fragment: the run the picker is on, or a new one."""
    if not run_label:
        return tr(_CHOSEN_NEW)
    # Already translated by the caller ("Run 1"); wrapping it again would only
    # create a `tr("{run}")` key that means nothing to a translator.
    return run_label


def calibration_phrase(calibration: bool) -> str:
    """The ``{cal}`` fragment of :data:`M_PROJECT_EXISTS` — empty, or the one
    sentence saying the project has a calibration of its own."""
    return (" " + tr(_ALSO_CALIBRATION)) if calibration else ""


def holds_phrase(run: str, *, chart: bool = False, measurement: bool = False,
                 profile: bool = False, verifications: int = 0) -> str:
    """The ``{holds}`` sentence of :data:`M_PROJECT_EXISTS`.

    A LIST, NOT A SENTENCE, deliberately: joining the parts with commas and a
    final "and" would need the comma and the conjunction themselves to be
    translatable, and word order differs enough between the thirteen languages
    that the result would be wrong somewhere. One bullet per thing is right
    everywhere. Count-aware, per the house rule \u2014 "1 dated verification
    checks" never reaches a user.
    """
    items = []
    if chart:
        items.append(tr(_HOLDS_CHART))
    if measurement:
        items.append(tr(_HOLDS_MEASUREMENT))
    if profile:
        items.append(tr(_HOLDS_PROFILE))
    if verifications == 1:
        items.append(tr(_HOLDS_VERIFICATION_ONE))
    elif verifications > 1:
        items.append(tr(_HOLDS_VERIFICATION_MANY).format(n=verifications))
    if not items:
        return tr(_HOLDS_NOTHING)
    return "\n".join(f"\u2022  {i}" for i in items)


# --- PROPOSED: are you sure you want to replace the whole project? ----------
# Basti, 2026-08-27: "Keep it but require a second confirmation". Three of the
# six data-loss faults found in the first implementation were about this one
# button, and it is the only control in the app that clears a whole project from
# the Create Chart tab. So it is never one click away from a window somebody
# opened by accident.
M_PROJECT_REPLACE_CONFIRM = _m(
    "M-PROJECT-REPLACE-CONFIRM",
    "Start \u201c{name}\u201d again from empty?",
    "Everything this project holds is about to be moved into its own “old” folder, with today’s date on it:\n\n{folder}\n\nNothing is deleted. That “old” folder stays inside the project, so you can open it at any time and take anything back out of it: the charts, the measurements, the profiles, all of it.\n\nAfter that, a new and completely empty project of the same name is started in the same place, and your new chart is made in its first run.\n\nIf what you wanted was to ADD to this project rather than start it again, go back and choose “Continue this project” instead. That leaves everything where it is.",
    approved=False)

# --- APPROVED (Basti, 2026-10-11): installing over a profile of the same name
#: Knut, #182 6102031563, answer 3 ("Installing replaces an installed profile
#: of the same name without asking. Should ChromIQ ask first?"): "Yes. Ask if
#: user wants to replace existing or cancel to rename the profile before
#: trying to install it again." Every Install button asks through
#: ui/install_profile.ask_install_path; the window's design (an editable
#: name, Replace / Install, Cancel) and these words are Basti's, 2026-10-11.
_INSTALL_REPLACE = "Replace"
_INSTALL_INSTALL = "Install"
M_PROFILE_INSTALL_REPLACE = _m(
    "M-PROFILE-INSTALL-REPLACE",
    "A profile with this name is already installed",
    "Keep the name to replace the installed profile, or give this profile "
    "another name.",
    approved=True)  # Basti, 2026-10-11 (design and wording)

# --- PROPOSED: the Replace that could not be carried out -------------------
# "Replace it" promises that everything is moved into the project's own "old"
# folder and nothing is deleted. When the move cannot be made — a read-only
# folder, a network share that has gone away, a file another program is holding
# open — the promise is not kept, and the old code said so in one line of the
# tab's log, which nobody reads. Everything is put back before this is shown.
M_PROJECT_REPLACE_FAILED = _m(
    "M-PROJECT-REPLACE-FAILED",
    "The existing project could not be moved aside",
    "ChromIQ was going to move everything in this project into its own “old” folder before starting a fresh one of the same name, and it could not:\n\n{folder}\n\nNothing has been changed. Anything that had already been moved has been put back, and no new chart has been made.\n\nThe reason given was:\n{reason}\n\nThis usually means the folder is read-only, is on a disk or a share that is no longer available, or holds a file another program still has open. Close anything that might be using it and try again, or choose “Use a different name” and leave this project alone.",
    approved=False)


# --- PROPOSED: an IMPORT lands on a name that is already a project ----------
# The loaders asked this question in their own words and, until 2026-08-31, with
# their own consequence: `txt_loader` said "Overwrite existing folder" and ran
# `shutil.rmtree`, while `ti2_loader` said "Replace existing" and archived. Same
# act, opposite outcome, decided by which file type the person happened to load.
#
# Basti ruled (2026-08-31) that the CONSEQUENCE and the VOCABULARY are shared
# with §S4.7 while the window stays the loaders' own — theirs has a name box and
# a live "this name is taken" line, which §S4.7's has no room for.
#
# "Continue this project" is deliberately absent: two of the three routes have
# no machinery for it (`_copy_txt` and `_copy_ti3_only` always call
# `Project.create` and always make run1), so offering it would be a button that
# cannot keep its promise.
#
# {subject} is "the measurement" for an i1Profiler .txt and a bare .ti3, and
# "the chart" for a .ti2.
M_IMPORT_REPLACE_CONFIRM = _m(
    "M-IMPORT-REPLACE-CONFIRM",
    "Start \u201c{name}\u201d again from empty?",
    "Everything this project holds is about to be moved into its own \u201cold\u201d folder, with today\u2019s date on it:\n\n{folder}\n\nNothing is deleted. That \u201cold\u201d folder stays inside the project, so you can open it at any time and take anything back out of it: the charts, the measurements, the profiles, all of it.\n\nAfter that, a new and completely empty project of the same name is started in the same place, and {subject} you are importing is put into its first run.",
    approved=False)

# --- PROPOSED: where the replaced project went -----------------------------
# Report 10, finding 9: nothing anywhere recorded it — no window, no log line,
# no tab log. "Nothing is deleted" is only true if the person can find it.
# --- PROPOSED: the second look before "Copy the whole project in" replaces --
# This route archived a whole project on ONE CLICK with no confirmation at all,
# while its own error line named a button ("Replace it") that was not on the
# window ("Replace existing"). It needs its own wording because what arrives is
# a whole project with its own runs, not a single file landing in run 1.
M_IMPORT_REPLACE_PROJECT_CONFIRM = _m(
    "M-IMPORT-REPLACE-PROJECT-CONFIRM",
    "Start \u201c{name}\u201d again from empty?",
    "Everything the project here holds is about to be moved into its own \u201cold\u201d folder, with today\u2019s date on it:\n\n{folder}\n\nNothing is deleted. That \u201cold\u201d folder stays in place, so you can open it at any time and take anything back out of it: the charts, the measurements, the profiles, all of it.\n\nThe project you are copying in then takes its place, with everything it brings of its own.",
    approved=False)

M_IMPORT_REPLACED_KEPT = _m(
    "M-IMPORT-REPLACED-KEPT",
    "The earlier \u201c{name}\u201d has been kept",
    "It has been moved into its own \u201cold\u201d folder:\n\n{folder}\n\nNothing was deleted. You can open that folder at any time and take anything back out of it.",
    approved=False)

# --- APPROVED: replacing the calibration chart, both branches -------------
# Basti, 2026-09-02, approving the wording that had to follow his option-3
# ruling on `RULING-calibration-old-charts.txt`. The BEHAVIOUR changed first —
# an unmeasured calibration chart is an experiment and is not kept — and until
# these words landed the window went on promising the opposite, which is the
# fault the whole thread came out of. Two strict xfails held the branch shut
# until this commit.
#
# The two windows have a window TITLE and a bold first line, which is one more
# string than `Message` carries, so the bold line is its own module constant
# beside the message it belongs to. It is not prose in the tab: the tab passes
# the NAME, so every sentence either window can show is written down here.
M_CAL_CHART_HEADLINE = (
    "You already made a calibration chart for this project, but it has not "
    "been measured yet.")

M_CAL_REPLACE_CHART = _m(
    "M-CAL-REPLACE-CHART",
    "Replace this project's calibration chart?",
    "Generating a new one replaces it, and the chart you have now is not kept. "
    "Nothing has been measured from it, so ChromIQ treats it as an attempt "
    "rather than as work to go back to. This is what a profile run does with a "
    "chart you have not measured.\n\n"
    "Once a calibration has been measured it is never replaced this way: the "
    "measurement, the calibration file made from it and the chart that "
    "produced them all move to the project's “cal/old” folder, "
    "and nothing is deleted.\n\n"
    "If you want to keep this chart, press Cancel and copy the “cal” "
    "folder somewhere else first.")

#: The bold first line of M-CAL-REPLACE-MEASURED. UNCHANGED wording — this
#: message was drafted at `docs/design/calibration_run_type_plan.md:240` and
#: the ruling did not touch the measured branch. It moves into the catalogue
#: with the other one so the whole window is governed in one place rather than
#: half of it.
M_CAL_MEASURED_HEADLINE = (
    "This project already has a finished calibration, and generating a new "
    "chart starts that work again from the beginning.")

M_CAL_REPLACE_MEASURED = _m(
    "M-CAL-REPLACE-MEASURED",
    "Replace this project's calibration?",
    "You would need to print the new chart and measure it before this project "
    "has a calibration once more.\n\n"
    "These move to the project's “cal/old” folder, in a folder "
    "named with today's date — nothing is deleted, and you can go "
    "back to them at any time:\n"
    "  •  the calibration chart\n"
    "  •  its measurement\n"
    "  •  the calibration file (.cal) made from it{runs_line}")

#: The {runs_line} fragment of M-CAL-REPLACE-MEASURED: the runs whose profiles
#: were built on the calibration about to be replaced. Real singular and
#: plural, never "(s)" — the house rule.
_CAL_RUNS_ONE = ("{run} was built using this calibration. It is not changed, "
                 "and its profile keeps working, but it was made with the "
                 "calibration you are about to replace.")
_CAL_RUNS_MANY = ("{runs} were built using this calibration. They are not "
                  "changed, and their profiles keep working, but they were "
                  "made with the calibration you are about to replace.")


def calibration_runs_phrase(names: "list[str]") -> str:
    """The ``{runs_line}`` fragment, already joined and already a paragraph.

    Empty when no run recorded this calibration — *absent means unknown*, and
    a run built before ChromIQ recorded it simply does not say, so guessing
    would be worse than staying quiet. *names* are display labels the caller
    has already translated ("Run 3"), so they are not wrapped again.
    """
    if not names:
        return ""
    if len(names) == 1:
        return "\n\n" + tr(_CAL_RUNS_ONE).format(run=names[0])
    head = ", ".join(names[:-1])
    joined = tr("{head} and {last}").format(head=head, last=names[-1])
    return "\n\n" + tr(_CAL_RUNS_MANY).format(runs=joined)


# --- APPROVED: where a replaced calibration went --------------------------
# Basti, 2026-09-02. `Calibration.reset()` returned the archive folder and
# every caller discarded it, so the window promised "a folder named with
# today's date" and the app then named it nowhere — true and unfindable, which
# fails "the user must always be able to answer where are my files". Found by
# the adversarial round. It is written into the log the build is already
# streaming into, beside the tool output, because that is where a person is
# looking when it happens.
M_CAL_ARCHIVED_HERE = _m(
    "M-CAL-ARCHIVED-HERE",
    "The calibration that was here has moved to this folder, and nothing in "
    "it was deleted:",
    "{folder}")

# --- the copy is filed and ChromIQ is NOT in the project --------------------
# APPROVED by Basti, 2026-09-02.
# Round 2 of the import-door review (2026-09-02), findings T1-A, T1-B and T1-C.
#
# `make_new_project_and_file` has three ways to end with the measurement copied
# to disk and the app still standing outside the project it was copied into: no
# manifest above the copy, an open that was attempted and failed, and no Create
# Chart tab to perform the open with. All three ended in a `log.warning` and a
# bar that said "Load a profile project" about a project ChromIQ had just made,
# which is the exact fault the door was rewritten to remove.
#
# The person is told the one thing they cannot work out for themselves: WHERE
# THE FILE IS. Driven: a truncated project.json left the bar saying "Load a
# profile project" and "Location being edited: out/Broken-One/runs/run1/" at the
# same time, with no window at all.
M_IMPORT_NOT_OPENED = _m(
    "M-IMPORT-NOT-OPENED",
    "The measurement is filed, but the project could not be opened",
    "Nothing has been lost. Your own file is untouched where it is, and the "
    "copy ChromIQ made is here:\n\n{folder}\n\nChromIQ could not open that "
    "project afterwards, so it is not the project you are working in, and the "
    "bar at the top still shows the one you were on.\n\nThe reason: "
    "{reason}.\n\nThat folder is an ordinary folder. Everything ChromIQ put "
    "in it, including the measurement you have just imported, is there and can "
    "be opened like any other folder on your computer. Once the reason "
    "above is dealt with, use "
    "\u201cOpen Project\u201d at the top left of the window to go there.",
    approved=True)

#: The three ``{reason}`` fragments of M-IMPORT-NOT-OPENED. They live here, in
#: the catalogue, so the door holds no prose of its own, and each is its own
#: module constant because the extractor resolves ``tr(NAME)`` only for those.
_NOT_OPENED_NO_PROJECT = ("there is no project.json in that folder or above "
                          "it, so ChromIQ has nothing to open")
_NOT_OPENED_UNREADABLE = "the project could not be read ({error})"
_NOT_OPENED_NO_TAB = ("the Create Chart tab, which performs the Open Project "
                      "step, is not open")


#: THE FRAGMENTS ARE READ THROUGH FUNCTIONS, NOT REACHED ACROSS THE IMPORT.
#: `scripts/i18n_extract.py` resolves ``tr(NAME)`` only for a constant in the
#: module the call is written in, so ``tr(M._NOT_OPENED_NO_TAB)`` written in a
#: tab is invisible to it and would ship untranslated in silence — the blind
#: spot that has cost this project before. Same shape as `runs_phrase` below.
def not_opened_no_project() -> str:
    """{reason}: there is no manifest anywhere above the copy."""
    return tr(_NOT_OPENED_NO_PROJECT)


def not_opened_unreadable(error: str) -> str:
    """{reason}: the manifest is there and will not read."""
    return tr(_NOT_OPENED_UNREADABLE).format(error=error)


def not_opened_no_tab() -> str:
    """{reason}: there is no Create Chart tab to perform the open with."""
    return tr(_NOT_OPENED_NO_TAB)


# --- the typed name is a FOLDER, and not a project -------------------------
# APPROVED by Basti, 2026-09-02.
# Round 2, finding T1-D. `_ask_profile_name` decided "already a project" from
# `(working_dir / name).exists()`, which is true of any folder. So the one
# window the import door still opens for a plain folder arrived asserting, in
# red, that the folder is a project - about the folder whose NOT being one is
# the only reason that window opened at all. Driven, 2026-09-02:
# `shots/repro-folder-win03.png`.
#
# The consequence and the vocabulary follow M-IMPORT-REPLACE-CONFIRM, which
# Basti ruled on for the project case (2026-08-31); only the claim about what
# is there is different, because what is there is different.
M_IMPORT_FOLDER_EXISTS = _m(
    "M-IMPORT-FOLDER-EXISTS",
    "There is already a folder called \u201c{name}\u201d",
    "ChromIQ found it here:\n\n{folder}\n\nIt is not a ChromIQ project: "
    "there is no project.json in it. Nothing has been changed yet.\n\n"
    "\u2022  Type a different name, and ChromIQ starts a new project under "
    "that name instead. Nothing in the folder above is touched.\n\n"
    "\u2022  Replace it: everything in that folder is moved into its own "
    "\u201cold\u201d folder, with today\u2019s date on it, and a new and "
    "empty project of the same name is started in its place, with what you "
    "are importing in its first run. Nothing is deleted, and ChromIQ asks you "
    "to confirm before it does it.\n\n"
    "\u2022  Cancel: stops here and changes nothing.",
    approved=True)

#: The live line under the name box, which is the form this message actually
#: takes today: the window is the loader's own, with a name box and a line that
#: follows what is typed. It is a fragment of M-IMPORT-FOLDER-EXISTS above, and
#: the twin of the sentence used when the name really is a project.
_FOLDER_TAKEN_LINE = ("\u201c{name}\u201d is a folder you already have, and "
                      "it is not a ChromIQ project. Choose a different name, "
                      "or click \u201cReplace it\u201d.")

#: The line the same window shows when the name points at the folder the file
#: being imported is IN. Its twin, for a real project, says "That project";
#: this one exists because the twin was shown for a plain folder too.
_SELF_COLLISION_FOLDER = ("That folder holds the file you are importing, so "
                          "replacing it would take the file with it. Please "
                          "pick a different name.")

def folder_taken_line(name: str) -> str:
    """The live line under the name box for a folder that is not a project."""
    return tr(_FOLDER_TAKEN_LINE).format(name=name)


def self_collision_folder_line() -> str:
    """…and the line for when that folder holds the file being imported."""
    return tr(_SELF_COLLISION_FOLDER)


M_IMPORT_REPLACE_FOLDER_CONFIRM = _m(
    "M-IMPORT-REPLACE-FOLDER-CONFIRM",
    "Move everything in \u201c{name}\u201d aside?",
    "That folder is not a ChromIQ project, and everything in it is about to "
    "be moved into its own \u201cold\u201d folder, with today\u2019s date "
    "on it:\n\n{folder}\n\nNothing is deleted. That \u201cold\u201d "
    "folder stays where the files were, so you can open it at any time and "
    "take anything back out of it.\n\nAfter that, a new and completely "
    "empty ChromIQ project of the same name is started in the same place, and "
    "{subject} you are importing is put into its first run.",
    approved=True)

M_IMPORT_REPLACE_FOLDER_FAILED = _m(
    "M-IMPORT-REPLACE-FOLDER-FAILED",
    "That folder could not be moved aside",
    "ChromIQ was going to move everything in this folder into its own "
    "\u201cold\u201d folder before starting a project of the same name in "
    "its place, and it could not:\n\n{folder}\n\nNothing has been changed. "
    "Anything that had already been moved has been put back, and nothing has "
    "been imported.\n\nThe reason given was:\n{reason}\n\nThis usually "
    "means the folder is read-only, is on a disk or a share that is no longer "
    "available, or holds a file another program still has open. Close "
    "anything that might be using it and try again, or type a different name "
    "and leave that folder alone.",
    approved=True)

# --- PROPOSED: the file picked as a chart has no chart in it ---------------
#
# #182, 2026-09-11. "Open chart file" filters on *.ti2 and its list hides
# everything else, but a file dialog also has a name box, and a name typed,
# pasted or dragged into it is accepted whatever it ends in. The import copied
# whatever it was handed into a new project as that project's chart, so a page
# bitmap became `<project>.ti2` with `II` as its first two bytes: a project
# that cannot be printed, measured or built from, made in silence. The guard is
# `workflow.chart_import.holds_a_chart`; the WORDING waits here.
M_IMPORT_NOT_A_CHART = _m(
    "M-IMPORT-NOT-A-CHART",
    "That file holds no chart",
    "“{name}” was opened as a chart file, and there is no patch "
    "list inside it. A chart file, “.ti2”, holds the colours "
    "ChromIQ prints and measures. A page image, “.tif”, is a "
    "picture of the printed sheet and holds none of them.\n\nNothing has "
    "been created and nothing has been copied. Your file is where it was, "
    "unchanged.\n\nOpen the “.ti2” file that sits beside the page "
    "images instead. It carries the same name as they do, without the page "
    "number.",
    approved=True)

# --- PROPOSED: the two ways a spot-read session can be thrown away --------
#
# Knut, 2026-09-03, reporting the spacebar: the window had no guard on either
# route. Clear emptied the list with no question and no way back, and closing,
# rejecting or pressing Escape discarded a whole measuring session in silence.
# The mechanism is in `ui/dialogs/spot_read_dialog.py`; the WORDING waits here.
M_SPOT_CLEAR = _m(
    "M-SPOT-CLEAR",
    "Clear every reading in this list?",
    "This window holds {n} readings, and none of them are saved to a file "
    "yet.\n\nClearing empties the list. Nothing is written to disk and "
    "nothing is asked of the instrument, so if you clear by mistake press "
    "\u201cUndo clear\u201d and every reading comes straight back. The next "
    "reading you take replaces what Undo would restore.\n\nTo keep them, "
    "choose Cancel and use Save first.",
    body_one="This window holds one reading, and it is not saved to a file "
             "yet.\n\nClearing empties the list. Nothing is written to disk "
             "and nothing is asked of the instrument, so if you clear by "
             "mistake press \u201cUndo clear\u201d and the reading comes "
             "straight back. The next reading you take replaces what Undo "
             "would restore.\n\nTo keep it, choose Cancel and use Save "
             "first.",
    count_key="n",
    approved=False)

M_SPOT_UNSAVED = _m(
    "M-SPOT-UNSAVED",
    "These readings are not saved yet",
    "This window holds {n} readings that are not written to any file. They "
    "live in this window only, so closing it lets them go.\n\nSave writes "
    "them as a CSV and an ArgyllCMS .ti3 beside the run you are working on, "
    "and then the window closes. Discard closes the window and loses the "
    "readings. Cancel leaves the window open exactly as it is, with every "
    "reading still in the list.",
    body_one="This window holds one reading that is not written to any file. "
             "It lives in this window only, so closing it lets it go.\n\n"
             "Save writes it as a CSV and an ArgyllCMS .ti3 beside the run "
             "you are working on, and then the window closes. Discard closes "
             "the window and loses the reading. Cancel leaves the window open "
             "exactly as it is, with the reading still in the list.",
    count_key="n",
    approved=False)

# --- APPROVED: the CR30 stopped answering during a spot session ------------
#
# Basti, beta 16 (2026-10-09): the CR30 switched itself off during a session
# in Tools ▸ Read single patches, Stop did nothing, and once it was on again
# nothing happened until the window was closed. The session now pauses, keeps
# every reading, and asks. The mechanism is in `ui/dialogs/spot_read_dialog.py`
# and `workflow/cr30_spot_manager.py`. Wording approved by Basti, 2026-10-10,
# who also confirmed that one short press of the button switches a CR30 on.
M_SPOT_CR30_GONE = _m(
    "M-SPOT-CR30-GONE",
    "Your CR30 is not answering",
    "ChromIQ has lost the connection to your CR30. Usually it has switched "
    "itself off to save its battery, its USB cable has come out, or it is out "
    "of Bluetooth range.\n\nEvery reading in this window is kept.\n\n"
    "Switch the instrument on again (press its button once) or plug it back "
    "in, then choose \u201cReconnect\u201d. ChromIQ looks for it and you carry "
    "on reading. If it is still not there, this window comes back.\n\n"
    "To finish instead, choose \u201cStop session\u201d. Your readings stay in "
    "the list either way.",
    approved=True)

# --- APPROVED: presses from before Ready were not used in a spot session ---
#
# Beta 17 review (2026-10-09): a press of the CR30's button right after the
# spot window said Ready was thrown away, with only a log line to show for it.
# Fixed: the window now says Ready only once the read is really listening, and
# every press after that is taken. A press the instrument announced BEFORE
# Ready (typically while the calibration's last window, which says to press the
# button, was still open) is still not used; this is what the window's log
# says then, so nobody waits for a row that will not come. Our words;
# approved by Basti, 2026-10-10 (both variants).
M_SPOT_CR30_EARLY_PRESS = _m(
    "M-SPOT-CR30-EARLY-PRESS",
    "A reading taken before Ready was not used",
    "{n} readings were taken before this window was ready for them, so they "
    "were not used. Take the reading again.",
    body_one="One reading was taken before this window was ready for it, so "
             "it was not used. Take the reading again.",
    count_key="n",
    approved=True)

# --- PROPOSED: a calibration that was probably too weak (item 41, 4.3.60) ---
#: Tools > Read single patches. ArgyllCMS accepts a white calibration taken
#: with too little light (the instrument not flat on its white tile): its check
#: looks at the tile's spectral SHAPE only, so the whole session then reads too
#: light by one factor. A tester's logs show it twice in 37 calibrations. The
#: physics behind the limit is in workflow/spot_calibration_check.py. The
#: reading is never changed or dropped; these windows say so once per
#: calibration and offer to calibrate again. Shown as proposed in the betas.
M_SPOT_CAL_TOO_LIGHT = _m(
    "M-SPOT-CAL-TOO-LIGHT",
    "This reading is lighter than a print can be",
    "The patch you just read comes out at about {percent} % of a perfect "
    "white surface. A printed colour or a paper cannot go above 100 % here, "
    "so the reading is very likely too light. Paper brighteners do not "
    "explain it either: they add almost nothing to this figure.\n\n"
    "The likeliest cause is the calibration: the instrument may not have been "
    "fully in its calibration position while it calibrated, for example not "
    "lying flat on its white tile, or with its dial not turned all the way. "
    "Then every reading of this session comes out too light by the same "
    "amount.\n\n"
    "Choose \u201cCalibrate again\u201d and follow the calibration window "
    "that comes next, then read the patch once more. The reading you just "
    "took stays in the list as it is; you can delete it afterwards.\n\n"
    "If this patch really is that bright (a fluorescent ink, for example), "
    "choose \u201cCarry on measuring\u201d. You will not be asked again until "
    "the next calibration.",
    approved=False)

M_SPOT_CAL_SATURATED = _m(
    "M-SPOT-CAL-SATURATED",
    "The instrument received more light than it can measure",
    "That patch could not be read: the instrument\u2019s sensor was "
    "saturated, which means more light came back than it is set up for. "
    "Nothing was added to the list.\n\n"
    "After a good calibration a printed patch never does this. The likeliest "
    "cause is the calibration: the instrument may not have been fully in its "
    "calibration position while it calibrated, for example not lying flat on "
    "its white tile, or with its dial not turned all the way. Then the "
    "readings of this session come out too light, or not at all.\n\n"
    "Choose \u201cCalibrate again\u201d and follow the calibration window "
    "that comes next, then read the patch once more.\n\n"
    "To go on without calibrating, choose \u201cCarry on measuring\u201d. You "
    "will not be asked again until the next calibration.",
    approved=False)

#: The short tip in the Calibration Complete window of Read single patches.
#: It covers what the check above cannot see: a calibration only a little too
#: weak, which leaves every reading below 100 % but still too light. It names
#: the window's Calibrate button, because stopping and starting the session
#: does not calibrate again with "Skip initial calibration" ticked.
M_SPOT_CAL_TIP = _m(
    "M-SPOT-CAL-TIP",
    "Check the calibration on the bare paper",
    "Tip: read the bare paper first. It should not read lighter than it did "
    "in earlier sessions. If it does, click Calibrate to calibrate the "
    "instrument once more.",
    approved=False)

# --- PROPOSED: the measurement condition in Read single patches (item 43) ---
#: An i1Pro 3 measures M0, M1 and M2 from every reading; stock spotread -F
#: chooses the one it returns. The row offering it is shown only for an
#: i1Pro 3. These three say what the row cannot be seen saying. New for item
#: 43, shown as proposed in the betas.
#:
#: -F was asked for, and the instrument's own report says it is not an i1Pro
#: 3 (or spotread refused the filter). Nothing has been read; the session
#: starts again in the instrument's normal light. Shown on the status line.
M_SPOT_CONDITION_NOT_I1PRO3 = _m(
    "M-SPOT-CONDITION-NOT-I1PRO3",
    "This instrument measures in its normal light only",
    "The instrument reported itself as \u201c{model}\u201d. Only an i1Pro 3 "
    "can measure in M1 or M2 here, so ChromIQ started the session again in "
    "the instrument's normal light. Nothing had been read yet, so nothing "
    "was lost.",
    approved=False)

#: Average selected with readings of different conditions. The same patch
#: in M0 and in M1 gives two different colours on purpose, and their mean is
#: a colour no light shows. Shown on the status line; nothing is added.
M_SPOT_AVERAGE_CONDITIONS = _m(
    "M-SPOT-AVERAGE-CONDITIONS",
    "These readings were taken in different conditions",
    "The selected readings were taken in different measurement conditions "
    "({conditions}), so they were not averaged. Select readings of one "
    "condition only, then click Average selected again.",
    approved=False)

#: A paragraph added to M-SPOT-CAL-TOO-LIGHT when the session reads in M1:
#: the check judges the M1 spectrum, and under M1 a fluorescent ink glows
#: more than under the lamp alone.
M_SPOT_CAL_CONDITION_M1 = _m(
    "M-SPOT-CAL-CONDITION-M1",
    "This session measures in M1",
    "This session measures in M1, light like daylight with its ultraviolet "
    "part. A fluorescent ink glows more in M1 than under the instrument's own "
    "lamp, so a patch printed with one can come out this light even after a "
    "good calibration.",
    approved=False)

#: Save, when the folder already holds condition files (<name>-M1.ti3 ...)
#: from an earlier save of the same name. The file dialog asks about the CSV
#: only. Buttons: Replace / Cancel (the default). Nothing is deleted.
M_SPOT_SAVE_CONDITION_FILES = _m(
    "M-SPOT-SAVE-CONDITION-FILES",
    "Files of this name are already there",
    "This folder already holds {files} from an earlier save with the same "
    "name. Saving now replaces each of these files that this list writes "
    "again. A file this list does not write stays as it is, with the earlier "
    "readings in it.",
    approved=False)

# --- PROPOSED: item 43 steps 2-3, every condition per reading --------------
#: ChromIQ's own spot session keeps M0, M1 and M2 of every reading (an i1Pro 3
#: with the conditions Beta; an i1Pro 2 with the dual scan Beta). Shown once
#: above the Ready line of such a session; the headline is not shown.
M_SPOT_ALL_CONDITIONS = _m(
    "M-SPOT-ALL-CONDITIONS",
    "Every reading keeps M0, M1 and M2",
    "This session keeps M0, M1 and M2 of every reading. Use \u201cShow the "
    "readings in\u201d above the list to switch the whole list between them "
    "at any time. Nothing is measured again.",
    approved=False)

#: An i1Pro 2 dual spot was refused because the calibration cannot give M1
#: and M2 (no UV reading of the tile, the UV light dark, another exposure).
#: Added after the reason's own sentence on the status line.
M_SPOT_DUAL_CALIBRATE = _m(
    "M-SPOT-DUAL-CALIBRATE",
    "Calibrate, then read this patch again",
    "Click Calibrate and put the instrument on its white tile. The "
    "calibration also reads the tile with the UV light, which M1 and M2 "
    "need. Then read the patch again.",
    approved=False)

#: M1 and M2 ended for the rest of a dual session; M0 goes on. {reason} is
#: the dual scan's own sentence for why (workflow/dual_scan/reasons.py).
M_SPOT_CONDITIONS_ENDED = _m(
    "M-SPOT-CONDITIONS-ENDED",
    "M1 and M2 are no longer available in this session",
    "{reason}\n\nThe readings go on in M0, with the instrument's own lamp. "
    "Readings already in the list keep their M1 and M2. Stop the session and "
    "start it again to get M1 and M2 back.",
    approved=False)

#: "Skip initial calibration" ticked for an i1Pro 2 dual session: not used.
M_SPOT_DUAL_SKIP_CAL = _m(
    "M-SPOT-DUAL-SKIP-CAL",
    "This session calibrates first",
    "M1 and M2 of an i1Pro 2 need a calibration that also reads the white "
    "tile with the UV light. So this session calibrates first, even though "
    "\u201cSkip initial calibration\u201d is ticked.",
    approved=False)

#: A paragraph in Calibration Required for an i1Pro 2 dual session.
M_SPOT_DUAL_CAL_TILE = _m(
    "M-SPOT-DUAL-CAL-TILE",
    "The tile is also read with the UV light",
    "For M1 and M2 the instrument also reads the tile with its UV light, "
    "which takes about a second longer. Keep it on the tile until the "
    "calibration is done.",
    approved=False)

#: The session was started for M0, M1 and M2 and the instrument gives no
#: other condition (the guess before Start was wrong). Started again as a
#: plain session before anything was read. {model}: the instrument's name.
M_SPOT_CONDITION_FALLBACK = _m(
    "M-SPOT-CONDITION-FALLBACK",
    "This instrument measures in its normal light only",
    "The instrument reported itself as \u201c{model}\u201d, which gives "
    "no M1 or M2 here. So ChromIQ started the session again in the "
    "instrument's normal light. Nothing had been read yet, so nothing was "
    "lost.",
    approved=False)

#: A one-line hint in Read single patches for an i1Pro (2) while the Beta
#: "keep M0, M1 and M2" is on and the dual scan is off: the line is the
#: headline, the body is its tooltip.
M_SPOT_DUAL_HINT = _m(
    "M-SPOT-DUAL-HINT",
    "M1 and M2 need the dual scan (Beta)",
    "An i1Pro 2 measures M1 and M2 only with the dual scan, a Beta option: "
    "Preferences > Beta, \u201cX-Rite i1Pro 2: also M1 and M2, by a dual "
    "scan\u201d. Without it this window reads with the instrument's own lamp "
    "(M0).",
    approved=False)

#: A calibration asked for in ChromIQ's own spot session failed. Nothing is
#: read until one succeeds. {reason}: what the instrument reported.
M_SPOT_CAL_FAILED = _m(
    "M-SPOT-CAL-FAILED",
    "The calibration did not succeed",
    "The instrument could not be calibrated. Nothing more is read until a "
    "calibration succeeds, so that no reading is made with a calibration "
    "that went wrong. Put the instrument flat on its white tile and click "
    "Calibrate to try again, or stop the session. Your readings in the list "
    "are kept.\n\nWhat the instrument reported: {reason}",
    approved=False)

# --- PROPOSED: the reference file covers only part of the target -----------
#: Review 5, 2026-09-03, finding D. A reference file holding the first 48 rows
#: of the target's own correct 288-row reference builds a profile from a sixth
#: of the sheet with every indicator green: "Ready, 288 patches", the alignment
#: tick, and a colprof self-check of 0.185/0.076 -- BETTER than the correct
#: build's 0.620/0.098, because forty-eight points fit a matrix beautifully.
#: The 288 on screen is the .cht's count and nothing ever compared it with the
#: reference's own rows. Counting is the only thing that sees this, so it is
#: counted the moment the reference is picked, where the user can still fix it
#: by choosing another file, rather than after a read.
M_SCAN_REF_SHORT = _m(
    "M-SCAN-REF-SHORT",
    "This reference file covers only part of the target",
    "The reference file you picked gives colours for {covered} of the {total} "
    "patches on this target. ChromIQ can only use the patches the reference "
    "names, so the other {missing} would be read from your scan and then "
    "thrown away, and the profile would describe your scanner from a fraction "
    "of the sheet.\n\n"
    "Nothing later would show it. A profile built from fewer patches passes "
    "its own quality check more easily, not less.\n\n"
    "In the \u201c{ref_row}\u201d row, pick the full reference file that "
    "came with this target. That file lists every patch, so it has about as "
    "many rows as the target has patches.",
    approved=False,
    body_one=(
        "The reference file you picked gives colours for {covered} of the "
        "{total} patches on this target. ChromIQ can only use the patches the "
        "reference names, so the remaining one would be read from your scan "
        "and then thrown away.\n\n"
        "In the \u201c{ref_row}\u201d row, pick the full reference file that "
        "came with this target. That file lists every patch, so it has about "
        "as many rows as the target has patches."),
    count_key="missing")


# --- PROPOSED: what was read does not match the reference ------------------
#: Review 5, findings B2 and B4. `scan_reference_correlation` reads +0.94 to
#: +0.97 on every good read and -0.60 to +0.14 on every broken one, and the
#: window computed it only to decide whether to run a FURTHER check -- then
#: printed a green tick from the geometric ladder, which never looks at the
#: reference at all. An upside-down scan is the ordinary case: the patch block
#: maps onto itself, so every geometric check passes and every patch reads its
#: opposite number's colour.
M_SCAN_REF_DISAGREES = _m(
    "M-SCAN-REF-DISAGREES",
    "What was read does not match this reference",
    "ChromIQ compared how light each patch came out of your scan with how "
    "light the reference says that patch is. On a good scan the two run "
    "together closely. Here they hardly agree at all: {rho}, where a good "
    "read is above 0.9.\n\n"
    "That is what happens when the scan is upside down or a quarter turn out, "
    "or when the reference belongs to a different target from the one you "
    "scanned. A profile built from this read would be wrong, and nothing "
    "later would tell you.\n\n"
    "Check that the scan is the right way up, and that the file in the "
    "\u201c{ref_row}\u201d row is the one that came with this target.",
    approved=False)


# --- PROPOSED: the scan has run out of scale -------------------------------
#: Review 5, finding B3. A scan with every value lifted 55 % built a clean
#: profile in silence: 39.2 % of patches read at the top of the device scale,
#: rank agreement +0.943 (so the agreement check cannot see it), and colprof's
#: self-check passed. Measured across an exposure ladder, profcheck against the
#: read's own data goes 0.098 -> 0.286 -> 1.097 -> 5.967 average dE as the
#: clipped share goes 0 % -> 6 % -> 16 % -> 39 %. Clipping is the one scan
#: fault that cannot be profiled around: the values are gone, not shifted.
M_SCAN_CLIPPED = _m(
    "M-SCAN-CLIPPED",
    "Part of this scan has no colour left in it",
    "{pct} of the patches were read at the very end of the scan's brightness "
    "range, where there is nothing left to record. Their real colours are "
    "gone, not merely shifted, so ChromIQ cannot tell those patches apart and "
    "the profile would treat \u201cas far as this scanner goes\u201d as a "
    "measurement.\n\n"
    "Scan the target again with the automatic brightness and contrast turned "
    "off in your scanner software, so that no patch reaches either end of the "
    "scale.",
    approved=False)


# --- PROPOSED: the scan never reached the top of the scale -----------------
#: beta 8, B8-01. The opposite twin of M-SCAN-CLIPPED, and the one nothing could
#: see. Every other guard in this window is SCALE-INVARIANT and an exposure slip
#: is PURE SCALE: darkening Knut's own Wolf Faust sheet by 30 % leaves coverage
#: unchanged, rank agreement unchanged to three decimals (+0.9839 -> +0.9838)
#: and the clipped share unmoved to the patch, so the build is silent -- while
#: the profile it produces is 21.7 dE out against a correctly exposed read. At
#: x0.18 it is 177.9 dE out and still silent. colprof's self-check cannot see it
#: either: it is computed against the same dark data, and across the whole
#: ladder it moves only 1.93 -> 2.59 against limits of 30 and 12.
M_SCAN_DARK = _m(
    "M-SCAN-DARK",
    "This scan came out darker than it should be",
    "The white patches on this target came out at {pct} of your "
    "scanner\u2019s brightness range. On a scan exposed for this target they "
    "sit just under the top of that range, and getting them there is what the "
    "brightness or exposure setting in your scanning software is for.\n\n"
    "Nothing later in ChromIQ would tell you. A dark scan is not harder to "
    "describe than a bright one: it passes every other check in this window, "
    "and the quality number you are shown at the end of the build is worked "
    "out from this same dark reading, so it comes out looking just as good. "
    "What changes is the profile itself \u2014 it would describe your scanner "
    "in a state you are unlikely to set up again, so it would not match your "
    "everyday scans.\n\n"
    "Scan the target again with the brightness or exposure turned back up in "
    "your scanner\u2019s own software \u2014 not in ChromIQ, which never "
    "changes your scan \u2014 so that the white patches sit just below the "
    "top of the scale without touching it.\n\n"
    "One exception: if you are scanning a transparency or a negative, a low "
    "reading here can be normal for that medium. Check the exposure before you "
    "go on, but you may find nothing is wrong.",
    approved=False)


# --- PROPOSED: the reference gives too few colours to fit a profile to -----
#: beta 8, B8-03, the pre-build half. colprof's self-check is measured against
#: the very rows it was fitted to, so it is SMALLEST exactly when there is least
#: to fit. A reference whose every SAMPLE_ID reads "A1" leaves one row and
#: scores peak 0.007339 / avg 0.007339 -- a perfect mark, and the log ends
#: "Install it as your scanner's input profile". A reference whose every value
#: reads "0.00" leaves 288 rows of ONE colour, sends colprof's Powell fit to
#: "residual error = nan" and lands a profile whose white point is nan nan nan.
#: An error FLOOR cannot separate these: the app's own ColorChecker demo build
#: scores avg 0.059311, only eight times the degenerate case. Counting the
#: distinct colours can -- 1 against 21 for the smallest target anybody ships.
M_SCAN_FIT_UNSUPPORTED = _m(
    "M-SCAN-FIT-UNSUPPORTED",
    "This reference file describes too few colours to build a profile from",
    "The reference file names only {support} different colours for this "
    "target. A profile describes how your scanner answers to colour, and that "
    "cannot be worked out from so few.\n\n"
    "ChromIQ can still build one, and it would pass its own quality check "
    "easily \u2014 when there is almost nothing to match against, almost any "
    "answer matches. The quality number you are shown at the end of the build "
    "would look better than a correct profile\u2019s, and it would mean "
    "nothing at all.\n\n"
    "In the \u201c{ref_row}\u201d row, choose the reference file that came "
    "with your target. It lists a different colour for every patch on the "
    "sheet.",
    approved=False,
    body_one=(
        "The reference file names the same colour for every patch it lists. A "
        "profile describes how your scanner answers to colour, and that cannot "
        "be worked out from a single one.\n\n"
        "ChromIQ can still build one, and it would pass its own quality check "
        "perfectly \u2014 when there is nothing to match against, any answer "
        "matches. The quality number you are shown at the end of the build "
        "would look better than a correct profile\u2019s, and it would mean "
        "nothing at all.\n\n"
        "In the \u201c{ref_row}\u201d row, choose the reference file that "
        "came with your target. It lists a different colour for every patch on "
        "the sheet."),
    count_key="support")


# --- PROPOSED: colprof's own quality check produced no number --------------
#: beta 8, B8-03, the post-build half. `_PROFCHECK_RE` matched only digits and
#: dots, so colprof's "avg err = nan" line did not match at all, `found` came
#: back empty and the verdict returned on its "if not found" line -- the one
#: case where the check had the most to say was the one case it could not read.
#: Even parsed, `0.0 <= 30.0` would have short-circuited the "or". The build
#: then wrote "[OK] Scanner profile saved" and "Install it as your scanner's
#: input profile" over a profile whose white point is nan nan nan.
M_SCAN_SELFCHECK_UNUSABLE = _m(
    "M-SCAN-SELFCHECK-UNUSABLE",
    "This profile could not be checked",
    "After building a profile, ChromIQ asks how closely it matches the colours "
    "it was built from, and shows you the answer as a quality number. This "
    "time no number came back at all \u2014 the answer was "
    "\u201c{raw}\u201d, which is what happens when the measurements handed "
    "over had nothing in them to match against.\n\n"
    "So the file on disk is a profile in name only, and nothing has confirmed "
    "that it describes your scanner. Treat it as unchecked: read the warnings "
    "above, put right what they name, and build again before you use it for "
    "anything.",
    approved=False)


# --- PROPOSED: where the profile this build replaced went ------------------
#: Review 5, finding B5. Building twice wrote over the first profile in place:
#: no copy, no question, and not a word in the log -- and it may be one the
#: user has installed and been working against. The app's habit everywhere else
#: is to archive, so the build now moves the previous profile and measurement
#: into old/<date>/ first. That much needs no new wording. Saying WHERE does,
#: and the adversarial round of 2026-09-02 already established that moving
#: something and naming the folder nowhere is its own fault -- see
#: M-CAL-ARCHIVED-HERE, whose shape this follows deliberately.
M_SCAN_PROFILE_ARCHIVED = _m(
    "M-SCAN-PROFILE-ARCHIVED",
    "The profile that was here has moved to this folder, and nothing in it "
    "was deleted:",
    "{folder}",
    approved=False)


# --- PROPOSED: the scanner white-point default moved, and said so ----------
#: 2026-09-05, Basti. The white-point handling a scanner/camera profile is
#: built with moved from "Map chart white to white" to "Scale white to a
#: perfect white surface" (colprof `-u -R`), and he ruled that EXISTING
#: remembered settings adopt it too: *"our user base is not very big at the
#: moment so i want the better default"*. That is the right call and it is also
#: a change of meaning nothing else in the app would explain — somebody who
#: re-profiles a scanner they have profiled before gets a visibly different
#: profile. So the migration says so, once, the first time the window opens
#: after it has happened.
#:
#: It is announced in the LOG, not a window: nobody asked for a window here.
#: The whole text is written there.
M_SCAN_WP_DEFAULT = _m(
    "M-SCAN-WP-DEFAULT",
    "The white point setting for new scanner profiles has changed",
    "ChromIQ used to build scanner and camera profiles so that the white "
    "patch of your test chart became pure white. It now scales white to a "
    "perfect white surface instead — the entry “Scale white to a perfect "
    "white surface (-u -R)” under Advanced… ▸ White Point ▸ White point "
    "handling. Your remembered settings for this window have been moved to "
    "it, which is why you are reading this.\n\n"
    "Why it moved. Under the old setting, anything you scanned that was "
    "lighter than your chart's own white board came out as flat white with "
    "no detail left in it, and no amount of editing afterwards could bring "
    "that detail back. A test chart's white board is not very white: on the "
    "scan this was measured from it is 84 % as bright as a perfect white "
    "surface, so that board, a brighter paper, a very bright paper and a "
    "perfect white surface all came out as exactly the same white. The new "
    "setting keeps them apart. It is just as accurate as the old one, and it "
    "keeps whites just as neutral.\n\n"
    "What this does not change. Every profile you have already built is a "
    "file on disk and is untouched. So is every measurement, every chart and "
    "every project. Nothing has been rebuilt, converted, moved or deleted, "
    "and no profile changes unless you build it again.\n\n"
    "What you will notice. A profile you build from now on makes scans open a "
    "little darker — a white board lands at about 93 out of 100 in lightness "
    "rather than at 100 — so a scan wants one levels or curves step to "
    "finish. Nothing has been lost by that: the highlight detail that used to "
    "be flattened is now there for you to work with.\n\n"
    "If you preferred the old behaviour, it has not gone anywhere. Open "
    "Advanced…, and under White Point set “White point handling” back to "
    "“Map chart white to white”. That is exactly what ChromIQ did before. "
    "Press “Save as Defaults” and it will stay that way.",
    approved=False)


# --- PROPOSED: the window said nothing at all when a scan was loaded -------
#: beta 8, B8-16 (Agent B, reproduced by Agent I). Loading a scan under the
#: wrong Target type produced an EMPTY log, a live Run button and a 288-cell
#: mesh drawn across 24 patches. Pressing Run does fire two guards, so it is
#: not a silent wrong profile -- but for as long as the user cares to look the
#: window is authoritative about a placement that cannot be right, and it
#: invites them straight past it.
#:
#: The honest fix is not a mismatch detector: at load time the app has not read
#: anything and cannot know. It is to stop being silent -- to say what was
#: loaded, what it will be read AS, and that nothing has been checked yet.
M_SCAN_LOADED = _m(
    "M-SCAN-LOADED",
    "Scan loaded",
    "{file} \u2014 {w} \u00d7 {h} pixels. It will be read as \u201c{target}\u201d, "
    "which has {n} patches.\n"
    "Nothing has been checked yet. Place the grid over the patch area, then "
    "press Check alignment \u2014 that reads the scan and says whether the grid "
    "is really on the patches.",
    approved=False)


# --- PROPOSED: a diagnostic image offered as a scan ------------------------
#: beta 8, B8-15. Knut did this in his own beta.7 log at 15:30: he picked
#: `diagnosticReadLSTarget01.tif` -- a scanin -dipn OUTPUT -- as the scan, the
#: app took it without a word, and the alignment check then reported a
#: misplacement that was not real ("sample boxes sit on patch edges, worst
#: 73.80 %") about a read that had been fine. The picture is recognised from
#: its pixels, not its name, because his file was written by his own scanin
#: command (`workflow/scan_diagnostic_image.py` carries the measurements).
M_SCAN_DIAGNOSTIC = _m(
    "M-SCAN-DIAGNOSTIC",
    "This looks like a diagnostic image, not a scan",
    "ChromIQ writes one of these after every read: your scan turned grey, with "
    "the colour painted back only where ArgyllCMS sampled it, and the patch "
    "names drawn on top. It is a picture of a read, not something that can be "
    "read again.\n\n"
    "The grid cannot line up on it, and the alignment check will report a "
    "misplacement that is not real. Load the original scan of your target "
    "instead \u2014 diagnostic images live in the \u201ccache\u201d folder "
    "beside it and are safe to delete.",
    approved=False)


# --- PROPOSED: an averaging slot that was left empty -----------------------
#: beta 8, B8-32 (sweep finding F-7). Press "＋ Add another scan to average",
#: stop there, and the window shows "Scan 1 / Scan 2" while `_page_ready` asks
#: only `any(...)`: the Run button stays live, the build reads ONE scan, runs
#: no averaging step, and ends "[OK] Scanner profile saved" as though one scan
#: had been asked for. Driven end to end in the real window (sweep check J32):
#: 2 slots, 1 file, exactly 1 scanin call, and nothing said anywhere.
#:
#: It says so rather than refusing, which is this window's rule elsewhere
#: (B8-15): what happens is a legitimate build from fewer scans, not a wrong
#: profile, and a Run button that greys out with no reason attached is a new
#: silence rather than the end of one.
#:
#: Every count in it is a bare number in a sentence that does not inflect
#: around it, so there is one message rather than a singular and a plural.
M_SCAN_SHOT_EMPTY = _m(
    "M-SCAN-SHOT-EMPTY",
    "An empty scan slot was skipped",
    "This page has {slots} scan slots, and a file has been picked for "
    "{filled} of them. An empty slot is not read and nothing is averaged with "
    "it, so this build uses only the scans that are there.\n"
    "If you meant to average repeated scans of this page, pick a file for "
    "each empty slot and build again. If a slot was added by mistake, "
    "\u201cRemove this scan\u201d takes it away.",
    approved=False)


# --- PROPOSED: the scan a target-type change throws away -------------------
#: beta 8, B8-32 (sweep finding F-9). Load a scan, place the grid, change
#: "Target type": the scan, its four corners and every other shot on the page
#: are dropped by `_set_std_targets` -> `_reset_shots`, and the log — which is
#: cleared in the same block — said nothing about any of it.
#:
#: The discard itself is right and is not being changed: a different target has
#: a different grid, so a placement made on the old one is meaningless on the
#: new one, and a demo scan belongs to the target that generated it. What was
#: missing is the sentence saying it happened.
M_SCAN_TARGET_CHANGED = _m(
    "M-SCAN-TARGET-CHANGED",
    "Target type changed \u2014 the loaded scan was cleared",
    "A scan is read through the target\u2019s own recognition file, and a "
    "different target has a different grid, so a placement made on the old one "
    "would not mean anything on this one. The scan that was loaded, its four "
    "corners and any further scans on this page have been dropped.\n"
    "Nothing on disk was touched. Pick the scan again \u2014 or press "
    "\u201cTry with a demo scan\u201d \u2014 for the target now selected.",
    approved=False)


# --- Auto align, in the scanner window's preview ---------------------------
# APPROVED by Basti, 2026-09-03.
#
# Auto align hands the scan to ArgyllCMS's own chart recogniser, checks the
# answer against this chart's reference, and either places the grid on it or
# changes nothing (`workflow/scan_auto_align.py`). The module answers with a
# machine-readable REASON -- "below-floor", "no-usable-candidate" and four
# more -- which is what the log file and the tests want, and is exactly what a
# user must never be shown. The first implementation printed it in brackets in
# the middle of the sentence. These messages are those reasons in the user's
# own terms, and `scan_align_refusal` below is the only place the two meet, so
# a reason with no message of its own falls back to words rather than reaching
# a window as a code (`tests/test_scan_auto_align.py` proves it cannot).
#
# All six refusals open with the same headline, because after a refusal the
# first thing the user needs to know is that they have lost nothing: the four
# corners they placed are untouched, and the button they pressed was safe to
# press.
_ALIGN_KEPT = "Auto align left your corners exactly where they are"

#: {ref_row} and {chart_row} name the row on screen the user should look at,
#: and there are three of them: a standard target is chosen in "Target type"
#: with its colours in "Target reference data", while a ChromIQ chart takes
#: both from one picker -- "Measured chart (.ti3)", or "Chart you printed
#: (.ti2)" in printer mode. The window fills them in from the labels it is
#: actually showing, so a message never names a row that is hidden.
M_SCAN_ALIGN_AMBIGUOUS = _m(
    "M-SCAN-ALIGN-AMBIGUOUS",
    _ALIGN_KEPT,
    "This chart's patches look the same whichever way round it is turned, so "
    "ChromIQ cannot work out which way your scan was made. If you know it "
    "needs turning, use the “⟳ Rotate 90°” button below "
    "the preview. Otherwise drag the four corners onto the chart yourself, "
    "which always works.")

M_SCAN_ALIGN_NO_MATCH = _m(
    "M-SCAN-ALIGN-NO-MATCH",
    _ALIGN_KEPT,
    "It found the chart, but what your scan shows does not match the "
    "reference closely enough to rely on. That usually means the reference "
    "file belongs to a different target, or the scan is of a different chart. "
    "Check the file in the “{ref_row}” row above and try again.")

M_SCAN_ALIGN_NOT_FOUND = _m(
    "M-SCAN-ALIGN-NOT-FOUND",
    _ALIGN_KEPT,
    "ChromIQ could not find this chart anywhere in the picture. That usually "
    "happens when the picture shows a lot more than the chart, or when one "
    "edge of the chart is missing. Drag the four corners roughly around the "
    "chart and press Auto align again: it will then search only inside them.")

#: THE SAME REFUSAL, WHEN THE CHART IS A HONEYCOMB AND THE ADVICE CANNOT WORK.
#:
#: Measured on screen 2026-09-11 on Knut's own CR30 hexagonal chart, from three
#: different starting placements: the search returns "not recognised" with ZERO
#: candidates every time, while the two stages after it work on a honeycomb and
#: separate a right placement from a wrong one by 0.969 against 0.514. So the
#: refusal itself is right and nothing is moved. What was wrong is that the
#: user was sent to drag the corners roughly around the chart and press the
#: button again, which narrows the search -- and on a honeycomb a narrower
#: search finds nothing either, because the step that fails is scanin's own
#: recogniser and it looks for the straight horizontal patch edges a grid of
#: rectangles has. A hexagon has none. Same ending, same safety, an instruction
#: the user can actually follow.
M_SCAN_ALIGN_NOT_FOUND_HEX = _m(
    "M-SCAN-ALIGN-NOT-FOUND-HEX",
    _ALIGN_KEPT,
    "Auto align cannot find a hexagonal chart. The search looks for the "
    "straight edges of a grid of rectangles, and a honeycomb has none, so "
    "pressing the button again will not help however the corners are placed. "
    "Drag the four corners onto the chart yourself: put each one on the "
    "outermost patch of its corner. Everything else in this window works "
    "normally on a honeycomb, including “Check alignment”, which will tell "
    "you whether what you placed is reading the right patches.",
    approved=False)

M_SCAN_ALIGN_NO_FIT = _m(
    "M-SCAN-ALIGN-NO-FIT",
    _ALIGN_KEPT,
    "ChromIQ found something chart-shaped in the picture, but no way of "
    "fitting this target's patches onto it. Check that the chart chosen in "
    "the “{chart_row}” row above is the one you actually scanned.")

#: PROPOSED, 4.3.18 (Knut, a flatbed scan of a 1944-patch ChromIQ chart). The
#: recogniser found the chart's outline and put its rectangle whole strips to
#: the side, so no orientation read the chart at all. Until then that reached
#: the user as M-SCAN-ALIGN-AMBIGUOUS, "looks the same whichever way round it
#: is turned", which sent him to the Rotate button for a fault rotation cannot
#: touch. Auto align now slides such a rectangle by whole patches and usually
#: lands; this is what it says when even that finds nothing.
M_SCAN_ALIGN_OFF_PATCHES = _m(
    "M-SCAN-ALIGN-OFF-PATCHES",
    _ALIGN_KEPT,
    "ChromIQ found the outline of the chart in your scan, but it could not "
    "line the grid up with the patches inside it. It tried every way up that "
    "fits that outline, and every position up to three patches to each side, "
    "and in none of them did the colours match this chart's measurements.\n\n"
    "Drag the four corners onto the four corner patches of the chart, as "
    "close as you can, and press Auto align again. Starting from your "
    "corners, it fine-tunes the grid onto the patches by itself.\n\n"
    "If the grid still does not fit, check that the chart in the "
    "“{chart_row}” row above is the one you scanned and, for a chart with "
    "more than one page, that the scan shows the page chosen under “Page”.",
    approved=False)

#: PROPOSED, 4.3.18 (review r4, SF-2 and N-2). The chart's colours do not say
#: where the grid belongs: the search found it reading the chart just about as
#: well in more than one POSITION, the same way up. Two ways in: a grid off the
#: patches whose nearby positions read the chart only ambiguously (before this,
#: M-SCAN-ALIGN-OFF-PATCHES said "in none of them did the colours match",
#: which was false), and a chart whose colours repeat further along its rows,
#: where a grid one whole repeat off reads almost perfectly and the colours
#: must not overrule the boundary check (before this, M-SCAN-ALIGN-NO-FIT).
#: Its last paragraph is M-SCAN-ALIGN-OFF-PATCHES' own (review r6, N-1): the
#: colours of a smooth chart read "as well elsewhere" also when the WRONG chart
#: is chosen (a column ramp scanned, a row ramp picked: turned, the one reads
#: as the other), and 4.3.17 told that user to check the chart chosen.
M_SCAN_ALIGN_REPEATS = _m(
    "M-SCAN-ALIGN-REPEATS",
    _ALIGN_KEPT,
    "ChromIQ found the chart in your scan, but this chart's colours cannot "
    "tell it where the grid belongs: the grid matches them just about as well "
    "in more than one position along the rows or columns, so ChromIQ did not "
    "guess. That happens when the same run of patches comes back further "
    "along the chart, or when neighbouring patches change only gradually, for "
    "example on a chart whose patches were printed in their original order "
    "instead of shuffled, or a chart definition that repeats a block of "
    "patches.\n\n"
    "Drag the four corners onto the four corner patches of the chart, as "
    "close as you can, and press Auto align again. Starting from your "
    "corners, it fine-tunes the grid onto the patches by itself.\n\n"
    "Then press “Check alignment” below to make sure the grid reads the right "
    "patches before you build anything.\n\n"
    "If the grid still does not fit, check that the chart in the "
    "“{chart_row}” row above is the one you scanned and, for a chart with "
    "more than one page, that the scan shows the page chosen under “Page”.",
    approved=False)

M_SCAN_ALIGN_NO_GEOMETRY = _m(
    "M-SCAN-ALIGN-NO-GEOMETRY",
    _ALIGN_KEPT,
    "The chart definition for this target does not record where its patches "
    "sit, and that is what Auto align needs to work. Place the four corners "
    "yourself; everything else in this window works normally.")

#: REVISED for B8-42, so back in the review queue with the headline unchanged.
#: It used to be the recogniser's ending alone -- "it searched, and your own
#: placement is already the closer match" -- and the merged button reaches it
#: only when BOTH halves declined: the search had nothing better and the
#: reshaping found nothing worth moving the corners for. The second half of the
#: body is the part that matters and is new: this ending is a statement about
#: what was SEARCHED, never a statement that the placement is right, and a grid
#: exactly one patch out is indistinguishable from the right answer to
#: everything measured inside the sample boxes. So it names the one check in
#: this window that can tell the difference, which the old wording did not.
M_SCAN_ALIGN_NO_BETTER = _m(
    "M-SCAN-ALIGN-NO-BETTER",
    _ALIGN_KEPT,
    "ChromIQ searched the picture for the chart, and then looked around the "
    "four corners you placed for a better place to put the grid. Neither "
    "found one worth moving them for \u2014 what you have is already the "
    "closest match it can see.\n"
    "That is not the same as saying the grid is on the right patches: a grid a "
    "whole patch out reads every patch as its neighbour and looks just as even. "
    "Press \u201cCheck alignment\u201d below \u2014 that reads the scan and "
    "can tell the difference.",
    approved=False)

M_SCAN_ALIGN_DONE = _m(
    "M-SCAN-ALIGN-DONE",
    "Auto align put the grid on the patches",
    "What the grid reads now agrees with this chart's own reference to {rho}, "
    "on a scale where 1.00 is a perfect match and anything below 0.80 is "
    "refused. Press “Check alignment” below to look at the read "
    "before you build anything. Nothing else has changed, and you can still "
    "drag any corner by hand.")

M_SCAN_ALIGN_NO_INPUT = _m(
    "M-SCAN-ALIGN-NO-INPUT",
    "Auto align has nothing to look at yet",
    "Load a scan for this page and choose the chart it was made from, then "
    "press Auto align again.")

# --- PROPOSED: the photograph path (beta 8, agent L) -----------------------
#: A camera writes JPEG and ``scanin`` reads TIFF and nothing else, so a
#: photograph picked through the file dialog's "All files" entry decoded
#: happily into the preview, aligned happily under the marquee, and then made
#: Argyll exit with `Not a TIFF or MDI file, bad magic number` at the very end
#: of the job. ChromIQ now converts it and says so, because a file the app
#: substituted for the one that was chosen must never be a silent substitution.
M_SCAN_CONVERTED = _m(
    "M-SCAN-CONVERTED",
    "This photograph was converted for reading",
    "ArgyllCMS reads TIFF images only, and {file} is not one. ChromIQ made a "
    "TIFF copy of it and will read that; your own file is not changed. The "
    "copy holds the same pixels \u2014 nothing has been sharpened, resized or "
    "colour-managed.",
    approved=False)

#: Measured on Knut's own Wolf Faust scan through a bow x camera x lens matrix
#: of 48 conditions: a 5.5 % bow alone costs nothing, a 15-degree compound tilt
#: alone costs nothing, and the two TOGETHER put 102 patches over 1 dE00 and 44
#: over 3 -- read at the best quad four corners can express. The same quad
#: moved a little, to balance the residual across the block instead of pinning
#: its ends, reads it with none over 1 dE00.
#: THE ONE ENDING WHERE THE REFINEMENT'S REASON IS ALL THERE IS TO SAY.
#: Reached when the recogniser had no diagnosis of its own -- it answered only
#: "your own placement scored as well as mine" -- and the refinement then found
#: its best placement further away than
#: :data:`workflow.photo_fit.CLAMP_PITCHES` allows it to move. Measured over
#: 290 starting placements, 2 of them end here.
#:
#: The arithmetic in the first version of this was wrong twice over: it said
#: "more than half a patch" of a limit that is three quarters, and "half a
#: patch further and the grid would be reading the neighbouring patch" of a
#: distance that is a quarter. A sentence with a number in it is a sentence
#: somebody will check.
M_SCAN_FIT_TOO_FAR = _m(
    "M-SCAN-FIT-TOO-FAR",
    _ALIGN_KEPT,
    "ChromIQ looked around the four corners you placed for a better place to "
    "put the grid, and the best one it found is further than three quarters of "
    "a patch away from them. That is as far as it will move your corners by "
    "itself: one whole patch and the grid would be reading the neighbouring "
    "squares, which looks just as convincing and is completely wrong.\n"
    "Drag the four corners onto the chart\u2019s patch area, as close to the "
    "real patches as you can get them, and press Auto align again.",
    approved=False)


M_SCAN_ALIGN_NOT_SEATED = _m(
    "M-SCAN-ALIGN-NOT-SEATED",
    _ALIGN_KEPT,
    "ChromIQ worked out where the grid would have to go, then looked at the "
    "picture once more to check it \u2014 and the patches are not where that "
    "placement puts them. Towards one edge of the sheet the grid would read "
    "part of the neighbouring patch, and a profile built from that is wrong "
    "without looking wrong. Nothing has been moved.\n\n"
    "This is what a photograph taken at a slight angle does \u2014 the end of "
    "the sheet further from the camera comes out smaller, so no single shape "
    "fits both ends of it. A flatbed scan does not have the problem at all.\n\n"
    "Scan the sheet, or photograph it square-on with the camera above the "
    "middle of it \u2014 or drag the four corners onto the chart yourself, "
    "which always works and is what the grid is for.",
    approved=False)


# --- PROPOSED (#182, Knut 2026-09-11): the grid IS placed, and was not
# trusted --------------------------------------------------------------------
#
# He was asked whether Auto align, when it cannot place the grid well enough to
# trust, should leave the corners alone and say so, or place its best attempt
# and tell the user to check it. *"place its best attempt and tell user to
# check it."*
#
# So the two endings that HAVE a best attempt -- the seating check refused it,
# or it does not agree with the chart's reference -- stop being refusals. The
# grid moves, the one-press undo is armed exactly as it is after a success, and
# these two messages are what is said instead of `_ALIGN_KEPT`. The other
# endings keep their refusals: there is nothing to place in any of them, and a
# window that claimed to have placed something would be lying.
#
# The headline is shared, because from the user's side there is one state: the
# grid moved and nobody is vouching for it. It deliberately does NOT open with
# the word "done" -- the approved M-SCAN-ALIGN-DONE owns that, and these two
# must not read like it at a glance.
_ALIGN_UNCHECKED = "Auto align placed the grid and could not confirm it"

M_SCAN_ALIGN_PLACED_UNCHECKED = _m(
    "M-SCAN-ALIGN-PLACED-UNCHECKED",
    _ALIGN_UNCHECKED,
    "ChromIQ found the chart and has put the grid on its best reading of it, "
    "so you can see what it found. What the grid reads there does not agree "
    "with this chart's own reference closely enough to rely on, which usually "
    "means the reference file belongs to a different target, or the scan is of "
    "a different chart.\n\n"
    "Check it before you build anything. Look at the file in the "
    "\u201c{ref_row}\u201d row above, press \u201cCheck alignment\u201d "
    "below to read the scan and see which patches it is really taking, and "
    "drag any corner by hand. \u201cUndo auto align\u201d puts your own "
    "corners back.",
    approved=False)

M_SCAN_ALIGN_PLACED_NOT_SEATED = _m(
    "M-SCAN-ALIGN-PLACED-NOT-SEATED",
    _ALIGN_UNCHECKED,
    "ChromIQ worked out where the grid would have to go and has put it there, "
    "then looked at the picture once more to check it, and the patches are not "
    "where that placement puts them. Towards one edge of the sheet the grid "
    "reads part of the neighbouring patch, and a profile built from that is "
    "wrong without looking wrong.\n\n"
    "This is what a photograph taken at a slight angle does: the end of the "
    "sheet further from the camera comes out smaller, so no single shape fits "
    "both ends of it. A flatbed scan does not have the problem at all.\n\n"
    "Check it before you build anything. Press \u201cCheck alignment\u201d "
    "below, and drag the corners that are off onto the patches by hand. "
    "\u201cUndo auto align\u201d puts your own corners back.",
    approved=False)


#: The two endings that now PLACE rather than refuse, and what each is told in.
#: `scan_align_refusal` still answers for every ending with nothing to place --
#: including these two, which can still be reached with no candidate when the
#: search itself ended on them and the user had placed no grid to refine from.
SCAN_ALIGN_UNCHECKED = {
    "below-floor": M_SCAN_ALIGN_PLACED_UNCHECKED,
    "not-seated": M_SCAN_ALIGN_PLACED_NOT_SEATED,
}


def scan_align_unchecked(reason: str) -> Message:
    """The message for a placement that was applied without being vouched for.

    An ending with no message of its own falls back to the reference wording
    rather than putting its name on screen, exactly as
    :func:`scan_align_refusal` does -- adding an ending and forgetting the
    message must cost a slightly wrong sentence, never a code in front of a
    user.
    """
    return SCAN_ALIGN_UNCHECKED.get(reason, M_SCAN_ALIGN_PLACED_UNCHECKED)


#: Auto align's internal refusal reasons, and the message each one is told in.
#: The reasons stay machine-readable -- they go to the log file and the tests
#: read them -- and this map is the ONLY place they turn into words.
SCAN_ALIGN_REFUSALS = {
    "ambiguous-orientation": M_SCAN_ALIGN_AMBIGUOUS,
    "below-floor": M_SCAN_ALIGN_NO_MATCH,
    "not-seated": M_SCAN_ALIGN_NOT_SEATED,
    "not-recognised": M_SCAN_ALIGN_NOT_FOUND,
    "no-usable-candidate": M_SCAN_ALIGN_NO_FIT,
    "off-the-patches": M_SCAN_ALIGN_OFF_PATCHES,
    "repeating-colours": M_SCAN_ALIGN_REPEATS,
    "no-chart-geometry": M_SCAN_ALIGN_NO_GEOMETRY,
    "no-better": M_SCAN_ALIGN_NO_BETTER,
    # ...and the one ending that belongs to the second half of the operation
    # rather than the first. It is in the same map, and answered by the same
    # function, because from the user's side there is one button and one
    # ending: nothing moved, and here is what to do about it.
    "too-far": M_SCAN_FIT_TOO_FAR,
}


def scan_align_refusal(reason: str, *, hexagonal: bool = False) -> Message:
    """The message for an Auto align refusal, by its internal reason.

    A reason with no message of its own gets the "could not find this chart"
    wording rather than putting its own name on screen -- so adding a reason
    to :mod:`workflow.scan_auto_align` and forgetting the message costs a
    slightly wrong sentence, never a code in front of a user. The test that
    pins the set of reasons is what stops it staying wrong.

    *hexagonal* says the chart on screen is a honeycomb, which changes ONE
    ending: "not recognised" then has a cause the generic advice cannot
    address, so it gets its own wording. It is a property of the CHART and not
    of the search, which is why the caller supplies it and the ladder's set of
    endings is untouched; and it stays here, because this function is the only
    place an ending turns into words.
    """
    if hexagonal and reason == "not-recognised":
        return M_SCAN_ALIGN_NOT_FOUND_HEX
    return SCAN_ALIGN_REFUSALS.get(reason, M_SCAN_ALIGN_NOT_FOUND)


# --- PROPOSED (#182, Knut D25): the chart cannot supply a row the limit set
# limits — Measurement Report window, the strip under "Judged against", and
# repeated in the report text -------------------------------------------------
M_REPORT_CHART_MISMATCH = _m(
    "M-REPORT-CHART-MISMATCH",
    "Some limits cannot be checked on this chart",
    "The limit set {set} puts a limit on values this chart cannot supply, so "
    "these rows read N-A (not applicable):\n{rows}\n\n"
    "A row that was not computed says nothing about the printer. Each reason "
    "above names what that row needs: most want patches added to the chart in "
    "Create Chart (for the grey balance: “Neutral grey ramp” with 16 steps), "
    "and the control strip wants the chart to declare one. Make the change, "
    "print the chart again and measure it.",
    approved=True)

# --- PROPOSED (#182, 2026-09-24, beta 40 challenge B): the same strip when no
# row it lists is a grey row a device grey ramp answers -----------------------
#
# The closing above names a lever for the grey balance, "Neutral grey ramp"
# with 16 steps, and it was printed whatever the list held: under a list with
# no grey row in it, and on a FROM PROFILE GAMUT chart, whose grey steps are
# its neutral aims and whose lever is a larger chart, never grey steps
# (§26.5 of `measurement_report_limits.md`). Same headline, same {set} and
# {rows}; the closing names no grey lever.
M_REPORT_CHART_MISMATCH_NO_GREY = _m(
    "M-REPORT-CHART-MISMATCH-NO-GREY",
    "Some limits cannot be checked on this chart",
    "The limit set {set} puts a limit on values this chart cannot supply, so "
    "these rows read N-A (not applicable):\n{rows}\n\n"
    "A row that was not computed says nothing about the printer. Each reason "
    "above names what that row needs: most want patches added to the chart in "
    "Create Chart, and the control strip wants the chart to declare one. Make "
    "the change, print the chart again and measure it.",
    approved=False)

# --- PROPOSED (#182, 2026-09-23): the same strip when only evenness is short --
#
# Round B before beta 37, M7: under a list holding only the two evenness rows
# the closing above sent the reader to add patches in Create Chart "(for the
# grey balance: “Neutral grey ramp” with 16 steps)". Evenness is judged over
# nine areas of ONE page, so what those rows lack is strips and rows on a
# page, which is the chart's layout. Same headline, same {set} and {rows}.
M_REPORT_CHART_MISMATCH_LAYOUT = _m(
    "M-REPORT-CHART-MISMATCH-LAYOUT",
    "Some limits cannot be checked on this chart",
    "The limit set {set} puts a limit on values this chart cannot supply, so "
    "these rows read N-A (not applicable):\n{rows}\n\n"
    "A row that was not computed says nothing about the printer. Evenness is "
    "judged over nine areas of one page, so these rows want a chart laid out "
    "with more strips and more rows on a page, and with patches that cover "
    "most of the page. Make the change, print the chart again and measure it.",
    approved=True)

# M-REPORT-NOT-FOR-CALIBRATION (#182 K26, beta 38) is WITHDRAWN, never having
# been approved: Knut retracted the ruling it spoke for (5794078008, "The run
# type set to calibration should be able to make a report after all"), so the
# window has no red line to show under Run type Calibration (beta 39).

# --- PROPOSED (#182, 2026-09-16): deleting one saved report ------------------
#
# The design authority asked for this before a non-beta: *"the selection and
# deletion of reports with a selector input box is needed and should be made
# first"*. Nothing in this model governs deleting a report, and §5 of
# `measurement_report_limits.md` governs only the archive-then-recalculate
# rule, which is about rewriting a report rather than removing one. So the
# window says exactly what goes and what stays, and the WORDING waits here.
# REVISED 2026-09-18 for Knut's L.7, which says what the button DOES: *"which
# then creates a dated report folder in the old/ folder where the files for
# that report is moved to."* The wording it replaces described an unlink and
# ended "ChromIQ cannot undo this", which was true of the old button and is
# false of this one. It also spoke of one FILE, and an entry in the list is now
# one DOCUMENT, which may be one file per measurement it covers (B8-383). Still
# PROPOSED: neither wording has been approved.
# REVISED 2026-09-23 for Knut's K25 answer (5789263863, Q5): the one-file body
# said "the measurement it describes" about a report of several dates, because
# since K23 a report of several measurements is ONE document file. {n} counts
# FILES, not measurements, so it cannot choose the word; his own words do:
# *"You could say 'the measurement(s) it describes', to make it simple."*
M_REPORT_DELETE = _m(
    "M-REPORT-DELETE",
    "Delete this report from the list?",
    "This report is taken out of the list of generated reports:\n\n{what}\n\n"
    "Its {n} files are moved here:\n\n{where}\n\n"
    "Nothing is destroyed. The files stay on your disk in that folder, and "
    "the measurement(s) it describes are not touched.",
    body_one=(
        "This report is taken out of the list of generated reports:\n\n"
        "{what}\n\n"
        "Its file is moved here:\n\n{where}\n\n"
        "Nothing is destroyed. The file stays on your disk in that folder, "
        "and the measurement(s) it describes are not touched."),
    count_key="n",
    approved=True)

# --- PROPOSED (#182, Knut 2026-09-19): Generate report with a selected report
# whose settings have been changed --------------------------------------------
#
# Knut wrote the text himself and ended it *"(or similar)"*, so it is his
# wording and it still goes through §M-PROPOSED: *"When Generate Report is then
# clicked, the user must be shown a popup message with following text (or
# similar): Settings were modified for the selected report. / What do you want
# to do? / 1. Update selected report with selected settings. / 2. Create new
# report with selected settings. / 3. Cancel. The window must then have three
# buttons: Update, Create New and Cancel."*
#
# THE NUMBERED LINES STAY IN THE BODY even though the buttons carry the same
# three words, because that is what he specified and because the numbered list
# is what says which button does what: "Update" alone does not say that the
# SELECTED report is what gets updated.
M_REPORT_UPDATE_OR_NEW = _m(
    "M-REPORT-UPDATE-OR-NEW",
    # HIS SENTENCE WITHOUT ITS FULL STOP: the house rule is that a
    # headline is not a sentence (`tests/test_message_catalogue.py`),
    # and he ended the whole block "(or similar)". Nothing else moved.
    "Settings were modified for the selected report",
    # K32 (Knut, #182 5813851807, beta 41): Create New comes FIRST, in the
    # list as on the buttons, because it is the safe answer and the default.
    "What do you want to do?\n\n"
    "1. Create new report with selected settings.\n"
    "2. Update selected report with selected settings.\n"
    "3. Cancel",
    approved=True)

# --- PROPOSED (#182, K4 of Knut's beta-34 batch, 2026-09-22) -----------------
# Generate report pressed with a saved report selected and NOTHING changed. It
# wrote a new report and asked nothing (four presses in nine seconds, 44 files,
# in his log), because the question above is asked only when a setting moved.
# His sentence for that one is a statement of fact ("Settings were modified"),
# so the unchanged case cannot borrow it; the three buttons are the same.
M_REPORT_UNCHANGED_UPDATE_OR_NEW = _m(
    "M-REPORT-UNCHANGED-UPDATE-OR-NEW",
    "Nothing was changed for the selected report",
    # K32: the same order as M-REPORT-UPDATE-OR-NEW's, Create New first.
    "What do you want to do?\n\n"
    "1. Create new report with the same settings.\n"
    "2. Update selected report, worked out again by this version of ChromIQ.\n"
    "3. Cancel",
    approved=True)

# --- PROPOSED (#182 K39-2, Knut 5831246553): Generate report pressed with a
# saved report selected and NOTHING changed, where this version works that
# report out differently from the version that saved it, so an Update changes
# its results (B8-1093: "Nothing was changed" was followed by FAIL turning
# into PASS). Asked of "Should that question have its own wording for this
# case, for example 'This version works the selected report out
# differently'?", Knut answered "Yes." The window decides by comparing the
# rows an Update would write with the page (`_update_would_change_the_report`).
# The same three buttons, in the same order, Create New first and the default.
M_REPORT_WORKED_OUT_DIFFERENTLY_UPDATE_OR_NEW = _m(
    "M-REPORT-WORKED-OUT-DIFFERENTLY-UPDATE-OR-NEW",
    "This version works the selected report out differently",
    "Nothing was changed in the settings of the selected report, but this "
    "version of ChromIQ works it out differently from the version that "
    "saved it: an update changes some of its results, or the notes that "
    "explain them.\n\n"
    "What do you want to do?\n\n"
    "1. Create new report with the same settings.\n"
    "2. Update selected report, worked out again by this version of ChromIQ.\n"
    "3. Cancel",
    approved=True)

# --- PROPOSED (#182 K39-3, Knut 5831246553): the red line under the settings
# after "New report…" is chosen. His rule: choosing it does NOT change the
# report on the page; the defaults of a new report are loaded into the
# controls, and a red line tells the user to change the settings as wanted and
# then press Generate report to make the new report. Window text, so it may
# name the button. Only the body is shown, after a warning sign.
M_REPORT_NEW_REPORT_SETTINGS = _m(
    "M-REPORT-NEW-REPORT-SETTINGS",
    "Settings loaded for a new report",
    "New report: change the settings as wanted, then press “Generate "
    "report” to make it. The report shown stays as it is until then.",
    approved=True)

# --- PROPOSED (#182, Knut D11/D24): the note at the foot of the Report limits
# window ----------------------------------------------------------------------
M_THRESHOLDS_NOT_CERTIFICATION = _m(
    "M-THRESHOLDS-NOT-CERTIFICATION",
    "ChromIQ measures against published values; it does not certify",
    # THE THIRD COPY OF A SENTENCE CORRECTED TWICE ELSEWHERE, and the one in
    # the window that actually draws the columns. It read "The columns named
    # after a standard hold that standard's published tolerance values", which
    # is false of the two Custom columns (they start from ChromIQ's own numbers
    # where nobody has supplied a standard's) and false of the two read-only
    # ones as ChromIQ ships (the data file is empty by design). The report's
    # guide was corrected for each half in turn; this copy was corrected
    # neither time, and `_notes_text` prints it two lines below its own correct
    # sentence, so one panel said both things at once.
    # …AND THE CORRECTION ITSELF WENT HALF-STALE ON 2026-09-21, when Knut's
    # researched industry figures became the two Custom columns' starting
    # values (#182). "ChromIQ's own numbers" then described nineteen of the
    # thirty-six cells and not the other seventeen. Both sources are named.
    # …AND AGAIN FOR #182 S-2 (§23 of the limits record): a set whose values
    # SHIP judges its read-only column with them while the Custom column
    # beside it keeps Knut's figures, so "where nobody has supplied them" no
    # longer divides the columns correctly. Each column is described by what
    # it starts from, as a condition, so the one sentence is true whether a
    # set ships, is supplied, or holds nothing.
    "A read-only column named after a standard is judged against that "
    "standard's published tolerance values, where ChromIQ ships them or a "
    "licence holder has supplied them. Such a column reads “–” for a row "
    "ChromIQ can measure that the standard puts no limit on, and ? where it "
    "limits the row but no "
    "number has been supplied for it. A "
    "Custom column starts from limits researched from industry practice and "
    "ChromIQ's own numbers, neither of which is that standard's, and no "
    "values file changes that. "
    "Either way the values are "
    "applied to the chart you printed and not to that standard's own control "
    "strip and chart, so a report can never say that a print conforms to a "
    "standard. What ChromIQ does is measure as many of the standard's values "
    "as your chart allows, say which it checked and which it did not, and let "
    "you follow them over time.\n\n"
    "Rows marked ✕ are requirements ChromIQ cannot measure at all; they stay in "
    "the table so you can see what the standard asks: {rows}",
    approved=False)

# --- PROPOSED (#182, Knut 2026-09-21): the note a bracketed limit points at -
#
# THE HALF OF THE RULING THAT IS NOT THE VERDICT WORD. Knut retired COND as a
# row word and asked, in the same message, for what replaces it: *"there should
# be a note associated with the metric its self, like a reference number at the
# end of the metric label-name, pointing to a note below the table in the
# Report Limits window (and in the report text also a number on the metric
# name, pointing to a note in the report text)."* One text, rendered in both
# places, because two copies are two documents that can drift apart.
#
# WHAT IT MAY NOT SAY. His first version of this note ended *"but does not
# affect the overall result of the ISO 12647 verification"*, and he WITHDREW
# that nine minutes later: *"all thresholds tested against are treated the
# same … If the test is applied the report shall show the result as is, and the
# overall result follows as normal."* So the note says what the standard calls
# the metric and stops. A sentence excusing the row from the Overall would be
# false of the code and against the ruling that replaced it.
M_LIMIT_RECOMMENDED = _m(
    "M-LIMIT-RECOMMENDED",
    "The standard recommends this metric rather than requiring it",
    "The standard calls this metric recommended rather than required, so it "
    "may be applied optionally. Its limit is shown in brackets. It was applied "
    "here, and the result is reported the same way as every other row.",
    approved=True)

# --- PROPOSED (#182, Knut B8-591): the one-page summary covers ONE
# measurement, and a user who has ticked several must be TOLD rather than
# corrected behind his back.
#
# Knut, 2026-09-20, in the same comment that removed "Show all measurement
# runs": *"color summary only allows one measurement date ticked, and if
# several is selected, user must be informed as mentioned above, and make a
# choice which to include"* — and, of the general shape: *"Upon generate
# report clicked, the user should be informed … Then the user can close that
# message and do the changes, and then click generate report again."*
#
# So it INFORMS and stops. It does not choose a measurement, and it does not
# untick anything: correcting the ticks silently is the fault he reported
# twice ("This unselected all but the last measurement without a warning" and
# "the measurement I had ticked was unticked and the last measurement in the
# list was automatically ticked (I did not ask for that)").
M_REPORT_ONE_PAGE_ONE_DATE = _m(
    "M-REPORT-ONE-PAGE-ONE-DATE",
    "A colour summary is one page about one measurement",
    "{count} measurements are ticked in “Included Measurements in report”, "
    "and this report type has room for one.\n\n"
    "Close this, untick the measurements you do not want on the page, and "
    "click “Generate report” again. “Deselect all” clears them all if that is "
    "quicker. To keep every measurement you have ticked, choose another "
    "report type instead.",
    approved=True)

# --- PROPOSED (challenge C, beta 39, #1): an Update that would narrow a
# report to what this side can find ------------------------------------------
#
# Update rewrites a report about every measurement it covers (§13.13). From a
# side that could not find one of them (a project renamed or moved, measured
# with the demo pack's Report-Limits-Renamed), it archived the whole report
# and rewrote it about the one date it found. No rule lets an Update drop a
# covered measurement it cannot find, so it refuses and says which and why.
# {missing} is one `report_gone_line` per measurement.
M_REPORT_UPDATE_NOT_FOUND = _m(
    "M-REPORT-UPDATE-NOT-FOUND",
    "This report cannot be updated from here",
    "The selected report covers measurements that ChromIQ cannot find:\n\n"
    "{missing}\n\n"
    "Updating it now would rewrite the report without them, so nothing was "
    "changed. Put the project back in the folder beside this one, or open "
    "the report from a project that can reach them, and try again. "
    "“Create New” writes a new report of what is ticked and leaves "
    "this one as it is.",
    approved=True)

# --- PROPOSED (challenge C, beta 39, #11): the Update leaves out
# measurements that are no longer on disk, and asks first --------------------
#
# §13.11 leaves out a folder that no longer holds its measurement. An Update
# did that in silence, and one such date was enough to retire a report across
# projects into a one-date report. The question names them; the user chooses.
M_REPORT_UPDATE_LEAVES_OUT = _m(
    "M-REPORT-UPDATE-LEAVES-OUT",
    "Some measurements of this report are no longer on disk",
    "The selected report covers measurements that are no longer on disk:\n\n"
    "{missing}\n\n"
    "Updating it now leaves them out, and the report then covers only what "
    "is still there. The report as it is now is kept in the old folder "
    "first.\n\n"
    "What do you want to do?",
    approved=True)

# --- PROPOSED (re-challenge R1, beta 39, #4): an Update that would leave a
# report of nothing ----------------------------------------------------------
#
# "Update without them" on a report whose EVERY measurement was gone wrote
# `measurements: []` under the report's old verdict and old scope, and the
# list and the page went on showing it as the report it had been. Nothing
# would be left to update, so the press is refused before anything is
# written and the window names the two buttons that do something.
M_REPORT_UPDATE_NOTHING_LEFT = _m(
    "M-REPORT-UPDATE-NOTHING-LEFT",
    "Nothing of this report is left to update",
    "None of the measurements the selected report covers is on disk any "
    "more:\n\n{missing}\n\n"
    "Updating it would leave a report that covers nothing, so nothing was "
    "changed and the report stays as it was written. "
    "“Delete Selected Report” moves it to the old folder, and "
    "“Create New” writes a new report of what is ticked.",
    approved=False)

# --- PROPOSED (B8-1655, 2026-09-28): a calibration file found while the
# ChromIQ layout engine lays the chart out -------------------------------
#
# The prefill of decision 7 (calibration_run_type.md, 2026-08-05) fills the
# printtarg -K and -I fields and says so. An engine build does not read those
# fields: it takes its calibration from the engine panel's own "Printer
# calibration" group (``LayoutOptionsPanel.cal_settings``). With the engine the
# default, the found .cal went where the build ignores it, and the status line
# told the user to switch on a field that does nothing. The engine panel's path
# is now offered the same way (filled only when empty, Mode left on "None"),
# and this is the status line for that case. The words are ours.
M_CAL_FOUND_ENGINE = _m(
    "M-CAL-FOUND-ENGINE",
    "Calibration file found",
    "Calibration file found: {name}. It is filled into “Printer calibration” "
    "in the ChromIQ layout section below, with Mode still on “None”: choose "
    "the mode you want there. “Apply & embed (-K)” reprints every patch "
    "through the calibration; “Embed only (-I)” only records it in the chart "
    "file.",
    approved=True)   # Knut, #182 5865088296, 2026-09-28: "Message 1 is ok"

# --- PROPOSED (challenge C, beta 39, #7): Delete Selected Report could not
# move the report ----------------------------------------------------------
#
# In a read-only folder the move copied the report into old/ and left the
# original, so the report existed twice, and the window showed Python's own
# "[Errno 13] Permission denied: '/Users/…'". The move is now all or nothing.
M_REPORT_DELETE_FAILED = _m(
    "M-REPORT-DELETE-FAILED",
    "The report could not be moved to the old folder",
    "ChromIQ could not change this folder:\n\n{folder}\n\n"
    "Nothing was moved, and the report is still in the list. The usual "
    "reason is that the folder is read-only. {remedy}",
    approved=False)

# --- PROPOSED (challenge C, beta 39, #8): an Update or a new report in a
# folder ChromIQ may not write in --------------------------------------------
#
# The press was already all or nothing; the window said only "Nothing could
# be written. The log says why." It now names the folders and the remedy.
M_REPORT_NOT_WRITABLE = _m(
    "M-REPORT-NOT-WRITABLE",
    "The report was not written",
    "ChromIQ is not allowed to write in:\n\n{folders}\n\n"
    "A report is written whole or not at all, so nothing was changed. Give "
    "yourself permission to change those folders, or copy the project "
    "somewhere you may write, and try again.",
    body_one="ChromIQ is not allowed to write in:\n\n{folders}\n\n"
    "A report is written whole or not at all, so nothing was changed. Give "
    "yourself permission to change that folder, or copy the project "
    "somewhere you may write, and try again.",
    count_key="count",
    approved=False)

# --- PROPOSED (2026-11-30): a press of Delete refused because ChromIQ is
# busy (a measurement, a chart or profile build, a tool) or because an earlier
# delete in the project did not finish. {reason} is the greyed button's own
# tooltip for that case (`core.run_delete.block_tooltip`), which says why and
# when Delete comes back.
M_RUN_DELETE_BUSY = _m(
    "M-RUN-DELETE-BUSY",
    "Delete is not available right now",
    "{reason}\n\nNothing was deleted or renumbered.",
    approved=False)

# --- PROPOSED (2026-11-30): a run delete refused before anything moved,
# because a folder (one the project does not list) stands where a renumbered
# run would have to go. {folders} is one folder per line; {count} how many.
M_RUN_DELETE_FOLDER_IN_THE_WAY = _m(
    "M-RUN-DELETE-FOLDER-IN-THE-WAY",
    "Profile run {n} was not deleted",
    "Nothing was deleted or renumbered. Deleting this run gives the runs "
    "after it new numbers, and there are already folders where some of them "
    "would have to go:\n\n{folders}\n\n"
    "ChromIQ never moves a run on top of another folder. If you did not put "
    "these folders there yourself, please ask for help on the forum or on "
    "GitHub before you change anything.",
    body_one="Nothing was deleted or renumbered. Deleting this run gives the "
    "runs after it new numbers, and there is already a folder where one of "
    "them would have to go:\n\n{folders}\n\n"
    "ChromIQ never moves a run on top of another folder. If you did not put "
    "this folder there yourself, please ask for help on the forum or on "
    "GitHub before you change anything.",
    count_key="count",
    approved=False)

# --- PROPOSED (2026-12-01, Change Order, Knut 2026-11-30): Apply in the
# Change Order window could not write project.json. {reason} is the
# system's error text.
M_RUN_ORDER_NOT_SAVED = _m(
    "M-RUN-ORDER-NOT-SAVED",
    "The new order was not saved",
    "ChromIQ could not write the project's file “project.json”, so your runs "
    "are still listed in their old order. Nothing else was changed: every "
    "run, its folder and its number are as they were.\n\n{reason}",
    approved=False)

# --- PROPOSED (2026-12-01, Change Order): the order the person chose no
# longer fits the runs (an older ChromIQ deleted or renumbered a run), so
# the list is back in number order. Shown once, when the bar finds it.
# Reworded 2026-12-01: the bar's Change Order button is gone; the window
# opens from the line at the bottom of the open Profile run list.
M_RUN_ORDER_RESET = _m(
    "M-RUN-ORDER-RESET",
    "Your runs are listed by number again",
    "The order you chose for this project's runs with “Change Order” no "
    "longer fits them, because runs were deleted or renumbered in the "
    "meantime, probably by an older version of ChromIQ. To make sure no "
    "place in the list points at the wrong run, ChromIQ now lists the runs "
    "by their run number again.\n\n"
    "Nothing else was changed: every run, its folder, its number and its "
    "description are as they were. You can put the runs in your order "
    "again: open the Profile run list and use the “click here” link in its "
    "last line.",
    approved=False)

# --- PROPOSED (re-challenge R2 of beta 39, #1): a run delete refused
# because the saved reports that name the later runs cannot be renumbered ----
#
# The refusal was a bare paragraph under the heading "This is what ChromIQ
# tried to remove:", followed by <project>/reports. ChromIQ never tried to
# remove that folder: it is where the reports it would have to CHANGE live.
# The window now has a headline and says what the folders are.
# {folders} is one folder per line; {count} is how many.
M_RUN_DELETE_REPORTS_LOCKED = _m(
    "M-RUN-DELETE-REPORTS-LOCKED",
    "Profile run {n} was not deleted",
    "Nothing was deleted. Deleting this run renumbers the runs after it, and "
    "the saved reports that name those runs by number must be renumbered "
    "with them. ChromIQ is not allowed to change the reports in these "
    "folders:\n\n{folders}\n\n"
    "Make them writable, or move the project somewhere you may write, and "
    "try again.",
    body_one="Nothing was deleted. Deleting this run renumbers the runs "
    "after it, and the saved reports that name those runs by number must be "
    "renumbered with them. ChromIQ is not allowed to change the reports in "
    "this folder:\n\n{folders}\n\n"
    "Make it writable, or move the project somewhere you may write, and try "
    "again.",
    count_key="count",
    approved=False)

# --- APPROVED (#182 A6, Knut 5817809396; words approved in 5820871320):
# Report Scope names a profile run the report covered that has since been
# deleted ------------------------------------------------------------------
#
# Knut, 5820871320: *"Given the above, the message is accepted"*, the above
# being that "profile run", "verification run" and "calibration run" are
# defined in the Dictionary help card and used the same way everywhere
# (K36-3). "Profile run" here is that defined term: the numbered run (run 2),
# whichever of its measurements the report covered.
#
# The bar's Delete renumbers the later runs and turns a saved report's
# reference to the deleted run into ``runs/runN.deleted``, which no folder
# ever answers. The report then shows fewer measurements than it was written
# about, and only an Update said why. Report text (window and PDF), so it is
# written for a reader of the document: nothing about ChromIQ's buttons.
# ``{runs}`` is `deleted_runs_label`'s: "run 2", "run 2 and run 4", or with
# the project's name when the report covers more than one project.
M_REPORT_SCOPE_RUN_DELETED = _m(
    "M-REPORT-SCOPE-RUN-DELETED",
    "Part of this report has since been deleted",
    "This report also covered {count} profile runs that have since been "
    "deleted ({runs} when the report was written). Their measurements are no "
    "longer in the report.",
    body_one="This report also covered a profile run that has since been "
    "deleted ({runs} when the report was written). Its measurements are no "
    "longer in the report.",
    count_key="count",
    approved=True)   # Knut, #182 5820871320

#: How `M_REPORT_SCOPE_RUN_DELETED` names one deleted run (A6). Module
#: constants, because the extractor resolves ``tr(NAME)`` only for those.
_DELETED_RUN = "run {n}"
_DELETED_RUN_OF = "{project}, run {n}"
_DELETED_RUNS_JOIN = "{first} and {last}"


def deleted_runs_label(entries: "list[tuple[str, str]]",
                       several_projects: bool) -> str:
    """``{runs}`` of M-REPORT-SCOPE-RUN-DELETED for ``[(project, n)]``."""
    names = [tr(_DELETED_RUN_OF).format(project=p, n=n) if several_projects
             else tr(_DELETED_RUN).format(n=n) for p, n in entries]
    if len(names) <= 1:
        return "".join(names)
    return tr(_DELETED_RUNS_JOIN).format(first=", ".join(names[:-1]),
                                         last=names[-1])


# --- APPROVED (#182 A10, Knut 5817809396; words approved in 5820871320): a
# chart with no paper patch -------------------------------------------------
#
# "Paper white" was the lightest measured patch; on a chart with no patch
# printed with no ink that is a light colour or grey, which was printed as
# the paper, drawn in its graph and divided into the readings. It now reads
# N-A with this numbered note. Report text: for a reader of the document.
#
# **PER MEASURED SHEET, NOT PER REPORT (K36-4).** Knut, 5820871320: *"do you
# mean the "chart sheet" or do you mean "nothing in this report"? Make sure
# the text cannot be misunderstood. Then this message is accepted."* The code
# decides it per measurement: `build_report` finds the paper patch and
# chooses the yardstick for each measured sheet on its own, and the note is
# attached to that sheet's "Paper white" line. A report can hold sheets of
# several charts, so the words name the sheet and say that the rest of the
# report is not affected.
#
# **"SHEET" WAS STILL UNCLEAR (Knut, 5824834975, on the four K37 notes that
# share these words).** Reworded 2026-09-25 in the report's own vocabulary:
# the measurement ("Detailed data per measurement"), which is what the note is
# decided for. The approval above is kept; §M records the rewording.
M_REPORT_NO_PAPER_PATCH = _m(
    "M-REPORT-NO-PAPER-PATCH",
    "This chart has no paper patch",
    "The chart of this measurement has no patch printed with no ink, so "
    "this measurement has no paper white of its own. Every colour of this "
    "measurement is therefore judged as measured, in absolute Lab, and none "
    "relative to the paper. Only the measurements that carry this note are "
    "judged this way; the report's other measurements are judged as usual.",
    approved=True)   # Knut, #182 5820871320


# --- PROPOSED (#182 K37, Knut 5822758830, answer 1): a sheet printed with an
# intent that maps white to the paper, whose chart has no paper patch -------
#
# Knut: *"Recommendation: (e), with a numbered note on the sheet, and (b)
# only when no profile can be read."* (§32.6 and §33 of
# `docs/design/measurement_report_limits.md`.)
#
# (e) The sheet is judged relative to the paper white of the profile it was
# printed through (else the run's own profile). M-REPORT-NO-PAPER-PATCH says
# "every colour on this sheet is therefore judged as measured, in absolute
# Lab", which is FALSE on such a sheet, so this note takes its place on that
# sheet's "Paper white" line and says both things: why the paper white reads
# N-A, and where the paper white the colours were judged against came from.
# The approved message stays on every sheet where its words are true.
M_REPORT_PAPER_WHITE_FROM_PROFILE = _m(
    "M-REPORT-PAPER-WHITE-FROM-PROFILE",
    "Paper white taken from the profile",
    "The chart of this measurement has no patch printed with no ink, so "
    "this measurement has no paper white of its own. The chart was printed "
    "with an intent that maps white to the paper, so the colours of this "
    "measurement are judged relative to the paper white recorded in the "
    "profile {profile} (L* {L}, a* {a}, b* {b}), which is the paper that "
    "profile was made for. If the measured paper differs from it (another "
    "batch, or paper that has aged), the results can be off by a little. "
    "Only the measurements that carry this note are judged this way; the "
    "report's other measurements are judged as usual.",
    approved=True)   # Knut, #182 5824834975 ("sheet" reworded)

# --- PROPOSED (#210, Basti 2026-10-15): the paper patch was measured much
# darker than other patches of the same sheet ---------------------------------
#
# A forum user's SELPHY report took an orange reading (L* 43) as "paper
# white": strip 7 was read one patch out, so patch 7D held another patch's
# colour. Ink only ever darkens the paper, so the patch printed with no ink is
# the lightest of its sheet (or within a few L* of it), whatever the paper's
# own tint: a coloured paper never trips this. Shown as a warning in the
# measurement's detailed data, and the report goes on with that paper white.
# Report text (K18, §19.1 of measurement_report_limits.md): causes, no
# ChromIQ how-to. {loc}/{L}/{a}/{b}: the paper patch; {lighter_loc}/
# {lighter_L}: the lightest reading; {dl}: how much lighter it is.
M_REPORT_PAPER_WHITE_DOUBT = _m(
    "M-REPORT-PAPER-WHITE-DOUBT",
    "This paper white does not look like paper",
    "The paper white of this measurement comes from patch {loc}, the patch "
    "printed with no ink. It was measured at L* {L}, a* {a}, b* {b}, while "
    "patch {lighter_loc} of the same measurement reads L* {lighter_L}, which "
    "is {dl} L* lighter.\n\n"
    "Ink can only make paper darker, so the patch with no ink is normally the "
    "lightest patch of the sheet, or within a few L* of it. That holds for "
    "white, cream and coloured papers alike, because the paper's own colour "
    "is in every patch. A difference this large usually means the reading of "
    "{loc} is not a reading of the bare paper: the instrument may have slipped "
    "by a patch along the strip, a strip may have been read in the wrong "
    "place, or the chart may have been printed with colour management, which "
    "puts ink on the paper patch too.\n\n"
    "The results of this measurement are worked out with this paper white "
    "all the same, so every value that is judged relative to the paper may "
    "be off: read this measurement's figures above with that in mind.",
    approved=False)   # proposed, 4.3.5 beta 8 (#210)


# (b) No profile could be read, so the sheet stays in absolute Lab. The note
# travels with every row whose verdict that moves (the colour-difference,
# control-strip, gamut, grey-balance, tone-ramp and evenness rows of that
# sheet), so a reader of a FAIL sees why it may not be the print's fault.
# M-REPORT-NO-PAPER-PATCH stays on the sheet's "Paper white" line: on this
# sheet its words are true.
M_REPORT_JUDGED_ABSOLUTE_NO_PAPER_WHITE = _m(
    "M-REPORT-JUDGED-ABSOLUTE-NO-PAPER-WHITE",
    "Judged without a paper white",
    "The chart of this measurement was printed with an intent that maps "
    "white to the paper, so its colours should be judged relative to its "
    "paper white. The chart has no patch printed with no ink, and no "
    "profile could be read to take the paper white from, so these rows of "
    "this measurement are judged as measured, in absolute Lab. The paper's "
    "own lightness and tint then count against every colour, so these "
    "results can read worse than the print is (on typical papers by about "
    "1.5 to 3 ΔE00 on the averages), and a limit can fail for that reason "
    "alone. Only the measurements that carry this note are judged this way; "
    "the report's other measurements are judged as usual.",
    approved=True)   # Knut, #182 5824834975 ("sheet" reworded)

# --- PROPOSED (#182 K37 (i), Knut 5823088098 "Yes do so", on our
# 5823015844): on a FROM PROFILE GAMUT chart the control strip's seven ink
# and black corner rungs are compared with the profile's prediction; the
# cube-corner table keeps the ideal values. The note on the three
# control-strip rows says a corner patch has two comparisons. ---------------
M_REPORT_STRIP_CORNERS_PREDICTED = _m(
    "M-REPORT-STRIP-CORNERS-PREDICTED",
    "A corner patch is compared two ways",
    "In this measurement the chart's solid ink, overprint and black patches "
    "are compared two ways. In the cube-corner table each is compared with "
    "its ideal value, which shows how far this printer's colour is from the "
    "ideal one. In the control-strip rows each is compared with the colour "
    "the profile predicts for it, like every other patch of this chart, "
    "which shows how accurately it was printed. Only the measurements that "
    "carry this note are judged this way; the report's other measurements "
    "are judged as usual.",
    approved=True)   # Knut, #182 5824834975 ("sheet" reworded)

# ...and when no profile can be read to ask: today's comparison stays.
M_REPORT_STRIP_CORNERS_IDEAL = _m(
    "M-REPORT-STRIP-CORNERS-IDEAL",
    "Corner patches compared with their ideal values",
    "No profile could be read to predict the colours of this measurement's "
    "solid ink, overprint and black patches, so in the control-strip rows "
    "they are compared with their ideal values, as in the cube-corner "
    "table. That difference is mostly how far this printer's colours are "
    "from the ideal ones, not a printing error, so these rows can read "
    "worse than the print is. Only the measurements that carry this note "
    "are judged this way; the report's other measurements are judged as "
    "usual.",
    approved=True)   # Knut, #182 5824834975 ("sheet" reworded)

# --- APPROVED (#182 K49, (b2), Knut 5841092535: "Should (b2) be built?
# Answer: Yes."): the paper row and the two solid rows compare the
# measurement with its profile's own description of the printing condition.
# The cube-corner table keeps the ideal values (§32.5 reversed for the two
# solid rows only), so a row and the table can read very differently about
# the same patch; the note on the row says why. Both notes APPROVED by Knut
# in 5845588201: *"Messages "M-REPORT-SOLIDS-PREDICTED" and
# "M-REPORT-PAPER-AGAINST-PROFILE" accepted."* ------------------------------
M_REPORT_SOLIDS_PREDICTED = _m(
    "M-REPORT-SOLIDS-PREDICTED",
    "Solid colours compared with the profile's prediction",
    "In this measurement the solid cyan, magenta, yellow and black patches "
    "are compared with the colours the profile predicts for them, which "
    "shows how accurately they were printed. The cube-corner table compares "
    "the same patches with their ideal values, which shows how far this "
    "printer's colours are from the ideal ones, so the two can differ a lot.",
    approved=True)   # Knut, #182 5845588201: "accepted"

# --- PROPOSED: a sheet printed through its profile, judged twice (beta 12) ---
#: Knut, #182 6045500910, answer 1 ("OK" to question 1 of 6044584365): the
#: profile's accuracy against its own prediction, and colour fidelity against
#: the TRUE source colour on in-gamut patches only. The ruling is CONFIRMED
#: (verification_printing_and_target.md B3, measurement_report_limits.md §58);
#: the words are ours and wait here. {profile}: the source profile's file name
#: (sRGB.icm); {intent}: the intent's name as the report prints it
#: ("relative colorimetric").
_REPORT_PROFILE_ACCURACY_HEADING = (
    "Profile accuracy (ΔE00 against the profile's own prediction)")
_REPORT_SOURCE_HEADING = (
    "Colour accuracy (ΔE00 against the colours the sheet was converted from)")
_REPORT_SOURCE_REFERENCE = (
    "the colours the sheet was converted from: the chart's colours in "
    "{profile}, {intent}. Only the colours inside the profile's gamut "
    "({intent}) are judged; the others are shown beyond the gamut, for "
    "information.")
_REPORT_SOURCE_MEASURED = (
    "two things: how faithfully the colours inside the profile's gamut were "
    "reproduced, and how accurate the profile is against its own prediction")
#: k40 (Knut 6059912998, answer 1): a failed table fails the sheet, so the
#: beta-12 line ("these words do not change the sheet's verdict") is revised.
#: The beta-12 line, kept for a report SAVED by beta 12 to 14 and shown as
#: it was saved (§53): its Overall word did not count the table (review of
#: beta 15). The beta-12 line 4 of M-REPORT-THROUGH-PROFILE, unchanged.
_REPORT_PROFILE_ACCURACY_NOTE_BEFORE_K40 = (
    "Every patch, inside the gamut or not, compared with what the profile "
    "predicts for the ink amounts that were really printed. Judged with the "
    "same limits; these words do not change the sheet's verdict.")
_REPORT_PROFILE_ACCURACY_NOTE = (
    "Every patch, inside the gamut or not, compared with what the profile "
    "predicts for the ink amounts that were really printed. Judged with the "
    "same limits, and a value over its limit here also fails the sheet's "
    "overall verdict.")
#: k41 (Knut 6059912998, answer 2): a sheet printed through the perceptual
#: or saturation intent. Its source comparison is shown for information and
#: the profile accuracy table judges it (`measurement_report.
#: RE_RENDERING_INTENTS`). Line 6 replaces line 2, line 7 replaces line 3;
#: lines 8 and 9 are the note on its five colour-accuracy rows.
_REPORT_SOURCE_REFERENCE_INFO = (
    "the colours the sheet was converted from: the chart's colours in "
    "{profile}, {intent}. The sheet was printed with a rendering intent that "
    "changes colours on purpose, so this comparison is shown for information "
    "only and is not judged.")
_REPORT_SOURCE_MEASURED_INFO = (
    "how accurate the profile is against its own prediction. The rendering "
    "intent changed the colours on purpose, so how closely they match the "
    "original colours is shown for information only")
_REPORT_INTENT_PERCEPTUAL_INFO = (
    "This sheet was printed with the perceptual rendering intent, which "
    "changes colours on purpose so that all of them fit inside the printer's "
    "gamut. So this value compares the print with the original colours for "
    "information only and is not judged against a limit. The sheet is judged "
    "on its profile accuracy instead: every patch against what the profile "
    "predicts for the ink amounts that were really printed.")
_REPORT_INTENT_SATURATION_INFO = (
    "This sheet was printed with the saturation rendering intent, which "
    "changes colours on purpose to make them as vivid as the printer allows. "
    "So this value compares the print with the original colours for "
    "information only and is not judged against a limit. The sheet is judged "
    "on its profile accuracy instead: every patch against what the profile "
    "predicts for the ink amounts that were really printed.")
_REPORT_PROFILE_ACCURACY_NONE = (
    "The profile's prediction of this sheet could not be worked out, so the "
    "profile's accuracy is not shown.")
M_REPORT_THROUGH_PROFILE = _m(
    "M-REPORT-THROUGH-PROFILE",
    _REPORT_PROFILE_ACCURACY_HEADING,
    "\n".join((_REPORT_SOURCE_HEADING, _REPORT_SOURCE_REFERENCE,
               _REPORT_SOURCE_MEASURED, _REPORT_PROFILE_ACCURACY_NOTE,
               _REPORT_PROFILE_ACCURACY_NONE, _REPORT_SOURCE_REFERENCE_INFO,
               _REPORT_SOURCE_MEASURED_INFO, _REPORT_INTENT_PERCEPTUAL_INFO,
               _REPORT_INTENT_SATURATION_INFO)),
    approved=False)

# --- PROPOSED: the chart preview shows the sheet as it will print (beta 12) -
#: Knut, #182 6045500910 answer 4: "preview should always look as paper would
#: look printed, assuming normal printing path"; Basti 6045468325: show the
#: soft-proofed version and "a little indicator that gives this information
#: without being a distraction". The behaviour is theirs, the words are ours.
#: The headline is the indicator over a page shown through the run's profile
#: (printed raw); line 1 the indicator of a page printed through the profile;
#: lines 2 to 4 the indicator of a page shown as its device values (no
#: profile yet, pages carrying the printer calibration, a conversion that
#: failed). Lines 5 to 9 are the indicator's tooltips, in the same order.
#: {profile}: the run profile's file name; {source}: the source profile's
#: file name; {intent}: the print's intent ("relative colorimetric").
_PREVIEW_AS_PRINTED_RAW = "As on paper, via the run's profile"
_PREVIEW_AS_PRINTED_THROUGH = "As on paper, printed through the profile"
_PREVIEW_DEVICE_NO_PROFILE = "Device values, no profile yet"
_PREVIEW_DEVICE_CALIBRATED = "Device values, calibrated pages"
_PREVIEW_DEVICE_FAILED = "Device values, profile not applied"
_PREVIEW_TIP_RAW = (
    "The preview shows this chart as it prints: the ink amounts in the file, "
    "as the run's profile {profile} predicts them on paper, with the paper "
    "shown as white. What is printed does not change.")
_PREVIEW_TIP_THROUGH = (
    "The preview shows this chart as it prints through the profile: its "
    "colours converted from {source} to {profile} ({intent}), as ChromIQ "
    "converts them when printing, then as the profile predicts them on "
    "paper, with the paper shown as white. What is printed does not change.")
_PREVIEW_TIP_NO_PROFILE = (
    "The preview shows the ink amounts in the file as screen colours, so it "
    "can look lighter or more colourful than the print. Once this run has a "
    "profile, the preview shows the chart as it prints.")
_PREVIEW_TIP_CALIBRATED = (
    "The pages of this chart carry the printer calibration, which the "
    "profile does not describe, so the preview shows the ink amounts in the "
    "file as screen colours.")
_PREVIEW_TIP_FAILED = (
    "ArgyllCMS could not convert this page through {profile}, so the "
    "preview shows the ink amounts in the file as screen colours.")
#: Basti, 2026-10-08: the indicator is also the SWITCH between the two views,
#: and stays small: collapsed an icon, on hover a short line. Line 10 and 11
#: are that line's view, lines 12 and 13 what a click does (shown beside it);
#: line 14 closes the tooltip of a page shown as on paper, line 15 is the
#: tooltip of a page shown as device values by choice, line 16 closes the
#: tooltip of a page that has no view on paper (lines 7 to 9). {keys}: the
#: platform's spelling of the shortcut (⌘Y, Ctrl+Y).
_PREVIEW_CHIP_PAPER = "As on paper"
_PREVIEW_CHIP_DEVICE = "Device values"
_PREVIEW_CHIP_TO_DEVICE = "click: device values"
_PREVIEW_CHIP_TO_PAPER = "click: as on paper"
_PREVIEW_TIP_CLICK_DEVICE = (
    "Click here, or press {keys}, to see the ink amounts in the file as "
    "screen colours instead. ChromIQ remembers your choice in Create Chart, "
    "Print Chart and Measure.")
_PREVIEW_TIP_DEVICE_CHOSEN = (
    "You chose to see the ink amounts in the file as screen colours, so the "
    "preview can look lighter or more colourful than the print. Click here, "
    "or press {keys}, to see the chart as it prints through {profile} again. "
    "What is printed does not change.")
_PREVIEW_TIP_NO_SWITCH = (
    "This page cannot be shown as on paper, so a click changes nothing here.")
M_PREVIEW_AS_PRINTED = _m(
    "M-PREVIEW-AS-PRINTED",
    _PREVIEW_AS_PRINTED_RAW,
    "\n".join((_PREVIEW_AS_PRINTED_THROUGH, _PREVIEW_DEVICE_NO_PROFILE,
               _PREVIEW_DEVICE_CALIBRATED, _PREVIEW_DEVICE_FAILED,
               _PREVIEW_TIP_RAW, _PREVIEW_TIP_THROUGH, _PREVIEW_TIP_NO_PROFILE,
               _PREVIEW_TIP_CALIBRATED, _PREVIEW_TIP_FAILED,
               _PREVIEW_CHIP_PAPER, _PREVIEW_CHIP_DEVICE,
               _PREVIEW_CHIP_TO_DEVICE, _PREVIEW_CHIP_TO_PAPER,
               _PREVIEW_TIP_CLICK_DEVICE, _PREVIEW_TIP_DEVICE_CHOSEN,
               _PREVIEW_TIP_NO_SWITCH)),
    approved=False)

# --- APPROVED (Sebastian, 2026-10-08): Simulate paper white, inside the preview's indicator (beta 14)
#: Basti, 2026-10-08: "when the user hovers the label icon and it extends and
#: the proof view is active could then there be also a button inside that
#: activates and deactivates simulate paper white? ... the choice should also
#: be remembered." The behaviour is his, the words are ours. The headline is
#: the small button's label inside the open indicator (only while a page is
#: shown as on paper); line 1 is the button's name for a screen reader,
#: line 2 the indicator's name while the paper white is simulated; lines 3
#: and 4 the button's tooltip when off and when on; lines 5 and 6 replace
#: the indicator's explanation (M-PREVIEW-AS-PRINTED lines 5 and 6) while
#: the paper white is simulated. Placeholders as in M-PREVIEW-AS-PRINTED.
_PREVIEW_PAPER_WHITE = "Paper white"
_PREVIEW_PAPER_WHITE_NAME = "Simulate paper white"
_PREVIEW_CHIP_PAPER_WHITE_ON = "As on paper, paper white simulated"
_PREVIEW_PAPER_WHITE_TIP_OFF = (
    "Simulate paper white is off: the paper is shown as the screen's white. "
    "Click, or press Space, to show the paper in its own tone, as the run's "
    "profile describes it. ChromIQ remembers your choice.")
_PREVIEW_PAPER_WHITE_TIP_ON = (
    "Simulate paper white is on: the paper is shown in its own tone, as the "
    "run's profile describes it (absolute colorimetric), and every colour "
    "sits on it as on the sheet. Click, or press Space, to show the paper as "
    "white again.")
_PREVIEW_TIP_RAW_PAPER = (
    "The preview shows this chart as it prints: the ink amounts in the file, "
    "as the run's profile {profile} predicts them on paper, with the paper "
    "in its own tone (paper white simulated). What is printed does not "
    "change.")
_PREVIEW_TIP_THROUGH_PAPER = (
    "The preview shows this chart as it prints through the profile: its "
    "colours converted from {source} to {profile} ({intent}), as ChromIQ "
    "converts them when printing, then as the profile predicts them on "
    "paper, with the paper in its own tone (paper white simulated). What is "
    "printed does not change.")
M_PREVIEW_PAPER_WHITE = _m(
    "M-PREVIEW-PAPER-WHITE",
    _PREVIEW_PAPER_WHITE,
    "\n".join((_PREVIEW_PAPER_WHITE_NAME, _PREVIEW_CHIP_PAPER_WHITE_ON,
               _PREVIEW_PAPER_WHITE_TIP_OFF, _PREVIEW_PAPER_WHITE_TIP_ON,
               _PREVIEW_TIP_RAW_PAPER, _PREVIEW_TIP_THROUGH_PAPER)),
    approved=True)  # Sebastian, 2026-10-08

# --- PROPOSED: the slow-chart window of a build with no profile (beta 12) ---
#: The window that offers the faster patch layout (ui/dialogs/
#: slow_chart_dialog.py) was written for a refinement chart: "with certain
#: pre-conditioning profiles", "the same profile", "for a refinement chart".
#: A plain chart (no targen -c) shows this text instead; a build with a
#: profile keeps the window's own text. Headline and buttons are unchanged.
M_CHART_SLOW_NO_PROFILE = _m(
    "M-CHART-SLOW-NO-PROFILE",
    "This chart is taking longer than usual",
    "ChromIQ hasn't frozen: your chart is still being built in the "
    "background. On larger (multi-page) charts, Argyll's standard way of "
    "arranging the colour patches can slow down dramatically, and that's "
    "what's happening here.\n\n"
    "You have three choices:\n\n"
    "• Keep waiting: let it finish with the highest-quality patch layout. Be "
    "aware this may take a very long time, and there's no reliable way to "
    "predict how long.\n\n"
    "• Rebuild with the faster layout (recommended): ChromIQ stops this "
    "attempt and immediately rebuilds the same chart, with the same number "
    "of patches, using a different patch-arrangement method that doesn't "
    "suffer from this slowdown. The patches are still spread evenly through "
    "the colour space, and it usually finishes in under a second.\n\n"
    "• Cancel: stop building the chart. Nothing is saved.",
    approved=False)

M_REPORT_PAPER_AGAINST_PROFILE = _m(
    "M-REPORT-PAPER-AGAINST-PROFILE",
    "Paper compared with the profile's paper",
    "In this measurement the paper is compared with the paper white recorded "
    "in the profile (the one the chart was printed through, or else the "
    "profile of its run), which is the paper that profile was made for. The "
    "cube-corner table compares the same patch with the chart's own aim for "
    "white, an ideal white, so the two can differ.",
    approved=True)   # Knut, #182 5845588201: "accepted"

# --- APPROVED: a saved report worked out by an earlier version (challenge 5
# of beta 42, M1, B8-1091). Its verdicts are kept (§6); a rule introduced since
# (K34's paper patch, K37's paper white from the profile and the strip corners
# against the profile's prediction) would work some of its rows out
# differently, and the rebuilt notes would contradict the kept words. The page
# shows the report as it was saved and says so, once.
# K39-1 (Knut, #182 5831246553): approved except "Update works the report out
# again.", because report text never names a feature, an action or a button of
# the app. The last sentence now speaks of the topic in general terms.
M_REPORT_WORKED_OUT_EARLIER = _m(
    "M-REPORT-WORKED-OUT-EARLIER",
    "Worked out by an earlier version",
    "This report was worked out by an earlier version of ChromIQ and is "
    "shown as it was saved. This version works some of its rows out "
    "differently. A newer report of the same measurements would be worked "
    "out the current way.",
    approved=True)   # Knut, #182 5831246553 (the UI reference removed)

# --- PROPOSED: a new report with a date whose measurement is gone (B8-1500) --
# Knut, #182 5857473253: a new or updated report is made entirely by the
# current version, every date worked out again from its measurement. Where a
# date's measurement is no longer on disk as it was measured, nothing can be
# worked out again, and its figures are the ones an earlier report saved. The
# report says so, rather than mixing them silently with this version's.
M_REPORT_NOT_WORKED_OUT = _m(
    "M-REPORT-NOT-WORKED-OUT",
    "Figures an earlier report saved",
    "The measurements of {dates} are no longer on disk as they were "
    "measured, so they could not be worked out again. Their figures are the "
    "ones an earlier report saved, worked out by the version of ChromIQ that "
    "saved it.",
    count_key="n",
    body_one=
    "The measurement of {dates} is no longer on disk as it was measured, so "
    "it could not be worked out again. Its figures are the ones an earlier "
    "report saved, worked out by the version of ChromIQ that saved it.",
    approved=True)   # Knut, #182 5858874320, 2026-09-27: "Approved."

# --- APPROVED (K59, Knut #182 5849392788; approved in 5850164956): A SHEET PRINTED RAW, OPTION C ---
# *"use recommended option C"*, with *"The word drift is not used at all ...
# Use the word "Change" instead of "Drift""* and, on the cell word, *"can we
# use the INFO but also have a numbered reference to a note that explains the
# issue, where that is relevant?"*. His answer to "I will propose the
# reworded sentence under the results, the guide entry and the "Judged
# against" text for your approval before they ship": *"Ok"*.
#
# Every text below replaced one that is false under his ruling (a cell or a
# sentence that says "drift" of a single sheet, a "Judged against" of "—"
# beside a column that says nothing about how it was printed). All fourteen
# were APPROVED by Knut in #182 5850164956: *"All messages under "B.
# PROPOSED, FOR YOUR APPROVAL (14 texts, all shown before approval)" are
# approved."*
# `tests/test_k59_no_drift_in_the_report.py` pins which one is used where.

#: The numbered note on a value of a raw sheet shown for information. Only on
#: the rows that compare the print with the chart's design colours
#: (`measurement_report.ROWS_COMPARED_WITH_THE_DESIGN`), which is where it is
#: "relevant": a repeatability row compares readings with readings, and the
#: paper and solid rows are compared with the profile.
M_REPORT_RAW_PRINT_INFO = _m(
    "M-REPORT-RAW-PRINT-INFO",
    "A value of a sheet printed raw, shown for information",
    "This sheet was printed raw, without the profile, so this value is shown "
    "for information only and is not judged: it compares the print with the "
    "chart's design colours, which a sheet printed without the profile is not "
    "expected to match closely.",
    approved=True)   # Knut, #182 5850164956

#: "Judged against" of a raw sheet's column, where it judged its paper or
#: solid rows ({set} is the limit set's name, as every other column shows it).
M_REPORT_RAW_JUDGED_AGAINST = _m(
    "M-REPORT-RAW-JUDGED-AGAINST",
    "Judged against, a sheet printed raw",
    "{set} (printed raw)",
    approved=True)   # Knut, #182 5850164956

#: ...and where it judged nothing (every value INFO or N-A).
M_REPORT_RAW_NOT_JUDGED = _m(
    "M-REPORT-RAW-NOT-JUDGED",
    "Judged against, a sheet printed raw that judged nothing",
    "not judged (printed raw)",
    approved=True)   # Knut, #182 5850164956

#: The Overall word's sentence (tooltip, one-page summary) of a raw column
#: that judged nothing. It replaces the profiling sheet's "It was measured to
#: build a profile rather than to check one", which is false of a
#: verification sheet; the same sentence is `compliance_sets.
#: SUMMARY_REASONS["raw_print"]`.
M_REPORT_RAW_OVERALL = _m(
    "M-REPORT-RAW-OVERALL",
    "Overall, a sheet printed raw that judged nothing",
    "This sheet was printed raw, without the profile, so its values are shown "
    "for information only and nothing on it was judged.",
    approved=True)   # Knut, #182 5850164956

#: The sentence under Report Results where a raw column judged ALL THREE of
#: its paper and solid rows, in every raw column: Knut's approved K51 clause
#: ("the paper and the solid colours are judged against the profile; the
#: other colours are compared with the chart's design colours for
#: information") is exactly true there and kept verbatim. Only the first
#: sentence, which named the "drift" cells, is new.
M_REPORT_RAW_RESULTS_JUDGED = _m(
    "M-REPORT-RAW-RESULTS-JUDGED",
    "Under the results, sheets printed raw that judged their paper and solids",
    "Columns marked “printed raw” under “Judged against” are sheets printed "
    "without the profile. On them the paper and the solid colours are judged "
    "against the profile; the other colours are compared with the chart's "
    "design colours for information, because a sheet printed raw is not "
    "expected to match the design closely, and PASS or FAIL there would be "
    "unfair to a perfectly healthy printer. For those sheets the detailed "
    "chapter shows how far the printer has moved since the previous raw "
    "check.",
    approved=True)   # Knut, #182 5850164956

#: ...where a raw column judged some of those rows but not all (a set that
#: limits the paper only, as ISO 12647-8 does; a row that read N-A). Challenge
#: 9 of beta 44: the clause must be true of exactly the rows judged.
M_REPORT_RAW_RESULTS_SOME = _m(
    "M-REPORT-RAW-RESULTS-SOME",
    "Under the results, sheets printed raw that judged some of their paper and "
    "solid rows",
    "Columns marked “printed raw” under “Judged against” are sheets printed "
    "without the profile. On them the paper and the solid colours are judged "
    "against the profile where the limit set has a limit for them and the "
    "measurement can answer them; the other colours are compared with the "
    "chart's design colours for information, because a sheet printed raw is "
    "not expected to match the design closely, and PASS or FAIL there would "
    "be unfair to a perfectly healthy printer. For those sheets the detailed "
    "chapter shows how far the printer has moved since the previous raw "
    "check.",
    approved=True)   # Knut, #182 5850164956

#: ...and where no raw column judged anything.
M_REPORT_RAW_RESULTS = _m(
    "M-REPORT-RAW-RESULTS",
    "Under the results, sheets printed raw that judged nothing",
    "Columns marked “printed raw” under “Judged against” are sheets printed "
    "without the profile. They are not expected to match the design closely, "
    "and PASS or FAIL would be unfair to a perfectly healthy printer, so their "
    "values are shown for information. For those sheets the detailed chapter "
    "shows how far the printer has moved since the previous raw check.",
    approved=True)   # Knut, #182 5850164956

#: "How to read this report": the paragraph about a raw column. The last
#: sentence, about the Overall word, is the one the guide carried before.
M_REPORT_RAW_GUIDE_JUDGED = _m(
    "M-REPORT-RAW-GUIDE-JUDGED",
    "How to read this report, a sheet printed raw",
    "A column marked “printed raw” under “Judged against” is a sheet printed "
    "without the profile. Its paper and solid colour rows are judged against "
    "the profile where the limit set has a limit for them; its values that "
    "compare the print with the chart's design colours read INFO, with a "
    "numbered note that says so. A column's Overall word is PASS when every "
    "row that could be checked passed; a row the test chart used could not "
    "answer is not counted as a failure, and the sentence under the word says "
    "how many there were.",
    approved=True)   # Knut, #182 5850164956

#: ...in a document whose raw columns judged nothing.
M_REPORT_RAW_GUIDE = _m(
    "M-REPORT-RAW-GUIDE",
    "How to read this report, a sheet printed raw that judged nothing",
    "A column marked “printed raw” under “Judged against” is a sheet printed "
    "without the profile. Its values that compare the print with the chart's "
    "design colours read INFO, with a numbered note that says so. A column's "
    "Overall word is PASS when every row that could be checked passed; a row "
    "the test chart used could not answer is not counted as a failure, and "
    "the sentence under the word says how many there were.",
    approved=True)   # Knut, #182 5850164956

#: The detailed chapter, under a raw sheet's table (Knut: "Change", not
#: "Drift"). The first raw sheet of a chart:
M_REPORT_RAW_BASELINE = _m(
    "M-REPORT-RAW-BASELINE",
    "The first raw check of a chart",
    "This sheet was printed raw, without the profile, and it is the first raw "
    "check of this chart: it is the baseline that later raw checks of this "
    "chart are compared with.",
    approved=True)   # Knut, #182 5850164956

#: ...a raw sheet whose previous raw check used another chart:
M_REPORT_RAW_INCOMPARABLE = _m(
    "M-REPORT-RAW-INCOMPARABLE",
    "A raw check after one of a different chart",
    "This sheet was printed raw, without the profile. The previous raw check "
    "used a different chart, so the change from print to print cannot be "
    "measured for this pair; the next raw check of THIS chart will start a "
    "fresh comparison.",
    approved=True)   # Knut, #182 5850164956

#: ...the print-to-print comparison with the previous raw check. Knut: "A
#: Comparison against another value cannot conclude that it is a drift. It is
#: better that a person looks at the trend to diagnose this."
M_REPORT_RAW_CHANGE = _m(
    "M-REPORT-RAW-CHANGE",
    "Change since the previous raw check",
    "Change since the previous raw check ({prev}): average {avg} ΔE00, "
    "maximum {max}: this print measured against that print, patch by patch, "
    "{n} patches. Small numbers mean the printer still behaves as it did "
    "then; larger numbers mean it has changed since. Whether it keeps "
    "changing in one direction can be read from the trend graphs, across all "
    "the dated checks. (PASS and FAIL against the report's limit set are not "
    "shown here: a raw sheet is not expected to match the design closely, so "
    "it would fail even a perfectly healthy printer.)",
    approved=True)   # Knut, #182 5850164956

#: ...a raw sheet with no comparison record at all:
M_REPORT_RAW_SHEET = _m(
    "M-REPORT-RAW-SHEET",
    "A sheet printed raw",
    "This sheet was printed raw, without the profile. Its figures compared "
    "with the chart's design colours describe the distance from the design, "
    "and what matters is how they change between dated checks, not their "
    "size.",
    approved=True)   # Knut, #182 5850164956

#: The opening of a report whose sheets were printed both ways (B8-1380).
#: Knut: *"The use of the word “drift” for a chart printed raw is not a good
#: wording ... When that is resolved and the message reworded, the rest of
#: the message is ok."* Only "marked “drift”" is reworded: the others are now
#: marked "printed raw" under "Judged against". Shown because
#: the approved sentence it replaces ("It was verified by printing a chart
#: through that profile") is false of the raw sheets.
M_REPORT_MIXED_OPENING = _m(
    "M-REPORT-MIXED-OPENING",
    "The opening of a report of sheets printed both ways",
    "This report judges the profile built in {where}. Some of its sheets were "
    "printed through that profile and compared with the chart's own aim "
    "values; the others, marked “printed raw”, were printed without it. The "
    "measurements it covers are listed under Report Scope.",
    approved=True)   # Knut, #182 5850164956

#: The opening of a report ACROSS RUNS whose sheets were printed both ways
#: (B8-1397). Knut, #182 5850164956, D2: *"Accepted."*, verbatim.
M_REPORT_MIXED_OPENING_RUNS = _m(
    "M-REPORT-MIXED-OPENING-RUNS",
    "The opening of a report across runs of sheets printed both ways",
    "This report judges the profiles built in {where}. Some of their sheets "
    "were printed through their profiles and compared with the charts' own "
    "aim values; the others, marked “printed raw”, were printed without them. "
    "The measurements it covers, and the profile run each comes from, are "
    "listed under Report Scope.",
    approved=True)   # Knut, #182 5850164956 (D2, "Accepted.")

#: The K59 texts as one tuple, in the order PROPOSALS.txt lists them (all
#: fourteen approved by Knut in #182 5850164956).
K59_TEXTS = (
    M_REPORT_RAW_PRINT_INFO, M_REPORT_RAW_JUDGED_AGAINST,
    M_REPORT_RAW_NOT_JUDGED, M_REPORT_RAW_OVERALL,
    M_REPORT_RAW_RESULTS_JUDGED, M_REPORT_RAW_RESULTS_SOME,
    M_REPORT_RAW_RESULTS, M_REPORT_RAW_GUIDE_JUDGED, M_REPORT_RAW_GUIDE,
    M_REPORT_RAW_BASELINE, M_REPORT_RAW_INCOMPARABLE, M_REPORT_RAW_CHANGE,
    M_REPORT_RAW_SHEET, M_REPORT_MIXED_OPENING,
)

#: The two remedies of M-REPORT-DELETE-FAILED (re-challenge R2, #8). "Copy
#: the project" is only a remedy for a report that lives in a project; a
#: report across projects lives in the folder that holds them, and copying
#: one project would leave it behind.
_DELETE_REMEDY_PROJECT = ("Give yourself permission to change it, or copy "
                          "the project somewhere you may write, and try "
                          "again.")
_DELETE_REMEDY_OUTSIDE = ("This report is not kept in a project but beside "
                          "the projects it covers. Give yourself permission "
                          "to change it, or copy {place}, the folder that "
                          "holds those projects, somewhere you may write, "
                          "and try again.")


def report_delete_remedy(report_file, stop=None) -> str:
    """The ``{remedy}`` of M-REPORT-DELETE-FAILED for a report at
    *report_file*: the project's remedy when a folder above it holds a
    ``project.json``, otherwise the one that names the folder holding the
    projects (``<ChromIQ folder>/reports/`` or a ``reports/`` beside the
    projects)."""
    from pathlib import Path
    p = Path(str(report_file))
    for up in list(p.parents)[:6]:
        if (up / "project.json").is_file():
            return tr(_DELETE_REMEDY_PROJECT)
    place = p.parent.parent if p.parent.name == "reports" else p.parent
    return tr(_DELETE_REMEDY_OUTSIDE).format(place=str(place))


#: The reasons `report_gone_line` gives, one module constant each so the
#: extractor resolves ``tr(NAME)`` (challenge C, beta 39).
_GONE_PROJECT = "ChromIQ cannot find this project"
_GONE_RUN = "its profile run was deleted"
_GONE_FOLDER = "its folder is no longer in the project"
_GONE_FILE = "its measurement file is no longer in its folder"
_GONE_PLACE_RUN = "{project}, run {run}, {when}: {why}"
_GONE_PLACE_CAL = "{project}, calibration, {when}: {why}"


def report_gone_line(entry: dict) -> str:
    """One line of M-REPORT-UPDATE-NOT-FOUND's or M-REPORT-UPDATE-LEAVES-OUT's
    ``{missing}``: where the measurement was, when it was measured, and why
    it is not there (an entry of `workflow.measurement_report.update_losses`).
    """
    from pathlib import PurePath
    from core.report_refs import DELETED_RUN_SUFFIX
    reason = str(entry.get("reason") or "")
    if reason == "project":
        why = tr(_GONE_PROJECT)
    elif reason == "run_deleted":
        why = tr(_GONE_RUN)
    elif reason == "file":
        why = tr(_GONE_FILE)
    else:
        why = tr(_GONE_FOLDER)
    parts = list(PurePath(str(entry.get("dir") or "")).parts)
    when = str(entry.get("created") or "").replace("T", " ")[:16]
    if parts and parts[-1] == "cal":
        project = parts[-2] if len(parts) >= 2 else ""
        return "•  " + tr(_GONE_PLACE_CAL).format(
            project=project, when=when, why=why)
    run, project = "", ""
    if "runs" in parts:
        i = len(parts) - 1 - parts[::-1].index("runs")
        project = parts[i - 1] if i >= 1 else ""
        run = parts[i + 1] if i + 1 < len(parts) else ""
    if run.endswith(DELETED_RUN_SUFFIX):
        run = run[:-len(DELETED_RUN_SUFFIX)]
    num = run[3:] if run.startswith("run") else run
    return "•  " + tr(_GONE_PLACE_RUN).format(
        project=project, run=num, when=when, why=why)


# --- APPROVED (Sebastian, 2026-10-08): printing in the state a Photoshop print gets (beta 15)
#: Basti, 2026-10-08: a profiling chart must print in exactly the printer state
#: his image prints from Photoshop get ("Photoshop manages colours"). For a
#: Canon IJ or Epson queue the Print Chart tab now sends that job, and the
#: confirmation window says so instead of "Colour management: Off (forced)",
#: which was not true of a Canon on photo paper. Lines 1 to 5 are the window's
#: rows: three row names and three values (the third row is shown for a Canon
#: only, whose own colour processing depends on the paper profile).
_PRINT_ROW_COLOUR = "Colour management"
_PRINT_ROW_COLOUR_BY_CHROMIQ = "By ChromIQ, as when Photoshop manages colours"
_PRINT_ROW_PAPER_PROFILE = "Paper profile"
_PRINT_ROW_PRINTER_COLOUR = "Printer's own colour processing"
_PRINT_ROW_PRINTER_COLOUR_OFF = "Off for this paper"
_PRINT_ROW_PRINTER_COLOUR_ON = "On for this paper type, as for prints from Photoshop"
M_PRINT_COLOUR_CONFIRM = _m(
    "M-PRINT-COLOUR-CONFIRM",
    _PRINT_ROW_COLOUR,
    "\n".join((_PRINT_ROW_COLOUR_BY_CHROMIQ, _PRINT_ROW_PAPER_PROFILE,
               _PRINT_ROW_PRINTER_COLOUR, _PRINT_ROW_PRINTER_COLOUR_OFF,
               _PRINT_ROW_PRINTER_COLOUR_ON)),
    approved=True)  # Sebastian, 2026-10-08 (DECISIONS_print_fix_beta15, A1)

#: After every print, on both routes, ChromIQ reads the job back from the
#: printing system (CUPS) and says what it carries, in the Print Chart tab's
#: status line. Until beta 14 the macOS dialog route "verified" its colour
#: setting by reading back its own dictionary, which could not fail.
_PRINT_JOB_SENT_PROFILE = (
    "Sent as job {job}. The printing system confirms it carries application "
    "colour matching and the paper profile {profile}.")
_PRINT_JOB_SENT_PLAIN = (
    "Sent as job {job}. The printing system confirms it carries application "
    "colour matching.")
_PRINT_JOB_SENT_TAGGED = (
    "The chart went with that same profile attached, so macOS leaves its "
    "colours unchanged.")
_PRINT_JOB_UNREAD = (
    "Sent. ChromIQ could not read the job back from the printing system, so "
    "its colour settings are not confirmed.")
M_PRINT_JOB_CONFIRMED = _m(
    "M-PRINT-JOB-CONFIRMED",
    "Print job sent",
    "\n".join((_PRINT_JOB_SENT_PROFILE, _PRINT_JOB_SENT_PLAIN,
               _PRINT_JOB_SENT_TAGGED, _PRINT_JOB_UNREAD)),
    approved=True)  # Sebastian, 2026-10-08 (DECISIONS_print_fix_beta15, A2)

# --- PROPOSED: the job read back from CUPS is not what ChromIQ sent (beta 15)
#: The window when the job read back from CUPS does not carry what ChromIQ
#: sent. Replaces the beta 14 window "Colour Management Lock Not Verified".
#: {details} is one line per key, built from the first line below; the second
#: line is added when, besides, the chart could not be given the job's paper
#: profile. Sebastian, 2026-10-08, did not approve it: its opening sentence is
#: wrong when the paper profile is the only problem, which now has its own
#: window, M-PRINT-JOB-UNTAGGED.
_PRINT_JOB_DIFFERS_LINE = "{key}: {got} (ChromIQ sent {want})"
_PRINT_JOB_UNTAGGED_LINE = (
    "The chart could not be given the job's own profile, so macOS may convert "
    "its colours.")
M_PRINT_JOB_NOT_AS_SENT = _m(
    "M-PRINT-JOB-NOT-AS-SENT",
    "The print job is not what ChromIQ sent",
    "The job was sent, but the printing system shows other colour settings "
    "on it than ChromIQ asked for:\n\n{details}\n\n"
    "The sheet may not carry the chart's own colours, and a measurement of it "
    "would not describe your printer. If it has not printed yet, cancel it in "
    "the printer's queue and print again.",
    approved=False)

# --- PROPOSED: the chart could not be given the job's paper profile (beta 15)
#: The macOS dialog route tags the chart with the paper profile the job prints
#: with, so macOS leaves its colours alone. When that profile could not be read,
#: or the job read back from CUPS uses another one, and nothing else on the job
#: differs, this window says so (review 2026-10-08: the M-PRINT-JOB-NOT-AS-SENT
#: wording, "other colour settings than ChromIQ asked for", was wrong here).
M_PRINT_JOB_UNTAGGED = _m(
    "M-PRINT-JOB-UNTAGGED",
    "The chart may not print with its own colours",
    "The job was sent, but ChromIQ could not give the chart the profile this "
    "job prints with. macOS may therefore change the chart\u2019s colours "
    "on the way to the printer, and a measurement of that sheet would not "
    "describe your printer.\n\n"
    "If it has not printed yet, cancel it in the printer\u2019s queue and print "
    "again. If this message comes back, turn off \u201cUse default macOS printer "
    "dialog\u201d in Preferences and print from the Print Chart tab directly.",
    approved=False)

# --- APPROVED (Basti, 2026-10-10, "text approved"): printing a verification chart, the Print Chart tab (B3)
#: Knut, #182 6095262115 (2026-10-10): with Run type Verification, the Print
#: Chart tab's notice "seems to describe a profiling run". It is the same
#: notice for every run type; nothing in §M or the verification specification
#: says what a verification print needs. Measured for this proposal on capture
#: queues set up like Knut's HP CLJ5550 (generic PostScript PPD, his own profile
#: assigned in ColorSync): the chart's numbers reach the printer unchanged on
#: both routes, whether the dialog's Color Matching panel is left alone or
#: another profile is chosen in it; but the dialog route hands a PostScript
#: printer the chart as calibrated RGB (CIEBasedABC) where the direct route
#: sends device RGB. Not shown anywhere until approved.
#: REVIEW R3 (2026-10-10), on capture queues, choices made in the panel's own
#: Color Matching sheet: a PostScript queue with a ColorSync profile, a Canon
#: PRO-300 and an Epson ET-8550 queue printed the chart unchanged with the
#: sheet untouched, with another profile picked in it, and (Canon, PostScript)
#: with the vendor's matching chosen. The Epson's "EPSON colour matching"
#: reaches the job as EPIJ_OSColMat=1 (2 otherwise), which ChromIQ does not
#: check, and on a generic CMYK raster queue (CUPS sample HP DeskJet) with a
#: ColorSync profile the re-tag CHANGES the raster (macOS converts from the
#: tag and ignores the output intent there), so the body promises nothing
#: about the sheet and names only the printers where the same profile was
#: measured to leave the chart unchanged. "Calibrated RGB" became "marked as
#: sRGB": the CIEBasedABC is sRGB's (D65 white, Rec. 709 matrix).
M_PRINT_VERIFY_ROUTE = _m(
    "M-PRINT-VERIFY-ROUTE",
    "Printing a verification chart",
    "Print this chart on the same printer, paper, media type and quality as "
    "the profiling chart this profile was made from, and by the same route "
    "(the macOS print dialog, or straight to the printer). The profile "
    "describes the printer only in that state.\n\n"
    "Leave the colour settings in the macOS print dialog as they are, "
    "including its Color Matching panel. When macOS prints the job with a "
    "Canon or Epson paper profile, or with a profile set for a PostScript "
    "printer in ColorSync Utility, ChromIQ gives the chart that same profile "
    "after you close the dialog, so macOS does not change the chart\u2019s "
    "colours.\n\n"
    "On a PostScript printer the two routes do not reach the printer in the "
    "same form: the dialog sends the chart\u2019s colour values marked as "
    "sRGB, which the printer converts with its own colour rendering, and the "
    "direct route sends them as the printer\u2019s own RGB. Print the "
    "profiling chart and its verification charts the same way.",
    approved=True)  # Basti, 2026-10-10 ("text approved"), B5 switched it on
#: Shown (B5) on the Print Chart tab under its notice, on macOS, for a
#: verification run with a chart loaded, on BOTH routes: paragraphs 1 and 3
#: are about choosing the route and hold whichever route is set; paragraph 2
#: is about the macOS print dialog and is shown only while that route is on.



# --- APPROVED (Basti, 2026-10-11) and PROPOSED (k81, 4.3.5): the macOS dialog
# route of a verification print ---------------------------------------------
#: Shown by `ui/tabs/tab_print._update_verify_route_note` (AS-IS, THROUGH,
#: PS-EARLIER) and `_report_job_ticket` (DEVICE-RGB), each only while
#: approved. M-PRINT-VERIFY-ROUTE's paragraphs 2 and 3 are untrue for
#: PostScript printers since ChromIQ sends them its own PostScript on the
#: dialog route, so only its first paragraph is shown.
#: AS-IS and THROUGH: Basti's final wording, approved 2026-10-11 "if every
#: statement is true". Checked by the combined review of 4.3.5 (report folder
#: 2026-10-11_435_combined_review) on capture queues, real app on screen: a
#: PostScript queue (with and without a ColorSync profile) gets the chart as
#: DeviceRGB, every chart pixel unchanged, the same document as the direct
#: route; a Canon PRO-300 and an Epson ET-8550 queue get it tagged with the
#: job's paper profile, raster unchanged from 4.3.4; RGB raster queues (other
#: Canon, Epson, HP, Brother, Gutenprint RGB) unchanged from 4.3.4. NOT true on
#: a queue whose driver takes CMYK raster, where macOS converts the chart into
#: CMYK itself (M-PRINT-CMYK-RASTER-ROUTE): there neither paragraph is shown,
#: and the notice above it carries M-PRINT-CMYK-RASTER-ROUTE instead.
#: RETIRED 2026-10-13 (Basti, 4.3.5 beta 2): M-PRINT-VERIFY-DIALOG-AS-IS and
#: -THROUGH, the verification note's two dialog-route paragraphs, are true
#: only on a printer that is neither a CMYK raster nor a PostScript printer
#: getting the chart as macOS sends it, and the printer is chosen only IN the
#: dialog, so the tab cannot know before it. Dropped from the tab, the
#: catalogue and the language files; their words are kept in §M (RETIRED).
#: REVIEW (combined review of 4.3.5, 2026-10-11): one statement of the wording
#: proposed by k81 was untrue. "the macOS print dialog sent it marked as sRGB"
#: holds for a PostScript queue with no profile set in ColorSync Utility
#: (CIEBasedABC, D65 white); with a profile set there, as on Knut's HP Color
#: LaserJet 5550, 4.3.4 sent the chart marked with THAT profile (CIEBasedDEF,
#: a colour table from the profile, D50 white), measured on capture queues.
#: Corrected below; PROPOSED again and not shown until approved.
M_PRINT_VERIFY_PS_EARLIER = _m(
    "M-PRINT-VERIFY-PS-EARLIER",
    "Printing a verification chart",
    "On a PostScript printer both routes now send the chart as the printer\u2019s own RGB. With ChromIQ 4.3.4 and earlier the macOS print dialog sent it marked as sRGB, or with the profile set for the printer in ColorSync Utility, and the printer converted it with its own colour rendering. A profile made from a chart printed that way describes the printer together with that conversion: print and measure its profiling chart again before you verify it.",
    approved=True)  # Basti, 2026-10-11: corrected wording approved
#: Approved by Basti, 2026-10-11, as proposed; checked by the combined review
#: of 4.3.5: the dialog route's job to a PostScript queue is ChromIQ's own
#: PostScript, DeviceRGB with cups-disable-cmm, every chart pixel unchanged,
#: the page image identical to the direct route's.
M_PRINT_JOB_DEVICE_RGB = _m(
    "M-PRINT-JOB-DEVICE-RGB",
    "The chart went as the printer\u2019s own RGB",
    "The chart went to this PostScript printer as its own RGB values, as the direct route sends it, so neither macOS nor the printer converted its colours.",
    approved=True)  # Basti, 2026-10-11 (approved as proposed; checked)

# --- APPROVED: the PostScript printer's form, 4.3.5 beta 2 -----------------
#: Basti, 2026-10-12: "giving the user the choice here is better because what
#: if he then wants to make use of the profile he created just to notice the
#: app he wants to print from does not support postscript". Measured on capture
#: queues (report folder 2026-10-12_b2_postscript): Photoshop writes its own
#: PostScript; with "Photoshop Manages Colors" and the printer profile it sends
#: DeviceRGB with the converted values (ChromIQ's k81 form); with "Printer
#: Manages Colors" CIEBasedABC (sRGB), or CIEBasedDEF from a document's own
#: profile; Preview goes through macOS: CIEBasedABC (sRGB), or CIEBasedDEF
#: with a ColorSync profile set (4.3.4's form). The row on the Print Chart tab
#: (headline: the row's label; line 1 and 2: its two choices), its help, the
#: notice paragraphs for each form, and the window for a paper the PostScript
#: printer does not list.
#: APPROVED by Basti, 2026-10-13 ("approved for now"), in his own rewording of
#: the builder's proposal (row, choices, help, the own-RGB notice, the paper
#: window); the as-macOS notice is ours, written in the style he gave, and
#: switched on with the rest after the combined review of beta 2 checked
#: every statement on capture queues (report folder
#: 2026-10-13_b2_combined_review).
M_PRINT_PS_FORM_CHOICE = _m(
    "M-PRINT-PS-FORM-CHOICE",
    "Print like",
    "Photoshop (Photoshop Manages Colors)\nPreview and most other apps",
    approved=True)  # Basti, 2026-10-13
M_PRINT_PS_FORM_HELP = _m(
    "M-PRINT-PS-FORM-HELP",
    "How a PostScript printer gets the chart",
    "Choose the way you print your photos. A profile only fits photos that reach the printer the same way as its chart did. This printer can receive the chart in two ways, and ChromIQ uses the one you choose here for this run and all its verification charts.\n\n"
    "Photoshop (Photoshop Manages Colors): choose this if you print from Photoshop with \u201cPhotoshop Manages Colors\u201d and this profile as the printer profile. The chart\u2019s values go to the printer unchanged. (Sent as the printer\u2019s own RGB, like ChromIQ\u2019s direct route.)\n\n"
    "Preview and most other apps: choose this if you print from Preview or another app that leaves printing to macOS. The printer then adjusts the colours with its own settings, the same way for the chart and for your photos. To print a photo with this profile from Photoshop in this way: Edit > Convert to Profile (this profile), then Edit > Assign Profile > Don\u2019t Color Manage, and print with \u201cPrinter Manages Colors\u201d. (macOS sends the values marked as sRGB, or with the profile set in ColorSync Utility; this only works while no profile is set there.)\n\n"
    "If the print dialog has an RGB colour setting for the printer (on an HP Color LaserJet, \u201cRGB Color\u201d), ChromIQ sets it to Device. Do the same for your photos.",
    approved=True)  # Basti, 2026-10-13
#: RETIRED 2026-10-13 (merge of the combined review of beta 2 with the
#: ask-after-dialog work): M-PRINT-PS-ROUTE-OWN-RGB and -AS-MACOS were
#: notice paragraphs for BEFORE the dialog, from the printer the dialog
#: opens on, which the tab no longer reads. After the dialog they would come
#: too late (their second sentence is advice for the dialog), and their first
#: sentence is what the job's status line already says: M-PRINT-JOB-DEVICE-RGB
#: for a "Photoshop" job, M-PRINT-JOB-TAGGED-INTENT for a "Preview" job on a
#: queue with a ColorSync profile. Words kept in §M (RETIRED).
M_PRINT_PS_PAPER_NOT_LISTED = _m(
    "M-PRINT-PS-PAPER-NOT-LISTED",
    "This printer does not offer this paper size",
    "{size}, chosen in the print dialog, is not one of the paper sizes {printer} offers. Nothing was printed. Print again and choose one of the printer\u2019s paper sizes the chart fits on.",
    approved=True)  # Basti, 2026-10-13

# --- APPROVED: the PostScript choice is asked AFTER the dialog, 4.3.5 beta 2 -
#: Basti, 2026-10-13 ("go with 2"): on the macOS dialog route the user picks
#: the printer only IN the dialog, so nothing PostScript-specific may be
#: decided from the printer the dialog opens on. After the dialog closes with
#: Print, before anything is sent, a run with no stored choice whose chosen
#: printer is a PostScript queue gets M-PRINT-PS-ASK; its two buttons are
#: M-PRINT-PS-FORM-CHOICE's label followed by each of its two lines, then
#: Cancel (nothing printed). The answer is stored for the run
#: (``print_settings["postscript"]``). M-PRINT-PS-FORM-APPLIES is the line
#: under the row, which is shown only once the run has a stored choice.
#: APPROVED by Basti, 2026-10-13 ("option 2"). THE CHOICE BELONGS TO THE
#: PROJECT (Basti, same day): asked at the first print to a PostScript
#: printer through the dialog, calibration chart or not, kept in
#: ``project.json``; every run inherits it and may have its own (the row).
#: So M-PRINT-PS-ASK's body says "this project" where the approved proposal
#: said "this run" (flagged to Basti); otherwise verbatim.
M_PRINT_PS_ASK = _m(
    "M-PRINT-PS-ASK",
    "How should {printer} get the chart?",
    "{printer} is a PostScript printer. Your photos must reach it the same way as this project\u2019s charts, or the profile will not fit them. The choice is kept for the whole project: its calibration, its runs and their verification charts.",
    approved=True)  # Basti, 2026-10-13 (project wording: see above)
M_PRINT_PS_FORM_APPLIES = _m(
    "M-PRINT-PS-FORM-APPLIES",
    "When this choice applies",
    "Applies when this run prints to a PostScript printer through the macOS print dialog.",
    approved=True)  # Basti, 2026-10-13

# --- APPROVED: the headline of the "Print like" help, 4.3.5 beta 2 ----------
#: Basti, 2026-10-13: he did not approve "How a PostScript printer gets the
#: chart" as the help's headline. Proposed in its place, with the body's
#: first sentence left out because it would repeat the headline; otherwise
#: the approved body (M-PRINT-PS-FORM-HELP) word for word. APPROVED by Basti,
#: 2026-10-13, and switched on by the final review of beta 2 after every
#: statement was checked (report folder 2026-10-13_b2_final_review): the
#: row's ⓘ shows it in place of M-PRINT-PS-FORM-HELP.
M_PRINT_PS_FORM_HELP_TITLE = _m(
    "M-PRINT-PS-FORM-HELP-TITLE",
    "Choose the way you print your photos",
    "A profile only fits photos that reach the printer the same way as its chart did. This printer can receive the chart in two ways, and ChromIQ uses the one you choose here for this run and all its verification charts.\n\n"
    "Photoshop (Photoshop Manages Colors): choose this if you print from Photoshop with \u201cPhotoshop Manages Colors\u201d and this profile as the printer profile. The chart\u2019s values go to the printer unchanged. (Sent as the printer\u2019s own RGB, like ChromIQ\u2019s direct route.)\n\n"
    "Preview and most other apps: choose this if you print from Preview or another app that leaves printing to macOS. The printer then adjusts the colours with its own settings, the same way for the chart and for your photos. To print a photo with this profile from Photoshop in this way: Edit > Convert to Profile (this profile), then Edit > Assign Profile > Don\u2019t Color Manage, and print with \u201cPrinter Manages Colors\u201d. (macOS sends the values marked as sRGB, or with the profile set in ColorSync Utility; this only works while no profile is set there.)\n\n"
    "If the print dialog has an RGB colour setting for the printer (on an HP Color LaserJet, \u201cRGB Color\u201d), ChromIQ sets it to Device. Do the same for your photos.",
    approved=True)  # Basti, 2026-10-13

# --- APPROVED: a "Preview" run printed by ChromIQ's direct route, beta 2 ----
#: Basti, 2026-10-13 (decision e): the direct route (lp) always sends a
#: PostScript printer the chart as its own RGB, the way Photoshop prints with
#: "Photoshop Manages Colors". A run whose choice is "Preview and most other
#: apps" printed that way would get a profile that does not fit its photos.
#: Asked before anything is sent, on every print by the direct route to a
#: PostScript queue while the run's choice (own, parent's or the project's)
#: is "Preview and most other apps". Buttons: _PRINT_LIKE_PREVIEW_BTN_DIALOG
#: (the default: the same pages through the macOS print dialog, the printer
#: already chosen), _PRINT_LIKE_PREVIEW_BTN_ANYWAY, Cancel (nothing printed).
#: APPROVED by Basti, 2026-10-13, and switched on by the final review of
#: beta 2 after the three answers were driven on capture queues: "Use the
#: print dialog" sent the 4.3.4 dialog form (CIEBased), "Print anyway" the
#: direct route's DeviceRGB, Cancel nothing.
#: 4.3.5 beta 4: renamed in the words of the explained choices
#: (M-PRINT-PS-FORM-CHOICE-EXPLAINED), "This run prints like Preview" became
#: "This run lets the printer adjust the colours"; approved by Knut,
#: 2026-10-13 (#182 6152691121, "All messages/descriptions are accepted").
M_PRINT_DIRECT_LIKE_PREVIEW = _m(
    "M-PRINT-DIRECT-LIKE-PREVIEW",
    "This run lets the printer adjust the colours",
    "ChromIQ\u2019s own route can only send the colours unchanged. Print through the macOS print dialog instead, or print anyway?",
    approved=True)  # Knut, 2026-10-13 (#182 6152691121), in the explained choices' words
_PRINT_LIKE_PREVIEW_BTN_DIALOG = "Use the print dialog"
_PRINT_LIKE_PREVIEW_BTN_ANYWAY = "Print anyway"

# --- PROPOSED: ChromIQ's own print route on Windows, 4.3.8 (#205) ----------
#: Basti, 2026-10-10 (#205): Windows gets the macOS switch. With "Use default
#: Windows printer dialog" off, a PostScript printer gets ChromIQ's own
#: PostScript raw through the spooler (``workflow/win_raw_printer.py``); a
#: printer whose driver is not PostScript takes RGB only, so an RGB chart goes
#: through the Windows dialog and any other chart is refused (this window,
#: as ``ChartIsNotRGB`` on the macOS dialog route). {printer} is the queue,
#: {inks} ``chart_inks.ink_set_label``.
M_PRINT_WIN_INKS_NOT_POSTSCRIPT = _m(
    "M-PRINT-WIN-INKS-NOT-POSTSCRIPT",
    "This printer cannot print this chart unchanged",
    "{printer} does not understand PostScript, so ChromIQ can only send it the chart through its printer driver, and that driver accepts RGB colours only. This chart has {inks}. On the way through the driver every patch would be converted into RGB, so the printed sheet would no longer match the chart file, and a measurement of it would describe colours that were never printed.\n\nNothing was printed.\n\nWhat you can do:\n\u2022 Print this chart on a PostScript printer.\n\u2022 Print it from a RIP (printing software that controls the printer itself): the chart is stored as TIFF files in the run folder, with its own colour values.\n\u2022 Or make an RGB chart for this printer in step 1.",
    approved=False)
#: The Windows print dialog carries RGB only (Qt draws the page through
#: GDI). Until 4.3.8 it converted any other chart on the way without a word
#: (``Image.convert("RGB")``), the fault R26-F8 fixed on the macOS dialog.
M_PRINT_WIN_DIALOG_NOT_RGB = _m(
    "M-PRINT-WIN-DIALOG-NOT-RGB",
    "This chart cannot go through the Windows print dialog",
    "This chart has {inks}, but the Windows print dialog can only pass RGB colours to the printer. Sending it this way would change every patch\u2019s colour on the way, so the printed sheet would no longer match the chart file, and a measurement of it would describe colours that were never printed.\n\nNothing was printed.\n\nWhat you can do: if your printer understands PostScript, untick \u201cUse default Windows printer dialog\u201d in Preferences and print again: ChromIQ then sends it the chart directly, with every colour value unchanged. Otherwise print the chart from a RIP (printing software that controls the printer itself), or make an RGB chart in step 1.",
    approved=False)
#: The Windows dialog route places the chart at exactly 100 % since 4.3.8;
#: until then it scaled every chart to fill the paper's printable area. A
#: chart larger than the paper chosen in the dialog (2 % slack, either
#: orientation) is not shrunk: nothing is printed. {chart} and {paper} are
#: "W × H mm".
M_PRINT_WIN_DIALOG_TOO_BIG = _m(
    "M-PRINT-WIN-DIALOG-TOO-BIG",
    "The chart does not fit on this paper",
    "The chart measures {chart}, but the paper chosen in the print dialog is only {paper}.\n\nA profiling chart must be printed at exactly 100% size, so that every patch is where your measuring instrument expects it. ChromIQ therefore does not shrink the chart to fit.\n\nNothing was printed. Print again and choose a paper size in the dialog that the chart fits on. It may lie either way round: ChromIQ turns it automatically.",
    approved=False)
# --- PROPOSED: a chart a little larger than its paper (jctay 149803) -------
#: Basti, 2026-10-23: a chart slightly larger than the paper, where all that
#: hangs over is empty margin, prints at exactly 100 % with no question on
#: every route (workflow.overhang). Only when more would be lost is the user
#: told, here: the Windows and macOS print dialogs refuse (nothing printed,
#: {outcome} = _CUT_OUTCOME_NOTHING), the direct route's confirmation window
#: shows it ({outcome} = _CUT_OUTCOME_ANYWAY: its Print still prints at
#: 100 %, cut). {why}: one of the _CUT_WHY_* sentences. {chart} and {paper}
#: are "W × H mm". A chart much larger than its paper (more than 5 mm or 3 %
#: on a side) keeps M-PRINT-WIN-DIALOG-TOO-BIG or the size mismatch warning.
M_PRINT_CHART_CUT = _m(
    "M-PRINT-CHART-CUT",
    "Part of the chart would not be on this paper",
    "The chart measures {chart}, and the paper is {paper}. ChromIQ never makes "
    "a chart smaller to fit, because every patch has to be exactly where your "
    "measuring instrument expects it. A chart only a little larger than the "
    "paper is printed at exactly 100 % when the part that does not fit is "
    "empty margin, or only things no instrument reads: the end of the thin "
    "line of small print that ArgyllCMS writes along the edge of its charts "
    "(\u201cArgyllCMS - Chart \u2026\u201d), or the short ruler marks along the "
    "edge that only help you line up a ruler.\n\n"
    "Here it is not: {why} {outcome}\n\n"
    "What you can do:\n"
    "• Print on paper of the size the chart was made for, if your printer "
    "can print it.\n"
    "• Or lay the chart out again for this paper: in Create Chart, choose "
    "this paper size (or Custom, with its width and height) and generate the "
    "chart again. The patches are then placed for this paper, and the number "
    "of patches on a page, or their size, may change. A chart laid out again "
    "is a new chart, so print and measure the new one.",
    approved=False)
_CUT_WHY_CONTENT = ("printed parts of the chart, such as patches, strip "
                    "letters, numbers or notes, would be cut off.")
_CUT_WHY_LEAD = ("the blank paper before the first or after the last patch of "
                 "a strip, which your instrument needs to start and end each "
                 "strip, would become too short.")
_CUT_WHY_UNKNOWN = ("ChromIQ cannot tell which parts of this chart are empty, "
                    "so it does not risk cutting anything off.")
_CUT_OUTCOME_NOTHING = "Nothing was printed."
_CUT_OUTCOME_ANYWAY = ("If you print anyway, the chart is printed at 100 % and "
                       "that part is cut off.")
#: The quiet line in the Print Chart log when the chart was printed at 100 %
#: with only empty margin off the paper, and how much went off where.
_OVER_PAPER_LOG = ("Printed at exactly 100 %: the chart is a little larger "
                   "than the paper, and only empty margin is outside it "
                   "({left} mm left, {right} mm right, {top} mm at the top, "
                   "{bottom} mm at the bottom).")
#: …and the same line when part of printtarg's caption line ("ArgyllCMS -
#: Chart ...") is off the paper too (Basti, 2026-10-23: it may be cut).
_OVER_PAPER_LOG_CAPTION = (
    "Printed at exactly 100 %: the chart is a little larger than the paper. "
    "Outside it are only empty margin and the end of ArgyllCMS\u2019s line of "
    "small print along the edge (\u201cArgyllCMS - Chart \u2026\u201d), which no "
    "instrument reads ({left} mm left, {right} mm right, {top} mm at the "
    "top, {bottom} mm at the bottom). Every patch, letter and number is on "
    "the paper.")
#: …and when some of the ruler helper markers the layout engine drew along
#: the edges are off the paper (Basti, 2026-10-23: they may be cut).
_OVER_PAPER_LOG_MARKERS = (
    "Printed at exactly 100 %: the chart is a little larger than the paper. "
    "Outside it are only empty margin and parts of the short ruler marks "
    "along its edge, which are there only to help you line up a ruler "
    "({left} mm left, {right} mm right, {top} mm at the top, {bottom} mm at "
    "the bottom; ruler marks cut: {marks}). Every patch, letter and number "
    "is on the paper.")
#: {marks} in that line: one entry per edge, "{n} at the top" and so on,
#: joined with ", ".
_MARKS_TOP = "{n} at the top"
_MARKS_BOTTOM = "{n} at the bottom"
_MARKS_LEFT = "{n} on the left"
_MARKS_RIGHT = "{n} on the right"
M_PRINT_CHART_CUT_PARTS = _m(
    "M-PRINT-CHART-CUT-PARTS",
    "A chart a little larger than its paper: the reasons and the log line",
    "\n".join((_CUT_WHY_CONTENT, _CUT_WHY_LEAD, _CUT_WHY_UNKNOWN,
               _CUT_OUTCOME_NOTHING, _CUT_OUTCOME_ANYWAY, _OVER_PAPER_LOG,
               _OVER_PAPER_LOG_CAPTION, _OVER_PAPER_LOG_MARKERS)),
    approved=False)
# --- PROPOSED (4.3.14, Basti 2026-10-25, jctay's forum post 149836): the
#: edge of the paper a printer does not print (`workflow.printer_edges`). A
#: gentle note, never a block: under "Measured from Preview" in Create Chart
#: when a printer is known (the Print Chart tab's), and on the Print Chart tab
#: for the printer chosen there. {printer} is the queue's name, {edges} the
#: edge ("3.0 mm" when it is the same all round, else per side), {source} one
#: of the three _EDGE_SRC_ sentences, {lost} the parts joined by "; ", {fix}
#: the _EDGE_FIX_ sentences joined by spaces.
M_EDGE_NOT_PRINTED = _m(
    "M-EDGE-NOT-PRINTED",
    "Part of the chart falls where your printer does not print",
    "\u26a0 {printer} leaves an edge of the paper unprinted: {edges} ({source}). "
    "These parts of this chart fall into that edge, so they will be missing "
    "or cut off on paper: {lost}. {safe} To keep them on the paper: {fix} If "
    "your printer leaves a different edge than this, set it under "
    "Preferences \u25b8 Printing \u25b8 \u201cEdge this printer does not "
    "print\u201d.",
    approved=False)
#: 4.3.25 (F6, report point 8.1). M-EDGE-NOT-PRINTED for an FD-9 chart
#: whose marks or arrow fall into the printer's unprinted edge. It called
#: them "text" and advised moving the text in with a control the FD-9 greys;
#: but the FD-9 finds the sheet by them, and they cannot be moved. {where} is
#: the sides, in the _EDGE_AT_* words.
M_FD9_EDGE_MARKS_NOT_PRINTED = _m(
    "M-FD9-EDGE-MARKS-NOT-PRINTED",
    "The FD-9 could not find this chart as your printer prints it",
    "\u26a0 {printer} leaves an edge of the paper unprinted: {edges} "
    "({source}). On this FD-9 chart, the small black squares that the FD-9 "
    "uses to find the sheet lie in that edge {where}, so they would be "
    "missing or cut off on paper. The FD-9 finds a sheet only by those four "
    "squares and the arrow: without them it cannot find the patches and "
    "refuses to measure the sheet. So please do not print the chart like "
    "this. The squares have to be where they are, so the chart cannot simply "
    "be moved in. What you can do: print it on a printer that prints closer "
    "to the edge of the paper; or print it on a larger sheet of paper and cut "
    "the sheet to the chart's size before you measure it; or use this "
    "printer's borderless setting, but only if it prints the page at exactly "
    "100 %: many printers enlarge the page by a few percent for borderless "
    "printing, which moves every patch, so check this in the printer's "
    "settings first. If "
    "your printer leaves a different edge than this, set it under "
    "Preferences \u25b8 Printing \u25b8 \u201cEdge this printer does not "
    "print\u201d.",
    approved=False)
_EDGE_SRC_DRIVER = "as its Windows printer driver reports it"
_EDGE_SRC_PPD = "as the printer's description file gives it for this paper size"
_EDGE_SRC_OVERRIDE = "as you set it in Preferences"
_EDGE_ALL_ROUND = "{mm} mm all round"
_EDGE_PER_SIDE = ("{left} mm on the left, {right} mm on the right, {top} mm at "
                  "the top and {bottom} mm at the bottom")
_EDGE_LOST_MARKERS = "{n} of the ruler helper markers {where}"
_EDGE_LOST_CAPTION = "part of ArgyllCMS\u2019s line of small print {where}"
_EDGE_LOST_TEXT = "up to {mm} mm of printed text {where}"
_EDGE_LOST_PATCHES = "patches {where}"
_EDGE_SAFE = ("Nothing your instrument measures is in it, and you can print "
              "the chart like this.")
_EDGE_SAFE_NOT = ("Your instrument cannot read patches that are not printed, "
                  "so please move them in before you print this chart.")
_EDGE_AT_TOP = "at the top"
_EDGE_AT_BOTTOM = "at the bottom"
_EDGE_ON_LEFT = "on the left"
_EDGE_ON_RIGHT = "on the right"
_EDGE_FIX_MARKERS = ("Move the ruler helper markers further in by raising "
                     "\u201cDistance from page edge (mm)\u201d under \u201cRuler "
                     "helper markers\u201d by at least {mm} mm.")
_EDGE_FIX_TEXT = ("Move the text further in by raising \u201cText distance from "
                  "edge (mm)\u201d, or the margin on that side, by at least "
                  "{mm} mm.")
_EDGE_FIX_PATCHES = ("Move the patches further in by raising the margin on "
                     "that side under \u201cMargins (mm)\u201d by at least "
                     "{mm} mm.")
_EDGE_FIX_CAPTION = ("ArgyllCMS writes its line of small print along the edge "
                     "itself, so it cannot be moved; it is only a record, and no "
                     "instrument reads it.")
M_EDGE_NOT_PRINTED_PARTS = _m(
    "M-EDGE-NOT-PRINTED-PARTS",
    "The edge a printer does not print: the parts of the note",
    "\n".join((_EDGE_SRC_DRIVER, _EDGE_SRC_PPD, _EDGE_SRC_OVERRIDE,
               _EDGE_ALL_ROUND, _EDGE_PER_SIDE, _EDGE_LOST_MARKERS,
               _EDGE_LOST_CAPTION, _EDGE_LOST_TEXT, _EDGE_LOST_PATCHES,
               _EDGE_SAFE, _EDGE_SAFE_NOT, _EDGE_AT_TOP,
               _EDGE_AT_BOTTOM, _EDGE_ON_LEFT, _EDGE_ON_RIGHT,
               _EDGE_FIX_MARKERS, _EDGE_FIX_TEXT, _EDGE_FIX_PATCHES,
               _EDGE_FIX_CAPTION)),
    approved=False)
#: An FD-9 sheet's page number or clip border in the edge the printer does
#: not print (4.3.25 review, L1). Neither is measured and neither is moved by
#: a control the FD-9 leaves live, so they are never "printed text" with the
#: text advice (which names controls the FD-9 greys). {lost}: the lost parts,
#: from _FD9_EDGE_LOST_*, joined by "; "; {fix}: the matching _FD9_EDGE_FIX_*.
_FD9_EDGE_LOST_LABEL = "the small page number {where}"
_FD9_EDGE_LOST_CLIP = "part of the FD-9 clip border {where}"
_FD9_EDGE_FIX_LABEL = ("The page number helps you feed the sheets in the right "
                       "order. It always sits in the same place and has no "
                       "setting, so to have it printed in full, print the "
                       "chart on a printer that prints closer to the edge of "
                       "the paper.")
_FD9_EDGE_FIX_CLIP = ("To keep the clip border whole, print the chart on a "
                      "printer that prints closer to the edge of the paper. "
                      "If you do not need the clip border, you can switch it "
                      "off instead: set “Clip border” to Off in the layout "
                      "settings on the Create Chart tab.")
M_FD9_EDGE_SHEET_TEXT_NOT_PRINTED = _m(
    "M-FD9-EDGE-SHEET-TEXT-NOT-PRINTED",
    "Part of the FD-9 sheet's page number or clip border will not be printed",
    "\u26a0 {printer} leaves an edge of the paper unprinted: {edges} "
    "({source}). On this FD-9 chart, this lies in that edge and would be "
    "missing or cut off on paper: {lost}. The FD-9 does not use any of it to "
    "find or measure the sheet, so your measurement is not affected, and you "
    "can print the chart like this. {fix} If your printer leaves a different "
    "edge than this, set it under Preferences \u25b8 Printing \u25b8 "
    "\u201cEdge this printer does not print\u201d.",
    approved=False)
M_FD9_EDGE_SHEET_TEXT_PARTS = _m(
    "M-FD9-EDGE-SHEET-TEXT-PARTS",
    "The FD-9 sheet's page number and clip border in the edge: the parts of the note",
    "\n".join((_FD9_EDGE_LOST_LABEL, _FD9_EDGE_LOST_CLIP,
               _FD9_EDGE_FIX_LABEL, _FD9_EDGE_FIX_CLIP)),
    approved=False)
#: 2026-11-13 (i1iO table Beta, review r3 m3): an i1iO chart's numbered
#: aiming marks in the edge a printer does not print. The person aims the
#: table's sight at them, and no control moves them. {where}: the sides, in
#: the _EDGE_AT_* words.
M_I1IO_EDGE_MARKS_NOT_PRINTED = _m(
    "M-I1IO-EDGE-MARKS-NOT-PRINTED",
    "The i1iO chart's aiming marks fall where your printer does not print",
    "\u26a0 {printer} leaves an edge of the paper unprinted: {edges} "
    "({source}). On this i1iO chart, the thin corner brackets that you aim "
    "the table's sight at lie in that edge {where}, so they would be missing "
    "or cut off on paper. ChromIQ finds every patch on the table from those "
    "three brackets, so please do not print the chart like this. The brackets "
    "have to be where they are, so the chart cannot simply be moved in. What "
    "you can do: print it on a printer that prints closer to the edge of the "
    "paper, or print it on a larger sheet of paper and cut the sheet to the "
    "chart's size before you measure it. If your printer leaves a different "
    "edge than this, set it under Preferences \u25b8 Printing \u25b8 "
    "\u201cEdge this printer does not print\u201d.",
    approved=False)
#: The same for a printed sheet that is cut into pieces.
M_I1IO_EDGE_MARKS_OF_PIECES = _m(
    "M-I1IO-EDGE-MARKS-OF-PIECES",
    "Aiming marks of the sheet's pieces fall where your printer does not print",
    "\u26a0 {printer} leaves an edge of the paper unprinted: {edges} "
    "({source}). On this sheet, thin corner brackets of its pieces lie in "
    "that edge {where}, so they would be missing or cut off on paper. ChromIQ "
    "finds every patch of a piece from its three brackets, so please do not "
    "print the sheet like this. What you can do: print it on a printer that "
    "prints closer to the edge of the paper, or print it at 100 % in the "
    "middle of a larger paper and cut it along the grey lines as usual. If "
    "your printer leaves a different edge than this, set it under Preferences "
    "\u25b8 Printing \u25b8 \u201cEdge this printer does not print\u201d.",
    approved=False)
#: The same for its strip letters, patch numbers and name line, which the
#: table does not read and which sit in fixed places: never "printed text"
#: with the text advice, which names controls an i1iO chart greys. {lost}:
#: _I1IO_EDGE_LOST_TEXT; {fix}: _I1IO_EDGE_FIX_TEXT.
_I1IO_EDGE_LOST_TEXT = ("part of the strip letters, the patch numbers or the "
                        "line with the chart\u2019s name {where}")
_I1IO_EDGE_FIX_TEXT = ("On an i1iO chart they always sit in the same places, "
                       "so they cannot be moved in. If you would rather leave "
                       "the strip letters or the patch numbers off, untick "
                       "\u201cShow strip indicators\u201d or \u201cShow row "
                       "indicators\u201d in the layout settings of Create "
                       "Chart\u2019s Manual mode.")
M_I1IO_EDGE_TEXT_NOT_PRINTED = _m(
    "M-I1IO-EDGE-TEXT-NOT-PRINTED",
    "Part of the i1iO chart's lettering will not be printed",
    "\u26a0 {printer} leaves an edge of the paper unprinted: {edges} "
    "({source}). On this i1iO chart, this lies in that edge and would be "
    "missing or cut off on paper: {lost}. The table does not read any of it, "
    "so your measurement is not affected, and you can print the chart like "
    "this. {fix} If your printer leaves a different edge than this, set it "
    "under Preferences \u25b8 Printing \u25b8 \u201cEdge this printer does "
    "not print\u201d.",
    approved=False)
M_I1IO_EDGE_TEXT_PARTS = _m(
    "M-I1IO-EDGE-TEXT-PARTS",
    "The i1iO chart's lettering in the edge: the parts of the note",
    "\n".join((_I1IO_EDGE_LOST_TEXT, _I1IO_EDGE_FIX_TEXT)),
    approved=False)
#: An i1iO sheet's own check (`workflow.i1io.chart.check_sheet`) and the
#: options' warnings (`option_warnings`): one line each, in the build's log
#: and under "Measured from Preview"; the refusals end a build (review 5 nit).
_I1IO_SHEET_NOT_PORTRAIT = ("An i1iO chart is printed on an upright (portrait) "
                            "sheet, this one is {w} x {h} mm, and the sheet is "
                            "laid across the table so its strips run along "
                            "the arm. Choose the size the other way round.")
_I1IO_SHEET_OVER_REACH = ("This sheet ({w} x {h} mm), laid across the table, "
                          "is larger than the area the i1iO's arm can reach "
                          "({rx} x {ry} mm). Choose a smaller sheet.")
_I1IO_PIECE_NUMBER_LOST = ("There is no room on piece {number} for its number, which says "
                           "which piece it is. Write it on the back of the piece before "
                           "you cut the sheet, or make the margins larger.")
#: …and for drawing the pieces: {pieces} ("40 pieces").
_I1IO_PIECES_OVER_BUDGET = (
    "This chart would be drawn as {pieces}, at {w} x {h} pixels ({mpx} "
    "megapixels) per piece. Drawing it would need about {gb} GB of memory, and "
    "ChromIQ keeps to {limit} GB so that it never runs out of memory. To make "
    "it fit, lower the resolution, choose 8 bit if 16 bit is chosen, or use "
    "fewer patches so that the chart takes fewer sheets, and generate the "
    "chart again.")
_I1IO_PIECES_RECORD_BAD = (
    "the chart's own record of its pages cannot be trusted. It is damaged, does "
    "not fit the chart's other files, belongs to another sheet, or was written "
    "by a newer ChromIQ. Nothing was drawn. Choose the paper again in Create "
    "Chart and generate a new chart, or use the ChromIQ this chart was made "
    "with.")
#: {w} {h} pixels, {mpx} megapixels, {gb} gigabytes; {tail} is one of
#: `_PAGE_NOTHING_WRITTEN` and `_PAGE_NOT_DRAWN`.
_I1IO_SHEET_OVER_BUDGET = (
    "The printed sheet of this chart would be {w} x {h} pixels ({mpx} "
    "megapixels). Getting it ready to print would need about {gb} GB of "
    "memory, and ChromIQ keeps to {limit} GB so that it never runs out of "
    "memory. To make it fit, lower the resolution, choose 8 bit if 16 bit is "
    "chosen, or choose a smaller paper, and generate the chart again.")
_I1IO_PIECES_PIXELS = ("This sheet is larger than the i1iO table, so it is divided "
                       "into pieces, and a size typed in pixels cannot be divided "
                       "exactly. Type the size in millimetres or inches.")
_I1IO_SHEET_TOO_SMALL = ("This sheet is too small for one strip of patches "
                         "with the margins, the corner brackets and the "
                         "labels it needs. Choose a larger sheet, or make "
                         "the patches or the margins smaller.")
#: {pages} and {per_page}: the layout's own numbers (review 6, nit: a 40 x 60
#: mm custom sheet took 2 patches a page and 264 pages, unsaid). A notice
#: under "Measured from Preview" before anything is built, never a refusal.
_I1IO_MANY_PAGES = ("This chart needs {pages} sheets, because only "
                    "{per_page} patches fit on one sheet of this size. That "
                    "is a lot of printing and of loading the table; a larger "
                    "sheet, or fewer patches, takes fewer pages.")
#: An i1iO custom size typed lying down, turned upright in the panel (review
#: 6, item 2); said under the size boxes and in the log.
_I1IO_CUSTOM_TURNED = ("Turned to {w} x {h} mm, upright: the i1iO's sheet "
                       "is printed upright and laid across the table a "
                       "quarter turn.")
#: The page count from which `_I1IO_MANY_PAGES` is said.
I1IO_MANY_PAGES_FROM = 21
_I1IO_SIZE_UNTESTED = ("This sheet ({w} x {h} mm) is larger than A4 or Letter "
                       "in one direction. It lies inside the area the arm can "
                       "reach as X-Rite publishes it, but no sheet of this "
                       "size has been tried on a table yet.")
#: What one page of an i1iO chart may hold (`table_facts.layout_maxima`):
#: refused before anything is written (START's own check is the same).
_I1IO_OVER_PER_STRIP = ("This layout has {n} patches in one strip. The i1iO "
                        "table can measure at most {max}. Make the patches "
                        "longer along the strip.")
_I1IO_OVER_STRIPS = ("This layout has {n} strips on one sheet. The i1iO table "
                     "can measure at most {max}. Make the patches wider "
                     "across the strip.")
_I1IO_OVER_PER_SHEET = ("This layout has {n} patches on one sheet. The i1iO "
                        "table can measure at most {max}. Make the patches "
                        "larger.")
_I1IO_OVER_SHEETS = ("This chart needs {n} sheets. The i1iO table can measure "
                     "at most {max} in one chart. Use fewer patches or a "
                     "larger sheet.")
_I1IO_PATCH_OFF_SHEET = ("A patch would lie partly off the sheet. Make the margins, "
                         "the chart offset or the patch size smaller.")
#: A corner bracket on a patch or on a strip's blank run (`chart.check_sheet`;
#: by construction it never is: the guard's words)
_I1IO_BRACKET_ON_PATCH = ("A corner bracket for aiming would be printed on a patch or on the "
                          "blank paper at the end of a strip. Make the margins larger or the "
                          "chart offset smaller.")
#: A page's brackets in the edge a printer may not print (a no-marks page at Manual's floor that
#: gets its brackets): refused at Generate. {page}, {mm} the printer's edge ChromIQ keeps clear
_I1IO_BRACKET_IN_PRINTER_EDGE = (
    "On page {page} ChromIQ has to print corner brackets to aim at, and they would lie within "
    "{mm} mm of the paper's edge, where many printers print nothing, so a point you aim at could "
    "be missing. Make the margins larger, or choose Corner brackets under Aiming marks, which "
    "keeps the margins the brackets need.")
#: Brackets close together on a narrow sheet (`chart.points_far_enough`): a warning
_I1IO_BRACKETS_CLOSE = ("The corner brackets lie close together on this narrow sheet, so a "
                        "small aiming error can make ChromIQ refuse the alignment. Aim very "
                        "exactly at the corners of the brackets, or choose a wider sheet.")
#: ...and so close that the table could never align on them (`chart.legs_refused`)
_I1IO_BRACKETS_TOO_CLOSE = ("On page {page}, the corner brackets lie only {mm} mm apart, and "
                            "the table needs its three aiming points at least 10 mm apart, so "
                            "this chart could never be measured on the table. Choose a larger "
                            "sheet.")
#: 4.3.57 (item 30): a page without marks whose corner patches lie close
#: together, where the margins set by hand leave no room for its brackets
_I1IO_CORNERS_CLOSE = ("On page {page}, the corner patches you aim at lie only {mm} mm "
                       "apart, so a small aiming error at one of them can make ChromIQ "
                       "refuse the alignment. The margins you set leave no room for "
                       "corner brackets on that page. Aim very exactly at the centres of "
                       "the corner patches, or make the margins larger: that page then "
                       "gets its brackets.")
_I1IO_CORNERS_TOO_CLOSE = ("On page {page}, the corner patches you would aim at lie only "
                           "{mm} mm apart, and the table needs its three aiming points at "
                           "least 10 mm apart. The margins you set leave no room for corner "
                           "brackets on that page. Make the margins larger: that page then "
                           "gets its brackets.")
#: A page of a chart without marks whose corner patches cannot be aimed at
#: safely: strips so narrow for their length that a corner patch aimed at one
#: strip off would not be seen (`chart.corners_tell_a_strip`), or patches so
#: long that a run ends more than 20 mm beyond them (`runs_stay_by_the_aims`)
_I1IO_PAGE_GETS_BRACKETS = (
    "Some pages get corner brackets although you chose No aiming marks: their "
    "strips are so narrow, or their patches so long, that aiming at the corner "
    "patches would not be safe. On those pages you aim at the brackets.")
_I1IO_PAGE_NO_ROOM_BRACKETS = (
    "On page {page} the corner patches cannot be aimed at safely (the strips "
    "are too narrow or the patches too long), so the page needs its corner "
    "brackets, and the margins you set leave no room for them. Make the "
    "margins larger.")
#: What a chart's sizes mean for reading it (`chart.size_notes`): {share} the
#: neighbour's part of what the instrument sees, 1.2 mm off
_I1IO_SMALL_PATCH = (
    "These patches are so small that the instrument can see the one beside "
    "it. When the instrument stands 1.2 mm off (an ordinary aim and the arm's "
    "own landing error together), {share} % of what it sees belongs to the "
    "neighbour, and the values can be wrong by several dE without a warning. "
    "Choose {size} mm or more for values you can trust.")
_I1IO_SHORT_PATCH = (
    "Patches under {size} mm have hardly been read as strips on a real table "
    "yet: only patches of 8 mm, on one table. A "
    "row that cannot be placed safely is refused and read again.")
_I1IO_SPOT_PATCH = (
    "Patches under {size} mm along the strip are too short to be read in one "
    "movement of the arm. The table reads each of them by itself, which takes "
    "much longer.")
_I1IO_THIN_SPACER = (
    "Spacers under {size} mm have not been tried on a table yet. They leave "
    "less of an edge between two patches for a row to be placed by.")
#: Under the paper while a sheet larger than the table is chosen (Guided and
#: Manual): {sheets} "1 sheet" / "2 sheets", {pieces} "2 pieces" / "1 piece"
_I1IO_PIECES_INFO = (
    "{sheets}, {pieces}, {patches} patches. You print the whole sheet and cut "
    "it into its pieces. The table measures one piece after the other. So far "
    "this has been tried on a simulated table only, not on a real one. The "
    "preview here shows the pieces; the Print Chart tab shows the whole "
    "sheets.")
#: The chart notes on the name line of an i1iO chart: said at Generate and in
#: "Measured from Preview" when they do not print whole.
_I1IO_NOTE_SHORTENED = (
    "The chart notes are longer than the free place on the line with the "
    "chart's name, so they are printed shortened, ending with “…”. They stay "
    "stored as you typed them.")
_I1IO_NOTE_LEFT_OFF = (
    "There is no free place for the chart notes on the line with the chart's "
    "name, so they are not printed on this sheet. They stay stored as you "
    "typed them.")
#: The Print tab's line for a chart whose printed sheets are cut into pieces:
#: how to print, cut and lay it. {n} pieces on the sheet shown, {example} the number
#: printed on one of them ("2/4").
_I1IO_PRINT_PIECES = (
    "This sheet holds {n} pieces. Print it at 100 %, without scaling, then cut "
    "along the grey lines, not more than 1 mm off. Every piece is a page of "
    "its own: lay one on the table, aim, measure it, then take the next. The "
    "number on each piece, for example {example}, says which one it is.")
_I1IO_PRINT_PIECES_ONE = (
    "This sheet holds one piece of the chart. Print it at 100 %, without "
    "scaling, then cut along the grey lines, not more than 1 mm off, and lay "
    "the piece on the table.")
_I1IO_PRINT_LAY_BRACKETS = (
    "Lay a piece so that the chart's name reads the right way up. You aim at "
    "the corners of the thin brackets just outside its top-left, bottom-left "
    "and bottom-right corners.")
_I1IO_PRINT_LAY_PATCHES = (
    "Lay a piece so that its first strip is at the top and patch 1 of it at "
    "the top left. It has no aiming marks: you aim at the centres of the "
    "top-left, bottom-left and bottom-right patches.")
_I1IO_PRINT_LAY_EITHER = (
    "Lay a piece so that its letters and numbers read the right way up. If it "
    "has thin corner brackets, you aim at their corners; if it has none, you "
    "aim at the centres of the top-left, bottom-left and bottom-right "
    "patches.")
#: The sheets were not there, or not of these pages: built again.
_I1IO_PIECES_REBUILD = (
    "The sheets to print were not ready, so ChromIQ has put them together "
    "from the chart's pieces.")
#: The status line (and the Create Chart log) while that happens.
_I1IO_PIECES_BUILDING = (
    "Putting the sheets to print together from the chart's pieces. This can "
    "take some seconds.")
#: Not enough free space to do it. {need} and {free} gigabytes.
_I1IO_PIECES_NO_ROOM = (
    "The sheets to print cannot be put together: that takes about {need} GB of "
    "free space on the disk the project is on, and {free} GB are free. Nothing "
    "can be printed from here until there is room. Free some space, then open "
    "this tab again.")
#: The sheets cannot be built: nothing is printed.
_I1IO_PIECES_NO_SHEETS = (
    "The sheets to print cannot be put together: a piece's image is missing or "
    "does not fit the chart, the chart file (.ti2) is not there, or the record "
    "of the pieces is damaged. Nothing can be printed from here. Bring the "
    "chart's files back from a backup, use Restore Used Chart in Create Chart, "
    "or generate the chart again.")
#: "Chart layout: Compact" (Guided and Manual): what it is and what is not
#: known about it, under the choice while it is chosen
_I1IO_COMPACT_INFO = (
    "Compact: patches of 8 × 8 mm, about a fifth more on a sheet. Its rows "
    "have been read on one real table so far, without the dual scan. The patches "
    "are read in one movement of the arm at a "
    "slower speed. A row that lies too far from its place, about 1 to 2 mm, "
    "is refused and read again, or patch by patch. With the dual scan every "
    "patch is read by itself, which takes much longer.")
#: A layout of an earlier ChromIQ, or carried over from another instrument
#: (`chart.asked_sizes`), said once when it is taken over or built.
_I1IO_OLD_SIZE_REPLACED = (
    "This layout was saved by an earlier ChromIQ, or it comes from another "
    "instrument, and some of its sizes come out differently on an i1iO chart "
    "now: {changes}. You can set every size in Manual.")
#: ...its parts, one per size ({name} as the layout panel names it): a size
#: that is used as asked for now; a size that is not used (by then neither);
#: a size that is not used, and what an earlier ChromIQ printed instead
_I1IO_SIZE_NOT_HELD = ("{name}: {now} mm (an earlier ChromIQ held it to "
                       "{before} mm)")
_I1IO_SIZE_NOT_USED = ("{name}: {now} mm, the i1iO's own, not the {asked} mm "
                       "of the layout")
_I1IO_SIZE_NOT_USED_EITHER = (
    "{name}: {now} mm, the i1iO's own, not the {asked} mm of the layout (an "
    "earlier ChromIQ printed {before} mm)")
_I1IO_SIZE_LABELS = "Size of the letters and numbers"
_I1IO_SIZE_COUNTS = ("patches on a full sheet: {now} (an earlier ChromIQ: "
                     "{before})")
_I1IO_PATCH_IN_CLIP = ("A patch would lie in the clip border. Make the clip border "
                       "narrower, or the left margin larger.")
#: item 80d (safety review N-4): a corner bracket off the sheet
_I1IO_BRACKET_OFF_SHEET = ("A corner bracket for aiming would lie partly off the sheet. Make "
                           "the margins larger.")
_I1IO_BRACKET_IN_CLIP = ("A corner bracket for aiming would lie in the clip border. Make the "
                         "clip border narrower, or the left margin larger.")
#: The new margin rule (Basti, 2026-12-01): a strip's blank run would come
#: within RUN_EDGE_MM of the sheet's edge or past it. Refused at Generate (the
#: instrument may catch the edge, START refuses a run off the page): {mm}
_I1IO_RUN_AT_EDGE = ("The blank paper the arm reads before or after a strip would come "
                     "closer than {mm} mm to the edge of the sheet, or go past it. The "
                     "instrument could catch the edge of the paper there (on a cut piece, "
                     "the cut edge), or the table could not measure the chart at all, so "
                     "the chart is not made. Make the left or right margin larger.")
#: ...patches within the printer's edge on a chart without aiming marks: a warning, {mm}
_I1IO_PATCH_IN_PRINTER_EDGE = ("Some patches lie within {mm} mm of the paper's edge, where "
                               "many printers print nothing. They may come out short or "
                               "missing and then be read as the wrong colour. Make the "
                               "margins larger if your printer leaves an edge.")
#: ...a honeycomb's brackets (they hug its block) in the printer's edge: refused, {page} {mm}
_I1IO_HEX_BRACKET_IN_PRINTER_EDGE = (
    "On page {page} the corner brackets around the hexagons would lie within {mm} mm of the "
    "paper's edge, where many printers print nothing, so a point you aim at could be "
    "missing. Make the margins larger.")
#: ...and the one line the build log gets when a margin is below ChromIQ's own for the
#: chart: {t} {r} {b} {l} the margins laid out, {t0} {r0} {b0} {l0} ChromIQ's own (mm)
_I1IO_MARGINS_BELOW_OWN = ("Margins lower than ChromIQ's own for this chart: top {t}, right "
                           "{r}, bottom {b}, left {l} mm (ChromIQ's own: {t0}, {r0}, {b0}, "
                           "{l0} mm). That is allowed; the warnings say what it may cost.")
_I1IO_RUN_NEAR_EDGE = ("A strip has too little blank paper before its first or after its "
                       "last patch. They may not be read whole when the sheet lies a "
                       "little off. Make the top or bottom margin larger.")
_I1IO_RUN_INTO_CLIP = ("The blank paper at the end of a strip would run into the "
                       "clip border. Make the clip border narrower, or the left "
                       "margin larger.")
_I1IO_CLIP_CONTENT_NEAR = ("The clip border's content would come too close to the "
                           "patches. Make the clip border wider, or its text smaller.")
_I1IO_EDGE_SPACERS = ("Edge spacers print a spacer on the blank paper at both ends "
                      "of every strip. Charts with edge spacers have not been tried on a table, and a "
                      "spacer may be taken for a patch there. Switch “Edge spacers (bracket "
                      "each strip)” off if a strip is read wrongly.")
_I1IO_TOP_MARKERS = ("The ruler helper markers along the top and bottom edges "
                     "print on the blank paper at the ends of every strip. The table "
                     "may take them for a patch; switch off “Top/bottom "
                     "(horizontal)” for the markers if a strip is read wrongly.")
#: The Beta "Custom page size in inches or pixels, and high resolution"
#: (#215, `workflow.page_output.support`): its notes in Create Chart's
#: layout panel, its refusal before a page too large to draw is drawn (one
#: page or several), and the words for a chart made with it and opened, or
#: drawn again, while it is off. {w} {h} pixels, {mpx} and {limit}
#: megapixels, {gb} gigabytes, {pages} the page count, {ppi} the resolution,
#: {size} the page as it was typed.
_PAGE_OVER_BUDGET_ONE = (
    "This page would be {w} x {h} pixels ({mpx} megapixels). Drawing it "
    "would need about {gb} GB of memory, and so that ChromIQ never runs out "
    "of memory while it draws a chart, a chart like this one can have pages "
    "of up to about {limit} megapixels. To make it fit, lower the resolution "
    "or make the page smaller, and generate the chart again.")
_PAGE_OVER_BUDGET_MANY = (
    "Each of the {pages} pages of this chart would be {w} x {h} pixels "
    "({mpx} megapixels). Drawing them would need about {gb} GB of memory, and "
    "so that ChromIQ never runs out of memory while it draws a chart, a chart "
    "of {pages} pages like this one can have pages of up to about {limit} "
    "megapixels. To make it fit, lower the resolution, make the page smaller, "
    "or use fewer patches so that the chart takes fewer pages, and generate "
    "the chart again.")
#: The last sentence of the two above: "nothing was written" only when
#: Generate refused before anything ran; the build's own check runs after the
#: patch set was made, and says what is true there (review F4).
_PAGE_NOTHING_WRITTEN = "Nothing was written."
_PAGE_NOT_DRAWN = "No page of the chart was drawn."
_PAGE_PIXELS = ("The page will be {w} x {h} pixels ({mpx} megapixels) at "
                "{ppi} pixels per inch.")
#: The same line with the Units choice: the page also in the units its
#: fields do not show ({other_units}: "1,4998 x 0,9996 in", "38,1 x 25,39
#: mm", or "38,1 x 25,39 mm (1,4998 x 0,9996 in)" with pixels chosen). Not
#: `{size}`: in the lines below that is the page as it was typed.
_PAGE_PIXELS_SIZE = ("The page will be {w} x {h} pixels ({mpx} megapixels) "
                     "at {ppi} pixels per inch, which is {other_units}.")
_PAGE_PIXELS_OVER = (
    "That is more than ChromIQ can draw for one chart: a chart with these "
    "inks and this many pages can have pages of up to about {limit} "
    "megapixels, so that drawing it never runs out of memory. Generate will be refused "
    "until the resolution is lower or the page is smaller.")
#: A side typed in pixels that makes less than 1 mm or more than 2000 mm at
#: the resolution on screen (re-review R3-a): said under the fields and at
#: Generate; the typed pixels are kept. {size} the size as typed, {ppi} the
#: resolution, {on_paper} what that makes in millimetres, {lo} {hi} the
#: resolutions that fit.
_PAGE_SIZE_OUT_OF_RANGE = (
    "At {ppi} pixels per inch, the size you typed, {size}, would be "
    "{on_paper} on paper, and each side can be from 1 to 2000 mm. Your size "
    "is kept exactly as you typed it. To make this chart, set the resolution "
    "to between {lo} and {hi} pixels per inch, or change the size. Until "
    "then, Generate makes no chart.")
_PAGE_SIZE_NEVER_FITS = (
    "At {ppi} pixels per inch, the size you typed, {size}, would be "
    "{on_paper} on paper, and each side can be from 1 to 2000 mm. No "
    "resolution ChromIQ offers makes both sides fit, so please change the "
    "size. Your size is kept exactly as you typed it, and until it fits, "
    "Generate makes no chart.")
_PAGE_BETA_OFF_NOTE_KEPT = (
    "This chart was made with the beta option \u201cCustom page size in "
    "inches or pixels, and high resolution\u201d, which is switched off now. "
    "Its page is {size}, and the size fields cannot show fractions of a "
    "millimetre while the option is off, so they show the nearest whole "
    "millimetres. Nothing has been changed: the chart's files stay exactly as "
    "they are, and Generate still makes the chart at {size}, not at the "
    "rounded size shown. If you choose another paper size here, Generate "
    "uses what you chose.")
_PAGE_BETA_OFF_NOTE_REFUSED = (
    "This chart was made with the beta option \u201cCustom page size in "
    "inches or pixels, and high resolution\u201d, which is switched off now. "
    "Its page is {size} at {ppi} pixels per inch, and these fields cannot "
    "show that while the option is off, so they show the nearest values they "
    "can. Nothing has been changed: the chart's files stay exactly as they "
    "are. Generate is refused while the option is off, so that no chart is "
    "made at another size or resolution by mistake. To make this chart again, "
    "switch the option on in Preferences, on the Beta tab, and restart "
    "ChromIQ. If you choose another paper size or resolution here instead, "
    "Generate uses what you chose.")
_PAGE_BETA_OFF_REDRAW = (
    "This chart was made with the beta option \u201cCustom page size in "
    "inches or pixels, and high resolution\u201d, which is switched off now. "
    "Its page size or resolution needs that option, so nothing was drawn: "
    "without it, the chart would come out different. Switch the option on in "
    "Preferences, on the Beta tab, and restart ChromIQ; or choose another "
    "paper size or resolution in Create Chart and generate again.")
M_PAGE_OUTPUT_PARTS = _m(
    "M-PAGE-OUTPUT-PARTS",
    "Custom page size and high resolution (beta): the parts of the notes",
    "\n".join((_PAGE_OVER_BUDGET_ONE, _PAGE_OVER_BUDGET_MANY,
               _PAGE_NOTHING_WRITTEN, _PAGE_NOT_DRAWN, _PAGE_PIXELS,
               _PAGE_PIXELS_SIZE, _PAGE_PIXELS_OVER, _PAGE_SIZE_OUT_OF_RANGE,
               _PAGE_SIZE_NEVER_FITS, _PAGE_BETA_OFF_NOTE_KEPT,
               _PAGE_BETA_OFF_NOTE_REFUSED, _PAGE_BETA_OFF_REDRAW)),
    approved=False)
M_I1IO_SHEET_CHECK_PARTS = _m(
    "M-I1IO-SHEET-CHECK-PARTS",
    "The i1iO sheet's own check: the parts of the note",
    "\n".join((_I1IO_SHEET_NOT_PORTRAIT,
               _I1IO_SHEET_OVER_REACH, _I1IO_PIECES_RECORD_BAD,
               _I1IO_PIECES_PIXELS, _I1IO_SHEET_OVER_BUDGET,
               _I1IO_PIECES_OVER_BUDGET,
               _I1IO_PIECE_NUMBER_LOST,
               _I1IO_SHEET_TOO_SMALL,
               _I1IO_SIZE_UNTESTED, _I1IO_MANY_PAGES, _I1IO_CUSTOM_TURNED,
               _I1IO_OVER_PER_STRIP, _I1IO_OVER_STRIPS,
               _I1IO_OVER_PER_SHEET, _I1IO_OVER_SHEETS,
               _I1IO_PATCH_OFF_SHEET,
               _I1IO_BRACKET_ON_PATCH, _I1IO_BRACKET_IN_PRINTER_EDGE,
               _I1IO_BRACKETS_CLOSE,
               _I1IO_BRACKETS_TOO_CLOSE,
               _I1IO_PAGE_GETS_BRACKETS, _I1IO_PAGE_NO_ROOM_BRACKETS,
               _I1IO_THIN_SPACER,
               _I1IO_PATCH_IN_CLIP,
               _I1IO_RUN_NEAR_EDGE,
               _I1IO_RUN_AT_EDGE, _I1IO_PATCH_IN_PRINTER_EDGE,
               _I1IO_HEX_BRACKET_IN_PRINTER_EDGE, _I1IO_MARGINS_BELOW_OWN,
               _I1IO_RUN_INTO_CLIP,
               _I1IO_CLIP_CONTENT_NEAR,
               _I1IO_EDGE_SPACERS,
               _I1IO_TOP_MARKERS,
               _I1IO_BRACKET_OFF_SHEET, _I1IO_BRACKET_IN_CLIP)),
    approved=False)
M_I1IO_SMALL_PATCH = _m(
    "M-I1IO-SMALL-PATCH",
    "Patches so small that the instrument also sees the one beside",
    _I1IO_SMALL_PATCH, approved=False)
M_I1IO_SHORT_PATCH = _m(
    "M-I1IO-SHORT-PATCH", "Short patches read as strips",
    _I1IO_SHORT_PATCH, approved=False)
M_I1IO_PIECES_INFO = _m(
    "M-I1IO-PIECES-INFO", "A sheet that is cut into pieces", _I1IO_PIECES_INFO,
    approved=False)
M_I1IO_NOTE_CUT = _m(
    "M-I1IO-NOTE-CUT", "Chart notes that do not print whole",
    "\n".join((_I1IO_NOTE_SHORTENED, _I1IO_NOTE_LEFT_OFF)), approved=False)
M_I1IO_PRINT_PIECES = _m(
    "M-I1IO-PRINT-PIECES", "Printing and cutting a sheet of pieces",
    "\n".join((_I1IO_PRINT_PIECES, _I1IO_PRINT_PIECES_ONE,
               _I1IO_PRINT_LAY_BRACKETS, _I1IO_PRINT_LAY_PATCHES,
               _I1IO_PRINT_LAY_EITHER)), approved=False)
M_I1IO_PIECES_REBUILD = _m(
    "M-I1IO-PIECES-REBUILD", "The sheets to print",
    "\n".join((_I1IO_PIECES_REBUILD, _I1IO_PIECES_BUILDING,
               _I1IO_PIECES_NO_SHEETS, _I1IO_PIECES_NO_ROOM)),
    approved=False)
M_I1IO_COMPACT_INFO = _m(
    "M-I1IO-COMPACT-INFO", "The compact chart layout", _I1IO_COMPACT_INFO,
    approved=False)
M_I1IO_SPOT_PATCH = _m(
    "M-I1IO-SPOT-PATCH", "Patches too short for a strip", _I1IO_SPOT_PATCH,
    approved=False)
M_I1IO_OLD_SIZE_REPLACED = _m(
    "M-I1IO-OLD-SIZE-REPLACED", "Sizes of an earlier layout",
    "\n".join((_I1IO_OLD_SIZE_REPLACED, _I1IO_SIZE_NOT_HELD,
               _I1IO_SIZE_NOT_USED, _I1IO_SIZE_NOT_USED_EITHER,
               _I1IO_SIZE_LABELS, _I1IO_SIZE_COUNTS)), approved=False)
#: An i1iO chart's strip letters (and their underline) and patch numbers where
#: a person's options put them (review 3 of the i1iO Beta, items 2 and 5):
#: one line each, said in the build's log and under "Measured from Preview";
#: the two "off the sheet" lines are the build's refusals.
_I1IO_LETTERS_ON_PATCHES = ("The strip letters would print on the patches, and the table may "
                            "read them as part of a patch. Change “Label offset” (Y) or the "
                            "strip-indicator gap.")
_I1IO_LETTERS_ON_BRACKET = ("The strip letters would touch a corner bracket. Change "
                            "“Label offset”.")
_I1IO_LETTERS_PAST_EDGE = ("The strip letters would reach past the edge of the sheet, so part "
                           "of them may not be printed. Change “Label offset” or the text "
                           "distance “B”.")
_I1IO_LETTERS_ON_RUN = ("The strip letters or their underline would print "
                        "on the blank paper the arm starts or stops a strip "
                        "on. The table may take them for a patch; change "
                        "\u201cLabel offset\u201d (Y) or the strip-indicator "
                        "gap.")
_I1IO_NUMBERS_LEFT_OFF = ("The patch numbers do not fit beside the strips "
                          "and are left off. Make the left margin larger or "
                          "the chart offset smaller.")
_I1IO_NUMBERS_STAY = ("The chart offset X moves the patches but not the "
                      "patch numbers: they keep their distance from the "
                      "edge of the sheet (\u201cSides\u201d), so they now "
                      "sit a little farther from or closer to the first "
                      "strip. They still name the right rows.")
_I1IO_LETTERS_OFF_SHEET = ("The strip letters would lie off the sheet. Change “Label offset” "
                           "or the chart offset.")
_I1IO_LINE_LEFT_OFF = ("The line with the chart's name and page number has "
                       "no free paper on this sheet and is left off. Make "
                       "the right margin larger, or choose Corner brackets "
                       "under Aiming marks.")
#: ...left off on a page with corner brackets because a right margin lowered
#: below ChromIQ's own brought the patches into its paper (challenge B1)
_I1IO_LINE_LEFT_OFF_BAND = ("The line with the chart's name and page number "
                            "has no free paper on this sheet: the patches reach "
                            "into the paper beside the corner brackets where it "
                            "stands, so it is left off rather than printed on "
                            "them. Make the bottom margin larger to bring it "
                            "back.")
_I1IO_LINE_LEFT_OFF_SMALL = ("The line with the chart's name and page number "
                             "does not fit beside the patches on this small "
                             "sheet and is left off. Choose a larger sheet, "
                             "or write the name and the page number on the "
                             "sheet by hand.")
_I1IO_ON_NAME_LINE = ("The patches, the strip letters or their underline "
                      "would touch the line with the chart's name. Make the "
                      "chart offset or \u201cLabel offset\u201d smaller, or "
                      "the right margin larger.")
_I1IO_NUMBERS_ON_BRACKET = ("A patch number would touch a corner bracket. Change the "
                            "chart offset or the margins.")
_I1IO_NUMBERS_PAST_EDGE = ("The patch numbers would reach past the edge of the sheet, so part "
                           "of them may not be printed. Change the chart offset or the "
                           "margins.")
_I1IO_NUMBERS_OFF_SHEET = ("The patch numbers would lie off the sheet. Change the chart offset"
                           " or the margins.")
M_I1IO_FURNITURE_PARTS = _m(
    "M-I1IO-FURNITURE-PARTS",
    "The i1iO chart's strip letters and patch numbers: the parts of the note",
    "\n".join((_I1IO_LETTERS_ON_PATCHES, _I1IO_LETTERS_ON_RUN,
               _I1IO_LETTERS_ON_BRACKET,
               _I1IO_LETTERS_PAST_EDGE, _I1IO_LETTERS_OFF_SHEET,
               _I1IO_NUMBERS_LEFT_OFF, _I1IO_NUMBERS_STAY,
               _I1IO_LINE_LEFT_OFF, _I1IO_LINE_LEFT_OFF_SMALL,
               _I1IO_LINE_LEFT_OFF_BAND,
               _I1IO_ON_NAME_LINE,
               _I1IO_NUMBERS_ON_BRACKET, _I1IO_NUMBERS_PAST_EDGE,
               _I1IO_NUMBERS_OFF_SHEET)),
    approved=False)
#: The spooler refused the raw job (``win_spooler.SpoolerError``); {reason}
#: is Windows' own sentence. Replaces, on Windows, "CUPS rejected the print
#: job (exit code ...)", which names a system Windows does not have.
M_PRINT_WIN_SPOOLER_FAILED = _m(
    "M-PRINT-WIN-SPOOLER-FAILED",
    "Windows did not accept the print job",
    "ChromIQ could not hand the chart over to {printer}. Windows gave this reason: {reason}\n\nNothing was printed.\n\nWhat you can do: open Printers & scanners in the Windows settings, choose this printer and check that it is not paused or set to offline, and that no old print job is stuck in its queue. Then print again.",
    approved=False)
#: Windows 11's own print dialog (shown for a dialog with a parent window
#: since 24H2) opens on the Windows default printer and ignores the one
#: ChromIQ preselects (measured, #205; review finding 5). When ChromIQ's own route hands an
#: RGB chart for a printer that is not PostScript to the dialog and the dialog
#: comes back with another printer, this window asks. {wanted}: the printer
#: chosen on the Print Chart tab; {chosen}: the dialog's. Buttons: "Print on
#: {chosen}" (_PRINT_OTHER_PRINTER_BTN) and Cancel, the default.
M_PRINT_WIN_DIALOG_OTHER_PRINTER = _m(
    "M-PRINT-WIN-DIALOG-OTHER-PRINTER",
    "The print dialog chose another printer",
    "You chose {wanted} on the Print Chart tab, but the Windows print dialog was set to {chosen} when you pressed Print. Windows 11 opens its print dialog on your default printer (with \u201cLet Windows manage my default printer\u201d switched on, that is the printer you used last), not on the one ChromIQ asks for, so the wrong printer is easy to miss.\n\nDo you want to print the chart on {chosen}? If not, press Cancel, print again and choose {wanted} in the print dialog.",
    approved=False)
_PRINT_OTHER_PRINTER_BTN = "Print on {printer}"

# --- PROPOSED: switch the driver's colour management off (Windows dialog) ---
#: 4.3.45: a tester printed through the Windows print dialog with the Canon
#: driver's colour management on and lost about 30 % of the gamut; the note
#: on the Print Chart tab had been passed over. Asked by
#: `TabPrint._confirm_driver_colour_off` on Windows only, before the print
#: dialog opens for a chart, until "Don't show this again" is ticked
#: (setting `print_win_hide_driver_cm_confirm`). The menu paths are the
#: makers' own manuals' (Canon IJ driver: Main > Color/Intensity: Manual >
#: Set... > Matching > Color Correction: None; Epson SC-P700/P900 user's
#: guide: Main tab, Mode: Off (No Color Adjustment); Epson SureColor T
#: series: Printer Settings > Advanced Settings > Color Mode: Off (No Color
#: Management); HP: Color tab, Application-Managed Colors). Review of 4.3.45,
#: S2: Epson's labels named by model, as Epson's own guides name them;
#: S4: the text also fits a verification chart printed through its
#: profile, which goes through the same dialog.
M_PRINT_WIN_DRIVER_CM = _m(
    "M-PRINT-WIN-DRIVER-CM",
    "Please switch off the printer driver's colour management",
    "The Windows print dialog opens next. Before you press Print in it, "
    "please switch off the colour management of the printer driver. "
    "ChromIQ cannot do this for you on this route, and most drivers have "
    "it switched on. If it stays on, the driver changes the colours of "
    "every patch on their way to the printer, so the chart on paper no "
    "longer has the colours ChromIQ sent. A chart for a profile then shows "
    "the driver's corrections instead of what your printer really does, "
    "the printer seems to print a much smaller range of colours than it "
    "can, and a profile built from it is wrong. A verification chart then "
    "checks the driver's corrections instead of your profile, so its "
    "result says little about the profile.\n"
    "\n"
    "Where the switch usually is: in the print dialog, press "
    "\"Preferences\" or \"Properties\" for the printer, then (the names "
    "differ a little from model to model):\n"
    "•  Canon: on the \"Main\" tab set \"Color/Intensity\" to \"Manual\", "
    "press \"Set...\", and on the \"Matching\" tab set \"Color Correction\" to "
    "\"None\".\n"
    "•  Epson: the names depend on the model. On the SureColor P700 and "
    "P900, set \"Mode\" on the \"Main\" tab to \"Off (No Color "
    "Adjustment)\". On the SureColor T series, press \"Advanced Settings\" "
    "on the \"Printer Settings\" tab and set \"Color Mode\" to \"Off (No "
    "Color Management)\". On other models look for one of these two.\n"
    "•  HP: on the \"Color\" tab choose \"Application-Managed Colors\", "
    "where the driver offers it.\n"
    "•  Other makes: look for \"No Color Adjustment\", \"None\", \"Off\" or "
    "\"Application Managed\".\n"
    "\n"
    "While you are there, choose the paper type and the print quality "
    "you will use with the profile, and use the same settings every time "
    "you print with it.\n"
    "\n"
    "Press “Open the print dialog” to go on, or “Cancel” to print "
    "nothing.",
    approved=False)
#: Added below M-PRINT-WIN-DRIVER-CM only while “Use default Windows printer
#: dialog” is ticked (review of 4.3.45, S1): on ChromIQ's own route (a
#: printer that is not PostScript, #205, or the “dialog” answer to one of
#: its questions) that box is already unticked, and the advice was wrong.
_PRINT_DRIVER_CM_DIRECT = (
    "If your printer understands PostScript, ChromIQ can also send the "
    "chart to it directly, so that no driver setting can change it: untick "
    "“Use default Windows printer dialog” in Preferences.")
_PRINT_DRIVER_CM_BTN = "Open the print dialog"

# --- APPROVED: the P18 window's own wording, 4.3.8 (Basti, 2026-10-20) -----
#: Basti, 2026-10-20: the window before the direct route sends a verification
#: chart to a PostScript printer, when the run's profiling chart was printed
#: by ChromIQ 4.3.4 or earlier, stays, with a wording of its own that covers
#: both ways the profiling chart may have gone, because ChromIQ cannot tell
#: them apart. Its buttons: _PRINT_LIKE_PREVIEW_BTN_DIALOG (prints this chart
#: through the macOS print dialog, letting the printer adjust the colours),
#: _PRINT_LIKE_PREVIEW_BTN_ANYWAY, and Cancel (the default). The note on the
#: tab keeps the approved M-PRINT-VERIFY-PS-EARLIER.
M_PRINT_VERIFY_PS_EARLIER_ASK = _m(
    "M-PRINT-VERIFY-PS-EARLIER-ASK",
    "How was this run\u2019s profiling chart printed?",
    "This run\u2019s profiling chart was printed before ChromIQ 4.3.5. "
    "Those versions did not record how a chart was sent to the printer, so "
    "ChromIQ cannot tell which way it went. A verification chart only gives a "
    "fair result if it goes to the printer the same way as the profiling "
    "chart did.\n\n"
    "\u2022  If you printed it with ChromIQ\u2019s own printing (\u201cUse "
    "default macOS printer dialog\u201d switched off in Preferences), "
    "everything is fine. Choose \u201cPrint anyway\u201d.\n"
    "\u2022  If you printed it through the macOS print dialog, the printer "
    "adjusted its colours on the way. Choose \u201cUse the print dialog\u201d "
    "to print this verification chart the same way, letting the printer "
    "adjust the colours as Preview does, as it did for the profile. Or print "
    "and measure the profiling chart again with this version of ChromIQ, and "
    "build its profile again, before you verify it.",
    approved=True)  # Basti, 2026-10-20: "text sounds ok", with the two R3-2 corrections

# --- PROPOSED: the "Print like" help and line in the PROJECT rule, beta 2 ---
#: Final review of beta 2 (2026-10-13): since the choice belongs to the
#: project (M-PRINT-PS-ASK), the approved help's "ChromIQ uses the one you
#: choose here for this run and all its verification charts" and the line
#: under the row are still TRUE (a choice made on the row is the run's own),
#: but they do not say that the choice came from the project, nor that
#: changing it leaves the project's as it is. Aligned wording, hidden until
#: Basti approves it; until then the approved texts stay on screen. The help
#: is M-PRINT-PS-FORM-HELP-TITLE with its first paragraph rewritten; the line
#: is M-PRINT-PS-FORM-APPLIES with a second sentence.
# M-PRINT-PS-FORM-HELP-PROJECT (final review of beta 2) and
# M-PRINT-PS-FORM-HELP-EXPLAINED (beta 3) are SUPERSEDED, never approved as
# such: Knut approved their merge (#182 6152691121, 2026-10-13), the project
# rule's first paragraph followed by the explained choices,
# M-PRINT-PS-FORM-HELP-PROJECT-EXPLAINED below.
M_PRINT_PS_FORM_APPLIES_PROJECT = _m(
    "M-PRINT-PS-FORM-APPLIES-PROJECT",
    "When this choice applies",
    "Applies when this run or its verification charts print to a PostScript printer through the macOS print dialog. Changing it here does not change the project\u2019s choice.",
    approved=True)  # Knut, 2026-10-13 (#182 6152691121)

# --- PROPOSED: the count help of FROM PROFILE GAMUT, k82 (4.3.5) ------------
#: The two paragraphs that replace the 4.3.4 help's "smaller charts are part
#: of larger ones" and "greys have a fixed share", both untrue since the even
#: spread. Hidden (left out of the help) until approved:
#: `ui/tabs/tab_chart._gamut_size_help_body`. The help shows the two lead-ins in
#: bold (its own Markdown); the catalogue holds the words.
#: Approved by Basti, 2026-10-11, as proposed; the combined review of 4.3.5
#: found one statement untrue: "at least eight of them". The grey steps are
#: capped at about one in eight with a floor of six (``_neutral_budget``), so a
#: chart of 50 to 59 colours gets six or seven (measured with Knut's run 5
#: profile: 55 and 59 colours, seven steps; 60 and more, eight or more).
#: Corrected below; PROPOSED again and not shown until approved. Checked true:
#: 400 and 1 000 colours share 193 of the 400; the eight corners are added to
#: every count (408, 1 008 ...); the selection is the same on every run.
M_HELP_GAMUT_SIZE_SPREAD = _m(
    "M-HELP-GAMUT-SIZE-SPREAD",
    "How many colours to test",
    "Each chart is spread for its own size: the colours are spread evenly over everything your profile can print, so a 400-colour chart and a 1 000-colour chart made from the same profile do not share all their colours. Compare figures from charts of the same size. The eight cube corners are always added on top, whatever you choose here.\n\nGrey steps: evenly spaced grey steps run along the neutral axis from the black to the white corner, at least eight of them on a chart of 60 colours or more (six or seven on a smaller one) and never more than about one patch in eight. A change in the printer shows in the greys first. All other colours are spread evenly through the whole range your profile can print: the more colours you choose, the closer together they sit, and none sits closer to another than it needs to.",
    approved=True)  # Basti, 2026-10-11: corrected wording approved

# --- APPROVED (Basti, 2026-10-10, "text approved"): the status line when the
# chart got the job's own profile and the job names no paper profile (B3) ----
#: M-PRINT-JOB-CONFIRMED line 3 ("The chart went with that same profile
#: attached…") follows only line 1, which names a paper profile. On a printer
#: without paper profiles (Knut's HP CLJ5550: a generic PostScript queue with
#: his own ColorSync profile) ChromIQ did tag the chart with the job's output
#: profile, and the status line said only "application colour matching", while
#: the dialog he had just closed showed ColorSync and his profile. The headline
#: names the case and is not shown; the body is added after line 2.
#: REVIEW R3 (2026-10-10): true where measured (a PostScript queue with a
#: ColorSync profile: 1,372,807 of 1,372,807 pixels unchanged), FALSE on a
#: generic CMYK raster queue with a ColorSync profile, where the tag changes the
#: raster. To be shown on PostScript queues only (a PPD without a CUPS raster
#: filter); not approved, back to Basti with that restriction.
M_PRINT_JOB_TAGGED_INTENT = _m(
    "M-PRINT-JOB-TAGGED-INTENT",
    "The chart went with the profile its job prints with",
    "The chart went with the profile macOS prints this job with ({profile}) "
    "attached, so macOS leaves its colours unchanged.",
    approved=True)  # Basti, 2026-10-10 ("text approved"); PostScript queues only

# --- APPROVED (Basti, 2026-10-10, "text approved"): Epson colour matching
# chosen in the dialog's Color Matching panel (B5, 4.3.4 beta 1) ---------------
#: Review R3 and B5, 2026-10-10, an ET-8550 capture queue with the panel driven
#: on screen: choosing the Epson option there instead of ColorSync puts
#: EPIJ_OSColMat=1 on the job (2 with the panel left alone, as a Photoshop print
#: carries it), and the status line still said the job was confirmed. Since B5
#: the macOS dialog route sets it back to 2 after the dialog
#: (`ppd_color.dialog_route_colour_locks`) and reads it back like every key it
#: sets: the corrected job's raster was byte-identical to the untouched one's.
#: Line 1 is proposed to follow M-PRINT-JOB-CONFIRMED when ChromIQ set it back
#: (`TicketReport.reset_by_chromiq`); the window when the job read back still
#: carries the Epson option (in place of M-PRINT-JOB-NOT-AS-SENT's line for
#: that key). Whether Epson's filter changes the printed colours with 1 could
#: not be measured (its filter produced nothing outside a real print, R3 and
#: B5), hence "may". Approved by Basti on 2026-10-10 and shown since (driver
#: round, 4.3.4 beta 1): line 1 after the status line whenever ChromIQ set the
#: Epson key back (``ui.tabs.tab_print._report_job_ticket``); the window when
#: the job read back still carries the Epson value and nothing else differs
#: (``_show_job_not_as_sent``). With other differences too, M-PRINT-JOB-NOT-AS-
#: SENT keeps listing every key.
_PRINT_JOB_EPSON_MATCHING_RESET = (
    "In the Color Matching panel the Epson colour matching was chosen instead "
    "of ColorSync. ChromIQ set it back to ColorSync, as a print from Photoshop "
    "is sent, so the job is the same as with the panel left alone.")
M_PRINT_JOB_EPSON_MATCHING_RESET = _m(
    "M-PRINT-JOB-EPSON-MATCHING-RESET",
    "Epson colour matching set back to ColorSync",
    _PRINT_JOB_EPSON_MATCHING_RESET,
    approved=True)  # Basti, 2026-10-10 ("text approved")
M_PRINT_JOB_EPSON_MATCHING = _m(
    "M-PRINT-JOB-EPSON-MATCHING",
    "The Epson driver may change this chart’s colours",
    "The job was sent with the Epson colour matching chosen in the Color "
    "Matching panel of the macOS print dialog, not with ColorSync, and ChromIQ "
    "could not set it back. The Epson driver may then adjust the chart’s "
    "colours, and a measurement of that sheet would not describe your printer "
    "as your prints from Photoshop use it.\n\n"
    "If it has not printed yet, cancel it in the printer’s queue. Print "
    "again and leave the Color Matching panel at ColorSync, or turn off "
    "“Use default macOS printer dialog” in Preferences and print from "
    "the Print Chart tab directly.",
    approved=True)  # Basti, 2026-10-10 ("text approved")

# --- PROPOSED: a printer whose paper profiles ChromIQ does not know (beta 15)
#: Basti, 2026-10-08: on the direct route ChromIQ sends the paper profile the
#: vendor's print dialog would choose for the medium. It knows that for the
#: models whose driver tables it reads or which it has measured, and learns it
#: from the user's own prints through the macOS dialog. For any other Canon or
#: Epson model it must not guess silently: this window says so before printing
#: and offers the dialog. {printer} is the queue, {medium} the paper type as the
#: driver names it, {profile} the driver's standard setting for the paper profile (the PPD's
#: default; Epson names it "None"), which a print sent
#: anyway carries. The three buttons are the lines after the body.
_PRINT_UNKNOWN_BTN_DIALOG = "Use the macOS Print Dialog"
_PRINT_UNKNOWN_BTN_ANYWAY = "Print Anyway"
M_PRINT_PAPER_PROFILE_UNKNOWN = _m(
    "M-PRINT-PAPER-PROFILE-UNKNOWN",
    "ChromIQ does not know this printer\u2019s paper profiles yet",
    "ChromIQ does not know which paper profile the driver of {printer} chooses "
    "for the paper type \u201c{medium}\u201d. A print from Photoshop gets that "
    "paper profile from the printer\u2019s own print dialog, and the chart has "
    "to print in the same state.\n\n"
    "Print this chart through the macOS print dialog and pick the same paper "
    "type there. The driver then chooses the paper profile itself, and ChromIQ "
    "remembers its choice, so later charts for this printer and paper type can "
    "go straight to the printer.\n\n"
    "If you print straight to the printer anyway, the chart goes with the "
    "driver\u2019s standard setting for the paper profile ({profile}), which "
    "may not be what your prints from Photoshop get on this paper.",
    approved=False)

# --- PROPOSED: the Print Chart tab on a CMYK raster queue, macOS dialog route (4.3.5)
#: Review R3 and B5 (4.3.4 beta 1) measured on capture queues that on a queue
#: whose driver takes CUPS raster in CMYK (the CUPS sample HP DeskJet driver,
#: Gutenprint with its CMYK colour model) macOS converts the chart into CMYK
#: itself and ignores an RGB profile assigned in ColorSync. Since 4.3.5 the
#: dialog route leaves the chart untagged on such a job
#: (``native_print_macos.cmyk_raster_job``). {printer} is the printer's name
#: as macOS shows it.
#: Basti, 2026-10-10: approved "as written only if every statement is true",
#: and, once shown, it takes the place of the general dialog-route notice's
#: paragraphs that promise the paper profile is attached so macOS does not
#: change the colours ("This works with any printer…"), on such a queue only
#: (``ui.tabs.tab_print._macos_dialog_notice``).
#: REVIEW R1 (4.3.5, report 2026-10-10_435_R1): one statement was not true.
#: "the profile set for this printer in ColorSync Utility does not change
#: that" holds for an RGB profile only: with a CMYK profile assigned (Argyll's
#: ref/cmyk.icm) the same untagged chart came out as a different raster on the
#: sample DeskJet and on Gutenprint CMYK (20 % of the bytes, three runs, the
#: same in 4.3.4); Generic CMYK Profile and two RGB profiles left it as with
#: none. Corrected below, so it is PROPOSED again and not shown anywhere until
#: approved (``_macos_dialog_notice`` reads ``approved``).
#: 4.3.5 B2: Basti, 2026-10-10, replaced the last two sentences with his own
#: wording, "approved if true". Each statement was checked against the capture
#: runs of report 2026-10-10_435_photoshop_cmyk (re-measured in
#: 2026-10-10_435_B2): the chart's job is spooled tagged sRGB IEC61966-2.1;
#: Photoshop with the document converted to the profile, untagged and printed
#: with Printer Manages Colors gives the chart's raster (Gutenprint CMYK: 0.0 %
#: per patch; sample DeskJet: within its dither), while Photoshop Manages
#: Colors spools the photo tagged with the profile (4.9 % mean, 48 % max on
#: the chart); Preview with Color Matching on ColorSync gives the chart's
#: raster (0.0 %) where its default on a queue with a CMYK profile did not
#: (14 % mean). APPROVED, and switched on with the notice it replaces.
M_PRINT_CMYK_RASTER_ROUTE = _m(
    "M-PRINT-CMYK-RASTER-ROUTE",
    "This printer\u2019s driver works in CMYK",
    "The driver of {printer} takes the chart in CMYK. On such a printer macOS "
    "converts the chart\u2019s colours into CMYK itself. A CMYK profile set "
    "for this printer in ColorSync Utility changes that conversion; an RGB "
    "profile set there does not. macOS treats the chart\u2019s numbers as "
    "sRGB colours when it converts them to CMYK. Your photos must reach it the "
    "same way, or the profile will not fit them. In Photoshop, do not print "
    "with \u201cPhotoshop Manages Colors\u201d and this profile. Instead use "
    "Edit > Convert to Profile with this profile, then Edit > Assign Profile > "
    "Don\u2019t Color Manage This Document, and print with \u201cPrinter "
    "Manages Colors\u201d. In Preview, set Colour Matching to ColorSync in "
    "the print dialog. Keep the same profile set for this printer in "
    "ColorSync Utility.",
    approved=True)  # Basti, 2026-10-10 ("approved if true"; checked, 4.3.5 B2)

# --- PROPOSED: a chart that is not RGB on a queue that changes its inks -------
#: 4.3.5 B2 (Basti, 2026-10-10: "when a CMYK/multi-ink chart goes to an
#: RGB-raster queue (macOS converts it), and when DeviceN reaches a printer
#: that cannot honour it ... tell the user plainly"). The direct route asks
#: before sending, with "Print Anyway" and "Cancel" (Cancel the default), and
#: the status line after sending says the title instead of "The printing
#: system confirms ...". {printer} is the queue's name as macOS shows it,
#: {inks} the chart's inks in words (``chart_inks.ink_set_label``: "CMYK,
#: 4 inks", "CMY + Orange, 4 inks"), {extra} the inks past CMYK or CMY
#: ("Orange", "Orange, Green"). Decided by ``ppd_color.ink_route``. PROPOSED:
#: neither window nor status line is shown until approved; until then the
#: status line after such a job is the neutral "Print job submitted
#: successfully." and nothing is asked.
M_PRINT_INKS_CONVERTED = _m(
    "M-PRINT-INKS-CONVERTED",
    "macOS converts this chart’s colours",
    "The driver of {printer} takes RGB, not ink values. macOS therefore turns "
    "the chart’s ink values ({inks}) into RGB colours on the way, and the "
    "driver works out its own ink amounts from those. The sheet would not "
    "carry the chart’s values, and a measurement of it would not describe "
    "your printer’s inks.\n\n"
    "Print this chart on a printer whose driver takes these inks, or through "
    "a RIP that does.",
    approved=True)  # Basti, 2026-10-11 ("approved if every statement is true"; checked)
#: Basti, 2026-10-11: approved IF every statement is true. The combined review
#: of 4.3.5 found one that is not: the alternate ChromIQ writes for a DeviceN
#: chart (``PostScriptGenerator._devicen_tint``) gives White no cyan, magenta,
#: yellow or black at all, and Medium Yellow and Medium Black (``-D 17``,
#: ``-D 18``) have no entry in ``_INK_TO_CMYK``, so a printer without those inks
#: prints nothing for them, not "an approximate mix". Corrected below;
#: PROPOSED again and not asked until approved.
M_PRINT_INKS_APPROXIMATE = _m(
    "M-PRINT-INKS-APPROXIMATE",
    "The chart’s extra inks may be printed as a mix",
    "The chart has {inks}. ChromIQ sends it to {printer} with every ink named, "
    "and a printer or RIP that has inks of those names prints it as it is. "
    "One without them, which includes every printer whose driver takes CMYK, "
    "does not print {extra} as such: it puts an approximate mix of cyan, "
    "magenta, yellow and black in its place on top of the other inks, or, "
    "for an ink with no such mix (white among them), nothing at all. Patches with {extra} would then not carry the "
    "chart’s values, and a measurement of them would not describe your "
    "printer’s inks.",
    approved=True)  # Basti, 2026-10-11: corrected wording approved

# --- APPROVED: the quality row of the Print Chart tab (beta 16) ---------------
#: Basti, 2026-10-09: he prints his photos at the highest quality the Canon print
#: dialog allows for the paper (its Custom slider at the top). The direct route
#: sent the dialog's standard quality and the tab had no Canon quality row. It
#: now offers the qualities the driver allows for the chosen paper, preselects
#: the one his last print through the macOS dialog used on that paper (else the
#: dialog's standard), and says, under the row, that photos must be printed at
#: the same quality. Line 1 follows the bold headline; line 2 is added when the
#: preselection came from his last dialog print; lines 3 and 4 mark the
#: qualities in the list ({quality} is the driver's own name for it).
_PRINT_QUALITY_WHY = (
    "The profile fits only prints made at the quality its chart was printed with.")
_PRINT_QUALITY_LEARNED = (
    "Chosen as in your last print on this paper through the macOS print dialog.")
_PRINT_QUALITY_HIGHEST = "{quality} (highest)"
_PRINT_QUALITY_STANDARD = "{quality} (standard)"
M_PRINT_QUALITY = _m(
    "M-PRINT-QUALITY",
    "Print your photos at this quality too",
    "\n".join((_PRINT_QUALITY_WHY, _PRINT_QUALITY_LEARNED,
               _PRINT_QUALITY_HIGHEST, _PRINT_QUALITY_STANDARD)),
    approved=True)  # Sebastian, 2026-10-09 (DECISIONS_beta16_quality.md, rows 1-4)


# --- PROPOSED (4.3.15, Knut forum 149832, 2026-10-25): the strip letters
#: against "T", which nothing checked; the marker notice it sat behind took
#: "Distance from page edge" + "Marker length" + 1.0 mm as a band across the
#: page and called letters set beside the dashes "on the markers".
M_CHART_STRIP_LABELS_PAST_T = _m(
    "M-CHART-STRIP-LABELS-PAST-T",
    "The strip letters come closer to the paper edge than \u201cT\u201d",
    "\u26a0 The strip letters come closer to the top edge of the paper than "
    "\u201cT\u201d under \u201cText distance from edge (mm)\u201d allows. "
    "\u201cT\u201d keeps {t} mm of paper clear above them, and the letters "
    "start {ink} mm from the edge, {over} mm closer than that. Many printers "
    "cannot print right up to the edge, so letters this close can come out "
    "cut off or missing. Raise \u201cY\u201d next to \u201cLabel "
    "offset\u201d under \u201cStrip indicators only\u201d by about {over} mm "
    "to give them their distance back.",
    approved=False)

# --- PROPOSED (4.3.15, Knut forum 149832): clip-border lines at a typed size
#: that the band cuts off ACROSS it. The branding's lines and an image's
#: caption are drawn inside the band, so what does not fit was lost in
#: silence ("the 4th is cut in half at an 11 mm clip border").
M_CHART_CLIP_LINES_CUT = _m(
    "M-CHART-CLIP-LINES-CUT",
    "Part of the clip border text is cut off",
    "\u26a0 The clip border text does not fit across its band, so part of it "
    "is cut off and not printed. Its {lines} lines at {size} pt need {need} mm "
    "across the band, and the band leaves {avail} mm for them once {edge} mm "
    "is kept clear at the paper edge. {detail} To print every line whole, set "
    "a smaller Size under \u201cClip-border content\u201d "
    "(\u201cauto\u201d always fits the lines across the band), widen "
    "\u201cClip border width\u201d to about {want} mm, or use fewer lines.",
    approved=False, count_key="lines",
    body_one=(
        "\u26a0 The clip border text does not fit across its band, so part of "
        "it is cut off and not printed. Its line at {size} pt needs {need} mm "
        "across the band, and the band leaves {avail} mm for it once {edge} mm "
        "is kept clear at the paper edge. {detail} To print it whole, set a "
        "smaller Size under \u201cClip-border content\u201d "
        "(\u201cauto\u201d always fits the line across the band), or widen "
        "\u201cClip border width\u201d to about {want} mm."))

M_CHART_CLIP_LINE_PART_CUT = _m(
    "M-CHART-CLIP-LINE-PART-CUT",
    "One clip border line is partly cut off",
    "Line {line} loses {cut} mm of its {height} mm, on the side that faces "
    "the patches.",
    approved=False)

M_CHART_CLIP_LINES_NOT_PRINTED = _m(
    "M-CHART-CLIP-LINES-NOT-PRINTED",
    "Clip border lines that are not printed at all",
    "Lines {first} to {last} are not printed at all.",
    approved=False, count_key="n",
    body_one="Line {first} is not printed at all.",
    body_two="Lines {first} and {last} are not printed at all.")

# --- PROPOSED (4.3.5 beta 3, Knut #182 6144104040): the 3D tool's "Show:" help
#: The approved-free tooltip of the colour view said "The lines and the faint
#: skin are the edges and sides of everything the profile can print". The
#: lines are the RGB cube's twelve edges carried through the profile: seams
#: ON the skin, not its outline. On Knut's CLJ5550 the skin bulges up to
#: 39 dE*ab past them (its most colourful green is at G=53). Proposed in its
#: place; hidden until approved (`patch_cube_dialog._view_help`).
M_HELP_COLOUR_VIEW_SEAMS = _m(
    "M-HELP-COLOUR-VIEW-SEAMS",
    "Ink amounts or colours",
    "Ink amounts: each patch sits at the red, green and blue values the printer is asked for, from 0 to 100.\n\n"
    "Colours through the profile: each patch sits where the profile says it lands as a colour (L* up, a* and b* across). The grey skin is everything the profile can print. The darker lines are seams on that skin, not its outline: they are the colours where two of the three ink amounts are at 0 or 100, for example from pure red to pure yellow. On many printers the most colourful colours lie on these seams. On others, often laser printers, the most colourful colours come from other mixes, and the skin bulges out between the seams. The outline you see is simply where the skin turns away from you, so it changes as you turn the view.\n\n"
    "The patches stay about half a spacing inside the skin. That is how evenly spaced patches fill a shape: each one stands for the colours around it, so the outermost ones sit a little in from the edge.\n\n"
    "A chart made From Profile Gamut spaces its colours evenly as colours. A printer does not respond evenly to ink amounts, so the same chart can look crowded in one part of the RGB cube and sparse in another.",
    approved=True)  # Knut, 2026-10-13 (#182 6152691121)

# --- PROPOSED (4.3.5 beta 3, Knut #182 6148467471): a key to the colour view
#: Knut asked for a small legend in Show patch distribution (3D), "Colours
#: through the profile": what the grey skin, the lines and the dots are. One
#: line per item, each beside a drawn sample of it (`patch_cube_dialog.
#: ColourViewLegend`), shown only in the colour view, above the plot, never
#: over it. The words name no shade: the skin is light grey with darker lines
#: in the light theme and dark grey with lighter lines in the dark one, and the
#: drawn samples show which. Hidden until approved. The headline is not shown.
M_HELP_COLOUR_VIEW_LEGEND = _m(
    "M-HELP-COLOUR-VIEW-LEGEND",
    "What the colour view shows",
    "Grey skin: every colour this profile can print (its gamut).\n"
    "Lines: seams on the skin, where two of the three inks are at 0 or 100 (for example from pure red to pure yellow). They are not the skin's outline.\n"
    "Dots: the chart's patches, each in its own colour.",
    approved=True)  # Knut, 2026-10-13 (#182 6152691121)

# --- PROPOSED (4.3.5 beta 3, Knut #182 6144104040): strip letters that run
# into each other ----------------------------------------------------------
#: Shown in red under "Measured from Preview", like the other text-overlap
#: notices, when a typed strip-label size makes neighbouring labels touch or
#: run closer together than the letters of one label
#: (`raster.strip_label_crowding`). {size}: the size in pt; {pitch}: mm from
#: one strip to the next; {first}/{second}: the tightest pair; {fits}: the
#: largest whole pt size that clears every pair. The headline is not shown.
M_CHART_STRIP_LABELS_CROWDED = _m(
    "M-CHART-STRIP-LABELS-CROWDED",
    "The strip letters run into each other",
    "\u26a0 The strip letters run into each other. At {size} pt each label is wider than the room above its strip ({pitch} mm from one strip to the next), so neighbours such as \u201c{first}\u201d and \u201c{second}\u201d touch or overlap and are hard to tell apart when you read the chart. In the \u201cStrip & row labels\u201d frame, choose a smaller size next to \u201cFont:\u201d ({fits} pt or smaller fits), or choose \u201cauto\u201d, which picks the largest size that fits by itself.",
    approved=True)  # Knut, 2026-10-13 (#182 6152691121)

# --- PROPOSED (4.3.13, Basti 2026-10-24): the strip letters moved sideways
# by "Label offset" X ---------------------------------------------------------
#: "Label offset" gained an X box (Basti: "another spinbox next to it that
#: allows offset in x direction as well"). The renderer holds the letters only
#: on the paper: inside the side text distance and off a clip border with
#: content (`raster.StripLabelShift`). -EDGE says so in red under "Measured
#: from Preview" when it does (`tab_chart.strip_label_x_held_notice`). {asked}:
#: the box, signed; {used}: what is printed, signed; {left}/{right}: how far
#: they can go each way on this chart. The headline is not shown.
#:
#: -NEAR-NEIGHBOUR is the gentle hint Basti asked for on review (2026-10-24)
#: in place of a limit: users move the letters out of the instrument's path on
#: purpose, so a letter nearer to the next strip than to its own is allowed and
#: only pointed out (`tab_chart.strip_label_x_neighbour_notice`). {used}: what
#: is printed, signed; {pitch}: strip to strip; {half}: half of that, the
#: largest value that keeps every letter over its own strip.
M_CHART_STRIP_LABELS_X_NEAR_NEIGHBOUR = _m(
    "M-CHART-STRIP-LABELS-X-NEAR-NEIGHBOUR",
    "A strip letter now stands nearer to the next strip",
    "\u26a0 With \u201cX\u201d next to \u201cLabel offset\u201d at {used} mm, each strip letter now stands nearer to the strip beside it than to its own strip (the strips are {pitch} mm apart). Someone reading the chart could take a letter for the name of the strip it now stands over. If you moved the letters on purpose, for example to keep them out of your instrument\u2019s path, you can leave it like this: just find each strip by its own letter when you measure. To put every letter back over its own strip, choose a value from -{half} to {half} mm.",
    approved=False)

# --- PROPOSED (4.3.5 beta 3, Knut #182 6144104040): the 3D tool's "Show:" help
#: The approved-free tooltip of the colour view said "The lines and the faint
#: skin are the edges and sides of everything the profile can print". The
#: lines are the RGB cube's twelve edges carried through the profile: seams
#: ON the skin, not its outline. On Knut's CLJ5550 the skin bulges up to
#: 39 dE*ab past them (its most colourful green is at G=53). Proposed in its
#: place; hidden until approved (`patch_cube_dialog._view_help`).
M_HELP_COLOUR_VIEW_SEAMS = _m(
    "M-HELP-COLOUR-VIEW-SEAMS",
    "Ink amounts or colours",
    "Ink amounts: each patch sits at the red, green and blue values the printer is asked for, from 0 to 100.\n\n"
    "Colours through the profile: each patch sits where the profile says it lands as a colour (L* up, a* and b* across). The grey skin is everything the profile can print. The darker lines are seams on that skin, not its outline: they are the colours where two of the three ink amounts are at 0 or 100, for example from pure red to pure yellow. On many printers the most colourful colours lie on these seams. On others, often laser printers, the most colourful colours come from other mixes, and the skin bulges out between the seams. The outline you see is simply where the skin turns away from you, so it changes as you turn the view.\n\n"
    "The patches stay about half a spacing inside the skin. That is how evenly spaced patches fill a shape: each one stands for the colours around it, so the outermost ones sit a little in from the edge.\n\n"
    "A chart made From Profile Gamut spaces its colours evenly as colours. A printer does not respond evenly to ink amounts, so the same chart can look crowded in one part of the RGB cube and sparse in another.",
    approved=True)  # Knut, 2026-10-13 (#182 6152691121)

# --- PROPOSED (4.3.5 beta 3, Knut #182 6148467471): a key to the colour view
#: Knut asked for a small legend in Show patch distribution (3D), "Colours
#: through the profile": what the grey skin, the lines and the dots are. One
#: line per item, each beside a drawn sample of it (`patch_cube_dialog.
#: ColourViewLegend`), shown only in the colour view, above the plot, never
#: over it. The words name no shade: the skin is light grey with darker lines
#: in the light theme and dark grey with lighter lines in the dark one, and the
#: drawn samples show which. Hidden until approved. The headline is not shown.
M_HELP_COLOUR_VIEW_LEGEND = _m(
    "M-HELP-COLOUR-VIEW-LEGEND",
    "What the colour view shows",
    "Grey skin: every colour this profile can print (its gamut).\n"
    "Lines: seams on the skin, where two of the three inks are at 0 or 100 (for example from pure red to pure yellow). They are not the skin's outline.\n"
    "Dots: the chart's patches, each in its own colour.",
    approved=True)  # Knut, 2026-10-13 (#182 6152691121)

# --- PROPOSED (4.3.5 beta 3, Knut #182 6144104040): strip letters that run
# into each other ----------------------------------------------------------
#: Shown in red under "Measured from Preview", like the other text-overlap
#: notices, when a typed strip-label size makes neighbouring labels touch or
#: run closer together than the letters of one label
#: (`raster.strip_label_crowding`). {size}: the size in pt; {pitch}: mm from
#: one strip to the next; {first}/{second}: the tightest pair; {fits}: the
#: largest whole pt size that clears every pair. The headline is not shown.
M_CHART_STRIP_LABELS_CROWDED = _m(
    "M-CHART-STRIP-LABELS-CROWDED",
    "The strip letters run into each other",
    "\u26a0 The strip letters run into each other. At {size} pt each label is wider than the room above its strip ({pitch} mm from one strip to the next), so neighbours such as \u201c{first}\u201d and \u201c{second}\u201d touch or overlap and are hard to tell apart when you read the chart. In the \u201cStrip & row labels\u201d frame, choose a smaller size next to \u201cFont:\u201d ({fits} pt or smaller fits), or choose \u201cauto\u201d, which picks the largest size that fits by itself.",
    approved=True)  # Knut, 2026-10-13 (#182 6152691121)

# --- PROPOSED (4.3.13, Basti 2026-10-24): the strip letters moved sideways
# less than "Label offset" X asks ---------------------------------------------
#: "Label offset" gained an X box (Basti: "another spinbox next to it that
#: allows offset in x direction as well"). The renderer holds the letters
#: above their own strip and inside the side text distance
#: (`raster.StripLabelShift`); when it does, one of these says so in red under
#: "Measured from Preview" beside the other strip-letter notices
#: (`tab_chart.strip_label_x_held_notice`). -STRIP when the own-strip limit
#: binds, -EDGE when the paper edge or the clip border does. {asked}: the box,
#: signed; {used}: what is printed, signed; {left}/{right}: how far they can
#: go each way on this chart. The headline is not shown.
M_CHART_STRIP_LABELS_X_HELD_STRIP = _m(
    "M-CHART-STRIP-LABELS-X-HELD-STRIP",
    "The strip letters stop above their own strip",
    "\u26a0 \u201cX\u201d next to \u201cLabel offset\u201d asks for {asked} mm, and the strip letters are printed at {used} mm instead. Each letter always stays above its own strip, so that it is never taken for the name of the strip next to it, and on this chart that lets the letters move at most {left} mm to the left and {right} mm to the right. The patches do not move. To keep this message away, type a value within those limits.",
    approved=False)

M_CHART_STRIP_LABELS_X_HELD_EDGE = _m(
    "M-CHART-STRIP-LABELS-X-HELD-EDGE",
    "The strip letters stop before the side of the paper",
    "\u26a0 \u201cX\u201d next to \u201cLabel offset\u201d asks for {asked} mm, and the strip letters are printed at {used} mm instead. Any further, and the first or last letter would come closer to the side of the paper than the side text distance (\u201cSides\u201d under \u201cText distance from edge\u201d, or the ruler helper markers when they are printed down the sides), or run into what is printed in the clip border. On this chart the letters can move at most {left} mm to the left and {right} mm to the right. The patches do not move. To keep this message away, type a value within those limits.",
    approved=False)

# --- PROPOSED (4.3.5 beta 3, Knut #182 6144104040): why the macOS print
# dialog shows a colour profile ----------------------------------------------
#: Knut: the dialog shows his default profile under Colour Matching (ColorSync
#: with a profile, or "In printer") and it cannot be switched off; the tab did
#: not say why. Measured on capture queues (report folder
#: 2026-10-13_b3_knut/item3): a generic PostScript queue, the HP Color
#: LaserJet 5550 PPD with his profile set in ColorSync Utility, both ways a
#: PostScript printer gets the chart, and the Canon PRO-300 driver: the job
#: with the dialog left on ColorSync and the job with "In printer" (or Canon's
#: own matching) chosen are byte for byte the same, profiling and From Profile
#: Gamut charts alike, because ChromIQ locks application colour matching
#: (`native_print_macos._LOCKED_COLOR_SETTINGS`), as Photoshop does and as
#: X-Rite documents for i1Profiler. A paragraph of the dialog route's notice
#: (`tab_print._macos_dialog_notice`); the headline is not shown.
M_PRINT_DIALOG_COLOUR_MATCHING = _m(
    "M-PRINT-DIALOG-COLOUR-MATCHING",
    "Why the print dialog shows a colour profile",
    "In the print dialog, under Colour Matching, macOS may show \u201cColorSync\u201d with a profile already chosen (often your default profile), and it offers no way to switch colour matching off. You can leave it as it is. ChromIQ tells macOS that it manages the chart\u2019s colours itself, the same way Photoshop does with \u201cPhotoshop Manages Colors\u201d, so this setting is not applied to the chart. Measured: with \u201cColorSync\u201d and a profile, or with \u201cIn printer\u201d, the printer received exactly the same job. How the chart\u2019s colours reach the printer is decided by ChromIQ, by the settings on this tab.",
    approved=True)  # Knut, 2026-10-13 (#182 6152691121)

# --- PROPOSED (4.3.5 beta 3, Knut #182 6143186611): the PostScript question,
# explained choice by choice ------------------------------------------------
#: Knut: "the message must explain each choice to the user properly, so that
#: they understand what they are choosing. Many people can not know what
#: photoshop or other software does." Each choice by what happens to the
#: colours and when to pick it; Photoshop and Preview only as examples. In
#: place of M-PRINT-PS-ASK, M-PRINT-PS-FORM-CHOICE (as the two buttons and the
#: row) and M-PRINT-PS-FORM-HELP-TITLE once approved; the approved texts stay
#: live until then (`tab_print.ps_texts`).
M_PRINT_PS_ASK_EXPLAINED = _m(
    "M-PRINT-PS-ASK-EXPLAINED",
    "How should ChromIQ send the chart to {printer}?",
    "{printer} is a PostScript printer, and macOS can hand it the chart in two ways. Choose the way you will later print your photos: a profile only fits pictures that reach the printer exactly the way its chart did. ChromIQ keeps the choice for this whole project, for its calibration, its runs and their verification charts.\n\n"
    "Send the colours unchanged: the printer gets the chart\u2019s colour values exactly as ChromIQ made them, and nothing on the way changes them. Choose this when the program you print your photos from converts them with your profile itself before printing (for example Photoshop with \u201cPhotoshop Manages Colors\u201d and this profile as the printer profile). ChromIQ also prints this way when you print without the macOS print dialog.\n\n"
    "Let the printer adjust the colours: macOS marks the chart as ordinary screen colours (sRGB, or the profile set for this printer in ColorSync Utility), and the printer then changes them with its own colour settings, as it does for most things you print. Choose this when you print from programs that leave the colours to macOS and the printer (for example Preview). The profile then describes your printer together with that adjustment, and fits only photos printed the same way.\n\n"
    "Not sure? Choose \u201cSend the colours unchanged\u201d. It is the usual way to make a printer profile, because nothing between ChromIQ and the paper changes the colours.",
    approved=True)  # Knut, 2026-10-13 (#182 6152691121)
M_PRINT_PS_FORM_CHOICE_EXPLAINED = _m(
    "M-PRINT-PS-FORM-CHOICE-EXPLAINED",
    "Colours to the printer",
    "Send the colours unchanged (like Photoshop)\nLet the printer adjust the colours (like Preview)",
    approved=True)  # Knut, 2026-10-13 (#182 6152691121)
#: 4.3.5 beta 4: the help of the row, approved by Knut on 2026-10-13
#: (#182 6152691121, text 6): the first paragraph of the project rule
#: (formerly M-PRINT-PS-FORM-HELP-PROJECT), then the explained choices and the
#: RGB-setting paragraph (formerly M-PRINT-PS-FORM-HELP-EXPLAINED).
M_PRINT_PS_FORM_HELP_PROJECT_EXPLAINED = _m(
    "M-PRINT-PS-FORM-HELP-PROJECT-EXPLAINED",
    "Choose the way you print your photos",
    "A profile only fits photos that reach the printer the same way as its chart did. This printer can receive the chart in two ways. The way chosen at the project\u2019s first print to a PostScript printer through the macOS print dialog is kept for the whole project: its calibration, its runs and their verification charts. A choice made here applies to this run and its verification charts, and to runs refined from it that have no choice of their own. The project\u2019s choice stays as it is.\n\n"
    "Send the colours unchanged: the printer gets the chart\u2019s colour values exactly as ChromIQ made them, and nothing on the way changes them. Choose this when the program you print your photos from converts them with your profile itself before printing (for example Photoshop with \u201cPhotoshop Manages Colors\u201d and this profile as the printer profile).\n\n"
    "Let the printer adjust the colours: macOS marks the chart as ordinary screen colours (sRGB, or the profile set for this printer in ColorSync Utility), and the printer then changes them with its own colour settings, as it does for most things you print. Choose this when you print from programs that leave the colours to macOS and the printer (for example Preview). The profile then describes your printer together with that adjustment, and fits only photos printed the same way. To print a photo with this profile from Photoshop in this way: Edit > Convert to Profile (this profile), then Edit > Assign Profile > Don\u2019t Color Manage, and print with \u201cPrinter Manages Colors\u201d. This only works while no profile is set for the printer in ColorSync Utility.\n\n"
    "If the print dialog has an RGB colour setting for the printer (on an HP Color LaserJet, \u201cRGB Color\u201d), ChromIQ sets it to Device. Do the same for your photos.",
    approved=True)  # Knut, 2026-10-13 (#182 6152691121)

# ---------------------------------------------------------------------------
#: #209 follow-up, 4.3.5 beta 6: THE CONVERTER'S OWN REASONS, IN THE USER'S
#: LANGUAGE. The reporter's screenshot showed a Russian window whose only
#: English was the sentence that mattered: ``ReferenceConvertError`` carried a
#: hard-coded English text from ``workflow/reference_convert.py`` into every
#: window that shows it (the Measure tab's import, Build Profile's "Load
#: measurement data", the Measurement Report's batch adder, the scanner
#: windows' notes and logs). Each reason is now a message here, rendered at
#: raise time (the language is fixed for the session, and ``core.i18n`` needs
#: no Qt), and the exception carries its ID and headline. One headline for all
#: of them: the one the Measure tab and Build Profile windows already show.
#: Shown since beta 6; APPROVED by Knut 2026-10-15 (#182 6181598560).
_CONVERT_HEADLINE = "The file could not be converted"

M_CONVERT_TOOL_MISSING = _m(
    "M-CONVERT-TOOL-MISSING",
    _CONVERT_HEADLINE,
    "ChromIQ converts this file with a program that comes with ArgyllCMS "
    "({tool}), and that program is not in the ArgyllCMS folder ChromIQ is set "
    "to use.\n\n"
    "Open Preferences (\u2699) and check the ArgyllCMS "
    "folder: it should be the \u201cbin\u201d folder inside your ArgyllCMS "
    "installation. Then try again.\n\n"
    "Your file has not been changed.",
    approved=True)   # Knut, 2026-10-15 (#182 6181598560): "Approved from my point of view"

M_CONVERT_TOOL_FAILED = _m(
    "M-CONVERT-TOOL-FAILED",
    _CONVERT_HEADLINE,
    "The ArgyllCMS program that converts this file ({tool}) stopped with an "
    "error. This usually means the file is not in a form that program can "
    "read, or it is damaged.\n\n"
    "Your file has not been changed.\n\n"
    "Details: {detail}",
    approved=True)   # Knut, 2026-10-15 (#182 6181598560): "Approved from my point of view"

M_CONVERT_NO_TI3 = _m(
    "M-CONVERT-NO-TI3",
    _CONVERT_HEADLINE,
    "The conversion finished but did not produce a measurement (.ti3 file). "
    "This usually means the file is not an i1Profiler measurement export, for "
    "example a list of patches that have not been measured yet.\n\n"
    "Your file has not been changed.",
    approved=True)   # Knut, 2026-10-15 (#182 6181598560): "Approved from my point of view"

M_CONVERT_NO_REFERENCE = _m(
    "M-CONVERT-NO-REFERENCE",
    _CONVERT_HEADLINE,
    "The conversion finished but did not produce a reference file. The file "
    "may not be a target reference of this kind.\n\n"
    "Your file has not been changed.",
    approved=True)   # Knut, 2026-10-15 (#182 6181598560): "Approved from my point of view"

M_CONVERT_CXF_UNREADABLE = _m(
    "M-CONVERT-CXF-UNREADABLE",
    _CONVERT_HEADLINE,
    "{name} could not be read as an i1Profiler measurement (CxF3 file). It "
    "may be damaged or only partly saved.\n\n"
    "Your file has not been changed.\n\n"
    "Details: {detail}",
    approved=True)   # Knut, 2026-10-15 (#182 6181598560): "Approved from my point of view"

M_CONVERT_CXF_NO_DEVICE_VALUES = _m(
    "M-CONVERT-CXF-NO-DEVICE-VALUES",
    _CONVERT_HEADLINE,
    "{name} does not give the chart\u2019s RGB or CMYK values (device values) "
    "for every patch. ChromIQ can import i1Profiler measurements of RGB and "
    "CMYK charts only.\n\n"
    "Your file has not been changed.",
    approved=True)   # Knut, 2026-10-15 (#182 6181598560): "Approved from my point of view"

M_CONVERT_CXF_NO_PATCHES = _m(
    "M-CONVERT-CXF-NO-PATCHES",
    _CONVERT_HEADLINE,
    "{name} holds no measured patches.\n\n"
    "Your file has not been changed.",
    approved=True)   # Knut, 2026-10-15 (#182 6181598560): "Approved from my point of view"

M_CONVERT_CXF_COUNTS_DIFFER = _m(
    "M-CONVERT-CXF-COUNTS-DIFFER",
    _CONVERT_HEADLINE,
    "{name} does not hold as many readings as patches (patches: {patches}, "
    "readings: {readings}), so ChromIQ cannot tell which reading belongs to "
    "which patch.\n\n"
    "Your file has not been changed.",
    approved=True)   # Knut, 2026-10-15 (#182 6181598560): "Approved from my point of view"

M_CONVERT_CXF_NO_SPECTRUM = _m(
    "M-CONVERT-CXF-NO-SPECTRUM",
    _CONVERT_HEADLINE,
    "A reading in {name} has no spectral data (reflectance spectrum), and "
    "ChromIQ needs it to work out the colour of each patch.\n\n"
    "Your file has not been changed.",
    approved=True)   # Knut, 2026-10-15 (#182 6181598560): "Approved from my point of view"

M_CONVERT_CXF_UNEQUAL_SPECTRA = _m(
    "M-CONVERT-CXF-UNEQUAL-SPECTRA",
    _CONVERT_HEADLINE,
    "The readings in {name} do not all cover the same wavelengths (their "
    "reflectance spectra differ in length), so ChromIQ cannot convert "
    "them.\n\n"
    "Your file has not been changed.",
    approved=True)   # Knut, 2026-10-15 (#182 6181598560): "Approved from my point of view"

#: Build Profile's window when its txt2ti3 run (through ArgyllRunner) fails.
#: It was English in every language: the text was never handed to tr(). The
#: wording is the one it always had, without its dash; the tool's own error
#: line follows it as :func:`convert_details`.
M_CONVERT_TXT_NOT_MEASUREMENT = _m(
    "M-CONVERT-TXT-NOT-MEASUREMENT",
    "This file could not be read as measurement data",
    "ChromIQ tried to convert this file into measurement data it can use, "
    "but the conversion failed. This usually means the file is not an "
    "i1Profiler measurement export: for example, it is a list of patches or "
    "reference values rather than actual readings, or it has no colour "
    "measurements in it.\n\n"
    "What to do:\n"
    "\u2022 In i1Profiler, make sure you have actually measured the chart, "
    "then save the measured data.\n"
    "\u2022 The saved file must contain both the device values (RGB or CMYK) "
    "and the measured colour (Lab/XYZ or spectral) for every patch.\n"
    "\u2022 Load that saved measurement file here.",
    approved=True)   # Knut, 2026-10-15 (#182 6181598560): "Approved from my point of view"

# --- APPROVED: the converted calibration measurement could not be saved ------
#: 4.3.5 beta 7. Build Profile with Run type = Calibration converts an
#: i1Profiler export (.txt / .mxf / .cxf) and saves the result as
#: ``<stem>.ti3`` beside the export (``TabProfile.
#: _convert_calibration_measurement``). When that save failed (a read-only
#: folder, a full disk) the window said ChromIQ "could not read" the file as a
#: measurement, which sent the user looking at a file that was fine. {name}:
#: the export's file name; {saved_as}: the file name it was to be saved under;
#: {folder}: the folder; {reason}: the system's own words.
M_CONVERT_NOT_SAVED = _m(
    "M-CONVERT-NOT-SAVED",
    "The converted measurement could not be saved",
    "ChromIQ converted {name}, but could not save the result as {saved_as} "
    "in this folder:\n{folder}\n\n"
    "The folder may be read-only, or the disk may be full.\n\n"
    "Your file has not been changed. Copy it to a folder you can save to, for "
    "example one in your home folder, and load it from there.\n\n"
    "Details: {reason}",
    approved=True)   # Knut, 2026-10-15 (#182 6191537939): "approved"


#: The paragraph a converter window adds when the ArgyllCMS program printed an
#: error line of its own. Read through the function, not across the import
#: (see `not_opened_no_project`).
_CONVERT_DETAILS = "Details: {detail}"


def convert_details(detail: str) -> str:
    """"Details: <the tool's own line>", in the user's language."""
    return tr(_CONVERT_DETAILS).format(detail=detail)


CONVERT_MESSAGES = (
    M_CONVERT_TOOL_MISSING, M_CONVERT_TOOL_FAILED, M_CONVERT_NO_TI3,
    M_CONVERT_NO_REFERENCE, M_CONVERT_CXF_UNREADABLE,
    M_CONVERT_CXF_NO_DEVICE_VALUES, M_CONVERT_CXF_NO_PATCHES,
    M_CONVERT_CXF_COUNTS_DIFFER, M_CONVERT_CXF_NO_SPECTRUM,
    M_CONVERT_CXF_UNEQUAL_SPECTRA, M_CONVERT_TXT_NOT_MEASUREMENT,
    M_CONVERT_NOT_SAVED,
)



# --- PROPOSED (4.3.23): which measurement condition of an i1Profiler CxF ---
#: An i1Profiler .mxf / .cxf holds every patch's spectrum under up to three
#: measurement conditions (M0, M1, M2). Until 4.3.23 the import took M2 in
#: silence (jctay, printerknowledge, 2026-11-03, compared it with his M1
#: readings). Basti, 2026-11-03: "ChromIQ offers a choice of condition." The
#: window (`ui.dialogs.cxf_condition_dialog`) opens on every door that
#: converts such a file when it holds more than one condition: the Measure
#: tab's IMPORT, Build Profile's import, Tools > Convert i1Profiler > TI3, the
#: calibration measurement, the Measurement Report's "add" and the scanner
#: target's i1Profiler measurement. {name} is the file's name, {conditions}
#: the conditions it holds ("M0, M1 and M2"). The options, the line about
#: i1Profiler's own setting, the FWA note and the log lines are the parts
#: below.
M_IMPORT_CXF_CONDITION = _m(
    "M-IMPORT-CXF-CONDITION",
    "Choose the measurement condition",
    "{name} holds the readings of every patch more than once: i1Profiler "
    "saved them under the measurement conditions {conditions}. The "
    "conditions differ only in how much ultraviolet light reached the paper "
    "while it was measured.\n\n"
    "That matters for papers with optical brighteners. Brighteners turn "
    "invisible ultraviolet light into visible blue light, which is what makes "
    "many papers look extra white. The more ultraviolet there is, the more "
    "they glow, so the same patch can measure a little differently under "
    "each condition. On a paper without brighteners the conditions give "
    "almost the same numbers.\n\n"
    "ChromIQ imports one condition. Choose the one that matches the light "
    "your prints will be seen in.",
    approved=False)
_COND_M0_LABEL = "M0: the instrument's own lamp"
_COND_M0_TEXT = ("The light of the lamp inside the instrument. It carries some "
                 "ultraviolet, but how much depends on the instrument, so the "
                 "glow of the brighteners can come out differently from one "
                 "instrument to another. Brightener compensation (FWA) in "
                 "Build Profile works only with these readings.")
_COND_M1_LABEL = "M1: daylight with ultraviolet (D50)"
_COND_M1_TEXT = ("Light with a defined amount of ultraviolet, like D50 "
                 "daylight. This is the standard condition (ISO 13655) for "
                 "papers with optical brighteners that are viewed in "
                 "daylight: the readings include the glow of the brighteners "
                 "as daylight shows it. If you are not sure, M1 is a good "
                 "choice.")
_COND_M2_LABEL = "M2: ultraviolet cut"
_COND_M2_TEXT = ("The ultraviolet is filtered out, so the readings look as if "
                 "the paper had no brighteners. Good for prints that will be "
                 "seen under light with little ultraviolet, such as many LED "
                 "and halogen lamps, or behind glass that blocks ultraviolet.")
_COND_SETTING_KNOWN = ("This measurement was saved in i1Profiler with "
                       "{condition} chosen as its measurement condition, so "
                       "ChromIQ has selected {condition} for you below. You "
                       "can still choose another condition if your prints "
                       "will be seen in different light.")
_COND_SETTING_ABSENT = ("In i1Profiler, {selected} was chosen as the "
                        "measurement condition, but this file holds no "
                        "{selected} readings. So ChromIQ has selected "
                        "{condition} below instead.")
_COND_SETTING_UNKNOWN = ("The file records i1Profiler's own setting as "
                         "\u201c{value}\u201d, but ChromIQ cannot tell for "
                         "certain which condition that stands for, so "
                         "{condition} is selected below.")
_COND_SETTING_NONE = ("The file does not say which condition i1Profiler was "
                      "set to, so {condition} is selected below.")
_COND_FWA_NOTE = ("Brightener compensation (FWA) in Build Profile and Check & "
                  "Refine only works with M0 readings, because it works out "
                  "the glow from the lamp inside the instrument. With M1 or M2 "
                  "readings it is switched off.")
_COND_KEPT = ("Your file is not changed. The condition you choose is written "
              "into the imported measurement, and the Measurement info window "
              "shows it later.")
_COND_IMPORT = "Import"
_COND_AND = "{first} and {last}"
_COND_LOG_ONLY = ("Measurement condition: {condition}, the only one in the "
                  "file.")
_COND_LOG_ONLY_OTHER_SAVED = ("Measurement condition: {condition}, the only "
                              "one in the file. In i1Profiler {selected} was "
                              "chosen, but the file holds no {selected} "
                              "readings, so ChromIQ imported {condition}.")
_COND_LOG_CHOSEN = ("Measurement condition: {condition}, as chosen (the file "
                    "also holds {others}).")
_COND_LOG_CANCELLED = ("Nothing was imported: no measurement condition was "
                       "chosen.")
M_IMPORT_CXF_CONDITION_PARTS = _m(
    "M-IMPORT-CXF-CONDITION-PARTS",
    "Choosing the measurement condition: the options, notes and log lines",
    "\n".join((_COND_M0_LABEL, _COND_M0_TEXT, _COND_M1_LABEL, _COND_M1_TEXT,
               _COND_M2_LABEL, _COND_M2_TEXT, _COND_SETTING_KNOWN,
               _COND_SETTING_ABSENT, _COND_SETTING_UNKNOWN,
               _COND_SETTING_NONE, _COND_FWA_NOTE,
               _COND_KEPT, _COND_IMPORT, _COND_AND, _COND_LOG_ONLY,
               _COND_LOG_ONLY_OTHER_SAVED, _COND_LOG_CHOSEN,
               _COND_LOG_CANCELLED)),
    approved=False)

# --- PROPOSED (4.3.24): a condition the i1Profiler file holds no readings for --
#: The conversion is asked for a condition the file does not hold. The window
#: offers only the conditions the file holds, so this is a door that names a
#: condition of its own (a stale choice, a script). Until 4.3.24 the refusal
#: said the file "does not hold as many readings as patches", which is not
#: what is wrong (the coordinator's review of 4.3.24, 2026-11-04). {name} is
#: the file's name, {condition} the condition asked for, {conditions} the
#: ones the file holds ("M1 and M2").
M_CONVERT_CXF_CONDITION_ABSENT = _m(
    "M-CONVERT-CXF-CONDITION-ABSENT",
    _CONVERT_HEADLINE,
    "{name} holds no readings measured under {condition}. i1Profiler saved "
    "this measurement under {conditions} only. ChromIQ never imports one "
    "condition in place of another, because the numbers would differ on a "
    "paper with optical brighteners.\n\n"
    "Import the file again and choose one of the conditions it holds. If you "
    "need {condition} readings, measure the chart again in i1Profiler with "
    "{condition} switched on and save the measurement.\n\n"
    "Your file has not been changed.",
    approved=False)

# --- PROPOSED (4.3.24): an i1Profiler spectrum ChromIQ cannot integrate ------
#: A value in a reflectance spectrum that is not a number ("NaN", "INF", a
#: word): the import wrote "nan" into the .ti3 before (review r1, L6). {name}
#: the file, {value} the value as written, {patch} which patch it is, in the
#: words of M-CONVERT-CXF-SPECTRUM-NOT-A-NUMBER-PARTS (review r3, R1): where
#: it sits on the sheet (page, row and column, from the reading's Location),
#: else the name the file gives it, else only its place among the readings.
M_CONVERT_CXF_SPECTRUM_NOT_A_NUMBER = _m(
    "M-CONVERT-CXF-SPECTRUM-NOT-A-NUMBER",
    _CONVERT_HEADLINE,
    "{name} holds a value that is not a number (\u201c{value}\u201d) in the "
    "reflectance spectrum of {patch}. ChromIQ needs a number for every "
    "wavelength to work out the colour of a patch, and it never guesses a "
    "missing one.\n\n"
    "Open the file in i1Profiler and look at that patch. If its reading is "
    "missing or broken, measure the patch or the chart again and save the "
    "measurement once more.\n\n"
    "Your file has not been changed.",
    approved=False)
#: Which patch, for M-CONVERT-CXF-SPECTRUM-NOT-A-NUMBER. {page}, {row} and
#: {column} are counted from 1 (i1Profiler's Location counts rows and
#: columns from 0, so 1 is added); {label} is the file's own name for the
#: patch; {index} and {count} its place among the readings.
_NAN_PATCH_AT = ("the patch on page {page}, row {row}, column {column} "
                 "(reading {index} of {count} in the file)")
_NAN_PATCH_NAMED = ("the patch named \u201c{label}\u201d (reading {index} of "
                    "{count} in the file)")
_NAN_PATCH_ONLY = "reading {index} of {count} in the file"
M_CONVERT_CXF_SPECTRUM_NOT_A_NUMBER_PARTS = _m(
    "M-CONVERT-CXF-SPECTRUM-NOT-A-NUMBER-PARTS",
    "Which patch a value that is not a number is in",
    "\n".join((_NAN_PATCH_AT, _NAN_PATCH_NAMED, _NAN_PATCH_ONLY)),
    approved=False)


def cxf_nan_patch(index: int, count: int, *, page=None, row=None,
                  column=None, label: "str | None" = None) -> str:
    """{patch} of M-CONVERT-CXF-SPECTRUM-NOT-A-NUMBER: the location (page,
    row, column, from 1) when known, else the file's name, else the place."""
    if page is not None and row is not None and column is not None:
        return tr(_NAN_PATCH_AT).format(page=page, row=row, column=column,
                                        index=index, count=count)
    if label:
        return tr(_NAN_PATCH_NAMED).format(label=label, index=index,
                                           count=count)
    return tr(_NAN_PATCH_ONLY).format(index=index, count=count)
#: Readings with fewer than 4 wavelengths: ArgyllCMS's method needs four
#: (review r1, L5). i1Profiler writes 36. {bands} is how many the file has.
M_CONVERT_CXF_TOO_FEW_BANDS = _m(
    "M-CONVERT-CXF-TOO-FEW-BANDS",
    _CONVERT_HEADLINE,
    "The readings in {name} cover too few wavelengths to work out the "
    "colours of the patches (wavelengths in the file: {bands}; ChromIQ, "
    "like ArgyllCMS, needs at least 4). An i1Profiler measurement normally "
    "holds 36, from 380 to 730 nm, so this file was probably written by "
    "another program or cut short.\n\n"
    "If the file was saved by i1Profiler, open the measurement there and "
    "save it once more. If another program wrote it, have that program save "
    "the complete spectra, and import the new file.\n\n"
    "Your file has not been changed.",
    approved=False)

#: The label and the explanation of each condition, in the window's order.
CXF_CONDITION_OPTIONS = {
    "M0": (_COND_M0_LABEL, _COND_M0_TEXT),
    "M1": (_COND_M1_LABEL, _COND_M1_TEXT),
    "M2": (_COND_M2_LABEL, _COND_M2_TEXT),
}


def cxf_condition_list(conditions) -> str:
    """"M0, M1 and M2" in the user's language."""
    items = [str(c) for c in conditions]
    if len(items) <= 1:
        return "".join(items)
    return tr(_COND_AND).format(first=", ".join(items[:-1]), last=items[-1])


# --- PROPOSED (4.3.23, review rounds 1 and 2): measurements of different ---
# --- conditions, merged, averaged or continued -----------------------------
#: Basti, 2026-11-03 (review round 1, S3; round 2, S-A2 and S-A3): the
#: pre-conditioning merge, Tools > Merge measurements, the Measure tab's
#: averaging and Tools > Average measurements refuse two measurements that
#: RECORD two different conditions. When one records none ("not recorded")
#: and the other M1, M2 or M3, they ASK (M-MERGE-CONDITION-ASK,
#: M-AVERAGE-CONDITION-ASK): none is not the same as M1/M2, but a
#: measurement made with ChromIQ 4.3.22 or older records none whatever -F it
#: was measured with. None with M0, or none with none, merges as before.
#: {pre} / {fresh} / {condition} / {other_condition} are a condition's name
#: ("M1 (daylight with UV, D50)"); a refusal never names "not recorded".
#: Shown in the beta while awaiting approval.
_MERGE_COND_HEAD = (
    "The pre-conditioning measurements were not merged into the chart just "
    "measured, because the two were not measured under the same measurement "
    "condition.\n\n"
    "Pre-conditioning measurements: {pre}\n"
    "Chart just measured: {fresh}")
_MERGE_COND_TOOLS_HEAD = (
    "'{name}' and '{other}' were not measured under the same measurement "
    "condition, so nothing was merged.\n\n"
    "'{other}': {other_condition}\n"
    "'{name}': {condition}")
_AVERAGE_COND_HEAD = (
    "'{name}' and '{other}' were not measured under the same measurement "
    "condition, so they were not averaged.\n\n"
    "'{other}': {other_condition}\n"
    "'{name}': {condition}")
_COND_WHAT = (
    "The measurement condition is the light the instrument shines on the "
    "paper while it measures: M0 is the instrument's own lamp, M1 is light "
    "with a defined amount of ultraviolet, like D50 daylight, and M2 cuts "
    "the ultraviolet out. Optical brighteners in the paper turn "
    "ultraviolet light into a blue glow, so on a paper with brighteners "
    "the same patch can read several ΔE apart under each condition. "
    "Readings taken under different conditions describe the paper in two "
    "different ways, and a profile built from both together would fit "
    "neither.")
_COND_FIX = (
    "To combine them, both need the same condition. Measure one of them "
    "again with “Spectral filter type (-F)” on the Measure tab "
    "switched on and set to the condition of the other. Or, if one of them "
    "was imported from i1Profiler, import its .mxf file again and choose "
    "the condition that matches the other measurement.")
_MERGE_COND_BODY = _COND_WHAT + "\n\n" + _COND_FIX
_MERGE_COND_TAIL = "The profile will be built from the new measurements only."
M_MERGE_CONDITION = _m(
    "M-MERGE-CONDITION",
    "Pre-conditioning data not merged",
    _MERGE_COND_HEAD + "\n\n" + _MERGE_COND_BODY + "\n\n" + _MERGE_COND_TAIL,
    approved=False)
M_MERGE_CONDITION_TOOLS = _m(
    "M-MERGE-CONDITION-TOOLS",
    "Measurements not merged",
    _MERGE_COND_TOOLS_HEAD + "\n\n" + _MERGE_COND_BODY,
    approved=False)
M_AVERAGE_CONDITION = _m(
    "M-AVERAGE-CONDITION",
    "Measurements not averaged",
    _AVERAGE_COND_HEAD + "\n\n" + _MERGE_COND_BODY,
    approved=False)

#: The question when one measurement records no condition (review round 2,
#: S-A3, Basti 2026-11-03). {measurements} is one line per measurement,
#: built from M-CONDITION-LINE; {condition} is the condition the others
#: record; {if_not} is what "Don't merge" / "Don't average" does there.
_COND_UNRECORDED_WHY = (
    "A measurement does not record its condition when it was made with "
    "ChromIQ 4.3.22 or older, or while the Measure tab's “Spectral "
    "filter type (-F)” option was switched off. The measurement "
    "condition is the light the instrument shines on the paper, and "
    "optical brighteners in the paper read differently under each one.")
M_MERGE_CONDITION_ASK = _m(
    "M-MERGE-CONDITION-ASK",
    "Merge these measurements?",
    "One of these measurements does not record the measurement condition "
    "it was measured under, so ChromIQ cannot check that they belong "
    "together.\n\n"
    "{measurements}\n\n"
    + _COND_UNRECORDED_WHY + "\n\n"
    "Merging them is right only if both were measured with the same "
    "setting. If you know that the one that is not recorded was measured "
    "under {condition} too, merge them. If you are not sure, don't.\n\n"
    "{if_not}",
    approved=False)
M_AVERAGE_CONDITION_ASK = _m(
    "M-AVERAGE-CONDITION-ASK",
    "Average these measurements?",
    "Some of these measurements do not record the measurement condition "
    "they were measured under, so ChromIQ cannot check that they belong "
    "together.\n\n"
    "{measurements}\n\n"
    + _COND_UNRECORDED_WHY + "\n\n"
    "Averaging them is right only if all of them were measured with the "
    "same setting. If you know that the ones that are not recorded were "
    "measured under {condition} too, average them. If you are not sure, "
    "don't.\n\n"
    "{if_not}",
    approved=False)
#: The question's parts: one line per measurement, the buttons and the
#: {if_not} sentences.
_COND_LINE = "'{name}': {condition}"
_COND_YES_MERGE = "Merge them"
_COND_NO_MERGE = "Don't merge"
_COND_YES_AVERAGE = "Average them"
_COND_NO_AVERAGE = "Don't average"
_COND_IF_NOT_BUILD = ("If you don't merge them, the profile is built from "
                      "the new measurement only.")
_COND_IF_NOT_MERGE = "If you don't merge them, nothing is written."
_COND_IF_NOT_AVERAGE = ("If you don't average them, your reads are all "
                        "kept, and {read}, the one you took last, is this "
                        "run's measurement.")
_COND_IF_NOT_AVERAGE_TOOL = "If you don't average them, nothing is written."
M_CONDITION_ASK_PARTS = _m(
    "M-CONDITION-ASK-PARTS",
    "Merge or average: the question's parts",
    "\n".join((_COND_LINE, _COND_YES_MERGE, _COND_NO_MERGE,
               _COND_YES_AVERAGE, _COND_NO_AVERAGE, _COND_IF_NOT_BUILD,
               _COND_IF_NOT_MERGE, _COND_IF_NOT_AVERAGE,
               _COND_IF_NOT_AVERAGE_TOOL)),
    approved=False)
_COND_IF_NOT = {
    "build": _COND_IF_NOT_BUILD,
    "merge": _COND_IF_NOT_MERGE,
    "average": _COND_IF_NOT_AVERAGE,
    "average_tool": _COND_IF_NOT_AVERAGE_TOOL,
}


def merge_condition_body() -> str:
    """The explanation shared by the merge and average refusals."""
    return tr(_MERGE_COND_BODY)


def merge_condition_text(pre: str, fresh: str) -> str:
    """M-MERGE-CONDITION's body: *pre* and *fresh* are the two conditions,
    already in words."""
    return M_MERGE_CONDITION.render(pre=pre, fresh=fresh)[1]


def merge_condition_tools_text(name: str, other: str, other_condition: str,
                               condition: str) -> str:
    """M-MERGE-CONDITION-TOOLS's body."""
    return M_MERGE_CONDITION_TOOLS.render(
        name=name, other=other, other_condition=other_condition,
        condition=condition)[1]


def average_condition_text(name: str, other: str, other_condition: str,
                           condition: str) -> str:
    """M-AVERAGE-CONDITION's body."""
    return M_AVERAGE_CONDITION.render(
        name=name, other=other, other_condition=other_condition,
        condition=condition)[1]


def condition_ask(kind: str, lines, condition: str,
                  read: str = "") -> "tuple[str, str, str, str]":
    """The question when one measurement records no condition:
    ``(title, body, yes, no)``. *kind* is ``"build"`` (the pre-conditioning
    merge), ``"merge"`` (Tools > Merge), ``"average"`` (the Measure tab's
    averaging; *read* the read kept when they are not averaged) or
    ``"average_tool"``; *lines* are ``(name, condition_in_words)``."""
    measurements = "\n".join(
        tr(_COND_LINE).format(name=n, condition=c) for n, c in lines)
    if_not = tr(_COND_IF_NOT[kind]).format(read=read)
    averaging = kind.startswith("average")
    msg = M_AVERAGE_CONDITION_ASK if averaging else M_MERGE_CONDITION_ASK
    title, body = msg.render(measurements=measurements, condition=condition,
                             if_not=if_not)
    if averaging:
        return title, body, tr(_COND_YES_AVERAGE), tr(_COND_NO_AVERAGE)
    return title, body, tr(_COND_YES_MERGE), tr(_COND_NO_MERGE)


#: The log line when a merge or an average that would have asked runs where
#: nobody can answer: it is not made (review round 2, S-A3).
M_CONDITION_NOT_ASKED = _m(
    "M-CONDITION-NOT-ASKED",
    "Not combined without asking",
    "[NOTE] '{name}' does not record its measurement condition and the "
    "other measurements were measured under {condition}, so they were not "
    "combined: nobody could be asked whether they belong together.",
    approved=False)


def condition_not_asked_line(name: str, condition: str) -> str:
    return M_CONDITION_NOT_ASKED.render(name=name, condition=condition)[1]


#: Refine / resume onto a measurement that records another condition than
#: the -F the Measure tab is set to now (review round 2, S-A1, Basti
#: 2026-11-03). {before} is the condition the measurement records, {now}
#: what the Measure tab is set to (a condition's name, or one of the two
#: phrases below), {setting} the "Spectral filter type (-F)" choice that
#: gives {before} ("M1: D50 daylight (with UV)"), {box} the resume or
#: refine box's own text.
M_RESUME_CONDITION = _m(
    "M-RESUME-CONDITION",
    "This measurement cannot be continued with this setting",
    "The measurement you are continuing records a different measurement "
    "condition from the one the Measure tab is set to now.\n\n"
    "The measurement so far: {before}\n"
    "The Measure tab now: {now}\n\n"
    "The measurement condition is the light the instrument shines on the "
    "paper. Optical brighteners in the paper read differently under each "
    "one, so new readings taken now would not belong with the ones already "
    "there.\n\n"
    "To continue this measurement, switch “Spectral filter type "
    "(-F)” on and set it to “{setting}” (the option is in Manual "
    "mode), then press Start again. Or untick “{box}” to measure the whole chart again "
    "under the new setting: your current measurement is then moved to the "
    "run's old folder, not deleted.\n\n"
    "Nothing has been measured or changed.",
    approved=False)
#: R4 review (4.3.39): the same refusal for a measurement whose condition
#: ChromIQ recorded from the instrument's NORMAL mode (-F was off when it was
#: started, MEASUREMENT_CONDITION_SOURCE "INSTRUMENT_DEFAULT"): the plain way
#: to continue it is to switch -F off again, not to set it to M0.
M_RESUME_CONDITION_DEFAULT = _m(
    "M-RESUME-CONDITION-DEFAULT",
    "This measurement cannot be continued with this setting",
    "The measurement you are continuing was started with “Spectral filter "
    "type (-F)” switched off, so the instrument measured in its normal mode, "
    "{before}. The Measure tab is now set to another measurement condition.\n\n"
    "The measurement so far: {before}\n"
    "The Measure tab now: {now}\n\n"
    "The measurement condition is the light the instrument shines on the "
    "paper. Optical brighteners in the paper read differently under each "
    "one, so new readings taken now would not belong with the ones already "
    "there.\n\n"
    "To continue this measurement, switch “Spectral filter type (-F)” off "
    "again (the option is in Manual mode), as it was when the measurement "
    "was started, then press Start again. Or untick “{box}” to measure the "
    "whole chart again under the new setting: your current measurement is "
    "then moved to the run's old folder, not deleted.\n\n"
    "Nothing has been measured or changed.",
    approved=False)

#: {now} when the row is off, and when it names a filter that is no
#: measurement condition (D65); and the log line when the measurement so
#: far records nothing (S-A1: allowed, and nothing is recorded at the end).
_RESUME_NOW_OFF = (
    "\u201cSpectral filter type (-F)\u201d switched off (the instrument's "
    "normal mode)")
_RESUME_NOW_NO_CONDITION = (
    "\u201cSpectral filter type (-F)\u201d set to \u201c{setting}\u201d, "
    "which is no measurement condition")
_RESUME_UNRECORDED_LOG = (
    "[NOTE] The first part of this measurement does not record its "
    "measurement condition, so none is recorded for it now either, "
    "although \u201cSpectral filter type (-F)\u201d is set to "
    "\u201c{setting}\u201d.")
M_RESUME_CONDITION_PARTS = _m(
    "M-RESUME-CONDITION-PARTS",
    "Continuing a measurement: the condition's parts",
    "\n".join((_RESUME_NOW_OFF, _RESUME_NOW_NO_CONDITION,
               _RESUME_UNRECORDED_LOG)),
    approved=False)


def resume_condition_now(setting: "str | None", condition: "str | None"
                         ) -> str:
    """{now} of M-RESUME-CONDITION: *setting* is the -F choice's label
    (None when the row is off), *condition* the condition it gives."""
    if not setting:
        return tr(_RESUME_NOW_OFF)
    if not condition:
        return tr(_RESUME_NOW_NO_CONDITION).format(setting=setting)
    from workflow.measurement_condition import condition_name
    return condition_name(condition)


def resume_condition_unrecorded_line(setting: str) -> str:
    return tr(_RESUME_UNRECORDED_LOG).format(setting=setting)


def cxf_condition_setting_line(selected_raw, selected, preselect) -> str:
    """The line about i1Profiler's own setting under the window's text:
    the condition chosen in i1Profiler, preselected (4.3.24: i1Profiler's
    numbers 0, 1, 2 count as M0, M1, M2); the one chosen there but missing
    from the file; a value ChromIQ cannot read as a condition; nothing."""
    if selected and selected == preselect:
        return tr(_COND_SETTING_KNOWN).format(condition=selected)
    if selected:
        return tr(_COND_SETTING_ABSENT).format(selected=selected,
                                               condition=preselect)
    if selected_raw:
        return tr(_COND_SETTING_UNKNOWN).format(value=selected_raw,
                                                condition=preselect)
    return tr(_COND_SETTING_NONE).format(condition=preselect)


def cxf_condition_label(condition: str) -> str:
    return tr(CXF_CONDITION_OPTIONS[condition][0])


def cxf_condition_text(condition: str) -> str:
    return tr(CXF_CONDITION_OPTIONS[condition][1])


def cxf_condition_fwa_note() -> str:
    return tr(_COND_FWA_NOTE)


def cxf_condition_kept_note() -> str:
    return tr(_COND_KEPT)


def cxf_condition_import_button() -> str:
    return tr(_COND_IMPORT)


def cxf_condition_log_line(condition: str, available,
                           selected: "str | None" = None) -> str:
    """The log line every door writes after the condition is settled.
    *selected* is the condition i1Profiler's saved choice names, when it
    does: a file with one condition whose saved choice is another says so
    (review r1, L6)."""
    others = [c for c in available if c != condition]
    if not others:
        if selected and selected != condition:
            return tr(_COND_LOG_ONLY_OTHER_SAVED).format(
                condition=condition, selected=selected)
        return tr(_COND_LOG_ONLY).format(condition=condition)
    return tr(_COND_LOG_CHOSEN).format(condition=condition,
                                       others=cxf_condition_list(others))


def cxf_condition_cancelled_line() -> str:
    return tr(_COND_LOG_CANCELLED)


# --- PROPOSED: a resume whose readings do not fit the chart's layout (#211) ---
#: Issue #211 (vezar, 4.3.5-beta.7): a measurement converted from i1Profiler
#: names its patches by i1Profiler's own sheet (A1 … T21 on each of four
#: pages), while the run's chart lays the same patches out on strips A to CB.
#: Both readers resume BY LOCATION, so Refine / resume put the first reading of
#: each name onto whatever this chart prints there, dropped the other 1,260,
#: and the shrink check put the old file back with the session's new readings
#: in it. Measuring on a sheet another program printed is not supported, so
#: ChromIQ stops BEFORE anything is archived or measured
#: (`measurement_pairing.resume_fit`, `TabMeasure._blocked_by_a_misfitting_
#: measurement`). `{tab}` is the Build Profile tab's name.
M_RESUME_LAYOUT_DIFFERS = _m(
    "M-RESUME-LAYOUT-DIFFERS",
    "This measurement does not fit this chart",
    "ChromIQ cannot carry on with this run's measurement, because {wrong} of "
    "its {rows} readings do not sit where this chart prints their patch.\n\n"
    "This usually means the measurement was made with another program on a "
    "sheet that program printed and laid out its own way, for example a "
    "chart printed and read in i1Profiler, and was then converted or imported "
    "into this run. The readings themselves are fine, and a profile can be "
    "built from them. But carrying on puts the readings back onto this "
    "chart's patches by their place on the sheet, and on this chart those "
    "places hold other patches: readings would land on the wrong patches, "
    "and some would be dropped.\n\n"
    "What you can do:\n"
    "•  Build the profile from the measurement as it is, on the {tab} tab. "
    "Nothing about it needs to change for that.\n"
    "•  To read some patches again, read them in the program that printed "
    "the sheet, and import its new measurement into ChromIQ again.\n"
    "•  Or print this run's chart from ChromIQ and measure it from the "
    "start, with “Refine / resume existing measurement (-r)” switched off.\n\n"
    "Nothing has been measured, and nothing has been changed.",
    body_one=(
        "ChromIQ cannot carry on with this run's measurement, because 1 of "
        "its {rows} readings does not sit where this chart prints its patch.\n\n"
        "This usually means the measurement was made with another program on "
        "a sheet that program printed and laid out its own way, for example a "
        "chart printed and read in i1Profiler, and was then converted or "
        "imported into this run. The readings themselves are fine, and a "
        "profile can be built from them. But carrying on puts the readings "
        "back onto this chart's patches by their place on the sheet, and on "
        "this chart that place holds another patch: a reading would land on "
        "the wrong patch, or be dropped.\n\n"
        "What you can do:\n"
        "•  Build the profile from the measurement as it is, on the {tab} "
        "tab. Nothing about it needs to change for that.\n"
        "•  To read some patches again, read them in the program that printed "
        "the sheet, and import its new measurement into ChromIQ again.\n"
        "•  Or print this run's chart from ChromIQ and measure it from the "
        "start, with “Refine / resume existing measurement (-r)” switched "
        "off.\n\n"
        "Nothing has been measured, and nothing has been changed."),
    count_key="wrong",
    approved=False)


# --- PROPOSED: after a refinement, the profile is not rebuilt by itself ---
#: Basti, #211 suggestion (a): after Stop + "Save and stop" in a refinement,
#: and after a refinement that ends normally, nothing said that the profile
#: the quality check judged is still the one built from the OLD readings. The
#: "Re-measurement Complete" window offered "Build Profile" and stopped there;
#: Save and stop said nothing at all, because a refinement of a finished chart
#: adds no readings (it replaces them), so not even "N patches added" appeared.
#: `{build_tab}` and `{check_tab}` are the tabs' names as the tab strip shows
#: them.
M_REFINE_REBUILD = _m(
    "M-REFINE-REBUILD",
    "Your profile has not changed yet",
    "The patches you read again are saved in this run's measurement. The "
    "profile you checked was built from the earlier readings, and it does not "
    "update by itself.\n\n"
    "To find out whether the new readings helped:\n"
    "•  Build the profile again on the {build_tab} tab.\n"
    "•  Then press “Analyse Profile Quality” on the {check_tab} tab again, so "
    "the new profile is checked against the new measurement.\n\n"
    "Judge the quality only after both steps.",
    approved=False)


#: The same moment on a VERIFICATION (Check & Refine in Run type
#: Verification, Basti 2026-10-22): the guide re-read strips of a dated
#: verification, which builds no profile, so M-REFINE-REBUILD's "build the
#: profile again" and the "Go to Build Profile" button are wrong there. Shown
#: in the "Re-measurement Complete" window under its opening line. {check_tab}
#: names the tab, {analyse} its button, {finish} and {cont} this window's two
#: buttons.
#:
#: NOTHING IS SAVED YET WHEN THIS WINDOW OPENS (agent 17, the reviewer's
#: finding): the reader still holds the new readings. Finish sends "d", the
#: reader writes the measurement, and `_finalize_verification` files it in the
#: date's folder; Continue keeps the reader running until the user presses d.
#: The readings the date had before were copied into its old/ folder when the
#: session started (`MeasurementSession.begin`, §2a).
M_REFINE_VERIFY_DONE = _m(
    "M-REFINE-VERIFY-DONE",
    "The new readings are saved when you finish",
    "The strips you read again will replace their old readings in this "
    "verification measurement, in its own dated folder. They are not saved "
    "yet: that happens when you press {finish}, or later, when you end the "
    "session with d. A copy of the readings this date had before was put in "
    "its \u201cold\u201d folder when you started, so nothing is lost. The "
    "profile is not changed: a verification only checks it.\n\n"
    "Once the new readings are saved, press \u201c{analyse}\u201d on the "
    "{check_tab} tab again to see the new figures, or open the Measurement "
    "Report for this date.\n\n"
    "{finish}: saves the verification measurement in its dated folder and "
    "ends the measuring session.\n"
    "{cont}: keeps the measurement running so you can read more strips "
    "yourself. You have full manual control: f and b move between strips, n "
    "jumps to the next unread one, and d saves the measurement and ends the "
    "session. The automatic strip navigation is switched off for the rest of "
    "this session.",
    approved=False)

#: The same window when the guide re-read the verification PATCH BY PATCH
#: (agent 17, the reviewer's finding): the opening line counts patches, so
#: the text under it says patches too, as the profiling window does (review
#: of 4.3.5 beta 8), and names the click on the preview that only a
#: patch-by-patch session has.
M_REFINE_VERIFY_DONE_PATCHES = _m(
    "M-REFINE-VERIFY-DONE-PATCHES",
    "The new readings are saved when you finish",
    "The patches you read again will replace their old readings in this "
    "verification measurement, in its own dated folder. They are not saved "
    "yet: that happens when you press {finish}, or later, when you end the "
    "session with d. A copy of the readings this date had before was put in "
    "its \u201cold\u201d folder when you started, so nothing is lost. The "
    "profile is not changed: a verification only checks it.\n\n"
    "Once the new readings are saved, press \u201c{analyse}\u201d on the "
    "{check_tab} tab again to see the new figures, or open the Measurement "
    "Report for this date.\n\n"
    "{finish}: saves the verification measurement in its dated folder and "
    "ends the measuring session.\n"
    "{cont}: keeps the measurement running so you can read more patches "
    "yourself. You have full manual control: f and b move between patches, "
    "n jumps to the next unread one, you can click a patch in the preview to "
    "jump to it, and d saves the measurement and ends the session. The "
    "automatic patch navigation is switched off for the rest of this "
    "session.",
    approved=False)


#: The PROFILING re-read window's next steps ("Re-measurement Complete",
#: guided refinement of a profiling run), 4.3.11 (agent 35, Basti: found
#: faults are fixed now). Its old text named a "Build Profile" button the
#: window does not have (the button reads "Go to Build Profile Tab →"), said
#: that button would "create your updated ICC profile" (it only opens the
#: tab), never explained "Close", and spoke of "chartread". Placeholders:
#: {build} {close} {cont} the three buttons as they read, {tab} the tab's
#: name, {build_profile} the button on that tab.
def _refine_next_build() -> str:
    """The {build} and {close} lines both next-step texts share. A
    function, not a module constant, for the extractor (see _slip_tail)."""
    return (
    "{build}: saves the measurement, ends the measuring session and takes you "
    "to the {tab} tab. The profile is not built yet: press \u201c{build_profile}"
    "\u201d there when your settings are how you want them, and your updated "
    "ICC profile is made from the new readings.\n"
    "{close}: saves the measurement and ends the measuring session as well, "
    "but stays on this tab. Go to the {tab} tab yourself whenever you are "
    "ready to build the profile.\n")


M_REFINE_DONE_NEXT = _m(
    "M-REFINE-DONE-NEXT",
    "What would you like to do next?",
    _refine_next_build() +
    "{cont}: keeps the measurement running so you can read more strips "
    "yourself. You have full manual control: f and b move between strips, n "
    "jumps to the next unread one, and d saves the measurement and ends the "
    "session. The automatic strip navigation is switched off for the rest of "
    "this session.",
    approved=False)

M_REFINE_DONE_NEXT_PATCHES = _m(
    "M-REFINE-DONE-NEXT-PATCHES",
    "What would you like to do next?",
    _refine_next_build() +
    "{cont}: keeps the measurement running so you can read more patches "
    "yourself. You have full manual control: f and b move between patches, n "
    "jumps to the next unread one, you can click a patch in the preview to "
    "jump to it, and d saves the measurement and ends the session. The "
    "automatic patch navigation is switched off for the rest of this "
    "session.",
    approved=False)

# --- PROPOSED: the Strip Read Failed window, one text per error (B1/M1) -----
#: Basti, 2026-10-21 (forum 149774, agent 1's M1 analysis): every strip
#: misread used to get the same advice, "scan more slowly and steadily, or
#: raise the Patch consistency tolerance", which does not help "Too many
#: patches" at all. Each error the drivers report (the same sentences in the
#: i1Pro, i1Pro 3 and ColorMunki drivers, i1pro.c:455-475) now gets its own
#: cause and remedy, taken from where the driver raises it
#: (i1pro_imp.c:6974-7026 and 7160-7201). Picked by
#: core.measure_pace.misread_kind. {reason} is the driver's own sentence.
#: M-STRIP-FAILED-BUTTON is added only when the engine says the connected
#: instrument's button can answer the window ("button_retry"): i1Pro,
#: i1Pro 2, i1Pro 3 and ColorMunki.
M_STRIP_FAILED_TOO_MANY = _m(
    "M-STRIP-FAILED-TOO-MANY",
    "The instrument found more patches than this strip has",
    "While you move along the strip, the instrument looks for the places "
    "where the colour changes, and counts a patch between each two of them. "
    "This time it counted more patches than are printed on the strip. It "
    "could then not tell which reading belongs to which patch, so it kept "
    "none of them. The strips you have already read are not affected.\n\n"
    "This usually has one of these causes:\n"
    "• The movement was not even. A pause, a hesitation or a change of speed "
    "in the middle of the strip looks like one more colour change.\n"
    "• Two neighbouring patches have very similar colours. The narrow divider "
    "printed between them can then be counted as a patch of its own. If the "
    "same strip fails again and again while the others read well, this is "
    "the most likely reason.\n"
    "• The patches are small. The closer they are to the smallest size your "
    "instrument can read, the more easily this happens.\n\n"
    "What to do: put the instrument down on the white paper before the first "
    "patch. If your instrument gives a short beep when it is ready, wait for "
    "it. Then move in one smooth movement at an even speed, and keep going "
    "until the instrument is on the white paper after the last patch. Try not "
    "to stop or slow down on the way. A ruler or a straight edge along the "
    "strip helps to keep the movement straight and even.\n\n"
    "What the instrument reported: {reason}",
    approved=False)

M_STRIP_FAILED_TOO_FEW = _m(
    "M-STRIP-FAILED-TOO-FEW",
    "The instrument found fewer patches than this strip has",
    "While you move along the strip, the instrument looks for the places "
    "where the colour changes, and counts a patch between each two of them. "
    "This time it found fewer patches than are printed on the strip. It could "
    "then not match its readings to the patches, so it kept none of them. "
    "The strips you have already read are not affected.\n\n"
    "This usually has one of these causes:\n"
    "• The movement started after the first patch or stopped before the last "
    "one, so a patch at one end was never seen.\n"
    "• The movement was too quick, so a patch passed under the instrument "
    "before it could take enough readings of it.\n"
    "• Two neighbouring patches have very similar colours, so the instrument "
    "did not notice the change from one to the other.\n\n"
    "What to do: put the instrument down on the white paper before the first "
    "patch. If your instrument gives a short beep when it is ready, wait for "
    "it. Then move steadily, a little more slowly than last time if you were "
    "quick, and keep going until the instrument is on the white paper after "
    "the last patch.\n\n"
    "What the instrument reported: {reason}",
    approved=False)

M_STRIP_FAILED_INCONSISTENT = _m(
    "M-STRIP-FAILED-INCONSISTENT",
    "The readings of one patch did not agree with each other",
    "Your instrument takes many readings of each patch as it moves along the "
    "strip. On this strip, the readings of at least one patch differed from "
    "each other by more than the patch consistency tolerance allows, so the "
    "instrument rejected the strip and kept none of it. The strips you have "
    "already read are not affected.\n\n"
    "This usually has one of these causes:\n"
    "• The speed changed while the instrument was on a patch, or the "
    "instrument tilted or lifted a little.\n"
    "• The instrument slid to one side, so part of a patch was read from the "
    "strip next to it. Narrow strips make this easier to do.\n"
    "• The patch itself is not printed evenly, for example because of "
    "banding, a clogging nozzle or a mark on the paper.\n\n"
    "What to do: put the instrument flat on the white paper before the first "
    "patch. If your instrument gives a short beep when it is ready, wait for "
    "it. Then move at one even speed and keep the instrument in the middle of "
    "the strip all the way to the white paper after the last patch. A ruler "
    "or a straight edge helps.\n\n"
    "If the strip keeps failing, look at it closely. A patch that is visibly "
    "uneven means the print is the problem, and printing the chart again "
    "helps more than reading it again. On a textured paper, a higher “Patch "
    "consistency tolerance (-T)” on the Measure tab makes this check more "
    "forgiving from the next measurement on. ChromIQ starts it at 0.7, which "
    "is a little stricter than the instrument's own 1.0.\n\n"
    "What the instrument reported: {reason}",
    approved=False)

# --- PROPOSED: the same strip refused a second time as inconsistent (R3) ----
#: 4.3.39 (jctay, forum 150236): strip 12 of his fixed-order chart was refused
#: 15 times out of 15 with "Reading is inconsistent". The text is the
#: instrument driver's own, the same in the i1Pro, i1Pro 2, i1Pro 3 and
#: ColorMunki drivers; its check compares the many readings the instrument
#: takes inside each patch with each other. On his chart a near-black patch
#: (7/7/8 %) came right after an almost white grey (94 %) on 8 mm patches:
#: the first readings of the dark patch still caught light from the bright
#: one, just past the limit. Added under M-STRIP-FAILED-INCONSISTENT from the
#: second such refusal of the same strip in one measurement.
M_STRIP_FAILED_INCONSISTENT_AGAIN = _m(
    "M-STRIP-FAILED-INCONSISTENT-AGAIN",
    "Strip {strip} was refused again for the same reason",
    "When the same strip is refused again and again with “Reading is "
    "inconsistent”, the way you read it is usually not the problem, and "
    "reading it more slowly or more carefully rarely helps. Most often, a very "
    "dark patch sits right next to a very light one on this strip. While the "
    "instrument moves from the light patch onto the dark one, its first "
    "readings of the dark patch still catch a little light from its bright "
    "neighbour, and the readings of that patch then disagree with each other "
    "by more than the instrument accepts. Patches that are shorter than the "
    "instrument likes make this worse, because fewer of its readings lie well "
    "inside each patch.\n\n"
    "What helps:\n"
    "• Read this strip patch by patch. A patch read on its own has no "
    "neighbour to pick up light from. ChromIQ cannot switch to patch by patch "
    "in the middle of a strip measurement, but it can finish this strip that "
    "way afterwards: choose {skip} (or {save_partial} when it is the last "
    "strip), finish the other strips, and then start measuring again with "
    "“Patch-by-patch mode” and “Refine / resume existing measurement (-r)” "
    "ticked. ChromIQ then starts at the patches that are still missing, "
    "which are the patches of this strip; once they are read, every patch of "
    "the chart has a reading and you can finish.\n"
    "• For your next chart: a randomised patch order, which rarely puts a "
    "very dark patch straight after a very light one, or longer patches in "
    "the direction you move the instrument. Create Chart says when a chart's "
    "patches are shorter than ArgyllCMS recommends for your instrument.",
    approved=False)

# --- PROPOSED: patches shorter than ArgyllCMS's minimum (R6, 4.3.39) ---------
#: A chart whose patches are shorter along the strip than printtarg's minimum
#: for the instrument (workflow/patch_size_check.py: i1Pro family 10 mm,
#: i1Pro 3 Plus 20 mm, ColorMunki 14 mm). A note, never a refusal: shown under
#: the Create Chart preview's measurements and, once per measurement, in the
#: Measure log. {patch} and {min} in mm, {instrument} the shared name.
M_CHART_PATCHES_SHORT = _m(
    "M-CHART-PATCHES-SHORT",
    "Patches shorter than ArgyllCMS recommends for this instrument",
    "The patches of this chart are {patch} mm long in the direction you move "
    "the instrument. ArgyllCMS makes them at least {min} mm long for the "
    "{instrument}, because the instrument needs enough readings well inside "
    "each patch. You can still print and measure this chart. With shorter "
    "patches, strips are refused more often (for example with “Too many "
    "patches” or “Reading is inconsistent”), especially where a very dark "
    "patch follows a very light one, and now and then a reading can land on "
    "the wrong patch. For dependable readings, make the patches at least "
    "{min} mm long: fewer patches per strip, a larger patch size or a larger "
    "paper.",
    approved=False)

#: The calm variant (combined review of 4.3.39, MAJOR-2): the patch length
#: is ChromIQ's own automatic choice (a Guided chart, or Manual area-first
#: with no patch size or minimum set) and longer than 8.0 mm, as on the
#: default Guided i1Pro chart on A4 (484 patches, 9.5 mm). An [INFO] line in
#: the Create Chart and Measure logs, nothing red on the panel
#: (`patch_size_check.CALM_ABOVE_MM` says why 8.0). {patch} and {min} in mm.
M_CHART_PATCHES_SHORT_AUTO = _m(
    "M-CHART-PATCHES-SHORT-AUTO",
    "Patches a little shorter than ArgyllCMS recommends",
    "The patches on this chart are {patch} mm long along the strip, a little "
    "below the {min} mm ArgyllCMS recommends for this instrument. Most strips "
    "read fine. If strips are refused or read wrongly, choose fewer patches "
    "per page.",
    approved=False)

# --- PROPOSED: i1Pro patches from 7 mm, a calm line about pace (2026-12-01) -
#: Knut 2026-12-01 approved the 7.0 mm threshold (iMessage). The wording below
#: is still proposed. An i1Pro-family chart whose patches are 7.0 mm or longer
#: but shorter than ArgyllCMS's 10 mm (`patch_size_check.I1_RED_BELOW_MM`):
#: one [INFO] line in the Create Chart log and, once per measurement, in the
#: Measure log; nothing red on the panel, no warning counted. Worded around
#: the reading pace, not ArgyllCMS's number. {patch} in mm, {instrument} the
#: shared name.
M_CHART_PATCHES_PACE = _m(
    "M-CHART-PATCHES-PACE",
    "Shorter patches read well at a steady pace",
    "The patches on this chart are {patch} mm long along the strip. Patches "
    "of this length read well on the {instrument} when you move it at a "
    "steady, unhurried pace, so that each strip takes about as long as the "
    "“Min. strip reading speed” for your instrument in Preferences → "
    "Measurement suggests. If a strip is refused, read it again a little more "
    "slowly.",
    approved=False)

#: The same for ChromIQ's own ColorMunki "Extra-high density" mode, which
#: lays patches out shorter than ArgyllCMS's usual 14 mm on purpose (its help
#: says to watch this warning): no blame, what the mode is for, what helps.
M_CHART_PATCHES_SHORT_EXTRA = _m(
    "M-CHART-PATCHES-SHORT-EXTRA",
    "Extra-high density: patches shorter than ArgyllCMS's usual length",
    "This chart uses the ColorMunki's “Extra-high density”, a ChromIQ "
    "extension that fits more patches on a sheet. Its patches are {patch} mm "
    "long in the direction you move the instrument, shorter than the {min} mm "
    "ArgyllCMS uses for the {instrument}. Many sheets read well like this, "
    "but strips may be refused more often (for example with “Too many "
    "patches” or “Reading is inconsistent”), especially where a very dark "
    "patch follows a very light one. If that happens, choose “High density "
    "(rig)” or “Hand-held”, or a larger patch size, for your next chart.",
    approved=False)

#: The one line on the surface of the "Measured from Preview" frame (the full
#: note is in the frame's ⓘ and in the Create Chart log).
M_CHART_PATCHES_SHORT_PANEL = _m(
    "M-CHART-PATCHES-SHORT-PANEL",
    "Patches shorter than ArgyllCMS recommends",
    "Patches {patch} mm long along the strip; ArgyllCMS uses at least {min} "
    "mm for the {instrument}, so strips may be refused more often. More in "
    "the Create Chart log.",
    approved=False)

M_MEASURE_PATCHES_SHORT_EXTRA = _m(
    "M-MEASURE-PATCHES-SHORT-EXTRA",
    "Extra-high density: patches shorter than ArgyllCMS's usual length",
    "Note: this chart uses the ColorMunki's “Extra-high density”, with "
    "patches {patch} mm long along the strip, shorter than the {min} mm "
    "ArgyllCMS uses. Strips may be refused more often. If a strip keeps "
    "being refused, reading it patch by patch helps, and “High density "
    "(rig)” or “Hand-held” avoid it on your next chart.",
    approved=False)

# --- PROPOSED: no spacers, and neighbours nothing tells apart (2026-11-15) ---
#: The owner saw a chart without spacers where whites stood next to whites
#: and blacks next to blacks, and asked how that can be read. With spacers
#: switched off (an open option) nothing marks the edge between two such
#: patches. Said in the Create Chart log and on the Measured from Preview
#: frame; nothing is refused, greyed or moved. {n}: how many pairs.
M_CHART_ALIKE_NO_SPACER = _m(
    "M-CHART-ALIKE-NO-SPACER",
    "Neighbouring patches that cannot be told apart without spacers",
    "This chart has no spacers between its patches, and some neighbouring "
    "patches along a strip have the same or almost the same colour (for "
    "example two whites or two blacks next to each other). Nothing marks the "
    "edge between such patches, so the instrument cannot tell where one ends "
    "and the next begins, and the strip may be refused (for example with "
    "“Not enough patches”) or its readings filed under the wrong patches. "
    "Neighbouring pairs that cannot be told apart: {n}.\n\n"
    "What helps: switch the spacers on again (ChromIQ chooses each spacer to "
    "stand out from both patches beside it), or use a randomised patch order, "
    "which puts such patches next to each other far less often. You can still print and "
    "measure this chart as it is.",
    approved=False)

M_CHART_ALIKE_NO_SPACER_PANEL = _m(
    "M-CHART-ALIKE-NO-SPACER-PANEL",
    "Neighbouring patches that cannot be told apart without spacers",
    "No spacers, and neighbouring patches with the same colour along a "
    "strip. Pairs the instrument cannot tell apart: {n}. Switch the spacers "
    "on, or use a randomised order. More in the Create Chart log.",
    approved=False)

M_MEASURE_PATCHES_SHORT = _m(
    "M-MEASURE-PATCHES-SHORT",
    "Patches shorter than ArgyllCMS recommends",
    "Note: the patches of this chart are {patch} mm long along the strip, "
    "shorter than the {min} mm ArgyllCMS uses for the {instrument}. Strips "
    "may be refused more often, especially where a very dark patch follows a "
    "very light one. If a strip keeps being refused, reading it patch by "
    "patch helps, and a chart with longer patches avoids it.",
    approved=False)

# --- PROPOSED: Create Chart moved patches apart (R7, 4.3.39) -----------------
#: A chart in fixed order with a near-black patch straight next to a
#: near-white one along a strip: the layout engine swapped the fewest patches
#: needed (workflow/layout_engine/neighbour_order.py). The Create Chart log
#: names each swap; {pairs} is "9I and 10I, 12I and 13I" (locations).
M_CHART_NEIGHBOURS_MOVED = _m(
    "M-CHART-NEIGHBOURS-MOVED",
    "Very dark patches moved away from very light ones",
    "To keep very dark patches away from very light ones along a strip, "
    "these patches changed places: {pairs}. Patches moved: {n}. A very dark "
    "patch read straight after a very light one can pick up light from it, "
    "and the instrument then refuses the strip more often. Every other patch "
    "is where the patch order puts it.\n\n"
    "Where each patch sits is recorded in the chart file (.ti2) and in the "
    "chart's other layout files, so ChromIQ measures and reports the printed "
    "sheet correctly, just as for a randomised chart. The patch set itself "
    "is unchanged, and so are its exports (the colour list and the "
    "i1Profiler patch set): they list the colours, not their places on the "
    "sheet. To measure this printed sheet in another program, give it the "
    "chart file, not the patch set. You can switch this off with “Keep very "
    "dark patches away from very light ones” under Randomisation.",
    approved=False)

M_CHART_NEIGHBOURS_LEFT = _m(
    "M-CHART-NEIGHBOURS-LEFT",
    "Some very dark patches still sit next to very light ones",
    "In some places along a strip, a very dark patch still sits straight "
    "next to a very light one, because no swap with another patch on the "
    "same page could clear them without making another such pair. Such a "
    "strip may be "
    "refused now and then with “Reading is inconsistent”; reading it patch by "
    "patch helps.",
    approved=False)

M_STRIP_FAILED_EDGES = _m(
    "M-STRIP-FAILED-EDGES",
    "The movement did not start and end on the white paper",
    "The instrument compares what it saw at the very start of the movement "
    "with what it saw at the very end. Both should be the plain white paper "
    "before and after the strip. This time the two were too different, so "
    "the instrument could not be sure where the strip began and ended, and it "
    "kept none of the readings. The strips you have already read are not "
    "affected.\n\n"
    "This usually happens when the movement started on the first patch "
    "instead of the paper in front of it, or stopped on the last patch, or "
    "ran off the edge of the sheet at the end.\n\n"
    "What to do: put the instrument down on the white paper a little before "
    "the first patch. If your instrument gives a short beep when it is ready, "
    "wait for it. Then move along the strip and stop only when the instrument "
    "is on the white paper after the last patch.\n\n"
    "What the instrument reported: {reason}",
    approved=False)

M_STRIP_FAILED_TOO_FAST = _m(
    "M-STRIP-FAILED-TOO-FAST",
    "The movement was too quick",
    "The instrument needs several readings of every patch. This time it "
    "passed at least one patch before it had taken enough of them, so it "
    "kept none of the readings of this strip. The strips you have already "
    "read are not affected.\n\n"
    "What to do: put the instrument down on the white paper before the first "
    "patch. If your instrument gives a short beep when it is ready, wait for "
    "it. Then move more slowly, at an even speed, until the instrument is on "
    "the white paper after the last patch.\n\n"
    "What the instrument reported: {reason}",
    approved=False)

#: "Reading is too short" (Basti, 2026-10-21, proved on his ColorMunki: a
#: press of the button with no swipe gives exactly this). The drivers raise it
#: when the scan ended before the instrument had delivered the minimum number
#: of readings it asks for first (munki_imp.c:9045, i1pro_imp.c:11800; about
#: 0.1 s of readings in the ColorMunki's strip mode, munki_imp.c:719). In
#: strip mode the i1Pro and the ColorMunki read for as long as the button is
#: held down.
M_STRIP_FAILED_TOO_SHORT = _m(
    "M-STRIP-FAILED-TOO-SHORT",
    "The reading stopped almost as soon as it started",
    "The instrument stopped reading after only a moment, before it had taken "
    "even the smallest number of readings it needs for a strip. So it could "
    "not look for any patches, and it kept nothing of this strip. The strips "
    "you have already read are not affected.\n\n"
    "This usually has one of these causes:\n"
    "• The button was pressed and let go straight away, without a movement "
    "along the strip. When you read a strip with the button, the instrument "
    "reads only for as long as you hold the button down.\n"
    "• The button was let go too early, while the instrument was still at the "
    "start of the strip.\n\n"
    "What to do: put the instrument down on the white paper before the first "
    "patch. Press the button and keep holding it down. If your instrument "
    "gives a short beep when it is ready, wait for it. Then move along the "
    "whole strip in one smooth movement at an even speed, and let go of the "
    "button only when the instrument is on the white paper after the last "
    "patch.\n\n"
    "What the instrument reported: {reason}",
    approved=False)

M_STRIP_FAILED_OTHER = _m(
    "M-STRIP-FAILED-OTHER",
    "The strip could not be read",
    "The instrument could not turn this movement into one reading for every "
    "patch on the strip, so it kept none of the readings of this strip. The "
    "strips you have already read are not affected.\n\n"
    "What to do: put the instrument flat on the white paper before the first "
    "patch. If your instrument gives a short beep when it is ready, wait for "
    "it. Then move in one smooth movement at an even speed along the middle "
    "of the strip, until the instrument is on the white paper after the last "
    "patch. If the same message keeps coming back, the instrument's own "
    "words below say what it found.\n\n"
    "What the instrument reported: {reason}",
    approved=False)

M_STRIP_FAILED_BUTTON = _m(
    "M-STRIP-FAILED-BUTTON",
    "You can also use the button on your instrument",
    "Instead of clicking Retry, you can press the button on your instrument "
    "once. That closes this window and gets the same strip ready to be read "
    "again, exactly as Retry does. Then put the instrument on the white paper "
    "before the strip and read it the way you always do, with the button. "
    "The first press reads nothing, so an accidental press only brings you "
    "back to reading this strip.",
    approved=False)

# --- PROPOSED: the ruler and the filing disagree about a strip's direction --
#: 4.3.37 (the ruler check Beta, i1Pro 3; 4.3.38 the i1Pro 2 too): a
#: tester's strip was saved back to
#: front by the reader's recognition (48-66 dE00 off) while the ruler showed
#: an ordinary stroke. "Forward" is learned from the majority of accepted
#: strips. Same window and buttons as M-STRIP-RULER-NOT-COVERED.
#: 4.3.40 (pharmacist, 2026-11-15): what is compared is the ruler's direction
#: times the saved order, which shows how the SHEET lay; a turned sheet looks
#: the same as a strip saved back to front. Asked only when the strip's own
#: colours do not confirm the saved order (otherwise a log line); the text
#: says what is compared and names the harmless cause first.
M_STRIP_RULER_DIRECTION = _m(
    "M-STRIP-RULER-DIRECTION",
    "Strip {strip} looks turned round compared with the strips before it",
    "For every strip, ChromIQ puts two things side by side: which way the "
    "instrument's ruler saw it move, and in which order the readings were "
    "saved. Together, they show how the sheet lay under the instrument. For "
    "strip {strip}, they show it lying the other way round from most of the "
    "strips you read just before it.\n\n"
    "The likeliest reason is harmless: the sheet or the ruler was turned "
    "round compared with those strips. If that is what happened, the "
    "readings of strip {strip} are fine, and Continue Anyway is the right "
    "choice.\n\n"
    "ChromIQ still asks, because to the ruler a strip saved back to front "
    "looks exactly the same. In that case every patch of strip {strip} would "
    "carry the colour of another patch. ChromIQ also compared the colours of "
    "this strip with the colours the chart expects, but they do not confirm "
    "that it was saved the right way round, so ChromIQ cannot tell the two "
    "cases apart by itself.\n\n"
    "What each button does:\n\n"
    "•  Re-read Strip: read strip {strip} again, from the white paper before "
    "the first patch to the white paper after the last, in one steady "
    "movement. The new reading replaces this one. Choose this if you did not "
    "turn anything round.\n\n"
    "•  Continue Anyway: keep what was just read and carry on with the next "
    "strip. Choose this if you turned the sheet or the ruler round. ChromIQ "
    "then takes this as the way the sheet lies for the next strips.\n\n"
    "This question comes from the ruler check, a beta option in Preferences, "
    "on the Beta tab. ChromIQ never changes a reading by itself. If this "
    "question appeared although you did not turn anything round, please tell "
    "us about it and send the diagnostics file this measurement writes.",
    approved=False)

# --- PROPOSED: the same, when the colours point to back to front ----------
#: 4.3.40 review (MINOR-2): the strip's own colours fit the chart clearly
#: better turned round (`slipped_strip.own_row_direction` verdict "other"),
#: though not by the back-to-front check's margin. Then a turned sheet is no
#: longer the likeliest reason, and the text says so. Same window and buttons.
M_STRIP_RULER_DIRECTION_COLOURS = _m(
    "M-STRIP-RULER-DIRECTION-COLOURS",
    "Strip {strip} may have been saved back to front",
    "For every strip, ChromIQ puts two things side by side: which way the "
    "instrument's ruler saw it move, and in which order the readings were "
    "saved. Together, they show how the sheet lay under the instrument. For "
    "strip {strip}, they show it lying the other way round from most of the "
    "strips you read just before it.\n\n"
    "On its own, that could mean that the sheet or the ruler was turned "
    "round. But ChromIQ also compared the colours of this strip with the "
    "colours the chart expects, and they suggest that the strip was saved "
    "back to front: taken the other way round, they fit the chart clearly "
    "better. In that case every patch of strip {strip} would carry the "
    "colour of another patch. Reading the strip again cannot make anything "
    "worse, and it usually settles the question.\n\n"
    "What each button does:\n\n"
    "•  Re-read Strip: read strip {strip} again, from the white paper before "
    "the first patch to the white paper after the last, in one steady "
    "movement. The new reading replaces this one.\n\n"
    "•  Continue Anyway: keep what was just read and carry on with the next "
    "strip. Choose this only if you are sure that the strip was saved the "
    "right way round.\n\n"
    "This question comes from the ruler check, a beta option in Preferences, "
    "on the Beta tab. ChromIQ never changes a reading by itself. If you are "
    "sure the strip was saved the right way round, please tell us about it "
    "and send the diagnostics file this measurement writes.",
    approved=False)

# --- PROPOSED: a resume at another spectral resolution (4.3.37) -----------
#: A tester's re-read strips were lost: the measurement was taken without -H,
#: the resume with it, and the reader only noticed when it wrote the file.
#: Asked at Start before anything is measured (`TabMeasure.
#: _blocked_by_a_resume_resolution`); the button measures as before for this
#: session only. {before}/{now}: "in high resolution" / "in standard
#: resolution"; {option}: the -H row's label; {box}: the resume box's text.
M_RESUME_RESOLUTION = _m(
    "M-RESUME-RESOLUTION",
    "This measurement was taken at another spectral resolution",
    "The measurement you are continuing was measured {before}. With the "
    "settings as they are now, the new strips would be measured {now}.\n\n"
    "All readings in one measurement file have to have the same spectral "
    "resolution. If they did not, the measurement could not be saved at the "
    "end, and the strips you read now would be lost.\n\n"
    "What each button does:\n\n"
    "•  Measure {before}: continue the measurement as it was started. This "
    "applies to this measurement only; “{option}” in the Measure tab stays "
    "as you set it.\n\n"
    "•  Cancel: start nothing. If you want the whole chart {now}, untick "
    "“{box}” and press Start again: your current measurement is then moved to "
    "the run's old folder, not deleted.\n\n"
    "Nothing has been measured or changed yet.",
    approved=False)

# --- PROPOSED: high resolution, continued with an instrument without it ---
#: 4.3.37 review (M4). {instrument}: the chart's (or the reported)
#: instrument name; {box}: the resume box's own text. Cancel only.
M_RESUME_RESOLUTION_INSTRUMENT = _m(
    "M-RESUME-RESOLUTION-INSTRUMENT",
    "This measurement cannot be continued with this instrument",
    "The measurement you are continuing was measured in high resolution. "
    "The instrument this chart is made for, {instrument}, has no "
    "high-resolution mode, so new strips could only be measured in "
    "standard resolution.\n\n"
    "All readings in one measurement file have to have the same spectral "
    "resolution. If they did not, the measurement could not be saved at the "
    "end, and the strips you read now would be lost.\n\n"
    "To continue this measurement, use an instrument that can measure in "
    "high resolution, such as an X-Rite i1Pro, i1Pro 2 or i1Pro 3, or a "
    "ColorMunki. If you want to measure the whole chart with this "
    "instrument instead, untick “{box}” and press Start again: your current "
    "measurement is then moved to the run's old folder, not deleted.\n\n"
    "Nothing has been measured or changed.",
    approved=False)

# --- PROPOSED: the technical line under a communication failure (4.3.36) ---
#: A tester's i1Pro 2 lost communication on every second strip and nothing
#: said which USB transfer had failed. The engine now says (the helper's
#: read-only USB watch); the window shows it in one line at the bottom, for a
#: report. {detail} is technical and not translated
#: (`workflow.measure_manager.coms_failure_detail`).
M_STRIP_FAILED_COMS_DETAIL = _m(
    "M-STRIP-FAILED-COMS-DETAIL",
    "Technical detail for a report",
    "{detail}",
    approved=False)

#: misread_kind() -> the message for it.
STRIP_FAILED_ADVICE = {
    "too_many": M_STRIP_FAILED_TOO_MANY,
    "too_few": M_STRIP_FAILED_TOO_FEW,
    "inconsistent": M_STRIP_FAILED_INCONSISTENT,
    "edges": M_STRIP_FAILED_EDGES,
    "too_fast": M_STRIP_FAILED_TOO_FAST,
    "too_short": M_STRIP_FAILED_TOO_SHORT,
    "other": M_STRIP_FAILED_OTHER,
}
STRIP_FAILED_MESSAGES = (*STRIP_FAILED_ADVICE.values(), M_STRIP_FAILED_BUTTON)


# --- PROPOSED: part of a strip read one patch out (forum post 149786) -------
#: jctay's i1Pro 3 read strip 36 of a 585-patch verification chart with
#: patches 36A to 36H one patch late (36A read the paper) and the rest of the
#: strip in step again. The engine's whole-strip net cannot see that;
#: `workflow.slipped_strip` can. LATE: each reading has the colour of the
#: patch before it; EARLY: of the patch after it. Shown by the Measure tab
#: right after the strip is read, with the Re-measure / Keep it / Stop
#: buttons of the "Strip may be misaligned" window.
#:
#: Agent 14's review, approved by Basti 2026-10-22: the figures are ΔE00, the
#: unit of the Measurement Report's tables, averaged over exactly the patches
#: {first} to {last}; the patch the slip pushed out of step is named apart in
#: {lead_line} (`slip_lead_line`), with whether it read the white paper.
_SLIP_LEAD_PAPER = "Patch {lead} came out with the colour of the white paper. "
_SLIP_LEAD_OTHER = ("Patch {lead} came out wrong as well, with a colour that "
                    "is neither its own nor its neighbour's. ")
#: The same for the TWO patches a strip two patches out pushes out of step
#: (review 36): both hold what lies beyond the strip.
_SLIP_LEADS_PAPER = ("Patches {lead} and {lead2} came out with the colour of "
                     "the white paper. ")
_SLIP_LEADS_OTHER = ("Patches {lead} and {lead2} came out wrong as well, with "
                     "colours that are neither their own nor their "
                     "neighbours'. ")


def slip_lead_line(lead: "str | None", paper: bool,
                   leads: "Sequence[str] | None" = None) -> str:
    """{lead_line} of the slip messages: the sentence about the patch (or,
    with *leads*, the two patches) the slip pushed out of step, ending in a
    space, or "" when there is none."""
    if leads and len(leads) == 2:
        return tr(_SLIP_LEADS_PAPER if paper else _SLIP_LEADS_OTHER).format(
            lead=leads[0], lead2=leads[1])
    if not lead:
        return ""
    return tr(_SLIP_LEAD_PAPER if paper else _SLIP_LEAD_OTHER).format(
        lead=lead)


#: {shift_line} of M-STRIP-REVERSED (review 36): a strip filed back to front
#: can also have slipped by one or by two patches, and the comparison then
#: takes the patch that many places along. Nothing when it did not slip.
_SLIP_REVERSED_SHIFT_ONE = (
    "The readings also slipped by one patch on the way, so each of these "
    "comparisons moves one patch further along the strip. ")
_SLIP_REVERSED_SHIFT_TWO = (
    "The readings also slipped by two patches on the way, so each of these "
    "comparisons moves two patches further along the strip. ")


#: {middle_line} of M-STRIP-REVERSED: only a strip filed back to front IN
#: STEP keeps one reading in its place, the patch in the middle; one that
#: also slipped keeps none (review 36).
_SLIP_REVERSED_MIDDLE = (" Only a patch in the middle of the strip can still "
                         "hold its own reading.")


def slip_middle_line(shift) -> str:
    """{middle_line} of M-STRIP-REVERSED: the sentence about the middle
    patch, starting with a space, for a strip that did not slip; else ""."""
    try:
        n = abs(int(shift or 0))
    except (TypeError, ValueError):
        n = 0
    return "" if n else tr(_SLIP_REVERSED_MIDDLE)


def slip_shift_line(shift) -> str:
    """{shift_line} of M-STRIP-REVERSED for a slip of *shift* patches (0, 1
    or 2; the sign does not matter), ending in a space, or ""."""
    try:
        n = abs(int(shift or 0))
    except (TypeError, ValueError):
        return ""
    if n == 1:
        return tr(_SLIP_REVERSED_SHIFT_ONE)
    if n >= 2:
        return tr(_SLIP_REVERSED_SHIFT_TWO)
    return ""


#: Languages that write a decimal comma inside a sentence, as the
#: Measurement Report does (B8-950).
from core.i18n import DECIMAL_COMMA as _DECIMAL_COMMA   # noqa: E402 — the one list


def locale_decimal(text: str) -> str:
    """*text*, a number written with a decimal point ("18.0"), with the
    decimal comma of the language the sentence is in ("18,0" in German)."""
    from core.i18n import current_language
    return (text.replace(".", ",") if current_language() in _DECIMAL_COMMA
            else text)


def slip_de_text(v) -> str:
    """{base}/{best} of the slip messages: a ΔE00 with one decimal, with the
    decimal comma of the language the sentence is in ("48,9" in German)."""
    try:
        t = f"{float(v):.1f}"
    except (TypeError, ValueError):
        return "?"
    return locale_decimal(t)


def _slip_tail() -> str:
    """The two closing paragraphs every slip question shares. A function,
    not a module constant: the extractor makes every string constant of this
    module a translation key of its own, and these are only ever part of the
    messages below."""
    return (
        "Readings filed under the wrong patch would make the profile, or a "
        "verification report, wrong for those colours, so this strip should "
        "be read again. Nothing else is affected: your other strips and "
        "everything read so far are saved.\n\n"
        "{remeasure}: go back to strip {strip} and read it again "
        "(recommended). Put the instrument down on the white paper before the "
        "first patch, and if it gives a short beep when it is ready, wait for "
        "it. Then move in one smooth movement at an even speed until it is on "
        "the white paper after the last patch.\n"
        "{keep}: keep this reading as it is.\n"
        "{stop}: stop measuring for now.")


def _shift_tail() -> str:
    """4.3.50 (re-review of the strip shift check, S1): the closing paragraphs
    of the four shift-score questions. The same as `_slip_tail` without "so
    this strip should be read again" and "(recommended)": these questions
    also name a cause (an unprinted patch, a print far from its design) for
    which Keep it is the right answer, so the window must not say both."""
    return (
        "Readings stored under the wrong patch would make the profile, or a "
        "verification report, wrong for those colours. Nothing else is "
        "affected: your other strips and everything read so far are saved.\n\n"
        "{remeasure}: go back to strip {strip} and read it again. Put the "
        "instrument down on the white paper before the first patch, and if it "
        "gives a short beep when it is ready, wait for it. Then move in one "
        "smooth movement at an even speed until it is on the white paper after "
        "the last patch.\n"
        "{keep}: keep this reading as it is.\n"
        "{stop}: stop measuring for now.")


#: {numbers_line} of M-STRIP-ENDS-SHIFTED-LATE / -EARLY (4.3.50, re-review S2):
#: the score works in CIE76 and the window shows ΔE00, so in rare cases the
#: colours one place along are not nearer in ΔE00. The sentence is then left
#: out rather than say "by only" of a larger number.
_SHIFT_NUMBERS = (
    "On average they miss their own expected colours by {base} ΔE00, but "
    "those colours by only {best} ΔE00. ")


def shift_numbers_line(base, best) -> str:
    """{numbers_line} of the two shift-score questions: the ΔE00 sentence,
    ending in a space, only when *best* is smaller than *base* as shown (one
    decimal); else ""."""
    try:
        b, s = round(float(base), 1), round(float(best), 1)
    except (TypeError, ValueError):
        return ""
    if not s < b:
        return ""
    return tr(_SHIFT_NUMBERS).format(base=slip_de_text(base),
                                     best=slip_de_text(best))




M_STRIP_PART_SLIPPED_LATE = _m(
    "M-STRIP-PART-SLIPPED-LATE",
    "Part of strip {strip} was probably read one patch out of place",
    "{lead_line}Patches {first} to {last} of strip {strip} came out with the "
    "colours of the patches just before them on the chart, not with their "
    "own. On average they miss their own expected colours by {base} ΔE00, "
    "but the expected colour of the patch before each of them by only "
    "{best} ΔE00. The rest of the strip was read correctly.\n\n"
    "This usually happens when the instrument counts one patch too many near "
    "the start of these patches (often the white paper in front of the first "
    "patch), and later, further along the strip, misses the change from one "
    "patch to the next. From there on its readings are in step again, so only "
    "the patches in between are filed one place too far along.\n\n"
    + _slip_tail(),
    approved=False)

M_STRIP_PART_SLIPPED_EARLY = _m(
    "M-STRIP-PART-SLIPPED-EARLY",
    "Part of strip {strip} was probably read one patch out of place",
    "{lead_line}Patches {first} to {last} of strip {strip} came out with the "
    "colours of the patches just after them on the chart, not with their "
    "own. On average they miss their own expected colours by {base} ΔE00, "
    "but the expected colour of the patch after each of them by only "
    "{best} ΔE00. The rest of the strip was read correctly.\n\n"
    "This usually happens when the instrument misses the change from one "
    "patch to the next near the start of these patches, and later, further "
    "along the strip, counts one patch too many (a mark, or the white paper "
    "after the last patch). From there on its readings are in step again, so "
    "only the patches in between are filed one place too early.\n\n"
    + _slip_tail(),
    approved=False)

#: SHORT SLIPS (agent 19's study, approved by Basti 2026-10-23): a slip of
#: one to three patches next to a patch that read the white paper at an end
#: of the strip, or of two or three patches inside it where one patch was read
#: twice (`workflow.slipped_strip`, `SlippedRun.kind`). The words above are
#: true for a short slip at the start of a strip; these say what is different.
#: A run of ONE patch, right after the first patch that read the paper.
M_STRIP_ONE_SLIPPED_LATE = _m(
    "M-STRIP-ONE-SLIPPED-LATE",
    "Part of strip {strip} was probably read one patch out of place",
    "{lead_line}Patch {first} of strip {strip} came out with the colour of "
    "the patch just before it on the chart, not with its own. It misses its "
    "own expected colour by {base} ΔE00, but the expected colour of the patch "
    "before it by only {best} ΔE00. The rest of the strip was read "
    "correctly.\n\n"
    "This usually happens when the instrument takes the white paper in front "
    "of the first patch for a patch of its own, and right after that misses "
    "the change from one patch to the next. From there on its readings are in "
    "step again, so only the first two patches of the strip came out "
    "wrong.\n\n"
    + _slip_tail(),
    approved=False)

#: The mirror: a run of ONE patch, right before the last patch, which read
#: the paper.
M_STRIP_ONE_SLIPPED_EARLY = _m(
    "M-STRIP-ONE-SLIPPED-EARLY",
    "Part of strip {strip} was probably read one patch out of place",
    "{lead_line}Patch {first} of strip {strip} came out with the colour of "
    "the patch just after it on the chart, not with its own. It misses its "
    "own expected colour by {base} ΔE00, but the expected colour of the patch "
    "after it by only {best} ΔE00. The rest of the strip was read "
    "correctly.\n\n"
    "This usually happens when the instrument misses the change from one "
    "patch to the next just before the end of the strip, and then takes the "
    "white paper after the last patch for a patch of its own. So only the "
    "last two patches of the strip came out wrong.\n\n"
    + _slip_tail(),
    approved=False)

#: Patches read one patch early right up to the end of the strip, whose last
#: patch read the paper. M-STRIP-PART-SLIPPED-EARLY would say the readings
#: are "in step again" after the slip, and nothing comes after it.
M_STRIP_END_SLIPPED_EARLY = _m(
    "M-STRIP-END-SLIPPED-EARLY",
    "Part of strip {strip} was probably read one patch out of place",
    "{lead_line}Patches {first} to {last} of strip {strip} came out with the "
    "colours of the patches just after them on the chart, not with their "
    "own. On average they miss their own expected colours by {base} ΔE00, "
    "but the expected colour of the patch after each of them by only "
    "{best} ΔE00. The rest of the strip was read correctly.\n\n"
    "This usually happens when the instrument misses the change from one "
    "patch to the next near the start of these patches. Every reading after "
    "that is filed one place too early, and at the end the instrument takes "
    "the white paper after the last patch for a patch of its own, so the last "
    "patch of the strip gets the reading of the paper.\n\n"
    + _slip_tail(),
    approved=False)

#: THE SHIFT SCORE AT AN END (4.3.50, the patch finder study of 2026-11-19):
#: `slipped_strip.shift_at_an_end`, asked only when the rules above find
#: nothing. It scores the first (or last) two or three readings TOGETHER
#: against "moved one place, with the white paper first", so these words say
#: only that: they name no paper reading (the first one is not tested for
#: it), claim nothing about the rest of the strip, and name the other cause
#: that looks the same (a print far from its design). {first} to {last}: the
#: readings the score rests on, in strip order; {base} / {best}: their mean
#: ΔE00 against their own expected colours / against the colours one place
#: along (the paper for the end patch). Same buttons as every slip question.
M_STRIP_ENDS_SHIFTED_LATE = _m(
    "M-STRIP-ENDS-SHIFTED-LATE",
    "The start of strip {strip} was probably read one patch out of place",
    "As a group, the first readings of strip {strip}, patches {first} to "
    "{last}, match the colours one place earlier better than their own "
    "colours. For patch {first}, the colour one place earlier is the white "
    "paper in front of the strip; for each of the others, it is the patch "
    "just before it. {numbers_line}ChromIQ compared only these readings, so "
    "it cannot say whether the rest of the strip is in step.\n\n"
    "This usually happens when the instrument takes the white paper in front "
    "of the first patch for a patch of its own. The readings after it are "
    "then stored one patch too late, at least for a few patches.\n\n"
    "A print whose colours are far from the chart's design can look the "
    "same, for example a print much lighter than planned. If you read the "
    "strip again carefully and this question comes back, the print is the "
    "likely cause: then choose {keep}.\n\n"
    "You can switch these questions off in Preferences ▸ Measurement: the "
    "option is called “Warn me if a strip looks misaligned”. It also "
    "switches off the other questions about misaligned strips.\n\n"
    + _shift_tail(),
    approved=False)

#: The mirror at the strip's last patches: the white paper after the strip,
#: and the patch just after each of the others.
M_STRIP_ENDS_SHIFTED_EARLY = _m(
    "M-STRIP-ENDS-SHIFTED-EARLY",
    "The end of strip {strip} was probably read one patch out of place",
    "As a group, the last readings of strip {strip}, patches {first} to "
    "{last}, match the colours one place later better than their own "
    "colours. For patch {last}, the colour one place later is the white "
    "paper after the strip; for each of the others, it is the patch just "
    "after it. {numbers_line}ChromIQ compared only these readings, so it "
    "cannot say whether the rest of the strip is in step.\n\n"
    "This usually happens when the instrument takes the white paper after "
    "the last patch for a patch of its own. The readings before it are then "
    "stored one patch too early, at least for a few patches.\n\n"
    "A print whose colours are far from the chart's design can look the "
    "same, for example a print much lighter than planned. If you read the "
    "strip again carefully and this question comes back, the print is the "
    "likely cause: then choose {keep}.\n\n"
    "You can switch these questions off in Preferences ▸ Measurement: the "
    "option is called “Warn me if a strip looks misaligned”. It also "
    "switches off the other questions about misaligned strips.\n\n"
    + _shift_tail(),
    approved=False)

#: The shift score's one-reading finding (k = 1): the first (or last)
#: reading, as read, is light and nearly neutral like the paper (L* 85 or
#: more, chroma 12 or less) while it misses its own expected colour by 50
#: CIE76 or more. One reading cannot tell a shift from a patch that did not
#: print, so the words give both causes and how to tell them apart.
#: {first}: that patch; {base}: its ΔE00 from its own expected colour.
M_STRIP_END_PAPER_LATE = _m(
    "M-STRIP-END-PAPER-LATE",
    "The first reading of strip {strip} looks like the white paper",
    "Patch {first} of strip {strip} came out with a colour like the white "
    "paper, but its own expected colour is far from the paper: the reading "
    "misses it by {base} ΔE00. ChromIQ looked only at this one reading.\n\n"
    "There are two usual causes. The instrument may have taken the white "
    "paper in front of the first patch for a patch of its own; then the "
    "readings after it may be stored one patch too late. Or patch "
    "{first} did not print, for example because a nozzle is blocked or an "
    "ink ran out.\n\n"
    "Look at patch {first} on the printed chart. If it is white or very "
    "pale, the print is the cause: reading the strip again will not change "
    "that, so choose {keep}. If the patch printed well, choose "
    "{remeasure}.\n\n"
    "You can switch these questions off in Preferences ▸ Measurement: the "
    "option is called “Warn me if a strip looks misaligned”. It also "
    "switches off the other questions about misaligned strips.\n\n"
    + _shift_tail(),
    approved=False)

M_STRIP_END_PAPER_EARLY = _m(
    "M-STRIP-END-PAPER-EARLY",
    "The last reading of strip {strip} looks like the white paper",
    "Patch {last} of strip {strip} came out with a colour like the white "
    "paper, but its own expected colour is far from the paper: the reading "
    "misses it by {base} ΔE00. ChromIQ looked only at this one reading.\n\n"
    "There are two usual causes. The instrument may have taken the white "
    "paper after the last patch for a patch of its own; then the readings "
    "before it may be stored one patch too early. Or patch {last} did not "
    "print, for example because a nozzle is blocked or an ink ran out.\n\n"
    "Look at patch {last} on the printed chart. If it is white or very pale, "
    "the print is the cause: reading the strip again will not change that, "
    "so choose {keep}. If the patch printed well, choose {remeasure}.\n\n"
    "You can switch these questions off in Preferences ▸ Measurement: the "
    "option is called “Warn me if a strip looks misaligned”. It also "
    "switches off the other questions about misaligned strips.\n\n"
    + _shift_tail(),
    approved=False)

#: Two or three patches inside the strip, one patch late, where the patch
#: just before them was read twice ({twice}).
M_STRIP_MID_SLIPPED_LATE = _m(
    "M-STRIP-MID-SLIPPED-LATE",
    "Part of strip {strip} was probably read one patch out of place",
    "Patches {first} to {last} of strip {strip} came out with the colours of "
    "the patches just before them on the chart, not with their own. On "
    "average they miss their own expected colours by {base} ΔE00, but the "
    "expected colour of the patch before each of them by only {best} ΔE00. "
    "The rest of the strip was read correctly.\n\n"
    "This usually happens when the instrument reads one patch twice: the "
    "reading filed under patch {first} is almost the same as the reading of "
    "patch {twice} just before it. A little further along, the instrument "
    "misses the change from one patch to the next, and from there on its "
    "readings are in step again. So only the patches in between are filed "
    "one place too far along.\n\n"
    + _slip_tail(),
    approved=False)

#: Two or three patches inside the strip, one patch early, where the patch
#: just after them was read twice ({twice}).
M_STRIP_MID_SLIPPED_EARLY = _m(
    "M-STRIP-MID-SLIPPED-EARLY",
    "Part of strip {strip} was probably read one patch out of place",
    "Patches {first} to {last} of strip {strip} came out with the colours of "
    "the patches just after them on the chart, not with their own. On "
    "average they miss their own expected colours by {base} ΔE00, but the "
    "expected colour of the patch after each of them by only {best} ΔE00. "
    "The rest of the strip was read correctly.\n\n"
    "This usually happens when the instrument misses the change from one "
    "patch to the next near the start of these patches, so from there on "
    "each reading is filed one place too early. A little further along it "
    "reads one patch twice: the reading filed under patch {last} is almost "
    "the same as the reading of patch {twice} just after it. From there on "
    "its readings are in step again, so only the patches in between are "
    "filed one place too early.\n\n"
    + _slip_tail(),
    approved=False)

#: The same check, when the run it finds is the WHOLE strip: the engine's
#: own net judges with the chart's design colours and can miss it on a
#: verification sheet, which is judged against the profile's prediction
#: (agent 14's review). "The rest of the strip was read correctly" would be
#: untrue, and the net's own window names no patches and no ΔE00.
M_STRIP_WHOLE_SLIPPED_LATE = _m(
    "M-STRIP-WHOLE-SLIPPED-LATE",
    "Strip {strip} was probably read one patch out of place",
    "{lead_line}Patches {first} to {last} of strip {strip} came out with the "
    "colours of the patches just before them on the chart, not with their "
    "own. On average they miss their own expected colours by {base} ΔE00, "
    "but the expected colour of the patch before each of them by only "
    "{best} ΔE00. So the whole strip was read one patch late, and the colour "
    "of its last patch was not read at all.\n\n"
    "This usually happens when the instrument takes the white paper in front "
    "of the first patch for a patch of its own. Every reading after it is "
    "then filed one place too far along.\n\n"
    + _slip_tail(),
    approved=False)

M_STRIP_WHOLE_SLIPPED_EARLY = _m(
    "M-STRIP-WHOLE-SLIPPED-EARLY",
    "Strip {strip} was probably read one patch out of place",
    "{lead_line}Patches {first} to {last} of strip {strip} came out with the "
    "colours of the patches just after them on the chart, not with their "
    "own. On average they miss their own expected colours by {base} ΔE00, "
    "but the expected colour of the patch after each of them by only "
    "{best} ΔE00. So the whole strip was read one patch early, and the "
    "colour of its first patch was not read at all.\n\n"
    "This usually happens when the instrument misses the change from the "
    "first patch to the second. Every reading after it is then filed one "
    "place too early.\n\n"
    + _slip_tail(),
    approved=False)

#: The engine's own net (#50) also finds a whole strip TWO patches out (it
#: tries shifts of one and two). Until 4.3.11 that raised the net's own
#: window, in CIE76 figures called "ΔE", naming no patch, and saying the
#: last patch read the paper whichever way the strip slipped (agent 35).
M_STRIP_WHOLE_SLIPPED_TWO_LATE = _m(
    "M-STRIP-WHOLE-SLIPPED-TWO-LATE",
    "Strip {strip} was probably read two patches out of place",
    "{lead_line}Patches {first} to {last} of strip {strip} came out with the "
    "colours of the patches two places before them on the chart, not with "
    "their own. On average they miss their own expected colours by {base} "
    "ΔE00, but the expected colour of the patch two places before each of "
    "them by only {best} ΔE00. So the whole strip was read two patches late: "
    "its first two patches hold readings of what lies in front of the strip, "
    "and the colours of its last two patches were not read at all.\n\n"
    "This usually happens when the instrument takes the white paper in front "
    "of the first patch, or the edge of the sheet, for patches of their own. "
    "Every reading after them is then filed two places too far along.\n\n"
    + _slip_tail(),
    approved=False)

M_STRIP_WHOLE_SLIPPED_TWO_EARLY = _m(
    "M-STRIP-WHOLE-SLIPPED-TWO-EARLY",
    "Strip {strip} was probably read two patches out of place",
    "{lead_line}Patches {first} to {last} of strip {strip} came out with the "
    "colours of the patches two places after them on the chart, not with "
    "their own. On average they miss their own expected colours by {base} "
    "ΔE00, but the expected colour of the patch two places after each of "
    "them by only {best} ΔE00. So the whole strip was read two patches "
    "early: the colours of its first two patches were not read at all, and "
    "its last two patches hold readings of what lies after the strip.\n\n"
    "This usually happens when the instrument misses the changes between the "
    "first few patches. Every reading after them is then filed two places "
    "too early.\n\n"
    + _slip_tail(),
    approved=False)

#: A strip FILED BACK TO FRONT (agent 14's review, approved by Basti
#: 2026-10-22): the engine files a strip in the direction its colours fit
#: best, and one that slipped by a patch can fit the wrong direction better.
#: Seen on screen (all 13 patches of a slipped strip 36 stored reversed) and
#: in #210's own data (strip 13 of Chart-192-Patches-new).
M_STRIP_REVERSED = _m(
    "M-STRIP-REVERSED",
    "Strip {strip} was probably filed back to front",
    "The readings of strip {strip} fit its patches far better when they are "
    "taken the other way round, from its last patch back to its first. "
    "{lead_line}On average, patches {first} to {last} miss their own expected "
    "colours by {base} ΔE00. Taken the other way round, so that the reading "
    "of the strip's first patch is compared with the expected colour of its "
    "last patch, the reading of its second patch with the patch before the "
    "last, and so on, they miss by only {best} ΔE00. {shift_line}So the "
    "readings of this strip were probably filed in the "
    "wrong order: patches {first} to {last} hold the readings of other "
    "patches of the strip, not their own.{middle_line}\n\n"
    "A strip can be read in either direction, and the reader decides from "
    "its colours which way round to file it. That decision can go wrong: "
    "when the reading slips by one or two patches on the way, for example "
    "because the instrument took the white paper in front of the first "
    "patch for a patch, or when this strip, read the other way round, looks "
    "much like another strip of the chart. And with “Bidirectional disabled "
    "(-B)” the reader always files a strip as if it had been read from its "
    "first patch to its last, so a strip read from the other end is filed "
    "back to front without a warning. Whatever the cause, what ChromIQ "
    "found is the same: this strip matches the chart far better turned "
    "round.\n\n"
    + _slip_tail(),
    approved=False)

#: R2 (4.3.39; jctay, forum 150222 / 150236): the same question with a fourth
#: answer, "Turn this strip round", shown instead of M-STRIP-REVERSED when the
#: strip is filed back to front IN STEP (no slip: turning it round puts every
#: reading on its own patch) and the engine can turn it ({"cmd":"turn"}). On
#: the tester's chart re-measuring came back back to front seven times; the
#: helper's own fix (R1) removes that loop on his chart, the button is for
#: the cases left. The readings are turned only on the person's click.
M_STRIP_REVERSED_TURN = _m(
    "M-STRIP-REVERSED-TURN",
    "Strip {strip} was probably filed back to front",
    "The readings of strip {strip} fit its patches far better when they are "
    "taken the other way round, from its last patch back to its first. "
    "{lead_line}On average, patches {first} to {last} miss their own expected "
    "colours by {base} ΔE00. Taken the other way round, so that the reading "
    "of the strip's first patch is compared with the expected colour of its "
    "last patch, the reading of its second patch with the patch before the "
    "last, and so on, they miss by only {best} ΔE00. So the readings of this "
    "strip were probably filed in the wrong order: patches {first} to {last} "
    "hold the readings of other patches of the strip, not their own."
    "{middle_line}\n\n"
    "A strip can be read in either direction, and the reader decides from "
    "its colours which way round to file it. That decision can go wrong, for "
    "example when this strip, read the other way round, looks much like "
    "another strip of the chart. And with “Bidirectional disabled (-B)” the "
    "reader always files a strip as if it had been read from its first patch "
    "to its last, so a strip read from the other end is filed back to front "
    "without a warning. Whatever the cause, what ChromIQ found is the same: "
    "this strip matches the chart far better turned round.\n\n"
    "Readings filed under the wrong patch would make the profile, or a "
    "verification report, wrong for those colours, so it is best not to "
    "keep this strip as it is. Nothing else is affected: your other strips "
    "and everything read so far are saved.\n\n"
    "{remeasure}: go back to strip {strip} and read it again (recommended). "
    "Put the instrument down on the white paper before the first patch, and "
    "if it gives a short beep when it is ready, wait for it. Then move in one "
    "smooth movement at an even speed until it is on the white paper after "
    "the last patch.\n"
    "{turn}: keep these readings, but turn them round, so that the reading "
    "taken last goes to the first patch, and save them in that order. Nothing "
    "is read again, and ChromIQ then checks the strip as if it had been read "
    "that way round. Choose this when the same question comes back after you "
    "have read the strip again, or when you are sure you read the whole strip "
    "in one smooth movement and only the order is wrong.\n"
    "{keep}: keep this reading as it is. Closing this window does the same.\n"
    "{stop}: stop measuring for now.",
    approved=False)

#: R2: the Measure log's line once the engine has turned a strip round.
M_STRIP_TURNED = _m(
    "M-STRIP-TURNED",
    "Strip {strip} turned round",
    "Strip {strip}: as you asked, its readings were turned round and saved in "
    "that order. The reading taken last now belongs to the strip's first "
    "patch. Nothing was read again.",
    approved=False)

#: The same finding in the Measurement Report, beside its Worst patches table
#: and under its Report Results, one paragraph per strip
#: (`report["shifted_strips"]`). {first}/{last}, {base}/{best} and
#: {lead_line} as in the questions above, against the report's reference.
M_REPORT_STRIP_SHIFTED_LATE = _m(
    "M-REPORT-STRIP-SHIFTED-LATE",
    "Strip {strip} looks shifted by one patch",
    "{lead_line}The readings of patches {first} to {last} match the expected "
    "colours of the patches just before them on the chart far better than "
    "their own: {best} ΔE00 against {base} ΔE00 on average. The instrument "
    "probably slipped by one patch while this strip was read, so these "
    "readings were filed under the wrong patches. Their large ΔE00 values "
    "come from that, not from the printer or the profile, and they pull the "
    "figures of this measurement up. Read strip {strip} again and make the "
    "report again.",
    approved=False)

M_REPORT_STRIP_SHIFTED_EARLY = _m(
    "M-REPORT-STRIP-SHIFTED-EARLY",
    "Strip {strip} looks shifted by one patch",
    "{lead_line}The readings of patches {first} to {last} match the expected "
    "colours of the patches just after them on the chart far better than "
    "their own: {best} ΔE00 against {base} ΔE00 on average. The instrument "
    "probably slipped by one patch while this strip was read, so these "
    "readings were filed under the wrong patches. Their large ΔE00 values "
    "come from that, not from the printer or the profile, and they pull the "
    "figures of this measurement up. Read strip {strip} again and make the "
    "report again.",
    approved=False)

#: The report's paragraph when the run is ONE patch (a short slip at an end
#: of the strip, next to the patch that read the paper): "patches {first} to
#: {last}" and "on average" would be wrong for one patch.
M_REPORT_PATCH_SHIFTED_LATE = _m(
    "M-REPORT-PATCH-SHIFTED-LATE",
    "Strip {strip} looks shifted by one patch",
    "{lead_line}The reading of patch {first} matches the expected colour of "
    "the patch just before it on the chart far better than its own: {best} "
    "ΔE00 against {base} ΔE00. The instrument probably slipped by one patch "
    "while this strip was read, so this reading was filed under the wrong "
    "patch. The large ΔE00 values of these two patches come from that, not "
    "from the printer or the profile, and they pull the figures of this "
    "measurement up. Read strip {strip} again and make the report again.",
    approved=False)

# --- 4.3.10 (Basti, 2026-10-23): the evenness rows ask for the patch block's
# SPREAD across the page in each direction instead of its area share. The
# report's reason (one page, several pages), its two "not counted" notes, and
# the presets window's line. {w} and {h} are the shares of the page's width
# and height the patches reach across, {k} and {c} the floor, all in percent
# (`measurement_report.EVENNESS_MIN_PAGE_SPAN`).
_EVENNESS_SPREAD_ONE = (
    "the patches on page {p} of the measured chart reach across {w} % of the "
    "page's width and {h} % of its height; to compare the nine areas of a "
    "page, the patches need to reach across at least {k} % of the width and "
    "at least {k} % of the height, so that the nine areas lie spread over the "
    "whole page")
_EVENNESS_SPREAD_MANY = (
    "the patches on pages {p} of the measured chart do not reach far enough "
    "across their page: on the page where they reach furthest, they reach "
    "across {w} % of its width and {h} % of its height; to compare the nine "
    "areas of a page, the patches need to reach across at least {k} % of the "
    "width and at least {k} % of the height, so that the nine areas lie "
    "spread over the whole page")
_EVENNESS_SPREAD_LEFT_ONE = (
    "The patches on page {p} reach across {w} % of the page's width and {h} % "
    "of its height. At least {k} % is needed in both directions, so this "
    "page is not counted.")
_EVENNESS_SPREAD_LEFT_MANY = (
    "The patches on pages {p} do not reach across at least {k} % of their "
    "page's width and at least {k} % of its height, so they are not counted.")
_EVENNESS_SPREAD_PRESET = (
    "On no page of this chart with at least {k} strips and {k} rows do the "
    "patches reach across at least {c} % of the page's width and at least "
    "{c} % of its height, so the nine areas of a page would not lie spread "
    "over the whole page.")
M_REPORT_EVENNESS_SPREAD = _m(
    "M-REPORT-EVENNESS-SPREAD",
    "Evenness: the patches do not reach far enough across the page",
    "\n".join((_EVENNESS_SPREAD_ONE, _EVENNESS_SPREAD_MANY,
               _EVENNESS_SPREAD_LEFT_ONE, _EVENNESS_SPREAD_LEFT_MANY,
               _EVENNESS_SPREAD_PRESET)),
    approved=False)

# --- 4.3.10 (Basti, 2026-10-23): the grey rows of a FROM PROFILE GAMUT chart
# space their steps from the chart's darkest to its lightest NEUTRAL AIM
# (`measurement_report.pick_even_grey_steps`), not from its black to its white
# as the old sentence said.
_NEUTRAL_AIMS_BUNCHED = (
    "the neutral aims of the measured chart are bunched together: none lies "
    "within {tol} of the lightness L* {level}, and {n} steps are needed, "
    "spaced roughly evenly from the darkest to the lightest neutral aim on "
    "the chart")
M_REPORT_NEUTRAL_AIMS_BUNCHED = _m(
    "M-REPORT-NEUTRAL-AIMS-BUNCHED",
    "Grey balance: the neutral aims are bunched together",
    _NEUTRAL_AIMS_BUNCHED,
    approved=False)

M_REPORT_PATCH_SHIFTED_EARLY = _m(
    "M-REPORT-PATCH-SHIFTED-EARLY",
    "Strip {strip} looks shifted by one patch",
    "{lead_line}The reading of patch {first} matches the expected colour of "
    "the patch just after it on the chart far better than its own: {best} "
    "ΔE00 against {base} ΔE00. The instrument probably slipped by one patch "
    "while this strip was read, so this reading was filed under the wrong "
    "patch. The large ΔE00 values of these two patches come from that, not "
    "from the printer or the profile, and they pull the figures of this "
    "measurement up. Read strip {strip} again and make the report again.",
    approved=False)

M_REPORT_STRIP_REVERSED = _m(
    "M-REPORT-STRIP-REVERSED",
    "Strip {strip} looks filed back to front",
    "The readings of strip {strip} match its patches far better when they "
    "are taken the other way round, from its last patch back to its first. "
    "{lead_line}For patches {first} to {last} that is {best} ΔE00 against "
    "{base} ΔE00 on average. Taken the other way round means that the "
    "reading of the strip's first patch is compared with the expected colour "
    "of its last patch, the reading of its second patch with the patch "
    "before the last, and so on (where the reading also slipped by one "
    "patch, with the patch beside that place). The strip was probably filed "
    "in the wrong direction (this can happen when a reading slips by one "
    "patch), so patches {first} to {last} hold the readings of other patches "
    "of the strip, not their own. Only a patch in the middle of the strip can "
    "still hold its own reading. The large ΔE00 values of these patches come "
    "from that, not from the printer or the profile, and they pull the "
    "figures of this measurement up. Read strip {strip} again and make the "
    "report again.",
    approved=False)


# --- PROPOSED: the pause between pages (jctay 149802, Basti 2026-10-23) -----
#: Preferences ▸ Measurement ▸ "Pause after each page so I can check it" (off
#: by default). After a strip is read and the next strip to read is on another
#: page, the reading engine holds and the Measure tab shows this, in a panel
#: beside the chart preview (not a window: the preview must stay readable, the
#: page just finished is what the user is checking). {continue} is the
#: Continue button's own label. The paragraph about the button is added only
#: when the engine says the instrument's button can answer (i1Pro, i1Pro 2,
#: i1Pro 3 and 3 Plus, ColorMunki).
M_PAGE_PAUSE = _m(
    "M-PAGE-PAUSE",
    "Page {page} of {pages} is done: next comes page {next_page}",
    "Before you go on, look over page {page} in the preview: a patch with a "
    "red outline has a reading that looks wrong. To read a strip again, click "
    "it in the preview or click “{reread}”. Then put page {next_page} under "
    "the instrument and click “{continue}”. The next strip to read is strip "
    "{target}.",
    approved=False)

#: The same moment after the last strip of the chart, or after the read that
#: completed it. "Continue" then lets the measurement go on exactly as without
#: the pause: once every patch has a reading the window that finishes the
#: measurement ("All Strips Read") opens, which is where the choice how to
#: finish is made. This panel asks nothing, so there is no second question.
M_PAGE_PAUSE_END = _m(
    "M-PAGE-PAUSE-END",
    "That was the last strip of the chart",
    "Before the measurement is finished, look over the chart in the preview: "
    "a patch with a red outline has a reading that looks wrong. To read a "
    "strip again, click it in the preview or click “{reread}”. When "
    "everything looks right, click “{continue}”, and ChromIQ finishes the "
    "measurement as it always does.",
    approved=False)

#: Added to M-PAGE-PAUSE-END on a chart of more than one page.
M_PAGE_PAUSE_OTHER_PAGES = _m(
    "M-PAGE-PAUSE-OTHER-PAGES",
    "The other pages",
    "This chart has {pages} pages: the buttons under the preview turn them.",
    approved=False)

#: Added when the connected instrument's button can continue (the engine's
#: "held" event says so). The press is reported by the engine only while it
#: holds, outside any scan, so it can never start the next strip; a press
#: within 0.3 s of the panel appearing is ignored (the end of the last scan).
#: The panel shows the body only; the headline names it in §M.
M_PAGE_PAUSE_BUTTON = _m(
    "M-PAGE-PAUSE-BUTTON",
    "You can also use the button on your instrument",
    "Instead of clicking “{continue}”, you can press the button on your "
    "instrument once. That press only continues: it never starts reading a "
    "strip.",
    approved=False)

#: The ⓘ beside the pause's headline: the whole of it, in plain words. The
#: note itself stays short: it lies over the chart preview for a few seconds,
#: and the page under it is what the user checks.
M_PAGE_PAUSE_HELP = _m(
    "M-PAGE-PAUSE-HELP",
    "Why ChromIQ stops here",
    "You switched on “Pause after each page so I can check it” in "
    "Preferences ▸ Measurement, so ChromIQ stops after the last strip of each "
    "page and after the last strip of the chart. While it waits, nothing is "
    "read: the instrument is not ready for the next strip.\n\n"
    "Look over the page: the preview still shows it. A patch "
    "with a red outline has a reading that looks wrong. With “Each patch "
    "shows: Expected & measured (split)” you can compare every patch with the "
    "colour it should have. The list in this note names the strips of the "
    "page that are worth a second look.\n\n"
    "To read a strip again, click it in the preview, or click the Re-read "
    "button, which offers the first strip worth a look. Read it as always. "
    "Once it has been read, ChromIQ stops here again, so you can check "
    "it.\n\n"
    "When the page looks right, put the next page under the instrument and "
    "click Continue. With an i1Pro, i1Pro 2, i1Pro 3 or ColorMunki you can "
    "instead press the button on the instrument once. That press only "
    "continues: it never starts reading a strip, so the next strip is read "
    "with the next press, as always. Return and the space bar continue "
    "too.\n\n"
    "This note fades away once there has been time to read it (between 8 "
    "and 30 seconds, depending on how much it says), or as soon as you click "
    "somewhere or press a key. The measurement goes on waiting until you "
    "continue.\n\n"
    "Stop works as it always does: it asks whether to keep what you have "
    "measured. To measure without these pauses, or without this note, "
    "change the two options in Preferences ▸ Measurement.",
    approved=False)

#: What ChromIQ knows about the page just finished, under the pause's text.
#: One line per strip worth a second look; the first line when there is none.
_PAUSE_NOTHING = ("Nothing on page {page} is marked: no patch has a red "
                  "outline, and you kept no strip of this page that ChromIQ "
                  "asked you about.")
_PAUSE_LOOK = "Worth a second look on page {page}:"
_PAUSE_RED_ONE = "Strip {strip}: 1 patch with a red outline ({locs})"
_PAUSE_RED = "Strip {strip}: {n} patches with a red outline ({locs})"
_PAUSE_KEPT_SLIP = ("Strip {strip}: ChromIQ asked whether it was read out of "
                    "step, and you kept it")
_PAUSE_KEPT_TWICE = ("Strip {strip}: ChromIQ asked whether it was read twice, "
                     "and you kept it")
M_PAGE_PAUSE_FOUND = _m(
    "M-PAGE-PAUSE-FOUND",
    "On this page",
    "\n".join((_PAUSE_NOTHING, _PAUSE_LOOK, _PAUSE_RED_ONE, _PAUSE_RED,
               _PAUSE_KEPT_SLIP, _PAUSE_KEPT_TWICE)),
    approved=False)

#: The panel's buttons, its log lines and the Re-read button's tooltip.
_PAUSE_CONTINUE_PAGE = "Continue with page {page}"
_PAUSE_CONTINUE = "Continue"
_PAUSE_REREAD = "Re-read strip {strip}"
_PAUSE_REREAD_TIP = ("Gets strip {strip} ready to be read again. To read a "
                     "different strip, click it in the preview instead.")
_PAUSE_LOG_PAGE = ("Paused after strip {strip}: page {page} is done, next "
                   "comes page {next_page}.")
_PAUSE_LOG_END = "Paused after strip {strip}, the last strip of the chart."
M_PAGE_PAUSE_CONTROLS = _m(
    "M-PAGE-PAUSE-CONTROLS",
    "The pause between pages: buttons and log",
    "\n".join((_PAUSE_CONTINUE_PAGE, _PAUSE_CONTINUE, _PAUSE_REREAD,
               _PAUSE_REREAD_TIP, _PAUSE_LOG_PAGE, _PAUSE_LOG_END)),
    approved=False)

# --- PROPOSED: the instrument's button shortcuts (Basti 2026-10-25) --------
#: The Measure tab's status line after a double or triple press of the
#: instrument's button (Preferences ▸ Measurement ▸ "Instrument button
#: shortcuts", jctay forum 149841). {press} is "Double press" or "Triple
#: press"; {label} is the strip or patch the reader is on NOW, named once the
#: engine has moved there, so the line says what really happened.
_GESTURE_BACK_STRIP = "{press}: back to strip {label}"
_GESTURE_FORWARD_STRIP = "{press}: on to strip {label}"
_GESTURE_NEXT_STRIP = "{press}: on to strip {label}, the next one not yet read"
_GESTURE_BACK_PATCH = "{press}: back to patch {label}"
_GESTURE_FORWARD_PATCH = "{press}: on to patch {label}"
_GESTURE_NEXT_PATCH = "{press}: on to patch {label}, the next one not yet read"
_GESTURE_PAUSED_STRIP = ("{press}: paused at strip {label}. Nothing is read "
                         "while ChromIQ waits. To go on, press the button on "
                         "your instrument once, or press Return.")
_GESTURE_PAUSED_PATCH = ("{press}: paused at patch {label}. Nothing is read "
                         "while ChromIQ waits. To go on, press the button on "
                         "your instrument once, or press Return.")
_GESTURE_GOING_ON = "Measuring goes on."
_GESTURE_AT_WINDOW = ("{press}: ChromIQ is already waiting for your answer in "
                      "the open window, so there is nothing to pause.")
#: ...and the page-pause note's sentence on them, with the user's own choices
#: (only while the shortcuts are on; off, the note is as before).
_GESTURE_PAUSE_DOUBLE_BACK = 'A double press of the button goes back one strip.'
_GESTURE_PAUSE_DOUBLE_FORWARD = 'A double press of the button moves on one strip.'
_GESTURE_PAUSE_DOUBLE_NEXT = 'A double press of the button goes to the next strip not yet read.'
_GESTURE_PAUSE_DOUBLE_PAUSE = 'A double press of the button continues, just like one press.'
_GESTURE_PAUSE_TRIPLE_BACK = 'A triple press of the button goes back one strip.'
_GESTURE_PAUSE_TRIPLE_FORWARD = 'A triple press of the button moves on one strip.'
_GESTURE_PAUSE_TRIPLE_NEXT = 'A triple press of the button goes to the next strip not yet read.'
_GESTURE_PAUSE_TRIPLE_PAUSE = 'A triple press of the button continues, just like one press.'
_GESTURE_PAUSE_LINES = {
    (2, 'back'): _GESTURE_PAUSE_DOUBLE_BACK,
    (2, 'forward'): _GESTURE_PAUSE_DOUBLE_FORWARD,
    (2, 'next_unread'): _GESTURE_PAUSE_DOUBLE_NEXT,
    (2, 'pause'): _GESTURE_PAUSE_DOUBLE_PAUSE,
    (3, 'back'): _GESTURE_PAUSE_TRIPLE_BACK,
    (3, 'forward'): _GESTURE_PAUSE_TRIPLE_FORWARD,
    (3, 'next_unread'): _GESTURE_PAUSE_TRIPLE_NEXT,
    (3, 'pause'): _GESTURE_PAUSE_TRIPLE_PAUSE,
}
M_GESTURE_STATUS = _m(
    "M-GESTURE-STATUS",
    "The instrument's button shortcuts: the status line",
    "\n".join((_GESTURE_BACK_STRIP, _GESTURE_FORWARD_STRIP,
               _GESTURE_NEXT_STRIP, _GESTURE_BACK_PATCH,
               _GESTURE_FORWARD_PATCH, _GESTURE_NEXT_PATCH,
               _GESTURE_PAUSED_STRIP, _GESTURE_PAUSED_PATCH,
               _GESTURE_GOING_ON, _GESTURE_AT_WINDOW)
              + tuple(_GESTURE_PAUSE_LINES.values())),
    approved=False)


# --- PROPOSED: the new profile engine (Preferences > Beta), 2026-11-10 -----
#: Shown when a build with the new profile engine went to colprof because
#: colprof could not give the engine its reference rendering: as an [INFO]
#: line in the Build Profile log when it happens, and as a window when that
#: build has ended. {reason} is what the colprof run reported.
M_BUILD_ENGINE_FALLBACK = _m(
    "M-BUILD-ENGINE-FALLBACK",
    "Built with ArgyllCMS colprof instead of the new profile engine",
    "The new profile engine could not be used for this build.\n\n"
    "The engine runs ArgyllCMS colprof once in the background to learn the "
    "colour rendering it has to match, and this time that run did not "
    "succeed:\n{reason}\n\n"
    "Without it the engine would have to guess, so ChromIQ does not let it. "
    "ChromIQ builds this profile with ArgyllCMS colprof instead, exactly as "
    "it does with the new profile engine switched off. Your measurement is "
    "untouched, and you do not have to do anything now.\n\n"
    "If you see this every time you build a profile, please check the "
    "ArgyllCMS folder in Preferences.",
    approved=False)
#: Asked when the app is closed while the new profile engine is building.
M_QUIT_DURING_BUILD = _m(
    "M-QUIT-DURING-BUILD",
    "A profile is still being built",
    "ChromIQ is still building a profile. If you quit now, the build stops "
    "and the profile it was making is not saved.\n\n"
    "Your measurement is not affected, and you can build the profile again "
    "at any time. If this run already had a profile, you find it in the "
    "run's “old” folder.\n\n"
    "Would you like to keep building, or quit anyway?",
    approved=False)


# --- PROPOSED: the i1Pro 2 lights (Preferences > Beta) may still be on -------
#: 2026-11-13. A precaution the owner asked for: ArgyllCMS's notes say a light
#: pattern that is still running can disturb the instrument's EEPROM read at
#: start-up, and a helper that crashed or was killed while the white light was
#: on could not switch it off. Asked at Start, before anything is connected,
#: only with the option on, only for a chart of the i1Pro family, and only
#: while core/i1pro2_lights_marker.py's marker says the last such session did
#: not end cleanly. Continue removes the marker; Cancel keeps it and starts
#: nothing. Shown by `TabMeasure._i1pro2_lights_left_on_window`.
M_I1PRO2_LIGHTS_LEFT_ON = _m(
    "M-I1PRO2-LIGHTS-LEFT-ON",
    "Please unplug the i1Pro 2 and plug it in again",
    "Your last measurement with the i1Pro 2 ended unexpectedly, before "
    "ChromIQ could switch the instrument's lights off. This can happen when "
    "ChromIQ, or the ChromIQ chart-reading engine that measures for it, "
    "stops suddenly, for example after a crash. So the white light on the "
    "instrument may still be on.\n\n"
    "ArgyllCMS, which ChromIQ measures with, notes that the instrument's "
    "lights can disturb the instrument while it starts up if they are still "
    "switched on. To be on the safe side, please restart the instrument "
    "before measuring:\n\n"
    "•  unplug the instrument's USB cable;\n"
    "•  wait a few seconds;\n"
    "•  plug it in again.\n\n"
    "Then press “Continue” and the measurement starts as usual. If you are "
    "measuring with a different instrument this time, you can simply press "
    "“Continue”.\n\n"
    "If you would rather not measure now, press “Cancel”. Nothing has been "
    "changed, and ChromIQ will ask again the next time you start a "
    "measurement.\n\n"
    "This window belongs to the beta option for the i1Pro 2's lights in "
    "Preferences, on the Beta tab.",
    approved=False)


# --- PROPOSED: the instrument refused the "Spectral filter type (-F)" choice --
#: 4.3.45 (dpreview #349, an i1Pro 2 also sold as ES-2000): with the row on,
#: chartread printed "Setting requested filter not supported by instrument"
#: (ArgyllCMS 3.5.0 spectro/chartread.c:705; the helper prints the same) and
#: exited, and the Measure tab went back to Start with nothing on screen.
#: Shown by `TabMeasure._filter_refused_window` when the read ends that way
#: (`MeasureManager.filter_refused`). {setting} is the row's entry as the list
#: shows it, {start} the Start button's own text. Not greyed: the row means
#: something on the instruments that accept it (the owner's rule).
M_FILTER_REFUSED = _m(
    "M-FILTER-REFUSED",
    "The instrument does not accept this filter choice",
    "The measurement did not start. On the Measure tab, “Spectral filter "
    "type (-F)” is switched on and set to “{setting}”, and the instrument "
    "you have connected does not accept that choice. ArgyllCMS, which "
    "ChromIQ measures with, reported: “Setting requested filter not "
    "supported by instrument”.\n\n"
    "In ArgyllCMS 3.5.0, some instruments accept no filter choice at all, "
    "not even “M0: no filter (lamp as it is)”. The i1Pro 2 (also sold as "
    "ES-2000) and the ColorMunki are among them: they always measure in "
    "their normal mode, which on the i1Pro 2 is M0, the instrument's own "
    "lamp without a filter. Other instruments accept only some of the "
    "choices: the i1Pro 3, for example, accepts “M3: polarising filter” "
    "only when it has a polariser fitted.\n\n"
    "What to do: switch “Spectral filter type (-F)” off (the option is in "
    "Manual mode), then press “{start}” again. The instrument then measures "
    "in its normal mode; on an i1Pro 2 the measurement is M0. If your "
    "instrument accepts other choices, you can choose one of those "
    "instead.\n\n"
    "Nothing has been measured or changed.",
    approved=False)


# --- PROPOSED: the X-Rite i1Pro 2 dual scan (Preferences > Beta, 2026-11-18)
#: `workflow/dual_scan/session.py` decides which applies; the Measure tab
#: shows them. Every one is §M-PROPOSED, shown in the Beta while awaiting
#: review. {reason} is a sentence of `workflow/dual_scan/reasons.REASONS`.

#: M-FILTER-REFUSED's variant for an i1Pro 2 when the dual scan could give
#: M1 / M2 but is switched off.
M_DUAL_FILTER_OFF = _m(
    "M-DUAL-FILTER-OFF",
    "The i1Pro 2 gives M1 and M2 only with a dual scan",
    "The measurement did not start. On the Measure tab, “Spectral filter "
    "type (-F)” is set to “{setting}”, and the i1Pro 2 reads M0 in a single "
    "scan: it has no filter that ArgyllCMS could switch.\n\n"
    "The i1Pro 2 can also give M1 and M2 with a dual scan: each strip is "
    "read twice, first with the lamp and then with the instrument's UV "
    "light, and ChromIQ works out M1 and M2 from the two passes. To use it, "
    "switch on “{option}” in {where}, then press “{start}” again: ChromIQ "
    "asks you to calibrate, and the calibration then reads the white tile "
    "with the UV light as well.\n\n"
    "Or choose “M0: no filter (lamp as it is)”, or switch the row off, to "
    "measure M0 now.\n\n"
    "Nothing has been measured or changed.",
    approved=False)

#: The dual scan is on and the row asks for the polariser or the D65 filter.
M_DUAL_FILTER_NOT_DUAL = _m(
    "M-DUAL-FILTER-NOT-DUAL",
    "The i1Pro 2 has no polarising filter and no D65 mode",
    "The measurement did not start. “Spectral filter type (-F)” is set to "
    "“{setting}”, and the i1Pro 2 has neither. With the dual scan, which is "
    "switched on in Preferences > Beta, it gives M0, M1 and M2: choose one "
    "of those in the row (or switch the row off for M0), then press "
    "“{start}” again.\n\n"
    "Nothing has been measured or changed.",
    approved=False)

#: The Measure tab before START, while the dual scan applies.
M_DUAL_BEFORE_START = _m(
    "M-DUAL-BEFORE-START",
    "Dual scan (beta, first try): each strip is read twice, on the ruler",
    "First as usual with the lamp, then once more over the same strip with "
    "the UV light, without lifting the instrument. "
    "From the two passes ChromIQ works out M1 and M2 besides M0, and the "
    "profile is made from {chosen}. This needs the ruler (the guide the "
    "i1Pro 2 slides along): without it only M0 is measured. Not yet tried "
    "on a real instrument; M1 and M2 are calculated.",
    approved=False)

#: Shown in the calibration window and under the chart while the dual
#: calibration reads the tile with the UV light (safety review S5), until
#: the helper's cal_done.
M_DUAL_CAL_TILE = _m(
    "M-DUAL-CAL-TILE",
    "Keep the instrument on its white tile",
    "Keep the instrument on its white tile: ChromIQ is now reading the tile "
    "with the UV light as well. This takes a few seconds; ChromIQ tells you "
    "when you can lift it.",
    approved=False)

#: In "Calibration Complete" after a dual calibration.
M_DUAL_CAL_DONE = _m(
    "M-DUAL-CAL-DONE",
    "Dual scan: the white tile was read with the UV light too",
    "The white tile was read with the lamp and with the UV light. You can "
    "lift the instrument now.",
    approved=False)

#: In "Calibration Complete" when the dual calibration gave no M1 / M2.
M_DUAL_CAL_REFUSED = _m(
    "M-DUAL-CAL-REFUSED",
    "M1 and M2 cannot be worked out from this calibration",
    "{reason}\n\n"
    "You can lift the instrument now. To keep M1 and M2, calibrate again "
    "(press K or the Calibrate button) before the next strip. If you read a "
    "strip with this calibration, ChromIQ does not keep it the first time "
    "and asks you once more to calibrate; if you then read it again without "
    "calibrating, ChromIQ keeps it and goes on with M0 only.",
    approved=False)

#: Above the chart while the first pass of a strip is due.
M_DUAL_PASS_ONE = _m(
    "M-DUAL-PASS-ONE",
    "Strip {strip}, pass 1 of 2 (lamp)",
    "Read strip {strip} as usual. ChromIQ then asks for its second pass, "
    "with the UV light.",
    approved=False)

#: Above the chart while the second pass of a strip is due.
M_DUAL_PASS_TWO = _m(
    "M-DUAL-PASS-TWO",
    "Strip {strip}, pass 2 of 2 (UV light)",
    "Now read strip {strip} once more, without lifting the instrument off "
    "the ruler: from the white paper before the first patch to the white "
    "paper after the last, at an even speed, in either direction. This time "
    "the instrument reads with its UV light.",
    approved=False)

#: The same, when ArgyllCMS did not recognise the first pass. 4.3.52
#: (pharmacist, thread 17593): its own headline, so the status line says at
#: once that pass 1 failed (the tab also plays "Strip read failed" then).
M_DUAL_PASS_TWO_UNREAD = _m(
    "M-DUAL-PASS-TWO-UNREAD",
    "Strip {strip}: pass 1 did not read. Read pass 2 anyway",
    "The first pass of this strip did not read. Read the second pass anyway "
    "(it closes the strip), then both passes of strip {strip} again.",
    approved=False)

#: 4.3.58 (item 17, approved as a direction by Basti, 23 Nov 2026): replaces
#: M-DUAL-PASS-TWO-UNREAD. A refused first pass asks for no second pass: one
#: press in place closes the instrument's ruler stream (the only recorded
#: form, chromiq_dualdev.c), then pass 1 of the same strip again, with no
#: "Strip Read Failed" window.
#: Reworded 2026-11-29 (Nelson's 4.3.72 log): says plainly that the
#: instrument is WAITING, not stuck, and that one press lets it go on.
M_DUAL_PASS_ONE_REFUSED = _m(
    "M-DUAL-PASS-ONE-REFUSED",
    "Strip {strip}: pass 1 did not read. The instrument is waiting: press its button once, then read pass 1 again",
    "The first pass of strip {strip} did not read, so ChromIQ does not ask for "
    "its second pass. Do not read the second pass. The instrument is not stuck: "
    "it is waiting for one press of its button, and that press lets it go on. "
    "Leave it where it is and press the button once, briefly. ChromIQ uses "
    "nothing from that press. Then read pass 1 of strip {strip} again, as usual. "
    "Its second pass follows as always.",
    approved=False)

#: 4.3.72 (helper 2026-11-29a; a tester's i1Pro 2 lost its connection twice when
#: a measurement was stopped during this wait): Stop or End measurement while a
#: dual strip waits for its press. The instrument's ruler stream is open and only
#: that press closes it, so the engine keeps the request until the press and
#: acts on it then (chromiq_dualdev.c cq_dd_strip). {seconds}: how long it waits.
M_DUAL_PRESS_TO_END = _m(
    "M-DUAL-PRESS-TO-END",
    "Strip {strip}: press the instrument's button once, then ChromIQ does what you asked",
    "The instrument is still in the middle of strip {strip}, and only one press "
    "of its button finishes it. Leave the instrument where it is and press its "
    "button once, briefly. ChromIQ uses nothing from that press, and then does "
    "what you asked. If there is no press within {seconds} seconds, ChromIQ "
    "ends the measurement anyway, and the instrument then has to be "
    "unplugged and plugged in again before it can measure again.",
    approved=False)

#: 4.3.72: the same wait ended without the press (the engine's bound ran out):
#: the instrument's ruler stream is still open, and on a tester's i1Pro 2 such an
#: instrument answered nothing more until it was unplugged.
M_DUAL_REPLUG = _m(
    "M-DUAL-REPLUG",
    "Unplug the i1Pro 2 and plug it in again before you measure again",
    "ChromIQ waited for the button press that finishes strip {strip}, but none "
    "came, so the measurement has ended. The instrument is still in the middle "
    "of that strip and may not answer any "
    "more. Before you measure again, unplug the i1Pro 2 from the computer, wait a few seconds, and plug "
    "it in again.",
    approved=False)

#: 4.3.58 (item 17): the strip prompt after a refused first pass, on the same
#: strip; {reason} is the instrument's own word for why pass 1 did not read.
M_DUAL_PASS_ONE_AGAIN = _m(
    "M-DUAL-PASS-ONE-AGAIN",
    "Strip {strip}, pass 1 of 2 again (lamp)",
    "The first pass did not read ({reason}). Read strip {strip} again as "
    "usual. ChromIQ then asks for its second pass, with the UV light.",
    approved=False)

#: In "Strip Read Failed" / "Patch Read Failed" when the second pass (or a
#: spot's UV half) was refused: the strip came back as a misread.
M_DUAL_PASS_FAILED = _m(
    "M-DUAL-PASS-FAILED",
    "The second pass of strip {strip} failed",
    "{reason}",
    approved=False)

#: The same for a patch read patch by patch.
M_DUAL_SPOT_FAILED = _m(
    "M-DUAL-SPOT-FAILED",
    "The UV reading of this patch failed",
    "{reason}",
    approved=False)

#: Under the chart and in the log when M1 / M2 end for the session and M0
#: goes on (the helper's conditions event, why dual_*).
M_DUAL_ENDED = _m(
    "M-DUAL-ENDED",
    "Dual scan: M1 and M2 stop for this measurement",
    "{reason}\n\n"
    "From here on ChromIQ reads M0 as always, one pass per strip: carry on "
    "measuring. A strip read from now on has M0 only, and Continue "
    "Measurement cannot add M1 and M2 to it later. For M1 and M2, measure "
    "the chart again as a new measurement.",
    approved=False)

#: 4.3.49 (Basti, 2026-11-19): the same ending when the engine KEEPS the
#: record (its event says "kept"): the strips already read keep M1 / M2, and
#: Continue Measurement completes the rest. M-DUAL-ENDED stays for the ends
#: that keep nothing (the disk, the memory, a measurement 4.3.48 rewrote).
M_DUAL_ENDED_KEPT = _m(
    "M-DUAL-ENDED-KEPT",
    "Dual scan: M1 and M2 stop for the rest of this sitting",
    "{reason}\n\n"
    "The strips already read with both passes keep their M1 and M2. From "
    "here on ChromIQ reads M0 as always, one pass per strip: carry on "
    "measuring. To give the strips read from now on their M1 and M2 as "
    "well, press Continue Measurement later with the dual scan still "
    "switched on: after a new calibration ChromIQ takes you to those strips "
    "and reads them again with both passes.",
    approved=False)

#: In the log when a session keeps all three conditions from dual scans.
M_DUAL_ON = _m(
    "M-DUAL-ON",
    "Dual scan (beta, first try)",
    "Every strip is read twice, with the lamp and with the UV light. This "
    "measurement is saved in M0 as usual, and M1 and M2, worked out from "
    "the two passes with the {source} factor {factor}, are kept beside it. "
    "Build Profile is set to {chosen} once every strip has both passes.",
    approved=False)

#: In the log for a second pass that was accepted with something unchecked.
M_DUAL_PASS_NOTE = _m(
    "M-DUAL-PASS-NOTE",
    "Strip {strip}, second pass accepted",
    "{note}",
    approved=False)

#: After each hand dual strip whose two passes were accepted (after 4.3.54,
#: the pace): in the Measure log and as the reading-speed line under the
#: chart. {lamp_s} / {uv_s} the passes' seconds of reading (readings x their
#: integration time; the time under the strip is the same number), {fewest}
#: the UV readings of the patch that got the fewest, {need} the least ChromIQ
#: takes (3). Green from {need} + 2; the _CLOSE variant (amber) below that,
#: where a pass about a quarter faster is refused (review m4).
M_DUAL_PASS_PACE = _m(
    "M-DUAL-PASS-PACE",
    "Strip {strip}: both passes read",
    "Pass 1 (lamp): {lamp_s} seconds, pass 2 (UV light): {uv_s} seconds of reading. "
    "Every patch got at least {fewest} readings in pass 2 (ChromIQ needs {need}): "
    "this pace leaves room.",
    approved=False)

M_DUAL_PASS_PACE_CLOSE = _m(
    "M-DUAL-PASS-PACE-CLOSE",
    "Strip {strip}: both passes read, close to the limit",
    "Pass 1 (lamp): {lamp_s} seconds, pass 2 (UV light): {uv_s} seconds of reading. "
    "Its emptiest patch got {fewest} readings, close to the {need} ChromIQ needs. "
    "A little slower and more even over the next strips keeps them from having "
    "to be read again.",
    approved=False)

#: A second pass refused as too fast, when the engine says by how much
#: (after 4.3.54): the {reason} of M-DUAL-PASS-FAILED and the log. Three
#: cases (fix round of 2026-11-21, review M3 / m1): the pass was slow enough
#: as a whole and one stretch was fast (_UNEVEN: half of the patches got
#: {median} or more, twice what is needed); the time it would need stays well
#: under the pass's limit (this one: {target_s} = the pass's seconds x
#: ({need} + 0.5) / {fewest}, rounded up to half a second, the half reading
#: for the room a count needs above the limit); or it would not (_EVEN, no
#: time named, {cap_s} the longest pass ChromIQ takes).
M_DUAL_PASS_TOO_FAST = _m(
    "M-DUAL-PASS-TOO-FAST",
    "The second pass (UV light) was too fast",
    "In the second pass (UV light) one patch got only {fewest} readings, and "
    "ChromIQ needs at least {need} on every patch. The pass lasted {uv_s} seconds "
    "of reading: next time take a little longer than {target_s} seconds for it, at "
    "an even speed. "
    "Read this strip once more, both passes: the first pass with the lamp "
    "as usual, then the second pass with the UV light right after it, "
    "without lifting the instrument. For now ChromIQ always reads the two "
    "passes of a strip together, so the first pass is read again too.",
    body_one="In the second pass (UV light) one patch got only 1 reading, and "
    "ChromIQ needs at least {need} on every patch. The pass lasted {uv_s} seconds "
    "of reading: next time take a little longer than {target_s} seconds for it, at "
    "an even speed. "
    "Read this strip once more, both passes: the first pass with the lamp "
    "as usual, then the second pass with the UV light right after it, "
    "without lifting the instrument. For now ChromIQ always reads the two "
    "passes of a strip together, so the first pass is read again too.",
    count_key="fewest",
    approved=False)

M_DUAL_PASS_TOO_FAST_UNEVEN = _m(
    "M-DUAL-PASS-TOO-FAST-UNEVEN",
    "One patch got too few readings in the second pass (UV light)",
    "In the second pass (UV light) one patch got only {fewest} readings, and "
    "ChromIQ needs at least {need} on every patch. Half of the patches got {median} "
    "readings or more, so the pass as a whole was not too fast: this one patch got "
    "fewer readings than the others (a quicker moment there, or a narrower patch). "
    "Next time keep your pace and move evenly over the whole strip. "
    "Read this strip once more, both passes: the first pass with the lamp "
    "as usual, then the second pass with the UV light right after it, "
    "without lifting the instrument. For now ChromIQ always reads the two "
    "passes of a strip together, so the first pass is read again too.",
    body_one="In the second pass (UV light) one patch got only 1 reading, and "
    "ChromIQ needs at least {need} on every patch. Half of the patches got {median} "
    "readings or more, so the pass as a whole was not too fast: this one patch got "
    "fewer readings than the others (a quicker moment there, or a narrower patch). "
    "Next time keep your pace and move evenly over the whole strip. "
    "Read this strip once more, both passes: the first pass with the lamp "
    "as usual, then the second pass with the UV light right after it, "
    "without lifting the instrument. For now ChromIQ always reads the two "
    "passes of a strip together, so the first pass is read again too.",
    count_key="fewest",
    approved=False)

M_DUAL_PASS_TOO_FAST_EVEN = _m(
    "M-DUAL-PASS-TOO-FAST-EVEN",
    "The second pass (UV light) was too fast",
    "In the second pass (UV light) one patch got only {fewest} readings, and "
    "ChromIQ needs at least {need} on every patch. Next time move a little slower "
    "and keep the speed even over the whole strip; a pass may last up to about "
    "{cap_s} seconds. "
    "Read this strip once more, both passes: the first pass with the lamp "
    "as usual, then the second pass with the UV light right after it, "
    "without lifting the instrument. For now ChromIQ always reads the two "
    "passes of a strip together, so the first pass is read again too.",
    body_one="In the second pass (UV light) one patch got only 1 reading, and "
    "ChromIQ needs at least {need} on every patch. Next time move a little slower "
    "and keep the speed even over the whole strip; a pass may last up to about "
    "{cap_s} seconds. "
    "Read this strip once more, both passes: the first pass with the lamp "
    "as usual, then the second pass with the UV light right after it, "
    "without lifting the instrument. For now ChromIQ always reads the two "
    "passes of a strip together, so the first pass is read again too.",
    count_key="fewest",
    approved=False)

#: The reading-speed line under the chart after such a refusal: the numbers
#: only (review m2: the whole message there was four lines of red).
M_DUAL_PASS_TOO_FAST_LINE = _m(
    "M-DUAL-PASS-TOO-FAST-LINE",
    "The second pass (UV light) was too fast",
    "One patch got only {fewest} readings ({need} needed) in {uv_s} seconds of "
    "reading.",
    body_one="One patch got only 1 reading ({need} needed) in {uv_s} seconds of "
    "reading.",
    count_key="fewest",
    approved=False)

#: A second pass refused because it did not line up with the first over the
#: readings that are averaged (fix round of 2026-11-21, review B1,
#: ``uv_pass_shifted``): the {reason} of M-DUAL-PASS-FAILED and the log; the
#: same sentence as workflow/dual_scan/reasons.py's.
M_DUAL_PASS_SHIFTED = _m(
    "M-DUAL-PASS-SHIFTED",
    "The second pass (UV light) did not line up with the first",
    "The second pass (UV light) did not line up closely enough with the first pass "
    "at the ends of the patches: on the way back the instrument's position along "
    "the ruler came out a little different, for example because it was lifted "
    "slightly, tilted or pressed differently. Near the patch edges ChromIQ then "
    "cannot be sure which patch a reading belongs to, so none of this pass is "
    "used. "
    "Read this strip once more, both passes: the first pass with the lamp "
    "as usual, then the second pass with the UV light right after it, "
    "without lifting the instrument. For now ChromIQ always reads the two "
    "passes of a strip together, so the first pass is read again too.",
    approved=False)

#: Before START: a dual measurement continued as a single scan, or the
#: other way round (`storage.start_guard`).
M_DUAL_START_REFUSED = _m(
    "M-DUAL-START-REFUSED",
    "This measurement cannot be continued this way",
    "{reason}\n\n"
    "Nothing has been measured or changed.",
    approved=False)


#: M-DUAL-FILTER-OFF when the option the dual scan sits under is off too
#: (review of 2026-11-18, texts M3: the dual switch is greyed then).
M_DUAL_FILTER_OFF_PARENT = _m(
    "M-DUAL-FILTER-OFF-PARENT",
    "The i1Pro 2 gives M1 and M2 only with a dual scan",
    "The measurement did not start. On the Measure tab, “Spectral filter "
    "type (-F)” is set to “{setting}”, and the i1Pro 2 reads M0 in a single "
    "scan: it has no filter that ArgyllCMS could switch.\n\n"
    "The i1Pro 2 can also give M1 and M2 with a dual scan: each strip is "
    "read twice, first with the lamp and then with the instrument's UV "
    "light, and ChromIQ works out M1 and M2 from the two passes. To use it, "
    "switch on “{parent}” in {where} and, under it, “{option}”, then press "
    "“{start}” again: ChromIQ asks you to calibrate, and the calibration "
    "then reads the white tile with the UV light as well.\n\n"
    "Or choose “M0: no filter (lamp as it is)”, or switch the row off, to "
    "measure M0 now.\n\n"
    "Nothing has been measured or changed.",
    approved=False)

#: The Measure tab before START, when the measurement to continue is a dual
#: scan whose M1 and M2 ended (review of 2026-11-18, M-1): the engine cannot
#: take them up again (its condition files no longer belong to the readings).
M_DUAL_CONTINUE_M0 = _m(
    "M-DUAL-CONTINUE-M0",
    "Dual scan: this measurement continues as M0 only",
    "M1 and M2 ended earlier in this measurement, so Continue Measurement "
    "reads the strips still missing with the lamp only, one pass per strip, "
    "and the measurement stays M0. For M1 and M2, measure the chart again "
    "as a new measurement.",
    approved=False)

#: 4.3.54 (the owner, 2026-11-20): what the Measure tab's status line says before
#: START about the dual scan, for every reason it will or will not run
#: (`TabMeasure._dual_note_now`); each can be switched off for good, per kind.
M_DUAL_BEFORE_START_TABLE = _m(
    'M-DUAL-BEFORE-START-TABLE',
    'Dual scan (beta, first try): the table reads everything twice',
    'In rows, each row is read twice: first with the lamp, then once more '
    'with the UV light. Patch by patch, each patch is read with the lamp '
    'and then with the UV light. From the two readings ChromIQ works out M1'
    ' and M2 besides M0, and the profile is made from {chosen}. Rows '
    'have been read this way on one real table so far; patch by patch is '
    'not yet tried to the end. M1 and M2 are calculated.',
    approved=False)

M_DUAL_M0_CHOSEN = _m(
    'M-DUAL-M0-CHOSEN',
    'Dual scan: not used, because M0 is chosen',
    'Each strip is read once, as without the dual scan, and only M0 is '
    'saved. To read M1 and M2 as well, choose M1 or M2 in “{row}” before '
    'you press “{start}”. Or choose “{always}” beside “{option}” in '
    '{where}.',
    approved=False)

M_DUAL_SINGLE_CONTINUES = _m(
    'M-DUAL-SINGLE-CONTINUES',
    'Dual scan: this measurement continues with one pass per strip',
    'It was started with one pass per strip, so it goes on that way and '
    'keeps M0 only, whatever condition is chosen now. For M1 and M2, '
    'measure the chart again as a new measurement, with M1 or M2 chosen.',
    approved=False)

M_DUAL_NOT_I1PRO2 = _m(
    'M-DUAL-NOT-I1PRO2',
    'Dual scan: not used, because the instrument is not an i1Pro 2',
    'ChromIQ knows the instrument as {known}. It measures as without the '
    'dual scan. If your instrument is an i1Pro 2, change this under '
    '“{model_row}” in {where}.',
    approved=False)

M_DUAL_NOT_THIS_CHART = _m(
    'M-DUAL-NOT-THIS-CHART',
    'Dual scan: not used for this chart',
    '{why} It is measured as without the dual scan.',
    approved=False)

M_DUAL_NO_ENGINE = _m(
    'M-DUAL-NO-ENGINE',
    "Dual scan: not used, because ChromIQ's chart-reading engine cannot do it",
    '{why} Without it, each strip is read once and only M0 is saved.',
    approved=False)

M_DUAL_HIGHRES_NOTE = _m(
    'M-DUAL-HIGHRES-NOTE',
    'Dual scan: cannot run while “{highres}” is on',
    "The instrument's factory data for M1 and M2 exist only in 10 nm steps,"
    ' so “{start}” will not start this measurement. Switch “{highres}” off '
    'to measure with the dual scan.{more}',
    approved=False)

M_DUAL_NOCAL_NOTE = _m(
    'M-DUAL-NOCAL-NOTE',
    'Dual scan: cannot run while “{nocal}” is on',
    'The dual scan needs a new calibration at the start, so “{start}” will '
    'not start this measurement. Switch “{nocal}” off to measure with the '
    'dual scan.{more}',
    approved=False)

M_DUAL_FILTER_NOTE = _m(
    'M-DUAL-FILTER-NOTE',
    'Dual scan: “{setting}” cannot be measured with it',
    'With the dual scan, “{row}” chooses M0, M1 or M2. Choose one of them, '
    'or “{start}” will not start this measurement.',
    approved=False)

M_DUAL_CANNOT_CONTINUE = _m(
    'M-DUAL-CANNOT-CONTINUE',
    'Dual scan: this measurement cannot be continued with it',
    '{reason} “{start}” will not start this measurement.',
    approved=False)

M_DUAL_LAST_CANNOT = _m(
    'M-DUAL-LAST-CANNOT',
    'Dual scan: the last measurement could not use it',
    'At the last measurement: {reason} ChromIQ tries the dual scan again at'
    " this measurement's calibration. If the same happens, this measurement"
    ' keeps M0 only.',
    approved=False)

#: 4.3.54 (review M2, "Row speed"): at the end of a table measurement read at a factor other
#: than 1.00 ({mark}: the file's own CHROMIQ_ROW_SPEED value)
#: "Row speed" above 1.00 and a chart whose patches are under 9.5 mm long: decided before the
#: table is opened (first on the first page, guided; the Measure tab's log and the notice area,
#: guidance off). {factor} the setting, {mm} the patch length, {from_mm} 9.5
#: {sent} `_I1IO_NOTHING_SENT` at START, "" in Create Chart.
_I1IO_NOTHING_SENT = " Nothing was sent to the table."
M_I1IO_CHART_NEWER = _m(
    "M-I1IO-CHART-NEWER",
    "This chart was made by a newer version of ChromIQ",
    "This i1iO chart was made by a newer version of ChromIQ, and this version cannot know where its "
    "patches lie. Please update ChromIQ, or make the chart again with this version, print it and "
    "then measure it.{sent}",
    approved=False)
M_I1IO_PIECES_RECORD = _m(
    "M-I1IO-PIECES-RECORD",
    "The record of this chart cannot be trusted",
    "The record of where this chart's patches lie is damaged, does not fit the chart's other files, "
    "or was written by a newer ChromIQ, so ChromIQ cannot know where the patches are. The "
    "measurement was not started, and the arm of the table did not move.\n\nOpen the chart in the ChromIQ it was made with, bring the chart's "
    "files back from a backup, or generate and print a new chart.",
    approved=False)
M_I1IO_ROW_SPEED_NOT_USED = _m(
    "M-I1IO-ROW-SPEED-NOT-USED",
    "Row speed is not used for this chart",
    "“Row speed” is set to {factor} in Preferences > Beta, but it is not used for this chart: its "
    "patches are {mm} mm long, and under {from_mm} mm a row read faster than ChromIQ's own speed "
    "would leave too few clean readings of every patch. The rows are read at ChromIQ's own speed "
    "(1.00). Your setting stays as it is. This also holds for an older chart with patches that "
    "short.",
    approved=False)
M_I1IO_ROW_SPEED_END = _m(
    'M-I1IO-ROW-SPEED-END',
    'Read at a row speed other than 1.00',
    'This measurement holds rows read at a row speed other than 1.00 ({mark}). ChromIQ checked '
    'each row against its own readings. Compare the measurement once with one at 1.00 before '
    'you build a profile from it.',
    approved=False)

M_DUAL_GUIDED_SINGLE = _m(
    'M-DUAL-GUIDED-SINGLE',
    'Dual scan: not used in GUIDED',
    'GUIDED has no choice of measurement condition, so each strip is read '
    'once and only M0 is saved. To read M1 and M2 as well, switch to MANUAL '
    'and choose M1 or M2 in “{row}”.',
    approved=False)

M_DUAL_OLD_FILE = _m(
    'M-DUAL-OLD-FILE',
    'Dual scan: the earlier measurement in this run is in the way',
    '{reason} This happens only with a ChromIQ reading program older than '
    '4.3.54.',
    approved=False)

#: Before START: "Skip initial calibration (-N)" with the dual scan (review
#: of 2026-11-18, S-5): a calibration kept from before has no reading of the
#: white tile with the UV light, so M1 and M2 would end at the first strip.
M_DUAL_NOCAL_REFUSED = _m(
    "M-DUAL-NOCAL-REFUSED",
    "The dual scan needs a calibration at the start",
    "The measurement did not start. “{nocal}” is switched on, and the dual "
    "scan needs a new calibration at the start of every measurement: only "
    "then is the white tile read with the UV light as well, and M1 and M2 "
    "are worked out from that reading. A calibration kept from before has "
    "no such reading.\n\n"
    "Switch “{nocal}” off and press “{start}” again: ChromIQ then asks you "
    "to calibrate. Or, to measure M0 without calibrating, switch off "
    "“{option}” in {where}.\n\n"
    "Nothing has been measured or changed.",
    approved=False)

#: The pass prompt after a dual calibration that cannot give M1 / M2
#: (revised 4.3.49: the engine no longer asks for a second pass that cannot
#: count; it reads the strip once and asks for a new calibration first).
M_DUAL_PASS_ONE_NO_CAL = _m(
    "M-DUAL-PASS-ONE-NO-CAL",
    "Strip {strip}: calibrate again first to keep M1 and M2",
    "The last calibration cannot give M1 and M2. To keep them, calibrate "
    "again now (press K or the Calibrate button) before you read strip "
    "{strip}. If you read strip {strip} without calibrating, ChromIQ does "
    "not keep it and asks you once more to calibrate; if you then read it "
    "again without calibrating, ChromIQ keeps it and goes on with M0 only "
    "for the rest of this measurement.",
    approved=False)

#: 4.3.49: in "Strip Read Failed" / "Patch Read Failed" when the reading was
#: refused because the last calibration cannot give M1 / M2 (the first
#: reading after that calibration); calibrating again keeps M1 and M2.
M_DUAL_CAL_AGAIN = _m(
    "M-DUAL-CAL-AGAIN",
    "Calibrate again to keep M1 and M2",
    "ChromIQ did not keep this reading, because the last calibration cannot "
    "give M1 and M2.\n\n"
    "{reason}\n\n"
    "To keep M1 and M2, press “{retry}” first. Then, before you read again, "
    "calibrate: press K or the Calibrate button, and keep the instrument on "
    "its white tile until ChromIQ says you can lift it. After that, read "
    "again, and M1 and M2 go on as before.\n\n"
    "ChromIQ asks only once for each calibration. If you read again without "
    "calibrating first, or skip this one and read another, ChromIQ keeps "
    "that reading with M0 only, and M1 and M2 end for the rest of this "
    "measurement.",
    approved=False)

#: 4.3.49 review round: the pass prompt after a dual calibration that cannot
#: give M1 / M2, once the engine has already refused one reading for it
#: ("calibrate again" comes once per calibration, cq_dd_ask_calibration).
M_DUAL_PASS_ONE_NO_CAL_KEPT = _m(
    "M-DUAL-PASS-ONE-NO-CAL-KEPT",
    "Strip {strip}: calibrate now, or M1 and M2 end",
    "The last calibration still cannot give M1 and M2, and ChromIQ has "
    "already asked you once to calibrate again. To keep M1 and M2, "
    "calibrate now (press K or the Calibrate button) before you read strip "
    "{strip}. If you read strip {strip} without calibrating, ChromIQ keeps "
    "it with M0 only, and M1 and M2 end for the rest of this measurement.",
    approved=False)

#: 4.3.49 (Basti, 2026-11-19): before START, a dual measurement continued
#: with strips that have M0 only (`session.m0_only_strips`); Continue
#: Measurement takes the reader to them (the guided re-read).
M_DUAL_CONTINUE_FILL = _m(
    "M-DUAL-CONTINUE-FILL",
    "Dual scan: Continue Measurement also reads {strips} again",
    "M1 and M2 are missing from {strips} of this measurement, read with M0 "
    "only. The other strips keep their M1 and M2. Continue Measurement "
    "starts with a calibration, reads the strips not read yet with both "
    "passes, and takes you back to {strips} for a new reading with both "
    "passes. Then the whole measurement has M1 and M2.",
    approved=False)

#: 4.3.50: the same note for a chart the i1iO table reads (the table reads
#: the rows itself; "takes you back to strip A" is the hand path's wording).
#: {rows}: "row A" / "rows A, C" (the letters printed beside the rows).
M_I1IO_DRIVE_DUAL_CONTINUE_FILL = _m(
    "M-I1IO-DRIVE-DUAL-CONTINUE-FILL",
    "Dual scan: Continue Measurement also reads {rows} again",
    "M1 and M2 are missing from {rows} of this measurement, read with M0 "
    "only. The other rows keep their M1 and M2. Continue Measurement "
    "starts with a calibration, and then the table reads the rows not read "
    "yet and {rows} again, each with both passes. Then the whole "
    "measurement has M1 and M2.",
    approved=False)

#: 4.3.49: before START, the same measurement while "Refine / resume" is
#: not ticked: how to complete it instead of measuring everything again.
M_DUAL_FILL_OFFER = _m(
    "M-DUAL-FILL-OFFER",
    "Dual scan: M1 and M2 are missing from {strips}",
    "In the measurement of this chart, M1 and M2 are missing from {strips}, "
    "read with M0 only. The other strips keep their M1 and M2. To complete "
    "the measurement, tick “{resume}” and press “{start}”: ChromIQ takes "
    "you back to {strips} for a new reading with both passes. Starting "
    "without the tick measures the whole chart again as a new measurement.",
    approved=False)

#: 4.3.50: ...and its table variant while "Refine / resume" is not ticked.
M_I1IO_DRIVE_DUAL_FILL_OFFER = _m(
    "M-I1IO-DRIVE-DUAL-FILL-OFFER",
    "Dual scan: M1 and M2 are missing from {rows}",
    "In the measurement of this chart, M1 and M2 are missing from {rows}, "
    "read with M0 only. The other rows keep their M1 and M2. To complete "
    "the measurement, tick “{resume}” and press “{start}”: the table then "
    "reads {rows} again with both passes, together with any rows not read "
    "yet. Starting without the tick measures the whole chart again as a new "
    "measurement.",
    approved=False)

#: 4.3.49 review SHOULD-1: the same two notes for a dual measurement with NO
#: M1 / M2 at all (`i1pro3_conditions.no_pair_kept`: lost to a save failure,
#: ended in 4.3.48, or the readings changed), where no other strip keeps any.
M_DUAL_CONTINUE_FILL_ALL = _m(
    "M-DUAL-CONTINUE-FILL-ALL",
    "Dual scan: Continue Measurement also reads {strips} again",
    "This measurement has M0 only: no M1 and M2 belong to its readings as "
    "they are now. They could not be kept during the measurement, or the "
    "readings were changed afterwards (for example imported or replaced). "
    "Continue Measurement starts with a calibration, reads the strips not "
    "read yet with both passes, and takes you back to {strips} for a new "
    "reading with both passes. Then the whole measurement has M1 and M2.",
    approved=False)

M_DUAL_FILL_OFFER_ALL = _m(
    "M-DUAL-FILL-OFFER-ALL",
    "Dual scan: this measurement has M0 only",
    "The measurement of this chart has M0 only: no M1 and M2 belong to its "
    "readings as they are now. They could not be kept during the "
    "measurement, or the readings were changed afterwards (for example "
    "imported or replaced). To add them, tick “{resume}” and press "
    "“{start}”: ChromIQ takes you back to {strips} for a new reading with "
    "both passes. Starting without the tick measures the whole chart again "
    "as a new measurement.",
    approved=False)

#: 4.3.49 (Basti, 2026-11-19: the same for the i1Pro 3): before START, a
#: measurement of the Beta "keep M0, M1 and M2" continued with strips that
#: have the main condition only.
M_COND_CONTINUE_FILL = _m(
    "M-COND-CONTINUE-FILL",
    "Continue Measurement also reads {strips} again",
    "{first} and {second} are missing from {strips} of this measurement, "
    "read with {own} only. The other strips keep {first} and {second} as "
    "well. Continue Measurement reads the strips not read yet and takes you "
    "back to {strips} for a new reading, so that the whole measurement has "
    "all three conditions. This needs the X-Rite i1Pro 3: another instrument "
    "reads {own} only, and the other strips would then lose their {first} "
    "and {second} as well.",
    approved=False)

#: 4.3.49: ...and while "Refine / resume" is not ticked.
M_COND_FILL_OFFER = _m(
    "M-COND-FILL-OFFER",
    "{first} and {second} are missing from {strips}",
    "In the measurement of this chart, {first} and {second} are missing "
    "from {strips}, read with {own} only. The other strips keep {first} and "
    "{second} as well. To complete the measurement, tick “{resume}” and "
    "press “{start}”: ChromIQ takes you back to {strips} for a new reading "
    "with all three conditions (this needs the X-Rite i1Pro 3: another "
    "instrument reads {own} only, and the other strips would then lose their "
    "{first} and {second} as well). Starting without the tick measures the "
    "whole chart again as a new measurement.",
    approved=False)

#: 4.3.49 review SHOULD-4: the fill note when what is known before the read
#: (the USB connection, the remembered instrument) says this read cannot
#: complete the measurement: the dual scan expects another instrument than an
#: i1Pro 2 (a dual measurement is then not continued at all: mixed_scan_kind).
M_DUAL_FILL_NOT_NOW = _m(
    "M-DUAL-FILL-NOT-NOW",
    "Dual scan: M1 and M2 are missing from {strips}",
    "In the measurement of this chart, M1 and M2 are missing from {strips}. "
    "Only an X-Rite i1Pro 2 with the dual scan can add them, and ChromIQ "
    "takes the instrument for this read to be another one (from its USB "
    "connection, or from what it remembers in {where}). So this read cannot "
    "complete the measurement: with “{resume}” ticked, the measurement does "
    "not start, because a dual measurement is not continued with single "
    "scans, and starting without the tick measures the whole chart again as "
    "a new measurement, without M1 and M2. To complete it, measure with the "
    "i1Pro 2. If your instrument is an i1Pro 2, change what ChromIQ remembers "
    "in {where}.",
    approved=False)

#: ...and for the i1Pro 3 option: the instrument seen is not an i1Pro 3.
M_COND_FILL_NOT_NOW = _m(
    "M-COND-FILL-NOT-NOW",
    "{first} and {second} are missing from {strips}",
    "In the measurement of this chart, {first} and {second} are missing from "
    "{strips}, read with {own} only. Only an X-Rite i1Pro 3 reads all three "
    "conditions, and the instrument ChromIQ sees for this read is another "
    "one. A Continue Measurement with it cannot add them: it reads {own} "
    "only, and the other strips would then lose their {first} and {second} "
    "as well. To complete the measurement, connect the i1Pro 3, tick "
    "“{resume}” and press “{start}”.",
    approved=False)

#: 4.3.49: a jump, a move or a change of strip asked for while the engine
#: waits for the second pass (UV light) of a hand dual strip: held, not made.
M_DUAL_PASS_HELD = _m(
    "M-DUAL-PASS-HELD",
    "Strip {strip}: read its second pass first",
    "ChromIQ is waiting for the second pass of strip {strip}, with the UV "
    "light, so it did not move to another strip or patch now. The first "
    "pass of strip {strip} can only be paired with this second pass: moving "
    "away now would end M1 and M2 for the rest of this measurement. Read the "
    "second pass first, then choose where to go next. A calibration you ask "
    "for now starts after the second pass. To end the measurement instead, "
    "use Stop.",
    approved=False)

#: 4.3.49: before START, "High resolution spectral mode (-H)" with the dual
#: scan by hand (the i1iO table refused it already): the factory data for M1
#: and M2 exists only at 10 nm steps.
M_DUAL_HIGHRES_REFUSED = _m(
    "M-DUAL-HIGHRES-REFUSED",
    "The dual scan reads in the standard resolution only",
    "The measurement did not start. “{highres}” is switched on, and the dual "
    "scan cannot use it: the i1Pro 2's factory values that M1 and M2 are "
    "worked out from are given only in 10 nm steps.\n\n"
    "Switch “{highres}” off and press “{start}” again. Or, to measure M0 in "
    "high resolution, switch off “{option}” in {where}.\n\n"
    "Nothing has been measured or changed.",
    approved=False)

#: The one question before START when the dual scan is on and ChromIQ
#: cannot tell which instrument is connected (the owner, 2026-11-18): not
#: from the USB connection, and not from an earlier measurement.
M_DUAL_MODEL_ASK = _m(
    "M-DUAL-MODEL-ASK",
    "Which instrument do you measure with?",
    "The dual scan (beta) works only with an X-Rite i1Pro 2. {usb} Your "
    "answer is remembered; you can change it in {where}.\n\n"
    "How to tell the instruments apart:\n\n"
    "•  The i1Pro 2 is the second generation of the i1Pro. ArgyllCMS, which "
    "ChromIQ measures with, calls it the “Eye-One Pro Rev E”. X-Rite sold it "
    "in packages named with “Pro 2”, for example i1Basic Pro 2.\n\n"
    "•  The first i1Pro (ArgyllCMS: Rev A, B or D; also sold as the EFI "
    "ES-1000) has no UV light and cannot make the dual scan. Choose "
    "“Another instrument” for it.\n\n"
    "•  An OEM i1Pro 2, such as an EFI ES-2000, may or may not have the UV "
    "light: ArgyllCMS names the part number EO2-XR-UF for the units built "
    "without it. Choose “i1Pro 2” for it all the same. You do not need to "
    "find out which kind yours is: ChromIQ notices it by itself at the start "
    "of the measurement or at the calibration, and an instrument without the "
    "UV light then measures as always, without the dual scan (so without M1 "
    "and M2). The Measure log says why.\n\n"
    "•  The i1Pro 3 and the i1Pro 3 Plus are a newer generation. They keep "
    "M0, M1 and M2 in their own way and need no dual scan: choose “Another "
    "instrument”.\n\n"
    "•  The surest sign is the instrument's own report: at the start of "
    "every measurement the Measure log shows a line “Instrument Type:”, "
    "which reads “i1Pro2” for an i1Pro 2. ChromIQ could not check what is "
    "printed on the instrument's label, so this window does not describe "
    "it.\n\n"
    "Not sure? Choose “Not sure”: ChromIQ then starts as for an i1Pro 2, "
    "and if the instrument reports another model, ChromIQ starts again the "
    "right way before anything is read.",
    approved=False)

#: In the log and under the chart when the instrument's own report at the
#: start differs from the model ChromIQ had assumed (the owner, 2026-11-18:
#: the report always wins).
M_DUAL_MODEL_CORRECTED = _m(
    "M-DUAL-MODEL-CORRECTED",
    "The instrument is not the one ChromIQ assumed",
    "The instrument reported itself as {reported}, not as {assumed}, so "
    "ChromIQ starts the measurement again the right way, before anything "
    "is read, and remembers the {reported} from now on.",
    approved=False)

#: The same when the measurement cannot simply start again the right way:
#: it goes on as started, and this says what that means.
M_DUAL_MODEL_NOTED = _m(
    "M-DUAL-MODEL-NOTED",
    "The instrument is not the one ChromIQ assumed",
    "The instrument reported itself as {reported}, not as {assumed}. "
    "ChromIQ remembers the {reported} from now on. This measurement goes "
    "on as it started, without the dual scan.",
    approved=False)


#: The ruler check (Preferences > Beta, 2026-11-14; §M-PROPOSED): an
#: accepted strip that the instrument's ruler says was clearly not read all
#: the way. Re-read Strip (the default) / Continue Anyway, as "Strip Read
#: Quickly"; sound Strip read failed. Shown by
#: `TabMeasure._prompt_ruler_not_covered`.
M_STRIP_RULER_NOT_COVERED = _m(
    "M-STRIP-RULER-NOT-COVERED",
    "Strip {strip} may not have been read all the way",
    "ChromIQ accepted the readings of strip {strip}, but the instrument's "
    "ruler says that it moved only {moved} while the strip was read. The "
    "patches of this strip take up {need}, so the instrument cannot have "
    "passed over all of them.\n\n"
    "ArgyllCMS still found the right number of patches, which is why the "
    "readings were accepted. But when part of a strip is missed, a reading "
    "can be taken in the wrong place, and a patch can end up with the colour "
    "of its neighbour.\n\n"
    "What each button does:\n\n"
    "•  Re-read Strip: read strip {strip} again, from the white paper before "
    "the first patch to the white paper after the last, in one steady "
    "movement. The new reading replaces this one.\n\n"
    "•  Continue Anyway: keep what was just read and carry on with the next "
    "strip.\n\n"
    "This question comes from the ruler check, a beta option in Preferences, "
    "on the Beta tab. Its limits are still provisional. If you are sure the "
    "whole strip was read, please press Continue Anyway, and tell us about it "
    "with the diagnostics file this measurement writes: that helps us set "
    "the limits right.",
    approved=False)


# --- PROPOSED: ChromIQ drives the X-Rite i1iO 2 table (build step 9, 2026-11-17) ----
#
# The Measure tab's window for the table drive (`ui/i1io_table_window.py`),
# inside the Beta "X-Rite i1iO support". The texts follow the step-4 proposal
# (STEP4_PROPOSAL.md section 3, drafts) and the job's confirmations
# (STEP8_NOTES.md section 0). M-I1IO-DRIVE-CONSENT is the text the owner
# approved in that proposal; it is entered here as PROPOSED like the rest
# until §M records the approval. Shown in betas as proposed texts (Knut,
# 2026-10-14). No em dash; every count has its singular.

M_I1IO_DRIVE_CONSENT = _m(
    "M-I1IO-DRIVE-CONSENT",
    "ChromIQ is about to drive your i1iO table",
    "This is part of the beta “X-Rite i1iO support”. Please read it once, completely.\n\n"
    "What ChromIQ will do. It connects to your i1iO 2 table and to the i1Pro 2 in its arm over "
    "USB. If the table has just been switched on, ChromIQ first starts it, the way i1Profiler "
    "does (the arm may move to its resting place). Then you aim the arm at three marks on your "
    "sheet, and ChromIQ moves the arm over the sheet and reads each patch with the instrument. "
    "Afterwards the arm goes back to its resting place.\n\n"
    "This is unofficial. X-Rite did not make or approve it, and removed the i1iO 2 and the "
    "i1Pro 2 from i1Profiler in version 3.8.7 (X-Rite's own release notes); 3.8.6 is the last "
    "version that works with them. ChromIQ's commands and timings were taken from USB "
    "recordings that one table owner made of i1Profiler, not from X-Rite's documentation. Some "
    "steps go beyond what was recorded and are first tries.\n\n"
    "What has been tried on a real table so far. One i1iO 2 with an i1Pro 2, on a Mac, with "
    "ChromIQ's separate tester program: the table's own homing and the moves over the empty "
    "table, as i1Profiler makes them, the start-up of a table that had just been switched on, "
    "the calibration on the instrument's own white tile and on the table's tile, and one "
    "reading of the table's tile all worked. With ChromIQ itself, a whole page of 528 patches "
    "was then read patch by patch on a real i1iO 2, on a Mac: the aiming, the slow steps "
    "towards the front and every row worked. Since then ChromIQ has also read rows as strips, "
    "a second page and rows with the dual scan on a real table, and has brought the arm from "
    "the front of the table to its resting place. Not tried on a real table yet: the dual scan "
    "patch by patch to the end, sheets cut into pieces, and what happens at the end of the "
    "arm's range of movement. On Windows and on Linux, nothing has been tried at all: it may "
    "not work there, and if it does not, ChromIQ stops and tells you what it found.\n\n"
    "Keep your hands away from the arm while it moves. Nothing may lie on the table's bed "
    "except your sheet.\n\n"
    "You can always switch the table off at its power switch. If anything looks or sounds "
    "wrong, switch the table off at its power switch. That is always allowed, and ChromIQ will "
    "never ask you not to. Leave it off for ten seconds before you switch it on again.\n\n"
    "Nothing is written into the memory of the table or of the instrument. The instrument's "
    "calibration is kept on this computer, as when you measure by hand.\n\n"
    "i1Profiler (3.8.6 or older) must be closed while ChromIQ drives the table, and i1Profiler "
    "cannot find the table while ChromIQ is using it. ChromIQ does not close it for you. On a "
    "Mac, opening the i1Pro 2 stops X-Rite's small background helper for the instrument (as "
    "measuring by hand in ChromIQ always has). ArgyllCMS's notes say the helper starts again "
    "by itself. If i1Profiler then does not find the instrument or the table, quit ChromIQ, "
    "unplug the table's USB cable from the computer and plug it in again; if that does not "
    "help, restart the computer. On the one Mac where this has been tried, i1Profiler worked "
    "normally afterwards; we do not know yet how often it does not.\n\n"
    "What we ask of you. ChromIQ writes a diagnostics file of every session: what was sent, "
    "what came back, the times and the readings, the versions of your system and of ChromIQ, "
    "but no serial numbers, no names and no folder paths. If anything goes wrong, or even if "
    "everything works, please send it to us on GitHub. It is how this gets better for "
    "everybody.",
    approved=False)

M_I1IO_DRIVE_PREPARE = _m(
    "M-I1IO-DRIVE-PREPARE",
    "Before ChromIQ starts the table",
    "Please get these things ready before you press Start:\n\n"
    "•  Quit i1Profiler, if it is open.\n"
    "•  Switch the table on, with the arm at its resting place over the "
    "small white tile, and nothing on the bed but your sheet.\n"
    "•  Set the arm's height for this paper, as X-Rite's guide for the "
    "table describes.\n"
    "•  Lay page {page} on the table the way it was printed for it, with "
    "{corner}.\n"
    "•  Keep your hands away from the table and the arm whenever it moves. "
    "Before the arm moves after any question, ChromIQ asks you to take your "
    "hands away and waits until you confirm it, on a page of its own or with "
    "your answer to that question.\n\n"
    "This chart has {pages} pages; ChromIQ reads them one after the other "
    "and asks you to lay the next one when a page is done.\n\n"
    "To stop the arm at once, switch the table off at its power switch. That "
    "is always allowed.",
    body_one=(
        "Please get these things ready before you press Start:\n\n"
        "•  Quit i1Profiler, if it is open.\n"
        "•  Switch the table on, with the arm at its resting place over "
        "the small white tile, and nothing on the bed but your sheet.\n"
        "•  Set the arm's height for this paper, as X-Rite's guide for "
        "the table describes.\n"
        "•  Lay page {page} on the table the way it was printed for it, "
        "with {corner}.\n"
        "•  Keep your hands away from the table and the arm whenever it "
        "moves. Before the arm moves after any question, ChromIQ asks you to "
        "take your hands away and waits until you confirm it, on a page of its "
        "own or with your answer to that question.\n\n"
        "To stop the arm at once, switch the table off at its power switch. "
        "That is always allowed."),
    count_key="pages", approved=False)

#: What lies where on a page or a piece, for {corner}: by its patches (the print note's words)
_I1IO_CORNER_PATCH = "its first strip at the top and patch 1 of it at the top left"
#: the same for a chart whose pages are pieces of a larger sheet (the new chart layout)
M_I1IO_DRIVE_PREPARE_PIECES = _m(
    "M-I1IO-DRIVE-PREPARE-PIECES",
    "Before ChromIQ starts the table",
    "Please get these things ready before you press Start:\n\n"
    "•  Cut the sheet first. Lay only piece {page} on the bed, as it was printed for the table, with "
    "{corner}, with no other paper on the bed, and nothing over the white tile.\n"
    "•  Quit i1Profiler, if it is open.\n"
    "•  Switch the table on, with the arm at its resting place over the small white tile.\n"
    "•  Set the arm's height for this paper, as X-Rite's guide for the table describes.\n"
    "•  Keep your hands away from the table and the arm whenever it moves. Before the arm moves "
    "after any question, ChromIQ asks you to take your hands away and waits until you confirm it, "
    "on a page of its own or with your answer to that question.\n\n"
    "This chart has {pages} pieces; ChromIQ reads them one after the other and asks you to lay the "
    "next one when a piece is done. The number printed on each piece, for example {page}/{pages}, "
    "says which one it is.\n\n"
    "To stop the arm at once, switch the table off at its power switch. That is always allowed.",
    body_one=(
        "Please get these things ready before you press Start:\n\n"
        "•  Cut the sheet first. Lay only the piece with the chart on the bed, as it was "
        "printed for the table, with {corner}, with no other paper on the bed, and nothing over the white "
        "tile.\n"
        "•  Quit i1Profiler, if it is open.\n"
        "•  Switch the table on, with the arm at its resting place over the small white tile.\n"
        "•  Set the arm's height for this paper, as X-Rite's guide for the table describes.\n"
        "•  Keep your hands away from the table and the arm whenever it moves. Before the arm moves "
        "after any question, ChromIQ asks you to take your hands away and waits until you confirm "
        "it, on a page of its own or with your answer to that question.\n\n"
        "To stop the arm at once, switch the table off at its power switch. That is always "
        "allowed."),
    count_key="pages", approved=False)

M_I1IO_DRIVE_READY = _m(
    "M-I1IO-DRIVE-READY",
    "Two things to check before ChromIQ talks to the table",
    "Please tick both, then press Start. ChromIQ connects to the table only "
    "after that, and nothing moves before you have been asked again.",
    approved=False)

M_I1IO_DRIVE_EARLIER = _m(
    "M-I1IO-DRIVE-EARLIER",
    "An earlier table measurement of this run was interrupted",
    "A table measurement of this run, started on {when}, ended without Save "
    "or Discard, for example because the computer went to sleep, the power "
    "went off or ChromIQ was closed. Its {read} readings are still kept in "
    "the run's folder.\n\n"
    "•  Complete it: ChromIQ keeps those readings and reads only the "
    "patches that are still missing.\n"
    "•  Discard it: those readings are not used, and this measurement "
    "starts from the beginning.\n\n"
    "Either way the folder with those readings stays on your disk; nothing "
    "is deleted. Nothing has been sent to the table yet.",
    body_one=(
        "A table measurement of this run, started on {when}, ended without "
        "Save or Discard, for example because the computer went to sleep, "
        "the power went off or ChromIQ was closed. Its one reading is still "
        "kept in the run's folder.\n\n"
        "•  Complete it: ChromIQ keeps that reading and reads only the "
        "patches that are still missing.\n"
        "•  Discard it: that reading is not used, and this measurement "
        "starts from the beginning.\n\n"
        "Either way the folder with that reading stays on your disk; nothing "
        "is deleted. Nothing has been sent to the table yet."),
    count_key="read", approved=False)

M_I1IO_DRIVE_OPTIONS = _m(
    "M-I1IO-DRIVE-OPTIONS",
    "How the Measure tab's options apply to the table",
    "Your options on the Measure tab are used for this measurement as far as "
    "they mean something when the table moves the instrument. These have no "
    "meaning here, so ChromIQ leaves them out this time:\n\n{options}\n\n"
    "Nothing on the Measure tab is changed; the options stay as you set them.",
    approved=False)

M_I1IO_DRIVE_OPTION_REFUSED = _m(
    "M-I1IO-DRIVE-OPTION-REFUSED",
    "An option on the Measure tab cannot be used with the table",
    "This option would change what is measured, and the table cannot measure "
    "that way:\n\n{options}\n\n"
    "Please switch it off on the Measure tab and press START MEASUREMENT "
    "again. Nothing has been sent to the table.",
    approved=False)

M_I1IO_DRIVE_OPTIONS_FIELDS = _m(
    "M-I1IO-DRIVE-OPTIONS-FIELDS",
    "These options would not match the readings being completed",
    "The readings this measurement completes were measured with other "
    "settings for these options than the Measure tab has now:\n\n{options}\n\n"
    "Readings of both kinds cannot go into one measurement file. So ChromIQ "
    "measures the rest the way the earlier readings were measured. Your "
    "settings on the Measure tab are not changed; they apply again to your "
    "next measurement.",
    approved=False)

M_I1IO_DRIVE_MARKER = _m(
    "M-I1IO-DRIVE-MARKER",
    "Please switch the table off first",
    "Last time, a move of the table may have been left waiting for the "
    "instrument's lamp. If you have not switched the table off since then, "
    "please do it now, before anything else: switch it off at its power "
    "switch, leave it off for ten seconds and switch it on again. Unplugging "
    "its USB cable is not enough, because that does not switch the table "
    "off.\n\n"
    "Press “I switched it off and on” only when you have done that. "
    "ChromIQ has not sent anything to the table yet.",
    approved=False)

M_I1IO_DRIVE_START_UP = _m(
    "M-I1IO-DRIVE-START-UP",
    "The table has just been switched on",
    "ChromIQ can start it now, the way i1Profiler does when it finds a table that was just "
    "switched on. The arm moves during the start-up and ends at its resting place, so please "
    "take your hands away from the table and the arm first. When you press “Start the table, "
    "my hands are away”, the start-up begins at once.\n"
    "\n"
    "ChromIQ's tester program has sent this start-up to a real table once: it took about three "
    "seconds, the arm travelled and came back to its resting place, and nothing went wrong.\n"
    "\n"
    "Or press Not now: ChromIQ then lets go of the table, and nothing moves. You can start "
    "again later with START MEASUREMENT.\n"
    "\n"
    "To stop the arm at once, switch the table off at its power switch.",
    approved=False,
    needs_old_i1profiler=False)

M_I1IO_DRIVE_GO = _m(
    "M-I1IO-DRIVE-GO",
    "The arm is about to move",
    "Please take your hands away from the table and the arm, and keep them "
    "away until ChromIQ asks you something again. Nothing may lie on the bed "
    "except your sheet.\n\n"
    "To stop the arm at once, switch the table off at its power switch. That "
    "is always allowed.",
    approved=False)

M_I1IO_DRIVE_SHEET_LAID = _m(
    "M-I1IO-DRIVE-SHEET-LAID",
    "Is page {page} on the table?",
    "Please lay page {page} on the table the way it was printed for it, with "
    "{corner}, and nothing else on the bed.\n\n"
    "Then take your hands away from the table and the arm. When you press "
    "“The page is laid, and my hands are away from the table”, the arm moves "
    "at once: it makes its homing at the resting place, then drives out over "
    "the bed to the place where you aim it, and the table lets go of it there, "
    "so that you can push it gently by hand.",
    approved=False)

#: the same for a piece of a larger sheet
M_I1IO_DRIVE_SHEET_LAID_PIECE = _m(
    "M-I1IO-DRIVE-SHEET-LAID-PIECE",
    "Is piece {page} on the table?",
    "Cut the sheet first. Lay only piece {page} on the bed, as it was printed for the table, with "
    "{corner}, with no other paper on the bed, and nothing over the white tile.\n\n"
    "Then take your hands away from the table and the arm. When you press “The piece is laid, and "
    "my hands are away from the table”, the arm moves at once: it makes its homing at the resting "
    "place, then drives out over the bed to the place where you aim it, and the table lets go of it "
    "there, so that you can push it gently by hand.",
    approved=False)

M_I1IO_DRIVE_ARM_FELT = _m(
    "M-I1IO-DRIVE-ARM-FELT",
    "Does the arm move freely?",
    "The table has let go of the arm. Please push it gently by hand, a few "
    "centimetres in each direction, and tell ChromIQ what you felt. Do not "
    "force it: if it does not move, it is still held by the table's motors.",
    approved=False)

M_I1IO_DRIVE_AIM_PATCH = _m(
    "M-I1IO-DRIVE-AIM-PATCH",
    "Aim at patch {patch}",
    "Push the arm gently by hand until the cross hairs of the sight sit exactly on the "
    "centre of patch {patch}, {corner}, as it is printed on your sheet. The preview shows "
    "that patch ringed. Then press Aimed.\n\n"
    "This chart has no aiming marks, so its corner patches are the three points you aim "
    "at. A patch has no fine point to aim at, as a bracket's corner has, so aim as well as "
    "you can at its middle. ChromIQ works out where every other patch lies from your three "
    "aims.\n\n"
    "The arm should slide easily. If it resists, do not push it. Press Stop.\n\n"
    "ChromIQ only reads where the arm is; it does not move it while you aim.",
    approved=False)

M_I1IO_DRIVE_AIM_BUTTON_PATCH = _m(
    "M-I1IO-DRIVE-AIM-BUTTON-PATCH",
    "You can also use the button on the instrument",
    "Instead of pressing Aimed here, you can press the button on the i1Pro 2 itself, once, "
    "while the cross hairs sit on the centre of patch {patch}. ChromIQ then takes that press "
    "as Aimed for this patch, so your hand can stay on the arm.\n\n"
    "The button never starts a move. Before the arm moves again, ChromIQ tells you on screen "
    "to take your hands away from the table.\n\n"
    "i1Profiler uses the button the same way on the table. ChromIQ's own way of listening for "
    "the press has been tried on one real table so far. If nothing happens when you press it, "
    "simply press Aimed here: nothing is lost.",
    approved=False)

M_I1IO_DRIVE_AIM_BUTTON = _m(
    "M-I1IO-DRIVE-AIM-BUTTON",
    "You can also use the button on the instrument",
    "Instead of pressing Aimed here, you can press the button on the i1Pro "
    "2 itself, once, while the cross hairs sit on mark {mark}. ChromIQ "
    "then takes that press as Aimed for this mark, so your hand can stay on "
    "the arm.\n\n"
    "The button never starts a move. Before the arm moves again, ChromIQ "
    "tells you on screen to take your hands away from the table.\n\n"
    "i1Profiler uses the button the same way on the table. ChromIQ's own way "
    "of listening for the press has been tried on one real table so far. If "
    "nothing happens when you press it, simply press Aimed here: nothing is "
    "lost.",
    approved=False)

#: 4.3.57 (item 32): added to M-I1IO-DRIVE-AIM (or -AIM-PATCH) when a button wait was started
#: for these aims but the helper did not answer press_armed for this mark within
#: job.BUTTON_ARMED_WAIT_S (or it stopped, or the last wait still holds the instrument): the
#: button is not offered, the panel's Aimed is the way.
M_I1IO_DRIVE_AIM_BUTTON_NOT_NOW = _m(
    "M-I1IO-DRIVE-AIM-BUTTON-NOT-NOW",
    "Please press Aimed on the screen",
    "The button on the instrument cannot answer this question right now: ChromIQ's reading "
    "program did not confirm that it is listening for the press. So please press Aimed on the "
    "screen once the cross hairs sit where they should. It counts exactly the same as the "
    "button.\n\n"
    "At the next aiming question, ChromIQ tries the button again.",
    approved=False)

M_I1IO_DRIVE_STRIP_OPTION = _m(
    "M-I1IO-DRIVE-STRIP-OPTION",
    "How the table reads each row",
    "For a chart made for the i1iO table, “Patch-by-patch mode (-p)” decides how the table "
    "reads your chart.\n\n"
    "Ticked (the default for a table chart): the arm stops on every patch, and the i1Pro 2 "
    "takes one reading there. This is the careful way, and it is the one we recommend.\n\n"
    "Not ticked: the arm drives along the whole row while the i1Pro 2 reads all the time, the "
    "way i1Profiler reads a row. Afterwards ChromIQ finds each patch in those readings by "
    "where the arm was at the time. This is much faster.\n\n"
    "Reading by strips is a first try. It is built from recordings of i1Profiler, and so far "
    "it has been used on only one real table. ChromIQ never guesses a value: a row that cannot "
    "be cut cleanly into its patches is not kept, and you can read it again, or read it patch "
    "by patch. A row that is too long for one strip move is read patch by patch by itself. If "
    "a strip move might still be waiting at the end, ChromIQ tells you to switch the table off "
    "with its power switch.\n\n"
    "Every table chart starts ticked, unless you saved another choice for the table: Save as "
    "Defaults on this tab keeps your choice for every table chart, and Preferences > Beta can "
    "change it as well. A project that keeps its own setting opens with its own. Charts for "
    "other instruments keep their own patch-by-patch setting.",
    approved=False)

M_I1IO_DRIVE_STRIP_DEFAULT_OFFER = _m(
    "M-I1IO-DRIVE-STRIP-DEFAULT-OFFER",
    "Reading rows as strips worked for this chart",
    "Every row of this chart was read as a strip, and none of them failed or had to be read "
    "again. Make reading rows as strips the default for the table? Every later table chart "
    "then starts with “Patch-by-patch mode (-p)” not ticked. Reading by strips is still a "
    "first try, and you can change this at any time with Save as Defaults on the Measure "
    "tab or in Preferences > Beta.",
    approved=False)

M_I1IO_DRIVE_STRIP_FIRST_TRY = _m(
    "M-I1IO-DRIVE-STRIP-FIRST-TRY",
    "Rows are read as strips",
    "“Patch-by-patch mode (-p)” is off, so the table reads each row as a strip: the arm drives "
    "along the row while the i1Pro 2 reads all the time, as i1Profiler does. This is a first "
    "try, so far on only one real table. Every row that cannot be cut cleanly into its patches "
    "is offered to you again, or patch by patch. To read patch by patch instead, press Not "
    "now, tick “Patch-by-patch mode (-p)” and press START MEASUREMENT again.",
    approved=False)

#: THE X-Rite i1Pro 2 DUAL SCAN ON THE i1iO 2 TABLE (2026-11-18, a first try; the owner: "you
#: have the commands so you will do patch by patch and strip mode so it can be tried"): the
#: table panel's first page with the dual scan on, rows (strip) or patch by patch. {chosen}
#: the condition chosen in the filter row (M0, M1 or M2).
M_I1IO_DRIVE_DUAL_ROWS = _m(
    "M-I1IO-DRIVE-DUAL-ROWS",
    "M1 and M2 by a dual scan (beta, a first try)",
    "The dual scan is switched on (Preferences > Beta), so the table reads every row "
    "twice, as i1Profiler does: first forward with the lamp, then straight back over the "
    "same row with the UV light. ChromIQ works out M1 and M2 from the two passes and "
    "keeps M0 as well. Build Profile starts at {chosen}, the condition chosen in the "
    "filter row. The calibration also reads the white tile with the UV light, so keep the"
    " white tile clean and uncovered.\n\nThis has been tried on one real table so far, and "
    "some rows had to be read again. Every"
    " command it sends to the table and to the i1Pro 2 was recorded from i1Profiler on a "
    "volunteer's table, and ChromIQ keeps every reading of both passes in this "
    "measurement's folder so that the first real runs can be checked. A row whose second "
    "pass does not match its first is offered to you again, as a row or patch by patch.",
    approved=False)

M_I1IO_DRIVE_DUAL_SPOT = _m(
    "M-I1IO-DRIVE-DUAL-SPOT",
    "M1 and M2, patch by patch (beta, a first try)",
    "The dual scan is switched on (Preferences > Beta), so the i1Pro 2 reads every patch "
    "twice on the same spot, as i1Profiler does: once with its lamp and once with its UV "
    "light. The table moves exactly as in any measurement patch by patch. ChromIQ works "
    "out M1 and M2 and keeps M0 as well. Build Profile starts at {chosen}, the condition "
    "chosen in the filter row. The calibration also reads the white tile with the UV "
    "light.\n\nThis has not been tried on a real table yet. A patch whose reading with the "
    "UV light does not succeed is read again, both readings together.",
    approved=False)

#: START of a chart whose patches are too short for a dual row (the chart layout "Compact"), rows
#: as strips chosen: the question before anything is opened or moves. {n} patches, {low} and {high}
#: minutes from the recorded pace (spot.DUAL_SPOT_PATCH_S). Read patch by patch / Not now
M_I1IO_DRIVE_DUAL_SPOT_WHOLE = _m(
    "M-I1IO-DRIVE-DUAL-SPOT-WHOLE",
    "With the dual scan, this chart is read patch by patch",
    "The patches of this chart are too short to be read twice in one movement of the arm, as the "
    "dual scan does. So the table reads every patch by itself, once with the lamp and once with "
    "the UV light. For {n} patches that takes about {low} to {high} minutes.\n\n"
    "To read the rows as strips instead, much faster and with M0 only, press “Not now”, switch "
    "the dual scan off in Preferences > Beta and start again.",
    approved=False)

#: a row whose patches are too short for a dual row: read patch by patch with the dual scan
M_I1IO_DRIVE_DUAL_PATCHES_TOO_SHORT = _m(
    "M-I1IO-DRIVE-DUAL-PATCHES-TOO-SHORT",
    "This row is read patch by patch",
    "The patches of row {row} are too short to be read twice as a strip at the speed the "
    "dual scan uses, so ChromIQ reads this row patch by patch, still with the dual scan. "
    "Nothing else changes.",
    approved=False)

M_I1IO_DRIVE_STRIP_TOO_LONG = _m(
    "M-I1IO-DRIVE-STRIP-TOO-LONG",
    "This row is read patch by patch",
    "Row {row} is too long to be read in one strip move on the table, so ChromIQ reads it "
    "patch by patch instead. Nothing else changes.",
    approved=False)

#: until 4.3.65 such a row was said to be too long
M_I1IO_DRIVE_STRIP_PATCHES_SHORT = _m(
    "M-I1IO-DRIVE-STRIP-PATCHES-SHORT",
    "This row is read patch by patch",
    "The patches of row {row} are too short for the instrument to take enough readings of each "
    "while the arm moves, so ChromIQ reads this row patch by patch instead. Nothing else "
    "changes.",
    approved=False)

M_I1IO_DRIVE_STRIP_OUTSIDE_AREA = _m(
    "M-I1IO-DRIVE-STRIP-OUTSIDE-AREA",
    "This row is read patch by patch",
    "To read row {row} as a strip, the arm would have to start or end the strip outside the "
    "part of the table ChromIQ may send it to now. So ChromIQ reads this row patch by patch "
    "instead. Nothing else changes.",
    approved=False)

M_I1IO_DRIVE_STRIP_NOT_POSSIBLE = _m(
    "M-I1IO-DRIVE-STRIP-NOT-POSSIBLE",
    "This row is read patch by patch",
    "In the chart's side file, row {row} is not one straight run of at least 10 mm. So "
    "ChromIQ reads this row patch by patch instead. Nothing else changes.",
    approved=False)

#: item 80b (2026-11-29, Preferences > Beta, "If a row cannot be read as a strip, read it patch by
#: patch by itself", off by default): a strip row refused for its readings after its move ended is
#: read patch by patch by itself, once. The panel's state line, the notice area and the Measure
#: tab's log. {why} the strip's reason as a clause (the failed-row page's words)
M_I1IO_DRIVE_STRIP_AUTO_PATCH = _m(
    "M-I1IO-DRIVE-STRIP-AUTO-PATCH",
    "Reading row {row} patch by patch",
    "Row {row} could not be read as a strip: {why}. ChromIQ is now reading the row again, one "
    "patch at a time, by itself. This takes longer, but it is the careful way. You do not need to "
    "do anything: the arm moves on by itself.",
    approved=False)

#: item 80b (fix round, 29 Nov): the automatic try ended with the row read; it takes the place of
#: M-I1IO-DRIVE-STRIP-AUTO-PATCH in the notice area and the tab's log (a failed try clears the
#: notice: the failed-row page speaks)
M_I1IO_DRIVE_AUTO_PATCH_DONE = _m(
    "M-I1IO-DRIVE-AUTO-PATCH-DONE",
    "Row {row} was read patch by patch",
    "Row {row} was read patch by patch, and ChromIQ uses those values.",
    approved=False)

#: item 80b: the first paragraph of the failed-row page (M-I1IO-DRIVE-ROW-FAILED) when the row was
#: tried as a strip and then patch by patch by itself, and neither gave usable values.
#: {strip_why} the strip's reason as a clause
M_I1IO_DRIVE_ROW_FAILED_AFTER_AUTO = _m(
    "M-I1IO-DRIVE-ROW-FAILED-AFTER-AUTO",
    "Row {row} was tried in both ways",
    "ChromIQ first tried to read row {row} as a strip, but the strip could not be used: "
    "{strip_why}. It then read the row patch by patch by itself, and that did not give usable "
    "values either. Please choose how to go on.",
    approved=False)

#: THE ROW IDENTITY CHECK (workflow/i1io/table/identity.py): the colours of a row are not this
#: row's. {piece} the page of a chart of several pages, {other} "; they look like row 4" or
#: "; they look like page 2", or nothing
M_I1IO_DRIVE_OTHER_PIECE = _m(
    "M-I1IO-DRIVE-OTHER-PIECE",
    "Is the right sheet on the table?",
    "The arm is held where the row ended and does not move. The colours ChromIQ just read do not "
    "look like page {page} of this chart{other}. ChromIQ has not kept this row yet. Please look "
    "at the sheet on the table, without moving it.\n\nIf it is the right sheet and it was not "
    "moved or swapped, press “It is the right sheet, and it was not moved”: the row is kept and "
    "ChromIQ reads on. Otherwise press “End measurement” below: the row is not kept. Before anything else is read "
    "the arm goes to its resting place, you lay the right sheet, and ChromIQ asks you to aim at its marks again.",
    approved=False)
#: the same on a chart whose pages are pieces of a larger sheet
M_I1IO_DRIVE_OTHER_OF_PIECES = _m(
    "M-I1IO-DRIVE-OTHER-OF-PIECES",
    "Is the right piece on the table?",
    "The arm is held where the row ended and does not move. The colours ChromIQ just read do not "
    "look like piece {page} of this chart{other}. ChromIQ has not kept this row yet. Please look "
    "at the piece on the table, without moving it: the number printed on it says which one it is, "
    "and no other paper may lie on the bed.\n\nIf it is the right piece and it was not moved or "
    "swapped, press “It is the right piece, and it was not moved”: the row is kept and ChromIQ "
    "reads on. Otherwise press "
    "“End measurement” below: the row is not kept. Before anything else is read the arm goes to its resting place, "
    "you lay the right piece, and ChromIQ asks you to aim at its marks again.",
    approved=False)
#: the same on a chart of one page
M_I1IO_DRIVE_OTHER_SHEET = _m(
    "M-I1IO-DRIVE-OTHER-SHEET",
    "Is the right sheet on the table?",
    "The arm is held where the row ended and does not move. The colours ChromIQ just read do not "
    "look like this chart{other}. ChromIQ has not kept this row yet. Please look at the sheet on "
    "the table, without moving it.\n\nIf it is the right sheet and it was not moved or swapped, "
    "press “It is the right sheet, and it was not moved”: the row is kept and ChromIQ reads on. "
    "Otherwise press “End "
    "measurement” below: the row is not kept. Before anything else is read the arm goes to its resting place, you "
    "lay the right sheet, and ChromIQ asks you to aim at its marks again.",
    approved=False)
#: a row the check found one or two patches off: the Measure tab's log (the failed-row page's
#: {why} says the same as a clause)
M_I1IO_DRIVE_ROW_NOT_IN_PLACE = _m(
    "M-I1IO-DRIVE-ROW-NOT-IN-PLACE",
    "A row read beside its place",
    "Row {row} was read one or two patches beside its place, so none of it was kept. Please look "
    "how the sheet lies, without moving it. If it lies off its place, end the step and aim at its "
    "marks again.",
    approved=False)

#: the failed-row page's last paragraph for such a row: ending the step gives the aims up
M_I1IO_DRIVE_ROW_AIM_AGAIN = _m(
    "M-I1IO-DRIVE-ROW-AIM-AGAIN",
    "A row read beside its place: aim again",
    "If the sheet lies off its place, if it was moved, or if it is not the right one, choose “End "
    "this step” and then “Next step”: the arm goes to its resting place, you lay the right sheet, "
    "ChromIQ asks you to aim at its marks again, and then this row is read. Please do not move the "
    "sheet just to read the row again: without aiming again, every row after it would be read beside "
    "its place.",
    approved=False)
M_I1IO_DRIVE_ROW_AIM_AGAIN_PIECE = _m(
    "M-I1IO-DRIVE-ROW-AIM-AGAIN-PIECE",
    "A row read beside its place: aim again",
    "If the piece lies off its place, if it was moved, or if it is not the right one, choose “End "
    "this step” and then “Next step”: the arm goes to its resting place, you lay the right piece, "
    "ChromIQ asks you to aim at its marks again, and then this row is read. Please do not move the "
    "piece just to read the row again: without aiming again, every row after it would be read beside "
    "its place.",
    approved=False)

#: the same for a row read patch by patch
M_I1IO_DRIVE_ROW_NOT_IN_PLACE_SPOT = _m(
    "M-I1IO-DRIVE-ROW-NOT-IN-PLACE-SPOT",
    "A row read beside its place",
    "Row {row} was read one or two patches beside its place, so none of it was kept. Please look "
    "how the sheet lies, without moving it. If it lies off its place, end the step and aim at its "
    "marks again.",
    approved=False)

#: 4.3.69 (item 76, workflow/i1io/table/page_blend.py): the page blend check found the rows of a
#: page partly read on their neighbouring rows. The failed-row page's {why} (a clause)
M_I1IO_DRIVE_PAGE_BESIDE = _m(
    "M-I1IO-DRIVE-PAGE-BESIDE",
    "Rows read on a sheet shifted across the rows",
    "the colours of this row and of the rows read before it since you aimed at the marks are partly "
    "those of their neighbouring rows, because the paper lies a few millimetres off, across the "
    "rows, from where you aimed at its marks; none of these rows is kept, and no row is kept until "
    "you have aimed at the marks again",
    approved=False)

#: the ending after "End measurement" at the question whether the right sheet lies there: the
#: rows read before it that the check could not judge stay, and are named ({strips} their letters)
M_I1IO_DRIVE_ROWS_NOT_JUDGED = _m(
    "M-I1IO-DRIVE-ROWS-NOT-JUDGED",
    "Rows ChromIQ could not judge",
    "You ended the measurement because the wrong sheet may have been on the table. ChromIQ did "
    "not keep the row it asked you about. It could not judge the colours of these strips, so "
    "they are kept: {strips}. They were read before ChromIQ asked you, and they could be from "
    "the wrong sheet. Nothing is deleted without you. If you are not sure, choose “Discard and "
    "stop” and measure the chart again.",
    approved=False)

#: 4.3.53: the message of each reason a row is read patch by patch in a strip session (the
#: job's strip_fallback event; the panel's state line and the Measure tab's log), None for a
#: reason that has its own words (only some patches wanted)
STRIP_FALLBACK_MESSAGE = {
    "strip_row_too_long": "M_I1IO_DRIVE_STRIP_TOO_LONG",
    "strip_row_patches_too_short": "M_I1IO_DRIVE_STRIP_PATCHES_SHORT",
    "strip_row_outside_area": "M_I1IO_DRIVE_STRIP_OUTSIDE_AREA",
    "strip_row_too_short": "M_I1IO_DRIVE_STRIP_NOT_POSSIBLE",
    "strip_row_not_on_a_line": "M_I1IO_DRIVE_STRIP_NOT_POSSIBLE",
    "dual_row_patches_too_short": "M_I1IO_DRIVE_DUAL_PATCHES_TOO_SHORT",
    "strip_row_not_in_its_place": "M_I1IO_DRIVE_ROW_NOT_IN_PLACE",
    "row_not_in_its_place": "M_I1IO_DRIVE_ROW_NOT_IN_PLACE_SPOT",
}


def strip_fallback_text(why: str, row, pieces: bool = False) -> "str | None":
    """The body of the message for a row read patch by patch for the reason *why* (4.3.53),
    or None when *why* has no message of its own. *pieces*: on a chart in pieces."""
    name = STRIP_FALLBACK_MESSAGE.get(str(why or ""))
    if name is None:
        return None
    return of_pieces(globals()[name], pieces).render(row=row)[1]


#: The words of a message about a row of a page, and of one of a piece.
_PIECE_WORDS = (("of page {page}", "of piece {page}"), ("on page {page}", "on piece {page}"),
                ("of this page", "of this piece"), ("on this page", "on this piece"),
                ("of the page", "of the piece"), ("how the sheet lies", "how the piece lies"),
                ("the sheet may lie", "the piece may lie"),
                ("If the sheet may have moved", "If the piece may have moved"))


def of_pieces(msg, pieces: bool = True):
    """*msg*, or on a chart in pieces (*pieces*) its twin that speaks of the piece
    (`PIECE_MESSAGES`)."""
    return PIECE_MESSAGES.get(msg.id, msg) if pieces else msg


def _piece_twin(msg):
    body = msg.body
    for a, b in _PIECE_WORDS:
        body = body.replace(a, b)
    return _m(msg.id + "-PIECE", msg.title, body, approved=False)


M_I1IO_DRIVE_ROW_FAILED_STRIP = _m(
    "M-I1IO-DRIVE-ROW-FAILED-STRIP",
    "Row {row} could not be read as a strip",
    "The arm is held where the strip move ended. Before it moves again, ChromIQ asks you to "
    "take your hands away from the table and the arm.\n\n"
    "Row {row} of page {page} could not be read as a strip: {why}. ChromIQ uses none of "
    "this row's values, because it never guesses a value. What would you like to do?\n"
    "  •  Read it again as a strip.\n"
    "  •  Read it patch by patch: slower, and the careful way.\n"
    "  •  Skip it: the measurement is saved without this row, and you can read it later.\n"
    "  •  End this step.",
    approved=False)

#: shown IN PLACE of M-I1IO-DRIVE-ROW-FAILED-STRIP when that attempt sent no move (the job's
#: "moved"): nothing is held "where the strip move ended", and the first answer is no loop
M_I1IO_DRIVE_ROW_FAILED_STRIP_NOT_MOVED = _m(
    "M-I1IO-DRIVE-ROW-FAILED-STRIP-NOT-MOVED",
    "Row {row} could not be read as a strip",
    "ChromIQ did not move the arm this time. Before it moves, ChromIQ asks you to take your "
    "hands away from the table and the arm.\n\n"
    "Row {row} of page {page} could not be read as a strip: {why}. Nothing was read this time. "
    "What would you like to do?\n"
    "  •  Read it again as a strip. If the reason above says what to do, please do that first. "
    "If the same reason comes again, choose another answer.\n"
    "  •  Read it patch by patch: slower, but without the strip move.\n"
    "  •  Skip it: the measurement is saved without this row, and you can read it later.\n"
    "  •  End this step.",
    approved=False)

#: 4.3.54 (the row placement check's fix round): shown IN PLACE of M-I1IO-DRIVE-ROW-FAILED-STRIP,
#: once per page, when the row placement check has refused a SECOND row of that page; its four
#: answers: again as a strip / "Rest patch by patch" (this row and every row after it on the
#: page) / skip / end this step. {why} the reason as a clause
M_I1IO_DRIVE_ROW_PLACEMENT_REST = _m(
    "M-I1IO-DRIVE-ROW-PLACEMENT-REST",
    "Row {row} could not be read as a strip",
    "The arm is held where the strip move ended. Before it moves again, ChromIQ asks "
    "you to take your hands away from the table and the arm.\n\nRow {row} of page "
    "{page} could not be read as a strip: {why}. This is the second row of this page "
    "where that happened: the sheet may lie a little off the marks you aimed at. "
    "ChromIQ uses none of this row's values, because it never guesses a value. What "
    "would you like to do?\n  •  Read it again as a strip.\n  •  Rest patch by "
    "patch: this row and every row after it on this page, each patch on its own, so "
    "this does not matter. The rows read so far keep their values.\n  •  Skip it: "
    "the measurement is saved without this row, and you can read it later.\n  •  End "
    "this step. If the sheet may have moved, end the measurement and start it again: "
    "you aim again, and Continue Measurement reads only the rows that are still "
    "missing.",
    approved=False)

#: 4.3.50 (Basti's rule of 19 Nov 2026, as by hand): a dual row whose first pass (the lamp) was
#: read and kept while its second pass (the UV light) could not be used: the row has M0 only,
#: every other row keeps its M1 and M2. {why} the second pass's reason as a clause
M_I1IO_DRIVE_ROW_M0_ONLY_STRIP = _m(
    "M-I1IO-DRIVE-ROW-M0-ONLY-STRIP",
    "Row {row} has M0 only for now",
    "The arm is held where the strip move ended. Before it moves again, ChromIQ asks you to "
    "take your hands away from the table and the arm.\n\n"
    "The first pass of row {row} on page {page}, with the lamp, was read and is kept, so this "
    "row has its M0 values. Its second pass, with the UV light, could not be used: {why}. So "
    "this row has no M1 and M2 yet; every other row keeps its own. What would you like to "
    "do?\n"
    "  •  Read it again as a strip, with both passes.\n"
    "  •  Read it patch by patch: slower, but more careful.\n"
    "  •  Skip it: the row keeps M0 only. Continue Measurement, with the dual scan still "
    "switched on, reads it again later with both passes.\n"
    "  •  End this step.",
    approved=False)

#: ...the same for a row read patch by patch whose reading program wrote no M1 and M2
M_I1IO_DRIVE_ROW_M0_ONLY = _m(
    "M-I1IO-DRIVE-ROW-M0-ONLY",
    "Row {row} has M0 only for now",
    "Row {row} of page {page} was read, and its M0 values are kept, but the reading program "
    "did not write the row's M1 and M2 values. So this row has no M1 and M2 yet; every other "
    "row keeps its own.\n\n"
    "•  Read it again: ChromIQ first asks you to take your hands away, then reads the row "
    "again with the UV light too.\n•  Skip it: the row keeps M0 only. Continue Measurement, "
    "with the dual scan still switched on, reads it again later.\n•  End this step: nothing "
    "more is read now, and nothing moves until you choose what happens next.",
    approved=False)

#: ...and when the reading program said that it could not write them (the row ended there): no
#: "Read it again", which would end the same way. Answers: Skip it / End this step
M_I1IO_DRIVE_ROW_M1_M2_NOT_WRITTEN = _m(
    "M-I1IO-DRIVE-ROW-M1-M2-NOT-WRITTEN",
    "The M1 and M2 values of row {row} could not be saved",
    "ChromIQ stopped reading row {row} of page {page}, because the reading program could not "
    "write the row's M1 and M2 values into this run's folder. The M0 values read so far are "
    "kept. Reading the row again now would end the same way, so ChromIQ does not offer it.\n\n"
    "Please check that the disk is not full and that ChromIQ may write into this run's folder.\n\n"
    "•  Skip it: ChromIQ goes on with the next row. Continue Measurement, with the dual scan "
    "still switched on, reads this row again later.\n•  End this step: nothing more is read "
    "now, and nothing moves until you choose what happens next.",
    approved=False)

#: item 71 c: the refused aims' reason when both sides of the aimed triangle are off by about the
#: same 1.5 to 8 %, the same way, and the corner is right. Words only: the aims stay refused
M_I1IO_DRIVE_AIMS_SCALED = _m(
    "M-I1IO-DRIVE-AIMS-SCALED",
    "The sheet may have been printed smaller or larger",
    "The three marks lie about {percent} % as far apart on the table as they should on this "
    "sheet, in both directions, and the corner is right. So the sheet was probably printed at "
    "about {percent} %, not at 100 %. ChromIQ does not accept it, and nothing has moved over "
    "your sheet. Please print the sheet again at 100 %, without “Fit to page” and without "
    "scaling. If the sheet was printed at 100 %, you aimed at another point at least once.",
    approved=False)

M_I1IO_DRIVE_FRONT = _m(
    "M-I1IO-DRIVE-FRONT",
    "The arm has not been this far forward on this table yet",
    "This is not an error. Part of your sheet lies closer to you than ChromIQ has moved the arm "
    "on this table so far. So this first time, ChromIQ moves the arm there slowly, 5 mm at a "
    "time, and checks every step. ChromIQ remembers how far the arm went. Next time it does not "
    "ask again, unless a sheet lies even closer to you.\n\n"
    "\u2022  Go forward carefully, my hands are away: the arm moves towards you slowly, and "
    "then it reads the rows. Before the first row, ChromIQ may ask you once more to take your "
    "hands away.\n"
    "\u2022  I will move the sheet: nothing moves. ChromIQ tells you how far to move the sheet "
    "away from you, and then you aim at it again.\n\n"
    "Please take your hands away from the table and the arm before you press “Go forward "
    "carefully, my hands are away”. The arm starts at once, or right after ChromIQ's question "
    "about the last step if it asks one. First it moves at normal speed to the place where the "
    "slow steps start, inside the part of the table it has already reached. Usually this first "
    "move goes away from you. You can press Stop between two slow steps: the arm then goes no "
    "further forward.\n\n"
    "If the arm cannot go further, it stops. ChromIQ then moves it no further forward, offers "
    "to bring it home and tells you how far to move the sheet. If the table reports an error or "
    "does not answer, ChromIQ sends nothing more and tells you what to do. To stop the arm at "
    "once at any time, switch the table off at its power switch.",
    approved=False)

M_I1IO_DRIVE_FIRST_VISIT = _m(
    "M-I1IO-DRIVE-FIRST-VISIT",
    "A move to a part of the table not driven before",
    "The next move takes the arm to a part of the table where this table's arm "
    "has not been before. It stays inside the area ChromIQ allows. ChromIQ "
    "remembers it for this table, so it asks this only once for each new part.\n\n"
    "To make this move, please take your hands away from the table and the "
    "arm, and then press “Make this move, my hands are away”: the arm makes "
    "it at once. If you say No, nothing moves and this step ends.",
    approved=False)

M_I1IO_DRIVE_READER_CONSENT = _m(
    "M-I1IO-DRIVE-READER-CONSENT",
    "ChromIQ now opens the i1Pro 2",
    "To read the patches, ChromIQ opens the i1Pro 2 in the table's arm with "
    "the ArgyllCMS library, as when you measure by hand.{mac}\n\n"
    "If you say No, nothing is read, and the arm stays where it is.",
    approved=False)

M_I1IO_DRIVE_READER_CONSENT_MAC = _m(
    "M-I1IO-DRIVE-READER-CONSENT-MAC",
    "On a Mac",
    "\n\nOn a Mac this closes X-Rite's small background helper for the "
    "instrument (i1ProDeviceService) if it is using the instrument, for up "
    "to two seconds; macOS normally starts it again by itself. X-Rite's "
    "other helper (xrdd) is not touched. On the one Mac where this has been "
    "tried, i1Profiler found the instrument and the table normally "
    "afterwards. The calibration is kept where a later reading by hand finds "
    "it.",
    approved=False)

# --- PROPOSED (4.3.52): the countdown, the consent's reader part and the table's log -------
# Preferences > Beta's two sub-options of "X-Rite i1iO support" (the owner, 2026-11-19, W7, W8).
# {countdown} is COUNTDOWN_SENTENCE (empty when the job's UNGUIDED_COUNTDOWN_S is 0); {alarm}
# is one of the two ALARM sentences (ui.i1io_table_window.ALARM_IGNORES_SOUND_SETTING).

M_I1IO_DRIVE_COUNTDOWN = _m(
    "M-I1IO-DRIVE-COUNTDOWN",
    "The arm is about to move",
    "The arm moves in {n} seconds. Please keep your hands away from the table and the "
    "arm. To keep the arm where it is, press Stop.\n\n"
    "Please check: only your sheet lies on the table, and the arm's height is set for this "
    "paper.",
    body_one=(
        "The arm moves in 1 second. Please keep your hands away from the table and the "
        "arm. To keep the arm where it is, press Stop.\n\n"
        "Please check: only your sheet lies on the table, and the arm's height is set for "
        "this paper."),
    count_key="n", approved=False)

M_I1IO_DRIVE_START_UP_ARM = _m(
    "M-I1IO-DRIVE-START-UP-ARM",
    "The table has just been switched on",
    "The table was just switched on. Is the arm at its resting place, over the small white "
    "tile?\n"
    "\n"
    "•  Yes: ChromIQ starts the table the way i1Profiler does. The arm moves during the "
    "start-up and ends at its resting place. {countdown}Please keep your hands away from the "
    "table and the arm.\n"
    "•  No, it is out: ChromIQ starts the table all the same. The start-up brings the arm "
    "home: the table has done that with an arm moved away from its resting place by hand. "
    "Please keep your hands away from the table and the arm.\n"
    "•  Not now: ChromIQ lets go of the table, and nothing moves. You can start again later "
    "with START MEASUREMENT.\n"
    "\n"
    "To stop the arm at once, switch the table off at its power switch.",
    approved=False,
    # 4.3.52 on 4.3.51: it sends the person to i1Profiler 3.8.6 or older, as START-UP does
    needs_old_i1profiler=False)

#: 2026-12-01 (Basti): "Guided, step by step measurement" is removed; its sentences and the
#: page's tick are gone. What stays is what consent version 5 already said of a measurement with
#: it off, which is now every measurement, plus one sentence from the removed help (the arm goes
#: into parts not visited before and creeps towards the front without asking; the safety
#: review's S-6). CONSENT_VERSION stays 5
M_I1IO_DRIVE_CONSENT_GUIDANCE = _m(
    "M-I1IO-DRIVE-CONSENT-GUIDANCE",
    "How the table measures",
    "Opening the i1Pro 2. To read the patches, ChromIQ opens the i1Pro 2 in the table's "
    "arm with the ArgyllCMS library, as when you measure by hand.{mac}\n\n"
    "ChromIQ does not ask before the arm moves, and it opens the i1Pro 2 without asking. "
    "The arm also goes into parts of the table it has not visited before, and towards the "
    "front in small steps, without asking. "
    "{countdown}Please stay beside the table while it measures, and watch it.\n\n"
    "{alarm}",
    approved=False)

M_I1IO_LOG_HELP = _m(
    "M-I1IO-LOG-HELP",
    "Keep the table's detailed log",
    "ChromIQ writes down everything it says to the table and everything the table answers, "
    "with the times. This helps us improve the table support. It needs a few hundred "
    "kilobytes for each measurement.\n\n"
    "When this is off, ChromIQ still keeps a short line for every movement, everything "
    "around anything that went wrong, and all of your readings. The app's own log always "
    "keeps its lines about the table.",
    approved=False)

#: the sentences the texts above put in for {countdown} and {alarm} (plain strings, not §M
#: messages of their own; their English is in the §M text of each message that uses them)
COUNTDOWN_SENTENCE = "Before the arm moves, ChromIQ shows a countdown of {seconds} seconds. "
ALARM_SENTENCE_WITH_SOUNDS_ON = (
    "When ChromIQ asks you to switch the table off, it plays the “Instrument error” sound, "
    "if “Play sounds during measurement” is ticked on the Measure tab.")
ALARM_SENTENCE_ALWAYS = (
    "When ChromIQ asks you to switch the table off, it plays a warning sound, even when "
    "sounds are switched off in ChromIQ. Please check that the sound of your computer is on.")


def i1io_countdown_sentence(seconds: float) -> str:
    """{countdown} of the guidance texts, for the job's UNGUIDED_COUNTDOWN_S (the caller
    passes it: this module never imports the table package): empty when it is 0."""
    try:
        s = float(seconds)
    except (TypeError, ValueError):
        s = 0.0
    if s <= 0:
        return ""
    return tr(COUNTDOWN_SENTENCE).format(seconds=f"{s:g}")


def i1io_alarm_sentence(ignores_setting: bool) -> str:
    """{alarm} of the consent's guidance part: the sentence that is true for the alarm."""
    if ignores_setting:
        return tr("When ChromIQ asks you to switch the table off, it plays a warning sound, "
                  "even when sounds are switched off in ChromIQ. Please check that the sound "
                  "of your computer is on.")
    return tr("When ChromIQ asks you to switch the table off, it plays the “Instrument error” "
              "sound, if “Play sounds during measurement” is ticked on the Measure tab.")


M_I1IO_DRIVE_CAL_PLACE = _m(
    "M-I1IO-DRIVE-CAL-PLACE",
    "Where should the i1Pro 2 be calibrated?",
    "Before it reads, the i1Pro 2 measures a white tile to calibrate itself. "
    "ChromIQ uses the table's white tile unless you choose otherwise here or in "
    "Preferences > Beta, and remembers your choice.\n\n"
    "•  On the table's white tile (the default): the instrument stays in the "
    "arm. This is how i1Profiler does it.\n"
    "•  On the instrument's own white tile: you lift the instrument out of the "
    "arm's holder and set it on its own tile; it stays connected by its cable. "
    "ChromIQ calibrates it there, and then you put it back into the arm.\n\n"
    "On a real i1iO 2 both places gave the same white within 0.13 ΔE00 on "
    "average, a difference nobody can see, so the table's tile is the easier "
    "choice.",
    approved=False)

#: 2026-11-29 (option A of the wavelength study): the (i) of Preferences > Beta > "Calibrate
#: the i1Pro 2 of a table measurement", its second paragraph. The i1Pro 2 corrects its own
#: wavelength scale at every calibration with a built-in reference light (X-Rite's design,
#: which ArgyllCMS follows); i1Profiler does so by hand, but took no such reading in either
#: recording of it on the i1iO table, and its table readings behave as if the light is not
#: used. Said as seen, not as how i1Profiler works (safety review 2026-11-29); the sizes are the
#: owner's instrument at about 1.1 nm. The headline is not shown.
M_I1IO_WAVELENGTH_HELP = _m(
    "M-I1IO-WAVELENGTH-HELP",
    "Why ChromIQ's table readings can differ a little from i1Profiler's",
    "Why ChromIQ's readings on the table can differ a little from i1Profiler's: at every "
    "calibration the i1Pro 2 measures a small reference light built into it and corrects its "
    "own wavelength scale with it. This is X-Rite's own design. i1Profiler makes this "
    "correction when you measure by hand, and ChromIQ makes it the same way, as ArgyllCMS "
    "does. In the recordings we have of i1Profiler on the i1iO table, it took no reading of "
    "this light, and its table readings behave as if the light is not used (we cannot see "
    "how i1Profiler works inside). So ChromIQ's table readings can differ from i1Profiler's "
    "table readings by a small, even amount: about 0.3 ΔE00 on average, about half a ΔE00 on "
    "greys and about 1 ΔE00 on strong reds. That difference comes from the instrument's "
    "scale, not from your print. ChromIQ reads every row of a table measurement with the "
    "scale of its calibration, and calibrates again when a row could not take it up.",
    approved=False)

M_I1IO_DRIVE_STORED_WHITE_REFUSED = _m(
    "M-I1IO-DRIVE-STORED-WHITE-REFUSED",
    "The table's stored white values are not used this time",
    "A table measurement uses the white tile values stored in the table, as "
    "i1Profiler does (the default, in Preferences > Beta), but {why}.\n\n"
    "So this measurement uses the i1Pro 2's own white reference, as when you "
    "measure by hand, and everything else goes on as usual. Nothing was "
    "written into the table.",
    approved=False)

M_I1IO_DRIVE_CAL_OWN_TILE = _m(
    "M-I1IO-DRIVE-CAL-OWN-TILE",
    "Put the i1Pro 2 on its own white tile",
    "Please lift the i1Pro 2 out of the arm's holder and set it on its own "
    "white calibration tile, as when you calibrate it by hand. Nothing moves "
    "while the instrument is out of the arm.\n\n"
    "Press Ready when it sits on the tile.",
    approved=False)

M_I1IO_DRIVE_CAL_RESEAT = _m(
    "M-I1IO-DRIVE-CAL-RESEAT",
    "Put the i1Pro 2 back into the arm",
    "The calibration is done. Please put the i1Pro 2 back into the arm's "
    "holder, seated as before, with its cable free so that it cannot catch.\n\n"
    "The arm does not move until you press Seated.",
    approved=False)

M_I1IO_DRIVE_ROW_FAILED = _m(
    "M-I1IO-DRIVE-ROW-FAILED",
    "Row {row} could not be read",
    "Row {row} of page {page} could not be read: {why}. The row counts as "
    "missing until it has been read completely; the rows read before it are "
    "kept.\n\n"
    "\u2022  Read it again: ChromIQ first asks you to take your hands away, "
    "then reads the row again. You can read it again as often as you like.\n"
    "\u2022  Skip it: the row stays missing; a later measurement with "
    "\u201cRefine / resume existing measurement (-r)\u201d reads it.\n"
    "\u2022  End this step: nothing more is read now, and nothing moves until "
    "you choose what happens next.",
    approved=False)

#: safety review 81, S2: the same page when the page blend check refused the row: the rows read
#: before it on these aims are NOT kept (its reason says so), so the sentence that says they are
#: is left out. Safety review 81b: End this step is the one answer (strips and patch by patch)
M_I1IO_DRIVE_ROW_FAILED_BESIDE = _m(
    "M-I1IO-DRIVE-ROW-FAILED-BESIDE",
    "Row {row} could not be read",
    "Row {row} of page {page} could not be read: {why}.\n\n"
    "\u2022  End this step: nothing more is read now, and nothing moves until "
    "you choose what happens next.",
    approved=False)

M_I1IO_DRIVE_ROW_NOT_AGAIN = _m(
    "M-I1IO-DRIVE-ROW-NOT-AGAIN",
    "Reading it again is not possible now",
    "Reading this row again is not possible now: {why}",
    approved=False)

M_I1IO_DRIVE_REPORT = _m(
    "M-I1IO-DRIVE-REPORT",
    "Did the table and the arm do what you expected?",
    "{step}\n\n"
    "{next}\n\n"
    "We ask this after each step because this measurement was stopped or had "
    "a problem. Your next measurement runs without these questions again. If "
    "anything looks or sounds wrong at any time, press Report a "
    "problem, or switch the table off at its power switch.",
    approved=False)

M_I1IO_DRIVE_PROBLEM = _m(
    "M-I1IO-DRIVE-PROBLEM",
    "Report a problem",
    "•  Send nothing more: nothing more is sent to the table in this "
    "measurement. A move that has already started finishes first, because the "
    "table never stops half way through a command.\n"
    "•  Something looks or sounds wrong: nothing more moves except "
    "bringing the arm home, which ChromIQ offers and asks about before it "
    "moves.\n\n"
    "Either way your readings so far are kept, and you can tell us in your "
    "own words what happened. To stop the arm at once, switch the table off "
    "at its power switch.",
    approved=False)

M_I1IO_DRIVE_NOTE = _m(
    "M-I1IO-DRIVE-NOTE",
    "What went wrong? (optional)",
    "What you type here goes into the diagnostics file of this measurement. "
    "It is only sent to us if you send that file.",
    approved=False)

M_I1IO_DRIVE_NEXT_PAGE = _m(
    "M-I1IO-DRIVE-NEXT-PAGE",
    "Page {page} is read",
    "The arm is back at its resting place. Please take page {page} off the "
    "table and lay page {next} on it, the same way, with nothing else on the "
    "bed. Then press Go on: you will aim at its three marks again.",
    approved=False)

#: the same for a chart whose pages are pieces of a larger sheet
M_I1IO_DRIVE_NEXT_PIECE = _m(
    "M-I1IO-DRIVE-NEXT-PIECE",
    "Piece {page} is read",
    "The arm is back at its resting place. Please take piece {page} off the table and lay piece "
    "{next} on it, the same way, with no other paper on the bed. Then press Go on: you will aim at "
    "its three marks again.",
    approved=False)

M_I1IO_DRIVE_STOPPED_BY_YOU = _m(
    "M-I1IO-DRIVE-STOPPED-BY-YOU",
    "Stopped",
    "You pressed Stop, so ChromIQ stopped before the next move. Nothing "
    "moves until you choose what happens next: bring the arm home, carry on "
    "(ChromIQ asks you to take your hands away first), or end the measurement "
    "and keep or discard what was read.",
    approved=False)

M_I1IO_DRIVE_REFUSED = _m(
    "M-I1IO-DRIVE-REFUSED",
    "ChromIQ did not do this step",
    "{why}\n\nThe true state of the table and the arm is shown on the Measure tab.",
    approved=False)

#: 4.3.49 fix round (safety review 449, SHOULD-3): the page after the creep met what is most
#: likely the end of the arm's travel; the arm DID move, so not "ChromIQ did not do this step"
M_I1IO_DRIVE_FRONT_END = _m(
    "M-I1IO-DRIVE-FRONT-END",
    "The arm stopped short of the front of this sheet",
    "{why}\n\nThe true state of the table and the arm is shown on the Measure tab.",
    approved=False)

#: 4.3.50 (safety review 449, SHOULD-2): the table answered one of the creep's 5 mm steps with
#: a status, refused it, or did not answer it. {what} the case (one sentence each, the window's
#: front_stop_what), {before} / {target} the reading before the step and its target, {way} the
#: numbered way on (the power switch, End measurement, ten seconds off, i1Profiler once),
#: {back_mm} how far further back the sheet needs no step beyond the confirmed front, {log} the
#: diagnostics file
M_I1IO_DRIVE_FRONT_STOPPED = _m(
    "M-I1IO-DRIVE-FRONT-STOPPED",
    "The table stopped during a small step towards the front",
    "{what} ChromIQ sends nothing more to the table in this measurement.\n\n"
    "Before this step the arm stood at {before}. The step was to take it 5 mm further towards "
    "you, to {target}. The table has not reported where the arm stands now.\n\n"
    "{way}\n\n"
    "To measure this sheet, lay it about {back_mm} mm further towards the back of the table "
    "(away from you) and start the measurement again. Please send us the diagnostics file of "
    "this measurement: {log}.",
    approved=False)

M_I1IO_DRIVE_HOME_OFFERED = _m(
    "M-I1IO-DRIVE-HOME-OFFERED",
    "The arm is out over the table",
    "The arm is out over the table, {where}. ChromIQ can bring it home now; "
    "it asks you to take your hands away first.",
    approved=False)

M_I1IO_DRIVE_SWITCH_OFF = _m(
    "M-I1IO-DRIVE-SWITCH-OFF",
    "Switch the table off now",
    "Switch the table off now with its power switch. A move may still be waiting, or a "
    "movement was not reported as finished. Please do not unplug its USB cable instead: that "
    "does not switch the table off, so the move would still be waiting.\n"
    "\n"
    "Leave it off for ten seconds and switch it on again. When this measurement has ended, "
    "press START MEASUREMENT again: ChromIQ starts the table, and the table brings the arm "
    "home. If the table is still in its aiming mode, ChromIQ ends that mode too. Please keep "
    "your hands away from the table and the arm while it moves. Your readings so far are kept. "
    "The diagnostics file of this measurement is {log}.",
    approved=False,
    needs_old_i1profiler=False)

M_I1IO_DRIVE_STOPPED = _m(
    "M-I1IO-DRIVE-STOPPED",
    "ChromIQ has stopped and let go of the table",
    "ChromIQ has stopped and let go of the table, and sends nothing more in this measurement. "
    "The arm last reported {where}.\n"
    "\n"
    "Your readings so far are kept, and you can still save them.\n"
    "\n"
    "To bring the arm home, press START MEASUREMENT for your next measurement: ChromIQ asks "
    "you to take your hands away, then brings the arm home before anything else, and ends the "
    "table's aiming mode if it is still on. If the table does not answer then, switch it off "
    "at its power switch, leave it off for ten seconds, switch it on again and press START "
    "MEASUREMENT: the table's start-up brings the arm home.\n"
    "\n"
    "Please send us the diagnostics file of this measurement: {log}.",
    approved=False,
    needs_old_i1profiler=False)

M_I1IO_DRIVE_LINK_LOST = _m(
    "M-I1IO-DRIVE-LINK-LOST",
    "The table's USB connection was lost",
    "The table's USB connection was lost. The arm last reported {where}; what the table did "
    "after that, ChromIQ cannot know. The safe way back, in this order:\n"
    "\n"
    "1. ChromIQ has stopped and let go of the table.\n"
    "2. Switch the table off with its power switch, wait ten seconds and switch it on again. "
    "Unplugging its USB cable is not enough, because that does not switch the table off.\n"
    "3. Check that the USB cable is plugged in, then press START MEASUREMENT. ChromIQ starts "
    "the table, and the table brings the arm home. If the table is still in its aiming mode, "
    "ChromIQ ends that mode too.\n"
    "4. If ChromIQ does not find the table, restart the computer.\n"
    "\n"
    "Your readings so far are kept. The diagnostics file is {log}.",
    approved=False,
    needs_old_i1profiler=False)

M_I1IO_DRIVE_LINK_LOST_SWITCH_OFF = _m(
    "M-I1IO-DRIVE-LINK-LOST-SWITCH-OFF",
    "Switch the table off: its USB connection was lost",
    "The table's USB connection was lost while a move may still be waiting. First switch the "
    "table off with its power switch, if you have not already, and leave it off for ten "
    "seconds. Please do not unplug its USB cable instead: that does not switch the table off, "
    "so a move that is waiting would still be waiting. Then, in this order:\n"
    "\n"
    "1. ChromIQ has stopped and let go of the table.\n"
    "2. Switch the table on again.\n"
    "3. Check that the USB cable is plugged in, then press START MEASUREMENT. ChromIQ starts "
    "the table, and the table brings the arm home. If the table is still in its aiming mode, "
    "ChromIQ ends that mode too.\n"
    "4. If ChromIQ does not find the table, restart the computer.\n"
    "\n"
    "Your readings so far are kept. The diagnostics file is {log}.",
    approved=False,
    needs_old_i1profiler=False)

M_I1IO_DRIVE_COLD = _m(
    "M-I1IO-DRIVE-COLD",
    "The table has not been started",
    "The table has just been switched on and has not been started yet. ChromIQ has let go of "
    "it, and nothing moved. When you are ready, press START MEASUREMENT again: ChromIQ then "
    "offers to start the table.",
    approved=False,
    needs_old_i1profiler=False)

M_I1IO_DRIVE_COLD_WAY_OUT = _m(
    "M-I1IO-DRIVE-COLD-WAY-OUT",
    "The table's start-up did not finish",
    "The table's start-up did not finish the way it was recorded, so ChromIQ has stopped and "
    "let go of the table. Please switch the table off at its power switch, leave it off for "
    "ten seconds and switch it on again. Then press START MEASUREMENT again: ChromIQ offers "
    "the table's start-up once more. Please send us the diagnostics file of this measurement: "
    "{log}.",
    approved=False,
    needs_old_i1profiler=False)

M_I1IO_DRIVE_FREE_LEFT = _m(
    "M-I1IO-DRIVE-FREE-LEFT",
    "The arm is still free",
    "The arm is still free: the motors have let go of it, and the table is still in the mode "
    "in which you aim by hand. Please leave the arm where it is. You do not need to do "
    "anything else now: the next time you press START MEASUREMENT, ChromIQ asks you to take "
    "your hands away, then brings the arm home and ends that mode before the measurement "
    "starts.",
    # 4.3.53 fix round (rows review SHOULD-3, the owner's ruling of 20 Nov 2026): the power
    # switch and ChromIQ's own START, no longer i1Profiler as the way out
    approved=False)

# --- PROPOSED (4.3.47): ChromIQ stopped and sends nothing more, the measurement still open --
# {free_arm}: M-I1IO-DRIVE-FREE-LEFT as its own paragraph ("\n\n" + its body) when the arm was
# left free out on the table, else empty (safety review 4.3.47, SHOULD-1: before the steps)
M_I1IO_DRIVE_STOPPED_END_FIRST = _m(
    "M-I1IO-DRIVE-STOPPED-END-FIRST",
    "ChromIQ has stopped",
    "ChromIQ has stopped and sends nothing more to the table in this measurement. The arm last "
    "reported {where}.{free_arm}\n"
    "\n"
    "What to do now:\n"
    "1. Press End measurement. Until you do, ChromIQ still holds the table's USB connection.\n"
    "2. Press START MEASUREMENT. ChromIQ asks you to take your hands away, then brings the arm "
    "home from where it is, and ends the table's aiming mode if it is still on.\n"
    "3. If the table does not answer then: switch it off at its power switch, leave it off for "
    "ten seconds, switch it on and press START MEASUREMENT again. Its start-up brings the arm "
    "home.\n"
    "\n"
    "Please send us the diagnostics file of this measurement: {log}.",
    approved=False,
    needs_old_i1profiler=False)

# --- PROPOSED (4.3.48): ChromIQ stopped at a place check, and may bring the arm home itself ----
M_I1IO_DRIVE_HOME_AFTER_STOP = _m(
    "M-I1IO-DRIVE-HOME-AFTER-STOP",
    "The arm is not at its resting place",
    "The arm is not at its resting place. The table reports it at {where}. The motors hold "
    "it there, and nothing is moving.\n\n"
    "ChromIQ can bring it home: press Bring the arm home. ChromIQ asks you first to take your "
    "hands away from the table and the arm. To stop the arm at once, switch the table off at "
    "its power switch.\n\n"
    "The diagnostics file of this measurement is {log}.",
    approved=False)

M_I1IO_DRIVE_HOME_AFTER_STOP_DONE = _m(
    "M-I1IO-DRIVE-HOME-AFTER-STOP-DONE",
    "The arm is at its resting place",
    "ChromIQ has brought the arm home, and the table reports it at its resting place. ChromIQ "
    "sends nothing more in this measurement.\n"
    "\n"
    "{next}",
    approved=False)

#: 2026-11-21 (the owner: "driving the table should work without involving i1profiler"):
#: see workflow/i1io/table/job.py, repair_at_start.
M_I1IO_DRIVE_REPAIR_AT_START = _m(
    "M-I1IO-DRIVE-REPAIR-AT-START",
    "The table is still in its aiming mode",
    "ChromIQ found the table in its aiming mode, the mode in which you aim at the marks by hand. "
    "To end it, ChromIQ brings the arm to its resting place. Then this measurement goes on as "
    "usual.\n"
    "\n"
    "The arm may be anywhere over the table, and from some places it first moves towards the "
    "middle. Please take your hands away from the table and the arm. To stop the arm at once, "
    "switch the table off at its power switch.\n"
    "\n"
    "If you press Not now, nothing moves. ChromIQ offers the same again here, and at your next "
    "START MEASUREMENT.",
    approved=False)

#: item 71 d: the first paragraph of the countdown page that stands in for that question with the
#: guidance off and the arm at its resting place (elsewhere it is asked, item 74)
M_I1IO_DRIVE_REPAIR_COUNTDOWN = _m(
    "M-I1IO-DRIVE-REPAIR-COUNTDOWN",
    "The table is still in its aiming mode",
    "ChromIQ found the table in its aiming mode, the mode in which you aim at the marks by hand. "
    "The arm is at its resting place. To end that mode, ChromIQ moves the arm a little and back "
    "to its resting place. Then this measurement goes on as usual.",
    approved=False)

#: 2026-11-21 (the owner: "driving the table should work without involving i1profiler"):
#: see workflow/i1io/table/job.py, repair_at_start.
M_I1IO_DRIVE_START_UP_AIMING = _m(
    "M-I1IO-DRIVE-START-UP-AIMING",
    "The table has just been switched on",
    "The table is also still in its aiming mode from an earlier measurement. ChromIQ ends that "
    "mode right after the start-up, with the arm at its resting place.",
    approved=False)

#: 2026-11-21 (the owner: "driving the table should work without involving i1profiler"):
#: see workflow/i1io/table/job.py, repair_at_start.
M_I1IO_DRIVE_REPAIR_MIXED = _m(
    "M-I1IO-DRIVE-REPAIR-MIXED",
    "Try to bring the arm home",
    "ChromIQ now tries to bring the arm to its resting place and to end the aiming mode. It "
    "sends the same commands it sends at the end of every measurement. X-Rite's software sends "
    "these commands too, with the aiming mode on and with it off.\n"
    "\n"
    "What is not known: no recording shows a table that answers the way yours did, so ChromIQ "
    "cannot say for sure what the table will do with them.\n"
    "\n"
    "What will move: the arm goes to its resting place. From some places it first moves "
    "towards the middle of the table.\n"
    "\n"
    "Please take your hands away from the table and the arm. To stop the arm at once, switch "
    "the table off at its power switch. If you press Not now, nothing moves.",
    approved=False)

#: 2026-11-21 (the owner: "driving the table should work without involving i1profiler"):
#: see workflow/i1io/table/job.py, repair_at_start.
M_I1IO_DRIVE_START_UP_UNKNOWN = _m(
    "M-I1IO-DRIVE-START-UP-UNKNOWN",
    "The table has just been switched on",
    "The table answered ChromIQ's first question about its state with {a0}. ChromIQ has not "
    "seen this answer before. It ends the same way as the answers of a table that was just "
    "switched on, so ChromIQ offers the same start-up. What the table does with it in this "
    "state is not known. Press Not now if you would rather not try it.",
    approved=False)

# --- PROPOSED (4.3.52): the arm found away from its resting place at a START ------------------
#: The project owner, 2026-11-20: "do you really think it matters for i1profiler or the table how
#: far out the arm is whether the app brings it to home or not? what else should it do if it is
#: not in the place where it is expected?" ONE page, from wherever the arm is: the hands-off
#: question of the START rule's homing (with the guidance off its first paragraph stands above
#: the countdown). Buttons: Not now, Bring the arm home, my hands are away.
M_I1IO_DRIVE_HOME_AT_START = _m(
    "M-I1IO-DRIVE-HOME-AT-START",
    "The arm is not at its resting place",
    "The arm is not at its resting place. ChromIQ can bring it there.\n\nPlease take your "
    "hands away from the table and the arm. To stop the arm at once, switch the table "
    "off at its power switch.",
    approved=False)

#: 4.3.57 (item 21): put ABOVE the homing question (M-I1IO-DRIVE-HOME-AT-START, or the GO
#: page of the homing after a stop) when it is asked again because the held arm read more than
#: its own creep away (session_table.HELD_ARM_MOVED_UNITS) right before the homing; nothing
#: moved. {mm}: how far, in mm.
M_I1IO_DRIVE_ARM_MOVED_ASK_AGAIN = _m(
    "M-I1IO-DRIVE-ARM-MOVED-ASK-AGAIN",
    "The arm moved while ChromIQ waited",
    "Right before bringing the arm home, ChromIQ asked the table where the arm is. It is now "
    "{mm} mm away from the place where it was when ChromIQ asked you. That is more than the "
    "arm moves by itself, so something may have touched it. ChromIQ sent no movement.\n\n"
    "If nobody is touching the arm or the table now, ChromIQ can bring the arm home from where "
    "it stands. Please take your hands away and answer the question below again.",
    approved=False)

#: 4.3.52: the one place ChromIQ does not bring a held arm home from, on physical grounds: the
#: back of the table beside the white tile's holder (job.in_back_strip). {way}:
#: M-I1IO-DRIVE-ARM-WAY-OUT. Button: End measurement.
M_I1IO_DRIVE_ARM_OUT_BACK = _m(
    "M-I1IO-DRIVE-ARM-OUT-BACK",
    "The arm is not at its resting place",
    "The arm is not at its resting place, and ChromIQ cannot work out a way home from where "
    "the table reports it.\n"
    "\n"
    "{way}",
    approved=False)

M_I1IO_DRIVE_HOME_AT_START_DONE = _m(
    "M-I1IO-DRIVE-HOME-AT-START-DONE",
    "The arm is at its resting place",
    "ChromIQ has brought the arm home, and the table reports it at its resting place. The "
    "measurement goes on as usual: press Go on.",
    approved=False)

#: the way on when ChromIQ cannot bring the arm home at a START: the power switch first,
#: i1Profiler only as a further option with its version limit (its title is not shown)
M_I1IO_DRIVE_ARM_WAY_OUT = _m(
    "M-I1IO-DRIVE-ARM-WAY-OUT",
    "The arm is not at its resting place",
    "What you can do:\n"
    "1. Press End measurement. Until you do, ChromIQ still holds the table's USB connection.\n"
    "2. Press START MEASUREMENT when you are ready. ChromIQ asks you to take your hands away "
    "from the table and the arm, then brings the arm home before anything else, and ends the "
    "table's aiming mode if it is still on.\n"
    "3. If the table does not answer then: switch it off at its power switch, leave it off for "
    "ten seconds, switch it on and press START MEASUREMENT again. The table's start-up brings "
    "the arm home.\n"
    "4. If the arm still does not get home, please do not force it by hand, and send us the "
    "diagnostics file of this measurement.",
    approved=False)

#: 4.3.52 (review 2, S-1): the way home on the DONE page, after ChromIQ has let go of the
#: table with the arm held away from its resting place: M-I1IO-DRIVE-ARM-WAY-OUT without
#: its End measurement step (the measurement has ended). States the version limit itself.
M_I1IO_DRIVE_ARM_WAY_OUT_ENDED = _m(
    "M-I1IO-DRIVE-ARM-WAY-OUT-ENDED",
    "The arm is not at its resting place",
    "The arm is not at its resting place.\n"
    "\n"
    "What you can do:\n"
    "1. Press START MEASUREMENT when you are ready. ChromIQ asks you to take your hands away "
    "from the table and the arm, then brings the arm home before anything else, and ends the "
    "table's aiming mode if it is still on.\n"
    "2. If the table does not answer then: switch it off at its power switch, leave it off for "
    "ten seconds, switch it on and press START MEASUREMENT again. The table's start-up brings "
    "the arm home.\n"
    "3. If the arm still does not get home, please do not force it by hand, and send us the "
    "diagnostics file of this measurement.",
    approved=False)

#: {why}: the reason in plain words; {where}; {way}: M-I1IO-DRIVE-ARM-WAY-OUT; {log}
M_I1IO_DRIVE_HOME_TRY_FAILED = _m(
    "M-I1IO-DRIVE-HOME-TRY-FAILED",
    "The arm did not get home",
    "ChromIQ could not bring the arm home. {why}\n\nThe table last reported the arm at "
    "{where}. ChromIQ sends nothing more to the table in this measurement.\n\n{way}\n\nPlease "
    "send us the diagnostics file of this measurement: {log}.",
    approved=False)

#: added by the table window to every one of its pages that names i1Profiler 3.8.6 and
#: does not already say that newer versions no longer work with the table (its title is
#: not shown)
M_I1IO_DRIVE_I1PROFILER_LIMIT = _m(
    "M-I1IO-DRIVE-I1PROFILER-LIMIT",
    "The arm is not at its resting place",
    "Please note: i1Profiler 3.8.7 and newer no longer work with the i1iO 2. Only i1Profiler "
    "3.8.6 or older can do what this page describes, so you may not have a version that can.",
    approved=False)

M_I1IO_DRIVE_END = _m(
    "M-I1IO-DRIVE-END",
    "The arm while you choose",
    "The arm stays where it is while you choose; nothing moves while this "
    "question is shown. After Save and stop or Discard and stop, ChromIQ then "
    "brings the arm home if it can, and asks you to take your hands away "
    "first. Keep measuring then reads the rows that are still missing; it asks the same question "
    "first."
    "",
    approved=False)

#: 4.3.50 (the first real page, 19 Nov 2026: the homing OFFERED after Save was not taken, and
#: the arm stayed out over the sheet): after an ending (saved, discarded, nothing read) the arm
#: is brought home as part of the ending, behind its hands-off GO, whose page this is. {what}:
#: how the measurement ended (the done page's own sentence).
M_I1IO_DRIVE_HOME_AT_END = _m(
    "M-I1IO-DRIVE-HOME-AT-END",
    "The arm now goes back to its resting place",
    "{what} The arm is still out over the table, so ChromIQ now moves it to its resting place. "
    "From some places the arm first moves towards the middle of the table.\n"
    "\n"
    "Please take your hands away from the table and the arm, then press “Bring the arm home, "
    "my hands are away”: the arm moves at once.\n"
    "\n"
    "If the arm does not go home now, the table stays in its aiming mode until the next START "
    "MEASUREMENT, which brings the arm home first. So press “Not now” only if you must get to "
    "the sheet first: nothing moves, and you can still bring the arm home from this window "
    "afterwards.\n"
    "\n"
    "Please do not move the arm while you reach for the sheet. ChromIQ brings the arm home "
    "only from the place where it left it. If the arm has been moved, ChromIQ does not move it "
    "any more.\n"
    "\n"
    "To stop the arm at once, switch the table off at its power switch.",
    approved=False)

#: 4.3.50 fix round (the review of 20 Nov 2026, MUST-1: "Leave it there" left the table in a
#: state ChromIQ then refused to start from): after "Not now" on M-I1IO-DRIVE-HOME-AT-END the
#: homing's hands-off question stays open, so the way home stays here while this window is open.
M_I1IO_DRIVE_HOME_NOT_NOW = _m(
    "M-I1IO-DRIVE-HOME-NOT-NOW",
    "The arm has not gone home yet",
    "Nothing has moved. The arm stays out over the table, and the table stays in its aiming "
    "mode.\n"
    "\n"
    "When you are ready, take your hands away from the table and the arm, then press “Bring "
    "the arm home, my hands are away”. The arm moves at once.\n"
    "\n"
    "If you press Close, ChromIQ ends its connection to the table and the arm stays where it "
    "is. That is all right: the next time you press START MEASUREMENT, ChromIQ asks you to "
    "take your hands away and brings the arm home first.\n"
    "\n"
    "Please do not move the arm while you reach for the sheet. From this window ChromIQ brings "
    "the arm home only from the place where it left it. If the arm has been moved, ChromIQ "
    "does not move it from this window.\n"
    "\n"
    "To stop the arm at once, switch the table off at its power switch.",
    approved=False)

#: 4.3.50 fix round (MUST-1): the last page after the measurement ended with the arm held out
#: over the table and the table still in its aiming mode (f1 sent, no f0: f0 is recorded only
#: after a homing). What is recorded: i1Profiler's own homing from a held arm in front of
#: Y 3114 is not; a just switched-on table is started (i0) only with the arm at rest.
M_I1IO_DRIVE_LEFT_OUT = _m(
    "M-I1IO-DRIVE-LEFT-OUT",
    "The arm stayed extended over the table",
    "The arm stayed out over the table, and the table is still in its aiming mode. You do not "
    "need to do anything now. The next time you press START MEASUREMENT, ChromIQ first brings "
    "the arm to its resting place and ends the aiming mode, and the measurement starts as "
    "usual. It asks you before the arm moves, unless the arm is back at its resting place by "
    "then.",
    approved=False,
    needs_old_i1profiler=False)

#: 4.3.50 fix round (MUST-1): at a START the table reports (f4 answers 01 at the opening) that it
#: is still in its aiming mode; ChromIQ sent nothing that moves and read nothing.
M_I1IO_DRIVE_STILL_AIMING = _m(
    "M-I1IO-DRIVE-STILL-AIMING",
    "The table's answers about its aiming mode do not agree",
    "The table answered the question about its aiming mode (the mode in which you aim at the "
    "marks by hand) four times, and not the same way each time. ChromIQ does not know this "
    "state. {sent}\n"
    "\n"
    "You can let ChromIQ try to bring the arm home: press “Try to bring the arm home”. ChromIQ "
    "then sends the same commands it sends at the end of every measurement. It asks you to "
    "take your hands away first.\n"
    "\n"
    "Or:\n"
    "1. Press End measurement. Until you do, ChromIQ still holds the table's USB connection.\n"
    "2. Switch the table off at its power switch, leave it off for ten seconds and switch it "
    "on again.\n"
    "3. Press START MEASUREMENT. ChromIQ starts the table; its start-up brings the arm home, "
    "and ChromIQ ends the aiming mode if the table reports it.\n"
    "4. If the table answers the same way again, please do not force the arm by hand, and send "
    "us the diagnostics file of this measurement: {log}.",
    approved=False,
    needs_old_i1profiler=False)

#: 4.3.50 integration (table re-review of 20 Nov 2026, MUST-A): the homing of the ending found the
#: held arm away from the place where ChromIQ left it (after "Not now" the person reached the
#: sheet and moved it). Only s0 and p0 were sent. {what}: how the measurement ended.
M_I1IO_DRIVE_HOME_ARM_MOVED = _m(
    "M-I1IO-DRIVE-HOME-ARM-MOVED",
    "The arm was moved, so it did not go home",
    "{what}\n\n"
    "Right before the homing, ChromIQ asked the table where the arm is. The arm was not at the "
    "place where ChromIQ left it, so it was moved while it waited. ChromIQ brings the arm home "
    "only from the place where it left it, so it sent no movement, and it sends nothing more to "
    "the table.\n\n"
    "Please press Close. The next page says how the arm can get home.\n\n"
    "Please send us the diagnostics file of this measurement: {log}.",
    approved=False)


#: 4.3.50 fix round (MUST-1): ChromIQ stopped at the opening, before anything was read (never
#: "your readings so far are kept" when there are none).
M_I1IO_DRIVE_STOPPED_AT_OPENING = _m(
    "M-I1IO-DRIVE-STOPPED-AT-OPENING",
    "ChromIQ has stopped at the start",
    "ChromIQ has stopped right after it connected to the table, and sends nothing more in this "
    "measurement. Nothing was read in it, so there is nothing to save.\n\n"
    "Please send us the diagnostics file of this measurement: {log}.",
    approved=False)

M_I1IO_DRIVE_DONE = _m(
    "M-I1IO-DRIVE-DONE",
    "The table measurement is over",
    "ChromIQ has let go of the table's USB connection. {what}\n\n"
    "The diagnostics file of this measurement is {log}. If anything was not "
    "as you expected, or even if everything worked, please send it to us on "
    "GitHub.",
    approved=False)

M_I1IO_DRIVE_NOT_I1IO2 = _m(
    "M-I1IO-DRIVE-NOT-I1IO2",
    "This table cannot be driven yet",
    "ChromIQ can drive only an i1iO 2 with an i1Pro 2 so far, and the table "
    "connected here answers differently. Nothing was sent to it, and ChromIQ "
    "has let go of it. You can still measure in i1Profiler 3.8.6 or older "
    "and bring the file back with IMPORT.",
    approved=False)

M_I1IO_DRIVE_NOT_I1PRO2 = _m(
    "M-I1IO-DRIVE-NOT-I1PRO2",
    "ChromIQ needs exactly one i1Pro 2",
    "ChromIQ needs exactly one i1Pro 2 in the table's arm and no other "
    "measuring instrument connected to this computer. It found: {seen}. "
    "Please connect only the i1Pro 2 of the table and press START "
    "MEASUREMENT again. Nothing was sent to the table.",
    approved=False)

M_I1IO_DRIVE_BUSY = _m(
    "M-I1IO-DRIVE-BUSY",
    "Another program is using the table",
    "ChromIQ cannot reach the i1iO table because another program is using it "
    "({holder}). Please quit it, wait a minute and press START MEASUREMENT "
    "again. ChromIQ does not close other programs (only X-Rite's background "
    "helper for the i1Pro 2, as when you measure by hand).",
    approved=False)

M_I1IO_DRIVE_I1PROFILER_OPEN = _m(
    "M-I1IO-DRIVE-I1PROFILER-OPEN",
    "Please quit i1Profiler first",
    "i1Profiler is open on this computer. While it runs, it may reach for "
    "the table or the instrument too, so ChromIQ does not start. Please quit "
    "i1Profiler and press START MEASUREMENT again. Nothing was sent to the "
    "table.",
    approved=False)

M_I1IO_DRIVE_USB_MISSING = _m(
    "M-I1IO-DRIVE-USB-MISSING",
    "ChromIQ could not load its USB library",
    "ChromIQ could not load its USB library, so it cannot talk to the table "
    "on this computer. Nothing was sent. Please tell us about it on GitHub "
    "and name your system; measuring in i1Profiler 3.8.6 or older and IMPORT "
    "still work.",
    approved=False,
    needs_old_i1profiler=True)

# Revised 2026-11-18 (the owner: "many modern pcs use arm processors so this should work for
# them"): the ARM64 build drives the table on a Windows for ARM computer; only the x64 build
# running there under emulation cannot (it cannot load the ARM64 libusb0.dll the driver
# installs), and this says what to do instead. The download's name is README.md's.
# Review WIN2, F-S3: neither the ARM64 build's table install nor its opening of a table has been
# tried yet, and the text says so, as the way back does.
M_I1IO_DRIVE_USB_NOT_ON_THIS_SYSTEM = _m(
    "M-I1IO-DRIVE-USB-NOT-ON-THIS-SYSTEM",
    "Use the ARM64 version of ChromIQ to drive the table on this computer",
    "This is a Windows for ARM computer, and this copy of ChromIQ is the version for Intel "
    "and AMD processors (x64), which Windows runs here through emulation. That version cannot "
    "load the table's USB driver file on an ARM computer, so it cannot drive the table here. "
    "Nothing was sent to the table.\n\n"
    "Use the ARM64 version of ChromIQ on this computer instead: the download named "
    "ChromIQ-Windows-arm64. It is made to reach the table through the same driver, and its "
    "Instrument drivers window offers to install that driver for the table. ChromIQ has not "
    "yet tried either version with a table on an ARM computer, so if you do, please tell us on "
    "GitHub how it went.\n\n"
    "Until then, measuring in i1Profiler 3.8.6 or older and IMPORT still work.",
    approved=False,
    needs_old_i1profiler=True)

M_I1IO_DRIVE_USB_WINDOWS_DRIVER = _m(
    "M-I1IO-DRIVE-USB-WINDOWS-DRIVER",
    "Windows did not let ChromIQ open the table",
    "Windows did not let ChromIQ open the table. Most likely X-Rite's own "
    "driver is in charge of it, and ChromIQ cannot use that driver. Nothing "
    "was sent. This has never been tried on Windows, so please send us the "
    "diagnostics file ({log}) and, if you can, the result of the short check "
    "in our guide: it tells us which driver your table uses.",
    approved=False)

# 4.3.46 (the owner, 2026-11-18): "why dont we allow to install the driver on windows? [...] the
# same issue exists with any other xrite instrument that is held by argylls driver. so nothing
# special here and it should be allowed to install it and the app shall help with it." Revised:
# the window now offers the install, through the same Instrument drivers window as an instrument.
M_I1IO_DRIVE_TABLE_DRIVER = _m(
    "M-I1IO-DRIVE-TABLE-DRIVER",
    "The table does not have the driver ChromIQ uses on Windows",
    "On Windows, ChromIQ reaches the table through the same driver it uses for your "
    "measuring instruments (libusb-win32), and the table does not have it yet. ChromIQ can "
    "install it for the table the same way as for an instrument.\n\n"
    "\u201c{install}\u201d opens the window \u201c{window}\u201d, where the table has a "
    "section and a button of its own, \u201c{button}\u201d. Nothing is installed until you "
    "press that button and allow it when Windows asks for your permission. It installs the "
    "driver for the table only; your instruments keep the drivers they have. When the driver "
    "is installed, press START MEASUREMENT again.\n\n"
    # review 446, W-M2: the way back as ArgyllCMS's guide documents it for instruments
    # (doc/Installing_MSWindows.html, "Using Argyll drivers with existing OEM drivers"), its
    # menu names quoted exactly; not tried with a table, and said so
    "As with any X-Rite instrument that has this driver: while the table has it, i1Profiler "
    "cannot use the table. ArgyllCMS's installation guide describes the way back for "
    "instruments: in Device Manager, right-click the table, choose \u201cUpdate Driver "
    "Software...\u201d, then \u201clet me pick from a list of device drivers on my "
    "computer\u201d, and choose X-Rite's driver from the list. ChromIQ has not yet tried these "
    "steps with a table. The window \u201c{window}\u201d describes them in full.\n\n"
    "\u201cNot now\u201d installs nothing. Nothing was sent to the table. You can also "
    "measure in i1Profiler 3.8.6 or older and use IMPORT.",
    approved=False,
    needs_old_i1profiler=True)

# 4.3.46: the i1Pro 2 in the table's arm is its own USB device and needs the same driver
M_I1IO_DRIVE_I1PRO2_DRIVER = _m(
    "M-I1IO-DRIVE-I1PRO2-DRIVER",
    "The i1Pro 2 does not have the driver ChromIQ uses on Windows",
    "The i1Pro 2 in the table's arm is a USB device of its own. On Windows, ChromIQ reads it "
    "through the same driver as your other measuring instruments (libusb-win32), the driver "
    "ArgyllCMS reads instruments through, and the i1Pro 2 does not have it yet.\n\n"
    "\u201c{install}\u201d opens the window \u201c{window}\u201d, where the i1Pro 2 is "
    "listed among your instruments. Nothing is installed until you press \u201c{button}\u201d "
    "there and allow it when Windows asks for your permission. That button installs the driver "
    "for the instruments marked \u201cdriver not installed\u201d and never for the table, "
    "which has a button of its own. When the driver is installed, press START MEASUREMENT "
    "again.\n\n"
    # review 446, W-M2: the way back as ArgyllCMS's guide documents it for instruments
    "As with any X-Rite instrument that has this driver: while the i1Pro 2 has it, i1Profiler "
    "cannot use the i1Pro 2. ArgyllCMS's installation guide describes the way back for "
    "instruments: in Device Manager, right-click the i1Pro 2, choose \u201cUpdate Driver "
    "Software...\u201d, then \u201clet me pick from a list of device drivers on my "
    "computer\u201d, and choose X-Rite's driver from the list. The window \u201c{window}\u201d "
    "describes these steps in full.\n\n"
    "\u201cNot now\u201d installs nothing. Nothing was sent to the table.",
    approved=False)

# review 446, W-S3: Windows lists the table with libusb-win32, but the opening found the driver's
# libusb0.dll missing (or it gave no backend). The Instrument drivers window then shows the table
# "driver installed" with its Reinstall button, so the offer says that, not "no driver"
M_I1IO_DRIVE_TABLE_DRIVER_FILE = _m(
    "M-I1IO-DRIVE-TABLE-DRIVER-FILE",
    "The table's driver is installed, but ChromIQ could not use it",
    "Windows lists the table with the driver ChromIQ uses (libusb-win32), but ChromIQ could not "
    "open the table through it: the driver's file libusb0.dll, which the driver's installation "
    "puts into Windows, is missing or did not work. Nothing was sent to the table.\n\n"
    "\u201c{install}\u201d opens the window \u201c{window}\u201d. The table is shown there as "
    "\u201cdriver installed\u201d, because Windows still lists the driver, and its button is "
    "\u201c{button}\u201d. Installing the driver again should put the missing file back. "
    "Nothing is installed until you press that button and allow it when Windows asks for your "
    "permission. Then press START MEASUREMENT again.\n\n"
    "\u201cNot now\u201d installs nothing. You can also measure in i1Profiler 3.8.6 or older "
    "and use IMPORT.",
    approved=False,
    needs_old_i1profiler=True)

M_I1IO_DRIVE_USB_LINUX_PERMISSION = _m(
    "M-I1IO-DRIVE-USB-LINUX-PERMISSION",
    "Linux did not give ChromIQ permission to open the table",
    "Linux did not give ChromIQ permission to open the table. A small rule "
    "file fixes this (our guide shows it, one line; it needs an "
    "administrator password); after adding it, unplug the table's USB cable "
    "and plug it in again. Nothing was sent. This has never been tried on "
    "Linux: please send us the diagnostics file ({log}).",
    approved=False)

M_I1IO_DRIVE_USB_LINUX_KERNEL_DRIVER = _m(
    "M-I1IO-DRIVE-USB-LINUX-KERNEL-DRIVER",
    "Another driver on this computer has taken the table",
    "Another driver on this Linux computer has taken the table, so ChromIQ "
    "cannot open it. Nothing was sent. Please send us the diagnostics file "
    "({log}) and the output of the command lsusb -t; we will tell you how "
    "to continue.",
    approved=False)

M_I1IO_DRIVE_USB_GONE = _m(
    "M-I1IO-DRIVE-USB-GONE",
    "ChromIQ lost the connection to the table",
    "The table could no longer be found while ChromIQ was opening it: its "
    "USB cable or its power may have been disconnected. Nothing was sent. "
    "Please check both and press START MEASUREMENT again.",
    approved=False)

M_I1IO_DRIVE_USB_UNEXPECTED = _m(
    "M-I1IO-DRIVE-USB-UNEXPECTED",
    "ChromIQ could not open the table",
    "ChromIQ could not open the table. Nothing was sent. Please send us the "
    "diagnostics file of this measurement ({log}).",
    approved=False)

M_I1IO_DRIVE_TABLE_NOT_FOUND = _m(
    "M-I1IO-DRIVE-TABLE-NOT-FOUND",
    "ChromIQ did not find the table",
    "ChromIQ did not find an i1iO table connected to this computer. Please "
    "check that the table is switched on and that its USB cable is plugged "
    "in, then press START MEASUREMENT again. Nothing was sent.",
    approved=False)

M_I1IO_DRIVE_SEVERAL_TABLES = _m(
    "M-I1IO-DRIVE-SEVERAL-TABLES",
    "More than one table is connected",
    "More than one i1iO table is connected to this computer, and ChromIQ "
    "drives only one at a time. Please connect only the table you want to "
    "use, then press START MEASUREMENT again. Nothing was sent.",
    approved=False)

M_I1IO_DRIVE_AFTER_PROBLEM = _m(
    "M-I1IO-DRIVE-AFTER-PROBLEM",
    "Nothing more moves in this measurement",
    "After the problem you reported, nothing more moves in this measurement, "
    "and the arm is at its resting place. Please press End measurement: you "
    "can keep what was read (Save and stop) or discard it. Afterwards you can "
    "start again with START MEASUREMENT.",
    approved=False)

# review 14 (last fix round before 4.3.45), M-1: the arm's TRUE state after a reported problem
# when ChromIQ cannot bring it home (the arm is out and the homing is refused)
M_I1IO_DRIVE_AFTER_PROBLEM_OUT = _m(
    "M-I1IO-DRIVE-AFTER-PROBLEM-OUT",
    "ChromIQ cannot bring the arm home now",
    "After the problem you reported, nothing more moves in this measurement, and ChromIQ "
    "cannot bring the arm home from where it is now. The table has not reported the arm at its "
    "resting place: it last reported {where}.\n"
    "\n"
    "To stop the arm at once, switch the table off at its power switch. That is always "
    "allowed.\n"
    "\n"
    "Please press End measurement: you can keep what was read (Save and stop) or discard it. "
    "Then press START MEASUREMENT when you are ready: ChromIQ asks you to take your hands away "
    "and brings the arm home first.",
    approved=False,
    needs_old_i1profiler=False)

# review 14, M-2: a session keeps the white reference of its first calibration
M_I1IO_DRIVE_WHITE_LATER_REFUSED = _m(
    "M-I1IO-DRIVE-WHITE-LATER-REFUSED",
    "This calibration cannot be used",
    "This measurement started with the white tile values stored in the table, as i1Profiler "
    "does, and it keeps that white reference to the end, so that all of its readings can go "
    "into one measurement file. After this new calibration, though, {why}.\n\n"
    "So ChromIQ does not use this calibration, and nothing is read with it. Nothing has moved "
    "for this, and the readings taken so far are kept.\n\n"
    "What each button does:\n\n"
    "\u2022  Calibrate again: ChromIQ calibrates the i1Pro 2 once more and tries the table's "
    "stored values again. Before the arm moves, ChromIQ asks you to take your hands away from "
    "the table.\n\n"
    "\u2022  Save what was read and end: ChromIQ saves the readings taken so far, all made with "
    "the table's stored values, into this run's measurement file and ends the measurement. "
    "You can read the missing patches later: tick \u201cRefine / resume existing measurement "
    "(-r)\u201d and press START MEASUREMENT.",
    approved=False)

# review 14, M-2: refused before START: the readings a resume, refinement or adoption completes
# were made with the other white reference
M_I1IO_DRIVE_WHITE_BASE_STORED = _m(
    "M-I1IO-DRIVE-WHITE-BASE-STORED",
    "These readings were made with the table's stored white values",
    "The readings this measurement would complete were made on the table with the white tile "
    "values stored in the table. In Preferences > Beta, \u201cUse the table's stored white "
    "tile values (as i1Profiler does)\u201d is now off. Readings made with two different "
    "white references cannot go into one measurement file.\n\n"
    "To complete them with the table, switch that option on again in Preferences > Beta and "
    "press START MEASUREMENT again. Or measure the chart again from the beginning instead of "
    "completing them. Nothing has been sent to the table, and your measurement is unchanged.",
    approved=False)

M_I1IO_DRIVE_WHITE_BASE_OWN = _m(
    "M-I1IO-DRIVE-WHITE-BASE-OWN",
    "These readings were made with the i1Pro 2's own white reference",
    "The readings this measurement would complete were made with the i1Pro 2's own white "
    "reference: by hand, or on the table while the stored values were switched off. In "
    "Preferences > "
    "Beta, \u201cUse the table's stored white tile values (as i1Profiler does)\u201d is on. "
    "Readings made with two different white references cannot go into one measurement "
    "file.\n\n"
    "To complete them with the table, switch that option off in Preferences > Beta and press "
    "START MEASUREMENT again. Or measure the chart again from the beginning instead of "
    "completing them. Nothing has been sent to the table, and your measurement is unchanged.",
    approved=False)

M_I1IO_DRIVE_ENDING_CLOSED = _m(
    "M-I1IO-DRIVE-ENDING-CLOSED",
    "Nothing was saved or discarded",
    "You closed the question about keeping your readings, so nothing was "
    "saved, nothing was discarded and nothing moved. You can carry on, bring "
    "the arm home, or press End measurement to be asked again.",
    approved=False)

M_I1IO_DRIVE_END_CHOICES = _m(
    "M-I1IO-DRIVE-END-CHOICES",
    "What each button does",
    "They are not in your measurement file yet. ChromIQ can write them now, or end the measurement without them.\n\nWhat each button does:\n\n•  Save and stop: writes what you have read so far into this run's measurement file and ends the measurement. If patches are still missing, you can read them later: tick “Refine / resume existing measurement (-r)” and press START MEASUREMENT, and the table reads only the patches that are still missing.\n\n•  Discard and stop: ends the measurement and writes nothing of it into the run. Your readings stay in this measurement's own folder, for the diagnostics only.\n\n•  Keep measuring: the measurement goes on here, where it stopped. Before the arm moves again, ChromIQ asks you to take your hands away from the table.",
    approved=False)

#: the same when the page's aims were given up (the row identity check): the last button does
#: something else then
I1IO_END_GOES_ON = ("the measurement goes on here, where it stopped. Before the arm moves again, ChromIQ "
                "asks you to take your hands away from the table.")
I1IO_END_AIMS_AGAIN = ("the paper on the table may be another one or may have been moved, so the arm "
                   "first goes back to its resting place. Then ChromIQ asks you to lay the paper and "
                   "to aim at its marks again, and reads on. Before the arm moves, ChromIQ asks you "
                   "to take your hands away from the table.")
M_I1IO_DRIVE_END_CHOICES_AIM_AGAIN = _m(
    "M-I1IO-DRIVE-END-CHOICES-AIM-AGAIN",
    "What each button does",
    M_I1IO_DRIVE_END_CHOICES.body.replace(I1IO_END_GOES_ON, I1IO_END_AIMS_AGAIN),
    approved=False)

M_I1IO_DRIVE_MARKER_APP_ENDED = _m(
    "M-I1IO-DRIVE-MARKER-APP-ENDED",
    "Please switch the table off first",
    "Last time, ChromIQ ended while it was still driving the table, for example because the computer was switched off or ChromIQ was closed by force. The table may still be in the middle of a step, and ChromIQ does not know where the arm is now.\n\nIf you have not switched the table off since then, please do it now, before anything else: switch it off at its power switch, leave it off for ten seconds and switch it on again. Unplugging its USB cable is not enough, because that does not switch the table off.\n\nPress “I switched it off and on” only when you have done that. ChromIQ has not sent anything to the table yet.",
    approved=False)

M_I1IO_DRIVE_REFINE = _m(
    "M-I1IO-DRIVE-REFINE",
    "Only the patches to refine are read",
    "This measurement reads again only the {n} patches that your list of strips to refine names (the list the quality check on the Check & Refine tab made). The table goes to each of them, patch by patch, and skips every other patch.\n\nWhen you press Save and stop, their new readings replace the earlier ones in this run's measurement, and every other reading stays exactly as it is. Your profile does not change by itself: build it again on the Build Profile tab afterwards.",
    body_one="This measurement reads again only the one patch that your list of strips to refine names (the list the quality check on the Check & Refine tab made). The table goes to it and skips every other patch.\n\nWhen you press Save and stop, its new reading replaces the earlier one in this run's measurement, and every other reading stays exactly as it is. Your profile does not change by itself: build it again on the Build Profile tab afterwards.", count_key="n",
    approved=False)

M_I1IO_DRIVE_RESUME = _m(
    "M-I1IO-DRIVE-RESUME",
    "Only the missing patches are read",
    "This run's measurement is still missing {n} patches. This measurement reads only those, and when you press Save and stop they are added to the readings the run already has.",
    body_one="This run's measurement is still missing one patch. This measurement reads only that one, and when you press Save and stop it is added to the readings the run already has.", count_key="n",
    approved=False)

M_I1IO_DRIVE_REFINE_NOT_ON_CHART = _m(
    "M-I1IO-DRIVE-REFINE-NOT-ON-CHART",
    "Measurement not started: the list of strips to refine does not fit this chart",
    "Your list of strips to refine names {strips}, and the chart {chart} has no strip of that name, so the table would have nothing to read again. The list was probably made for an earlier version of this chart.\n\nTo refine this chart, run the quality check on the Check & Refine tab again: it makes a new list for the chart you have now. To measure without a list, untick “Use refinement strips file for guided re-measurement” and press START MEASUREMENT again. Nothing was sent to the table, and your measurement is unchanged.",
    approved=False)

M_I1IO_DRIVE_REFINE_DONE_NEXT = _m(
    "M-I1IO-DRIVE-REFINE-DONE-NEXT",
    "What would you like to do next?",
    "{build}: takes you to the {tab} tab. Your measurement is saved already, with the new readings in it. The profile is not built yet: press “{build_profile}” there when your settings are how you want them, and your updated ICC profile is made from the new readings.\n{close}: keeps the measurement and stays on this tab. Go to the {tab} tab yourself whenever you are ready to build the profile.\nTo read more patches with the table, press START MEASUREMENT again: ChromIQ asks you to take your hands away from the table before the arm moves.",
    approved=False)

M_I1IO_DRIVE_EARLIER_ELSEWHERE = _m(
    "M-I1IO-DRIVE-EARLIER-ELSEWHERE",
    "Earlier table readings that do not belong to this measurement",
    "ChromIQ found the readings of an earlier table measurement that ended without Save or Discard, but they cannot be completed into this one:\n\n{sessions}\n\nThose readings stay on your disk; nothing is deleted. This measurement starts from the beginning. Nothing has been sent to the table yet.",
    approved=False)

I1IO_DRIVE_MESSAGES = (
    M_I1IO_DRIVE_CONSENT, M_I1IO_DRIVE_PREPARE, M_I1IO_DRIVE_READY,
    M_I1IO_DRIVE_EARLIER, M_I1IO_DRIVE_EARLIER_ELSEWHERE, M_I1IO_DRIVE_OPTIONS, M_I1IO_DRIVE_OPTION_REFUSED,
    M_I1IO_DRIVE_OPTIONS_FIELDS, M_I1IO_DRIVE_MARKER, M_I1IO_DRIVE_START_UP,
    M_I1IO_DRIVE_GO, M_I1IO_DRIVE_SHEET_LAID, M_I1IO_DRIVE_ARM_FELT,
    M_I1IO_DRIVE_AIM_BUTTON, M_I1IO_DRIVE_AIM_PATCH,
    M_I1IO_DRIVE_AIM_BUTTON_PATCH, M_I1IO_DRIVE_AIM_BUTTON_NOT_NOW, M_I1IO_DRIVE_STRIP_OPTION,
    M_I1IO_DRIVE_STRIP_FIRST_TRY, M_I1IO_DRIVE_STRIP_TOO_LONG, M_I1IO_DRIVE_STRIP_DEFAULT_OFFER,
    M_I1IO_DRIVE_STRIP_OUTSIDE_AREA, M_I1IO_DRIVE_STRIP_NOT_POSSIBLE,
    M_I1IO_DRIVE_STRIP_AUTO_PATCH, M_I1IO_DRIVE_ROW_FAILED_AFTER_AUTO,
    M_I1IO_DRIVE_AUTO_PATCH_DONE,
    M_I1IO_DRIVE_DUAL_ROWS, M_I1IO_DRIVE_DUAL_SPOT, M_I1IO_DRIVE_DUAL_PATCHES_TOO_SHORT,
    M_I1IO_DRIVE_DUAL_SPOT_WHOLE, M_I1IO_DRIVE_AIMS_SCALED,
    M_I1IO_DRIVE_REPAIR_COUNTDOWN,
    M_I1IO_DRIVE_ROW_FAILED_STRIP, M_I1IO_DRIVE_ROW_FAILED_STRIP_NOT_MOVED, M_I1IO_DRIVE_FRONT,
    M_I1IO_DRIVE_FIRST_VISIT, M_I1IO_DRIVE_READER_CONSENT,
    M_I1IO_DRIVE_READER_CONSENT_MAC, M_I1IO_DRIVE_COUNTDOWN, M_I1IO_DRIVE_START_UP_ARM,
    M_I1IO_DRIVE_CONSENT_GUIDANCE, M_I1IO_LOG_HELP,
    M_I1IO_DRIVE_CAL_PLACE, M_I1IO_WAVELENGTH_HELP, M_I1IO_DRIVE_STORED_WHITE_REFUSED,
    M_I1IO_DRIVE_CAL_OWN_TILE, M_I1IO_DRIVE_CAL_RESEAT,
    M_I1IO_DRIVE_ROW_FAILED, M_I1IO_DRIVE_ROW_FAILED_BESIDE,
    M_I1IO_DRIVE_ROW_NOT_AGAIN, M_I1IO_DRIVE_REPORT, M_I1IO_DRIVE_PROBLEM,
    M_I1IO_DRIVE_NOTE, M_I1IO_DRIVE_NEXT_PAGE, M_I1IO_DRIVE_STOPPED_BY_YOU,
    M_I1IO_DRIVE_REFUSED, M_I1IO_DRIVE_FRONT_END, M_I1IO_DRIVE_FRONT_STOPPED,
    M_I1IO_DRIVE_ROW_M0_ONLY_STRIP, M_I1IO_DRIVE_ROW_M0_ONLY,
    M_I1IO_DRIVE_ROW_M1_M2_NOT_WRITTEN,
    M_I1IO_DRIVE_ROW_PLACEMENT_REST,
    M_I1IO_DRIVE_HOME_OFFERED,
    M_I1IO_DRIVE_SWITCH_OFF,
    M_I1IO_DRIVE_STOPPED, M_I1IO_DRIVE_LINK_LOST,
    M_I1IO_DRIVE_LINK_LOST_SWITCH_OFF, M_I1IO_DRIVE_COLD,
    M_I1IO_DRIVE_COLD_WAY_OUT, M_I1IO_DRIVE_FREE_LEFT, M_I1IO_DRIVE_STOPPED_END_FIRST,
    M_I1IO_DRIVE_HOME_AFTER_STOP, M_I1IO_DRIVE_HOME_AFTER_STOP_DONE,
    M_I1IO_DRIVE_HOME_AT_START, M_I1IO_DRIVE_ARM_OUT_BACK,
    M_I1IO_DRIVE_REPAIR_AT_START, M_I1IO_DRIVE_START_UP_AIMING,
    M_I1IO_DRIVE_REPAIR_MIXED, M_I1IO_DRIVE_START_UP_UNKNOWN,
    M_I1IO_DRIVE_HOME_AT_START_DONE, M_I1IO_DRIVE_ARM_MOVED_ASK_AGAIN,
    M_I1IO_DRIVE_ARM_WAY_OUT, M_I1IO_DRIVE_ARM_WAY_OUT_ENDED, M_I1IO_DRIVE_HOME_TRY_FAILED,
    M_I1IO_DRIVE_I1PROFILER_LIMIT,
    M_I1IO_DRIVE_END,
    M_I1IO_DRIVE_HOME_AT_END, M_I1IO_DRIVE_HOME_NOT_NOW, M_I1IO_DRIVE_LEFT_OUT,
    M_I1IO_DRIVE_STILL_AIMING, M_I1IO_DRIVE_STOPPED_AT_OPENING, M_I1IO_DRIVE_HOME_ARM_MOVED,
    M_I1IO_DRIVE_DONE,
    M_I1IO_DRIVE_NOT_I1IO2, M_I1IO_DRIVE_NOT_I1PRO2,
    M_I1IO_DRIVE_BUSY, M_I1IO_DRIVE_I1PROFILER_OPEN,
    M_I1IO_DRIVE_USB_MISSING, M_I1IO_DRIVE_USB_NOT_ON_THIS_SYSTEM,
    M_I1IO_DRIVE_USB_WINDOWS_DRIVER, M_I1IO_DRIVE_TABLE_DRIVER, M_I1IO_DRIVE_I1PRO2_DRIVER,
    M_I1IO_DRIVE_TABLE_DRIVER_FILE,
    M_I1IO_DRIVE_USB_LINUX_PERMISSION, M_I1IO_DRIVE_USB_LINUX_KERNEL_DRIVER,
    M_I1IO_DRIVE_USB_GONE, M_I1IO_DRIVE_USB_UNEXPECTED,
    M_I1IO_DRIVE_TABLE_NOT_FOUND, M_I1IO_DRIVE_SEVERAL_TABLES,
    M_I1IO_DRIVE_AFTER_PROBLEM, M_I1IO_DRIVE_ENDING_CLOSED,
    M_I1IO_DRIVE_AFTER_PROBLEM_OUT,
    M_I1IO_DRIVE_WHITE_LATER_REFUSED,
    M_I1IO_DRIVE_WHITE_BASE_STORED,
    M_I1IO_DRIVE_WHITE_BASE_OWN,
    M_I1IO_DRIVE_REFINE_DONE_NEXT,
    M_I1IO_DRIVE_REFINE_NOT_ON_CHART,
    M_I1IO_DRIVE_RESUME,
    M_I1IO_DRIVE_REFINE,
    M_I1IO_DRIVE_MARKER_APP_ENDED,
    M_I1IO_DRIVE_END_CHOICES,
)

#: the message for each USB / opening problem id the table code names
#: (core.usb_library.MESSAGE_FOR_PROBLEM, open_failure, session_table)
I1IO_DRIVE_USB_MESSAGE = {m.id: m for m in (
    M_I1IO_DRIVE_USB_MISSING, M_I1IO_DRIVE_USB_NOT_ON_THIS_SYSTEM,
    M_I1IO_DRIVE_USB_WINDOWS_DRIVER, M_I1IO_DRIVE_USB_LINUX_PERMISSION,
    M_I1IO_DRIVE_USB_LINUX_KERNEL_DRIVER, M_I1IO_DRIVE_USB_GONE,
    M_I1IO_DRIVE_USB_UNEXPECTED, M_I1IO_DRIVE_BUSY, M_I1IO_DRIVE_NOT_I1IO2,
    M_I1IO_DRIVE_TABLE_DRIVER, M_I1IO_DRIVE_TABLE_NOT_FOUND,
    M_I1IO_DRIVE_SEVERAL_TABLES)}
#: session_table's own id for a Windows table without the libusb-win32 driver
I1IO_DRIVE_USB_MESSAGE["M-I1IO-DRIVE-TABLE-DRIVER-NOT-INSTALLED"] = M_I1IO_DRIVE_TABLE_DRIVER

#: The messages that speak of a page, as they are on a chart in pieces: the same words, but for
#: the piece (`of_pieces`).
# ---- ONLY THESE STRIPS on the i1iO table (Beta; wish A, DESIGN.md v2 of 2026-11-29) ----------
M_I1IO_DRIVE_STRIPS_REFUSED = _m(
    "M-I1IO-DRIVE-STRIPS-REFUSED",
    "Measurement not started: Only these strips",
    "{reason}\n\nPlease correct the strips in Only these strips, or untick it to measure the "
    "whole chart, and press START MEASUREMENT again. Nothing was sent to the table, and your "
    "measurement is unchanged.",
    approved=False)

M_I1IO_DRIVE_STRIPS_START = _m(
    "M-I1IO-DRIVE-STRIPS-START",
    "Only these strips",
    "Only these strips: {strips} ({counts}), building on the run's measurement.",
    approved=False)

M_I1IO_DRIVE_STRIPS_START_NEW = _m(
    "M-I1IO-DRIVE-STRIPS-START-NEW",
    "Only these strips, no measurement yet",
    "Only these strips: {strips} ({counts}). The run has no measurement yet, so these strips "
    "are saved as a part measurement.",
    approved=False)

M_I1IO_DRIVE_STRIPS_LONE = _m(
    "M-I1IO-DRIVE-STRIPS-LONE",
    "Strips the page check cannot judge",
    "Strips {strips} have no neighbour in your choice, so the page check cannot tell whether "
    "the sheet lies where it was aimed. Add a neighbour strip (for example {example}) if you "
    "want them checked.",
    approved=False, count_key="n",
    body_one="Strip {strips} has no neighbour in your choice, so the page check cannot tell "
             "whether the sheet lies where it was aimed. Add a neighbour strip (for example "
             "{example}) if you want it checked.")

M_I1IO_DRIVE_STRIPS_UNCHECKED = _m(
    "M-I1IO-DRIVE-STRIPS-UNCHECKED",
    "Read without the page check",
    "These strips were read without the page check: {strips}.",
    approved=False, count_key="n",
    body_one="This strip was read without the page check: {strips}.")

M_I1IO_DRIVE_STRIPS_SAVED = _m(
    "M-I1IO-DRIVE-STRIPS-SAVED",
    "The strips you chose are saved",
    "Saved the strips you chose ({strips}). {n} strips of this chart are not measured yet. "
    "To measure them later, press Continue Measurement, or name them in Only these strips.",
    approved=False, count_key="n",
    body_one="Saved the strips you chose ({strips}). 1 strip of this chart is not measured "
             "yet. To measure it later, press Continue Measurement, or name it in Only these "
             "strips.")

M_I1IO_DRIVE_STRIPS_AVERAGED = _m(
    "M-I1IO-DRIVE-STRIPS-AVERAGED",
    "The measurement is an average",
    "This measurement is the average of {n} reads. Re-reading strips would put one read into "
    "the average. Measure the chart again to average, or start a new measurement.",
    approved=False)

M_I1IO_DRIVE_PREPARE_ONE_PAGE = _m(
    "M-I1IO-DRIVE-PREPARE-ONE-PAGE",
    "Only one page is read",
    "Only page {page} of this chart's {pages} pages has something to read this time, so you lay "
    "only page {page}. The other pages stay off the table.",
    approved=False)

M_I1IO_DRIVE_PREPARE_SOME_PAGES = _m(
    "M-I1IO-DRIVE-PREPARE-SOME-PAGES",
    "Only some pages are read",
    "Pages {read} (of {pages}) have something to read this time; ChromIQ reads "
    "them one after the other and asks you to lay the next one when a page is done. The other "
    "pages stay off the table.",
    approved=False)

M_I1IO_DRIVE_PREPARE_ONE_PIECE = _m(
    "M-I1IO-DRIVE-PREPARE-ONE-PIECE",
    "Only one piece is read",
    "Only piece {page} of this chart's {pages} pieces has something to read this time, so you lay "
    "only piece {page}; the number printed on it, {page}/{pages}, says which one it is. The other "
    "pieces stay off the table.",
    approved=False)

M_I1IO_DRIVE_PREPARE_SOME_PIECES = _m(
    "M-I1IO-DRIVE-PREPARE-SOME-PIECES",
    "Only some pieces are read",
    "Pieces {read} (of {pages}) have something to read this time; ChromIQ reads "
    "them one after the other and asks you to lay the next one when a piece is done. The number "
    "printed on each piece says which one it is. The other pieces stay off the table.",
    approved=False)

M_I1IO_DRIVE_REFINE_DONE_NEXT_NO_PROFILE = _m(
    "M-I1IO-DRIVE-REFINE-DONE-NEXT-NO-PROFILE",
    "What would you like to do next?",
    "{build}: takes you to the {tab} tab. Your measurement is saved already, with the new "
    "readings in it. The profile is not built yet: press \u201c{build_profile}\u201d there when "
    "your settings are how you want them, and your ICC profile is made from these readings.\n"
    "{close}: keeps the measurement and stays on this tab. Go to the {tab} tab yourself whenever "
    "you are ready to build the profile.\nTo read more patches with the table, press START "
    "MEASUREMENT again: ChromIQ asks you to take your hands away from the table before the arm "
    "moves.",
    approved=False)

ONLY_STRIPS_MESSAGES = (
    M_I1IO_DRIVE_REFINE_DONE_NEXT_NO_PROFILE,
    M_I1IO_DRIVE_PREPARE_ONE_PAGE, M_I1IO_DRIVE_PREPARE_SOME_PAGES,
    M_I1IO_DRIVE_PREPARE_ONE_PIECE, M_I1IO_DRIVE_PREPARE_SOME_PIECES,
    M_I1IO_DRIVE_STRIPS_REFUSED, M_I1IO_DRIVE_STRIPS_START, M_I1IO_DRIVE_STRIPS_START_NEW,
    M_I1IO_DRIVE_STRIPS_LONE, M_I1IO_DRIVE_STRIPS_UNCHECKED, M_I1IO_DRIVE_STRIPS_SAVED,
    M_I1IO_DRIVE_STRIPS_AVERAGED,
)


# ---- AIM AT (the i1iO table Beta, 2026-11-29; the table owner, issue 129) ------------------------
#: The Measure tab's "Aim at (charts without crosses)": Patch centres (the default, as i1Profiler)
#: or Outer patch corners. Only the three points the person aims at change; every patch is read
#: where it was read before.

#: the {corner} of M-I1IO-DRIVE-AIM-CORNER (a whole phrase, so that a language can make the
#: words agree with "corner")
_I1IO_OUTER_CORNER = {"top-left": "the top-left corner",
                      "bottom-left": "the bottom-left corner",
                      "bottom-right": "the bottom-right corner"}


def i1io_outer_corner_text(corner: str) -> str:
    """"the top-left corner" (translated) for a corner of the table's aim points."""
    text = _I1IO_OUTER_CORNER.get(str(corner))
    return tr(text) if text else tr("the outer corner")


M_I1IO_DRIVE_AIM_CORNER = _m(
    "M-I1IO-DRIVE-AIM-CORNER",
    "Aim at {corner} of patch {patch}",
    "Push the arm gently by hand until the cross hairs of the sight sit exactly on "
    "{corner} of patch {patch}, as it is printed on your sheet: the point where its two outer "
    "edges meet. Lay one hair along each edge. The preview shows that point ringed. Then press "
    "Aimed.\n\n"
    "Aim at the corner of the coloured patch itself. If an edge spacer, a thin coloured bar, "
    "is printed beside it (the \u201cEdge spacers\u201d option of Create Chart), its corner is "
    "not the one. On a light patch the edge is faint, so look closely.\n\n"
    "This chart has no aiming marks, and you chose to aim at the outer corners of its corner "
    "patches (Aim at, on the Measure tab). ChromIQ works out where every other patch lies from "
    "your three aims.\n\n"
    "The arm should slide easily. If it resists, do not push it. Press Stop.\n\n"
    "ChromIQ only reads where the arm is; it does not move it while you aim.",
    approved=False)

M_I1IO_DRIVE_AIM_BUTTON_CORNER = _m(
    "M-I1IO-DRIVE-AIM-BUTTON-CORNER",
    "You can also use the button on the instrument",
    "Instead of pressing Aimed here, you can press the button on the i1Pro 2 itself, once, "
    "while the cross hairs sit on {corner} of patch {patch}. ChromIQ then takes that press as "
    "Aimed for this point, so your hand can stay on the arm.\n\n"
    "The button never starts a move. Before the arm moves again, ChromIQ tells you on screen to "
    "take your hands away from the table.\n\n"
    "i1Profiler uses the button the same way on the table. ChromIQ's own way of listening for "
    "the press has been tried on one real table so far. If nothing happens when you press it, "
    "simply press Aimed here: nothing is lost.",
    approved=False)

#: the refused aims fit the corner patches' CENTRES, while the corners were chosen
M_I1IO_DRIVE_AIMS_WERE_CENTRES = _m(
    "M-I1IO-DRIVE-AIMS-WERE-CENTRES",
    "You aimed at the centres of the patches",
    "Your three aims fit the centres of the corner patches exactly. This measurement is set to "
    "aim at their outer corners (Aim at, on the Measure tab: Outer patch corners), and ChromIQ "
    "never changes that by itself. Please aim again, at the outer corner of each patch, where "
    "its two outer edges meet. To aim at the centres instead, end this measurement, choose "
    "Patch centres under Aim at, and press START MEASUREMENT again.",
    approved=False)

#: the refused aims fit the corner patches' OUTER CORNERS, while the centres were chosen
M_I1IO_DRIVE_AIMS_WERE_CORNERS = _m(
    "M-I1IO-DRIVE-AIMS-WERE-CORNERS",
    "You aimed at the outer corners of the patches",
    "Your three aims fit the outer corners of the corner patches exactly. This measurement is "
    "set to aim at their centres (Aim at, on the Measure tab: Patch centres), and ChromIQ never "
    "changes that by itself. Please aim again, at the centre of each patch. To aim at the outer "
    "corners instead, end this measurement, choose Outer patch corners under Aim at, and press "
    "START MEASUREMENT again.",
    approved=False)

#: the Measure tab's log at START, when Outer patch corners is chosen and the chart has a page
#: without aiming marks
M_I1IO_DRIVE_AIM_AT_CORNERS_START = _m(
    "M-I1IO-DRIVE-AIM-AT-CORNERS-START",
    "Aim at: outer patch corners",
    "On the pages without aiming marks you aim at the outer corner of each corner patch this "
    "time, not at its centre (Aim at, on the Measure tab). Pages with corner brackets are "
    "aimed at their brackets, as always.",
    approved=False)

#: What to aim at (the "Good to know" paragraph) when Outer patch corners is chosen; {pages} as
#: in M-I1IO-AIM-CORNERS
M_I1IO_AIM_CORNERS_OUTER = _m(
    "M-I1IO-AIM-CORNERS-OUTER",
    "What to aim at on this i1iO chart: the outer corners of the corner patches",
    "Good to know for later: this chart was made without aiming marks. When the table "
    "measures it, you lay each sheet on the table as the preview "
    "shows it, a quarter turn clockwise from how it was printed, and show the table where it "
    "lies by aiming at three corner patches instead. You chose to aim at their outer corners "
    "(Aim at, on the Measure tab): push the arm until the cross hairs of its sight sit on the "
    "top-left corner of the top-left patch, then on the bottom-left corner of the bottom-left "
    "patch, then on the bottom-right corner of the bottom-right patch, one hair along each "
    "edge. Every sheet is laid down by hand, so every page is aimed at on its own. On this "
    "chart that means:\n{pages}\n"
    "From these three points the table works out where every patch is.",
    approved=False)

M_I1IO_AIM_CORNERS_OUTER_UNLABELLED = _m(
    "M-I1IO-AIM-CORNERS-OUTER-UNLABELLED",
    "What to aim at on this i1iO chart: the outer corners, unlabelled",
    "Good to know for later: this chart was made without aiming marks. When the table "
    "measures it, you lay each sheet on the table as the preview "
    "shows it, a quarter turn clockwise from how it was printed, and show the table where it "
    "lies by aiming at three corner patches instead. You chose to aim at their outer corners "
    "(Aim at, on the Measure tab): push the arm until the cross hairs of its sight sit on the "
    "top-left corner of the block of patches, then on its bottom-left corner, then on its "
    "bottom-right corner, one hair along each edge. The strip letters and patch numbers are not "
    "printed on this chart, so go by the corners. Every sheet is laid down by hand, so every "
    "page is aimed at on its own, at its own three corners.",
    approved=False)

#: added to M-I1IO-AIM-CORNERS (-UNLABELLED) while Patch centres is chosen and the choice is on
#: screen (the i1iO table Beta)
M_I1IO_AIM_CORNERS_CHOICE = _m(
    "M-I1IO-AIM-CORNERS-CHOICE",
    "What to aim at on this i1iO chart: or the outer corners",
    "You can also aim at the outer corner of each of these patches instead, where its two outer "
    "edges meet: choose Outer patch corners under Aim at, on the Measure tab.",
    approved=False)

# ---- item 80d: hexagonal patches on an i1iO chart (Beta), read patch by patch only -------------

#: Create Chart's log at Generate and the Measure tab's log when such a chart is loaded
M_I1IO_HEX_PATCH_BY_PATCH = _m(
    "M-I1IO-HEX-PATCH-BY-PATCH",
    "Hexagonal patches: measured patch by patch",
    "This chart has hexagonal patches. The table reads them one patch at a time, never as "
    "strips, so ChromIQ always measures this chart patch by patch: on the Measure tab "
    "“Patch-by-patch mode” stays ticked for it. This takes a little longer than strips, "
    "but nothing else changes.",
    approved=False)

#: the aiming page of a page aimed at its corner brackets (every chart with aiming marks since
#: 1 Dec 2026, and every chart of hexagonal patches). {corner} "the top-left corner"
#: (i1io_outer_corner_text)
M_I1IO_DRIVE_AIM_BRACKET = _m(
    "M-I1IO-DRIVE-AIM-BRACKET",
    "Aim at the bracket at {corner}",
    "Push the arm gently by hand until the cross hairs of the sight sit exactly on the corner of "
    "the thin bracket at {corner} of the patches: the point where its two short lines meet. Lay "
    "one hair along each line. The preview shows that point ringed. Then press Aimed.\n\n"
    "Aim at the corner of the bracket itself, the point where its two lines meet, not at the "
    "corner of the patch beside it.\n\n"
    "A thin bracket, two short lines at a right angle, is printed just outside each of three "
    "corners of the patches, and their corners are the three points you aim at. ChromIQ works out where every "
    "patch lies from your three aims.\n\n"
    "The arm should slide easily. If it resists, do not push it. Press Stop.\n\n"
    "ChromIQ only reads where the arm is; it does not move it while you aim.",
    approved=False)

#: M-I1IO-AIM-*'s paragraph for a chart aimed at its corner brackets
M_I1IO_AIM_BRACKETS = _m(
    "M-I1IO-AIM-BRACKETS",
    "What to aim at on this i1iO chart: the corner brackets",
    "Good to know for later: on this chart a thin bracket, two short lines at a right angle, is "
    "printed just outside each of three corners of the patches. When the table measures it, you lay each sheet on the table as the preview "
    "shows it, a quarter turn clockwise from how it was printed, and show the table where it "
    "lies: push the arm until the cross hairs of its sight sit exactly on the corner of the "
    "bracket at the top left, then at the bottom left, then at the bottom right, one hair along "
    "each line. Every sheet is laid down by hand, so every page is aimed at on its own.",
    approved=False)

#: START with a chart printed with aiming crosses by ChromIQ 4.3.79 or earlier (the side file
#: names a page aimed at a cross, or no points to aim at): refused before the table is opened
#: and before anything is sent (`table.job`, the second line `table.scan.aims_of`). The
#: crosses are gone from i1iO charts (Basti, 1 Dec 2026): such a sheet is made again.
M_I1IO_CHART_HAS_CROSSES = _m(
    "M-I1IO-CHART-HAS-CROSSES",
    "This chart has aiming crosses",
    "This chart was made with aiming crosses by an earlier ChromIQ. The i1iO table now aims at "
    "thin corner brackets, so this sheet cannot be measured on the table, and ChromIQ does not "
    "start the table with it. Please make the chart again (Create Chart, Generate) and print "
    "it.",
    approved=False)

HEX_MESSAGES = (M_I1IO_HEX_PATCH_BY_PATCH, M_I1IO_DRIVE_AIM_BRACKET, M_I1IO_AIM_BRACKETS,
                M_I1IO_CHART_HAS_CROSSES)

AIM_AT_MESSAGES = (
    M_I1IO_DRIVE_AIM_CORNER, M_I1IO_DRIVE_AIM_BUTTON_CORNER, M_I1IO_DRIVE_AIMS_WERE_CENTRES,
    M_I1IO_DRIVE_AIMS_WERE_CORNERS, M_I1IO_DRIVE_AIM_AT_CORNERS_START, M_I1IO_AIM_CORNERS_OUTER,
    M_I1IO_AIM_CORNERS_OUTER_UNLABELLED, M_I1IO_AIM_CORNERS_CHOICE,
    *HEX_MESSAGES,
)


# ---- F1a (Knut, 2026-11-30): a verification starts on its profile's measurement mode --------
# workflow/verify_mode.py, ui/verify_mode_ui.py. {run}: the profile run's name; {mode},
# {profile_mode}, {chosen_mode}: a mode by the name the "Spectral filter type (-F)" list gives
# it ("M1: D50 daylight (with UV)"); {profile_short}, {chosen_short}: "M1"; {setting}: the
# control's own name; {option}, {where}, {keep}: the Beta switches as Preferences names them.

#: the Measure tab's line, verification targets only (Guided, Manual and Import alike)
M_VERIFY_MODE_LINE = _m(
    "M-VERIFY-MODE-LINE",
    "The profile's measurement mode",
    "The readings the profile of {run} was built from were taken in “{mode}”.",
    approved=False)

#: ...its second sentence while the mode control holds the mode ChromIQ set
M_VERIFY_MODE_LINE_SET = _m(
    "M-VERIFY-MODE-LINE-SET",
    "The profile's measurement mode",
    "This verification starts in the same mode.",
    approved=False)

M_VERIFY_MODE_LINE_UNKNOWN = _m(
    "M-VERIFY-MODE-LINE-UNKNOWN",
    "The profile's measurement mode",
    "The profile of {run} does not record which measurement mode its readings were taken in, "
    "so nothing is set for you here.",
    approved=False)

M_VERIFY_MODE_LINE_MIXED = _m(
    "M-VERIFY-MODE-LINE-MIXED",
    "The profile's measurement mode",
    "The readings the profile of {run} was built from were taken in more than one measurement "
    "mode, so nothing is set for you here.",
    approved=False)

M_VERIFY_MODE_LINE_CANNOT = _m(
    "M-VERIFY-MODE-LINE-CANNOT",
    "The profile's measurement mode",
    "The readings the profile of {run} was built from were taken in “{mode}”, and this "
    "verification cannot be set to that mode here. The (i) beside this line says why and what "
    "you can do.",
    approved=False)

#: CHALLENGE S9: an imported verification whose file names another known mode (no window)
M_VERIFY_MODE_LINE_IMPORTED = _m(
    "M-VERIFY-MODE-LINE-IMPORTED",
    "The profile's measurement mode",
    "The readings imported for this verification were taken in “{chosen_mode}”, so the report "
    "compares them with a profile whose readings were taken in another mode.",
    approved=False)

#: the (i) beside the line
M_VERIFY_MODE_INFO = _m(
    "M-VERIFY-MODE-INFO",
    "The profile's measurement mode",
    "The measurement mode is the light the instrument shines on the paper. “{m0}” is the "
    "instrument's own lamp, “{m1}” is like daylight with its ultraviolet, and “{m2}” leaves the "
    "ultraviolet out. Optical brighteners in the paper glow under ultraviolet light, so the same "
    "print reads differently in each mode.\n\n"
    "A verification compares a new print with what the profile expects. That is only a fair "
    "comparison when the print is measured in the same mode as the readings the profile was "
    "built from. So when you open a verification, the Measure tab starts on the profile's mode: "
    "{where_set}. You can still choose another mode, for example to see how "
    "this paper reads in it. ChromIQ then asks you once whether you mean it, and nothing is "
    "measured until you press Start.\n\n"
    "In Guided mode, the measurement mode cannot be chosen: the readings it saves as the "
    "measurement are always taken in “{m0}”. To measure in M1 or M2, switch to MANUAL mode at the "
    "top and choose the mode under “{filter_setting}”.\n\n"
    "An X-Rite i1Pro 2 can give M1 and M2 only through the dual scan (“{option}”, in {where}). "
    "While that is switched off, a verification of a profile made from M1 or M2 readings of an "
    "i1Pro 2 cannot be measured in that mode, and the line says so.\n\n"
    "With “{keep}” switched on, an X-Rite i1Pro 3, or an i1Pro 2 measuring with the dual scan, "
    "keeps M0, M1 and M2 from the same scan, and the report then compares in the profile's mode "
    "whatever you choose here. ChromIQ does not ask in that case.\n\n"
    "When the profile does not record its mode (it was built before ChromIQ kept this, it was "
    "replaced or copied in afterwards, or it was built from imported readings that do not say), "
    "nothing is set for you and nothing is checked.",
    approved=False)

#: Knut's case: the person sets another mode (the -F row in MANUAL, or the FD-9's own list).
#: Buttons "Use {profile_short}" (the default, Return, Esc, the close box) and
#: "Keep {chosen_short}"
M_VERIFY_MODE_DIFFERS = _m(
    "M-VERIFY-MODE-DIFFERS",
    "This is not the mode the profile's readings were taken in",
    "The readings the profile of {run} was built from were taken in “{profile_mode}”. You have "
    "just set “{setting}” to “{chosen_mode}”.\n\n"
    "Paper with optical brighteners reads differently in each mode, so a verification measured "
    "in a different mode from the profile's readings shows that difference as if it were a fault in the print "
    "or in the profile.\n\n"
    "What each button does:\n\n"
    "•  Use {profile_short}: put the setting back to “{profile_mode}”, the mode of the "
    "profile.\n\n"
    "•  Keep {chosen_short}: keep “{chosen_mode}”, if you want to measure in it on purpose. "
    "ChromIQ will not ask again about this mode for this verification.\n\n"
    "Nothing has been measured.",
    approved=False)

#: at START, for a difference nobody was asked about (an old store, Guided, a rebuilt
#: profile, the table, the FD-9); its second part is one of the four below
M_VERIFY_MODE_DIFFERS_START = _m(
    "M-VERIFY-MODE-DIFFERS-START",
    "This verification would be measured in a different mode from the profile's readings",
    "The readings the profile of {run} was built from were taken in “{profile_mode}”. This "
    "measurement would be taken in “{chosen_mode}”.\n\n"
    "Paper with optical brighteners reads differently in each mode, so the report would show "
    "that difference as if it were a fault in the print or in the profile.",
    approved=False)

#: ...when the profile's mode can be set: "Measure in {profile_short}" (the default),
#: "Measure in {chosen_short}", Cancel (Esc)
M_VERIFY_MODE_START_SET = _m(
    "M-VERIFY-MODE-START-SET",
    "This verification would be measured in a different mode from the profile's readings",
    "What each button does:\n\n"
    "•  Measure in {profile_short}: set “{setting}” to “{profile_mode}” and measure like the "
    "profile. This is the usual choice.\n\n"
    "•  Measure in {chosen_short}: measure in “{chosen_mode}” on purpose. ChromIQ will not ask "
    "again about this mode for this verification.\n\n"
    "•  Cancel: start nothing and change nothing.\n\n"
    "Nothing has been measured yet.",
    approved=False)

#: ...in GUIDED, which has no choice of mode: "Measure in {chosen_short}" (the default), Cancel
M_VERIFY_MODE_START_GUIDED = _m(
    "M-VERIFY-MODE-START-GUIDED",
    "This verification would be measured in a different mode from the profile's readings",
    "In Guided mode, the measurement mode cannot be chosen: the readings it saves as the "
    "measurement are always taken in “{chosen_mode}”. To measure in “{profile_mode}”, press "
    "Cancel, switch to MANUAL mode at the top and choose it under “{setting}”. Or press “Measure in {chosen_short}” if you want to "
    "measure in it on purpose.\n\n"
    "Nothing has been measured yet.",
    approved=False)

#: ...when an i1Pro 2 would need the dual scan, which is off: "Measure in {chosen_short}"
#: (the default), Cancel
M_VERIFY_MODE_START_DUAL_OFF = _m(
    "M-VERIFY-MODE-START-DUAL-OFF",
    "This verification would be measured in a different mode from the profile's readings",
    "An X-Rite i1Pro 2 gives M1 and M2 only through the dual scan, which is switched off. To "
    "measure in “{profile_mode}” with an i1Pro 2, press Cancel and switch on “{option}” in "
    "{where}. That switch sits under “{keep}”, which has to be switched on first. Or press "
    "“Measure in {chosen_short}” if you want to measure in “{chosen_mode}” on purpose.\n\n"
    "Nothing has been measured yet.",
    approved=False)

#: ...on the i1iO table when this installation's reading program cannot do the dual scan
#: there: "Measure in {chosen_short}" (the default), Cancel
M_VERIFY_MODE_START_TABLE = _m(
    "M-VERIFY-MODE-START-TABLE",
    "This verification would be measured in a different mode from the profile's readings",
    "The i1iO table reads with an X-Rite i1Pro 2, which gives M1 and M2 only through the dual "
    "scan, and the ChromIQ reading program in this installation cannot do the dual scan on the "
    "table. Press “Measure in {chosen_short}” if you want to measure in “{chosen_mode}” on "
    "purpose, or Cancel to start nothing.\n\n"
    "Nothing has been measured yet.",
    approved=False)

#: CHALLENGE B2: added to either window while the instrument is not known yet and the read
#: may keep the profile's mode anyway ("keep M0, M1 and M2" on)
M_VERIFY_MODE_MAYBE_KEPT = _m(
    "M-VERIFY-MODE-MAYBE-KEPT",
    "This verification would be measured in a different mode from the profile's readings",
    "Good to know: with “{keep}” switched on, an X-Rite i1Pro 3, or an i1Pro 2 measuring with "
    "the dual scan, also keeps the readings in “{profile_mode}” from the same scan, and the "
    "report then compares those. ChromIQ cannot tell yet which instrument you will use. With "
    "any other instrument, only “{chosen_mode}” is measured.",
    approved=False)

VERIFY_MODE_MESSAGES = (
    M_VERIFY_MODE_LINE, M_VERIFY_MODE_LINE_SET, M_VERIFY_MODE_LINE_UNKNOWN,
    M_VERIFY_MODE_LINE_MIXED, M_VERIFY_MODE_LINE_CANNOT, M_VERIFY_MODE_LINE_IMPORTED,
    M_VERIFY_MODE_INFO, M_VERIFY_MODE_DIFFERS, M_VERIFY_MODE_DIFFERS_START,
    M_VERIFY_MODE_START_SET, M_VERIFY_MODE_START_GUIDED, M_VERIFY_MODE_START_DUAL_OFF,
    M_VERIFY_MODE_START_TABLE, M_VERIFY_MODE_MAYBE_KEPT,
)


PIECE_MESSAGES = {m.id: _piece_twin(m) for m in (
    M_I1IO_DRIVE_ROW_FAILED, M_I1IO_DRIVE_ROW_FAILED_BESIDE, M_I1IO_DRIVE_ROW_FAILED_STRIP,
    M_I1IO_DRIVE_ROW_M0_ONLY,
    M_I1IO_DRIVE_ROW_M0_ONLY_STRIP, M_I1IO_DRIVE_ROW_PLACEMENT_REST,
    M_I1IO_DRIVE_ROW_FAILED_STRIP_NOT_MOVED, M_I1IO_DRIVE_ROW_M1_M2_NOT_WRITTEN,
    M_I1IO_DRIVE_ROW_NOT_IN_PLACE, M_I1IO_DRIVE_ROW_NOT_IN_PLACE_SPOT)}

CATALOGUE = {m.id: m for m in (
    *VERIFY_MODE_MESSAGES,
    *PIECE_MESSAGES.values(),
    *ONLY_STRIPS_MESSAGES,
    *AIM_AT_MESSAGES,
    M_I1IO_SMALL_PATCH, M_I1IO_PIECES_INFO, M_I1IO_NOTE_CUT, M_I1IO_PRINT_PIECES,
    M_I1IO_EDGE_MARKS_OF_PIECES,
    M_I1IO_PIECES_REBUILD, M_I1IO_COMPACT_INFO, M_I1IO_ROW_SPEED_NOT_USED,
    M_I1IO_PIECES_RECORD, M_I1IO_CHART_NEWER, M_I1IO_DRIVE_PREPARE_PIECES, M_I1IO_DRIVE_SHEET_LAID_PIECE,
    M_I1IO_DRIVE_NEXT_PIECE, M_I1IO_DRIVE_OTHER_OF_PIECES,
    M_I1IO_DRIVE_OTHER_PIECE, M_I1IO_DRIVE_OTHER_SHEET,
    M_I1IO_DRIVE_ROWS_NOT_JUDGED,
    M_I1IO_DRIVE_ROW_NOT_IN_PLACE, M_I1IO_DRIVE_ROW_NOT_IN_PLACE_SPOT,
    M_I1IO_DRIVE_PAGE_BESIDE,
    M_I1IO_DRIVE_ROW_AIM_AGAIN, M_I1IO_DRIVE_ROW_AIM_AGAIN_PIECE,
    M_I1IO_DRIVE_END_CHOICES_AIM_AGAIN,
    M_I1IO_DRIVE_STRIP_PATCHES_SHORT,
    M_I1IO_SHORT_PATCH,
    M_I1IO_SPOT_PATCH,
    M_I1IO_OLD_SIZE_REPLACED,
    M_CHART_ALIKE_NO_SPACER,
    M_CHART_ALIKE_NO_SPACER_PANEL,
    M_CHART_PATCHES_SHORT_EXTRA,
    M_CHART_PATCHES_SHORT_PANEL,
    M_CHART_PATCHES_SHORT_AUTO, M_CHART_PATCHES_PACE,
    M_MEASURE_PATCHES_SHORT_EXTRA,
    M_RESUME_CONDITION_DEFAULT,
    M_CHART_NEIGHBOURS_MOVED,
    M_CHART_NEIGHBOURS_LEFT,
    M_CHART_PATCHES_SHORT,
    M_MEASURE_PATCHES_SHORT,
    M_STRIP_FAILED_INCONSISTENT_AGAIN,
    M_STRIP_REVERSED_TURN,
    M_STRIP_TURNED,
    M_STRIP_RULER_NOT_COVERED,
    M_I1PRO2_LIGHTS_LEFT_ON,
    M_FILTER_REFUSED,
    M_DUAL_FILTER_OFF, M_DUAL_FILTER_NOT_DUAL, M_DUAL_BEFORE_START,
    M_DUAL_CAL_TILE, M_DUAL_CAL_DONE, M_DUAL_CAL_REFUSED,
    M_DUAL_PASS_ONE, M_DUAL_PASS_TWO, M_DUAL_PASS_TWO_UNREAD,
    M_DUAL_PASS_ONE_REFUSED, M_DUAL_PASS_ONE_AGAIN,
    M_DUAL_PRESS_TO_END, M_DUAL_REPLUG,
    M_DUAL_PASS_FAILED, M_DUAL_SPOT_FAILED, M_DUAL_ENDED, M_DUAL_ON,
    M_DUAL_PASS_NOTE, M_DUAL_START_REFUSED, M_DUAL_FILTER_OFF_PARENT,
    M_DUAL_PASS_PACE, M_DUAL_PASS_PACE_CLOSE, M_DUAL_PASS_TOO_FAST,
    M_DUAL_PASS_TOO_FAST_UNEVEN, M_DUAL_PASS_TOO_FAST_EVEN, M_DUAL_PASS_TOO_FAST_LINE,
    M_DUAL_PASS_SHIFTED,
    M_DUAL_CONTINUE_M0, M_DUAL_NOCAL_REFUSED, M_DUAL_PASS_ONE_NO_CAL,
    M_DUAL_CAL_AGAIN, M_DUAL_PASS_HELD, M_DUAL_HIGHRES_REFUSED,
    M_DUAL_PASS_ONE_NO_CAL_KEPT,
    M_DUAL_CONTINUE_FILL, M_DUAL_FILL_OFFER, M_I1IO_DRIVE_DUAL_CONTINUE_FILL,
    M_I1IO_DRIVE_DUAL_FILL_OFFER, M_COND_CONTINUE_FILL,
    M_DUAL_CONTINUE_FILL_ALL, M_DUAL_FILL_OFFER_ALL,
    M_DUAL_FILL_NOT_NOW, M_COND_FILL_NOT_NOW,
    M_DUAL_ENDED_KEPT,
    M_COND_FILL_OFFER,
    M_DUAL_MODEL_ASK, M_DUAL_MODEL_CORRECTED,
    M_DUAL_MODEL_NOTED,
    M_DUAL_BEFORE_START_TABLE, M_DUAL_M0_CHOSEN, M_DUAL_SINGLE_CONTINUES, M_DUAL_NOT_I1PRO2, M_DUAL_NOT_THIS_CHART, M_DUAL_NO_ENGINE, M_DUAL_HIGHRES_NOTE, M_DUAL_NOCAL_NOTE, M_DUAL_FILTER_NOTE, M_DUAL_CANNOT_CONTINUE, M_DUAL_LAST_CANNOT, M_DUAL_GUIDED_SINGLE, M_DUAL_OLD_FILE, M_I1IO_ROW_SPEED_END,
    M_STRIP_FAILED_COMS_DETAIL,
    M_RESUME_RESOLUTION,
    M_RESUME_RESOLUTION_INSTRUMENT,
    M_STRIP_RULER_DIRECTION,
    M_STRIP_RULER_DIRECTION_COLOURS,
    M_READINGS_NOT_SAME_CHART, M_READINGS_UNUSABLE,
    M_IMPORT_TURNED_GRID_COLOURS,
    M_IMPORT_CXF_CONDITION, M_IMPORT_CXF_CONDITION_PARTS,
    M_CONVERT_CXF_CONDITION_ABSENT, M_CONVERT_CXF_SPECTRUM_NOT_A_NUMBER,
    M_CONVERT_CXF_SPECTRUM_NOT_A_NUMBER_PARTS,
    M_CONVERT_CXF_TOO_FEW_BANDS,
    M_MERGE_CONDITION, M_MERGE_CONDITION_TOOLS, M_AVERAGE_CONDITION,
    M_MERGE_CONDITION_ASK, M_AVERAGE_CONDITION_ASK, M_CONDITION_ASK_PARTS,
    M_CONDITION_NOT_ASKED, M_RESUME_CONDITION, M_RESUME_CONDITION_PARTS,
    M_GESTURE_STATUS,
    M_PAGE_PAUSE, M_PAGE_PAUSE_END, M_PAGE_PAUSE_OTHER_PAGES,
    M_PAGE_PAUSE_BUTTON, M_PAGE_PAUSE_FOUND, M_PAGE_PAUSE_CONTROLS,
    M_PAGE_PAUSE_HELP,
    M_PRINT_CHART_CUT, M_PRINT_CHART_CUT_PARTS,
    M_EDGE_NOT_PRINTED, M_EDGE_NOT_PRINTED_PARTS,
    M_STRIP_PART_SLIPPED_LATE, M_STRIP_PART_SLIPPED_EARLY,
    M_STRIP_WHOLE_SLIPPED_LATE, M_STRIP_WHOLE_SLIPPED_EARLY, M_STRIP_REVERSED,
    M_STRIP_WHOLE_SLIPPED_TWO_LATE, M_STRIP_WHOLE_SLIPPED_TWO_EARLY,
    M_REPORT_STRIP_SHIFTED_LATE, M_REPORT_STRIP_SHIFTED_EARLY,
    M_REPORT_STRIP_REVERSED,
    M_STRIP_ONE_SLIPPED_LATE, M_STRIP_ONE_SLIPPED_EARLY,
    M_STRIP_END_SLIPPED_EARLY, M_STRIP_MID_SLIPPED_LATE,
    M_STRIP_MID_SLIPPED_EARLY,
    M_STRIP_ENDS_SHIFTED_LATE, M_STRIP_ENDS_SHIFTED_EARLY,
    M_STRIP_END_PAPER_LATE, M_STRIP_END_PAPER_EARLY,
    M_REPORT_PATCH_SHIFTED_LATE, M_REPORT_PATCH_SHIFTED_EARLY,
    M_REPORT_EVENNESS_SPREAD, M_REPORT_NEUTRAL_AIMS_BUNCHED,
    M_LIMIT_RECOMMENDED,
    M_CAL_FOUND_ENGINE,
    M_REPORT_CHART_MISMATCH, M_REPORT_CHART_MISMATCH_LAYOUT,
    M_REPORT_CHART_MISMATCH_NO_GREY,
    M_THRESHOLDS_NOT_CERTIFICATION, M_REPORT_DELETE,
    M_REPORT_UPDATE_OR_NEW, M_REPORT_UNCHANGED_UPDATE_OR_NEW,
    M_REPORT_WORKED_OUT_DIFFERENTLY_UPDATE_OR_NEW,
    M_REPORT_NEW_REPORT_SETTINGS,
    M_REPORT_ONE_PAGE_ONE_DATE,
    M_REPORT_UPDATE_NOT_FOUND, M_REPORT_UPDATE_LEAVES_OUT,
    M_REPORT_UPDATE_NOTHING_LEFT,
    M_REPORT_DELETE_FAILED, M_REPORT_NOT_WRITABLE,
    M_RUN_DELETE_REPORTS_LOCKED,
    M_RUN_DELETE_BUSY,
    M_RUN_DELETE_FOLDER_IN_THE_WAY,
    M_RUN_ORDER_NOT_SAVED, M_RUN_ORDER_RESET,
    M_REPORT_SCOPE_RUN_DELETED, M_REPORT_NO_PAPER_PATCH,
    M_REPORT_PAPER_WHITE_FROM_PROFILE, M_REPORT_PAPER_WHITE_DOUBT,
    M_REPORT_JUDGED_ABSOLUTE_NO_PAPER_WHITE,
    M_REPORT_STRIP_CORNERS_PREDICTED, M_REPORT_STRIP_CORNERS_IDEAL,
    M_REPORT_SOLIDS_PREDICTED, M_REPORT_PAPER_AGAINST_PROFILE,
    M_REPORT_THROUGH_PROFILE,
    M_PREVIEW_AS_PRINTED, M_PREVIEW_PAPER_WHITE,
    M_REPORT_WORKED_OUT_EARLIER, M_REPORT_NOT_WORKED_OUT,
    *K59_TEXTS, M_REPORT_MIXED_OPENING_RUNS,
    M_REPLACE_PARTIAL, M_REPLACE_COMPLETE, M_TI3_MISMATCH,
    M_REPLACE_UNCOUNTABLE,
    M_PRINT_COLOUR_CONFIRM, M_PRINT_JOB_CONFIRMED, M_PRINT_JOB_NOT_AS_SENT,
    M_PRINT_JOB_UNTAGGED, M_PRINT_PAPER_PROFILE_UNKNOWN, M_PRINT_QUALITY,
    M_PRINT_CMYK_RASTER_ROUTE, M_PRINT_INKS_CONVERTED, M_PRINT_INKS_APPROXIMATE,
    M_PRINT_VERIFY_ROUTE, M_PRINT_JOB_TAGGED_INTENT, M_HELP_GAMUT_SIZE_SPREAD,
    M_PRINT_VERIFY_PS_EARLIER, M_PRINT_VERIFY_PS_EARLIER_ASK,
    M_PRINT_JOB_DEVICE_RGB,
    M_PRINT_PS_FORM_CHOICE, M_PRINT_PS_FORM_HELP, M_PRINT_PS_FORM_HELP_TITLE,
    M_PRINT_PS_PAPER_NOT_LISTED, M_PRINT_DIRECT_LIKE_PREVIEW,
    M_PRINT_WIN_INKS_NOT_POSTSCRIPT, M_PRINT_WIN_DIALOG_NOT_RGB,
    M_PRINT_WIN_DIALOG_TOO_BIG, M_PRINT_WIN_SPOOLER_FAILED,
    M_PRINT_WIN_DIALOG_OTHER_PRINTER,
    M_PRINT_WIN_DRIVER_CM,
    M_PRINT_PS_ASK, M_PRINT_PS_FORM_APPLIES,
    M_PRINT_PS_FORM_APPLIES_PROJECT,
    M_PRINT_JOB_EPSON_MATCHING_RESET, M_PRINT_JOB_EPSON_MATCHING,
    M_IMPORT_REPLACE_CONFIRM, M_IMPORT_REPLACE_PROJECT_CONFIRM,
    M_IMPORT_REPLACED_KEPT,
    M_IMPORT_NOT_OPENED, M_IMPORT_FOLDER_EXISTS,
    M_IMPORT_REPLACE_FOLDER_CONFIRM, M_IMPORT_REPLACE_FOLDER_FAILED,
    M_IMPORT_NOT_A_CHART,
    M_CHART_PROFILING, M_CHART_W4, M_CHART_VERIFY, M_CHART_NOPAGES,
    M_CHART_CORRUPT,
    M_PREVIEW_PAUSED, M_PROFILE_VERIFY,
    M_VERIFY_EARLIER_PROFILE, M_VERIFY_EARLIER_PROFILE_KEEP_CHART,
    M_VERIFY_EARLIER_PROFILE_NO_CHART,
    M_VERIFY_CHART_EARLIER_PROFILE, M_VERIFY_EARLIER_ARCHIVED_HERE,
    M_VERIFY_NO_PROFILE, M_VERIFY_NO_CHART, M_BUILD_ELSEWHERE,
    M_CM_NO_CCTIFF, M_CM_CONVERT_FAILED, M_CM_PROFCHECK_CONVERTED,
    M_CM_K_CHART_THROUGH, M_CM_RAW_UNCALIBRATED,
    M_CAL_APPLIED_TWICE, M_CAL_CALIBRATED_TWICE,
    M_CR_COLOUR_SETTINGS_DIFFER, M_CR_COLOUR_SETTINGS_INSISTED,
    M_CAL_TABLE_REPAIRED, M_CAL_TABLE_DAMAGED,
    M_PATCHSET_CAL_INKS, M_VIEW_RGB_ONLY,
    M_PATCH_COLOUR_RANGE,
    M_PATCH_EXPECTED_PREDICTED,
    M_PATCH_NEIGHBOUR, M_PATCH_NEIGHBOUR_VARIANTS, M_PATCH_SIMILAR,
    M_PATCH_LIMIT,
    M_MEASURED_SUSPECTS, M_MEASURED_SUSPECTS_VERIFY, M_CAL_DONE_STEPS,
    M_CAL_DONE_STEPS_PATCH, M_VERIFY_ALL_PATCHES_READ,
    M_CAL_DONE_STEPS_PATCH_SPECTROSCAN, M_CAL_DONE_DUAL_STEPS,
    M_CAL_DONE_BEEP_COLORMUNKI,
    M_HELP_PS_NOTE_PROJECT,
    M_PATCH_CORRECTED, M_PATCH_CORRECTED_VARIANTS, M_PATCH_UNSETTLED,
    M_PATCH_CARD_PLAIN,
    M_VERIFY_CREATE_NO_PROFILE, M_GAMUT_NO_PROFILE,
    M_IMPORT_MISMATCH, M_IMPORT_DATE_TAKEN, M_IMPORT_DONE,
    M_IMPORT_TURNED_GRID, M_IMPORT_IDENTITY_REASON,
    M_VERIFY_REFERENCE_MISMATCH, M_VERIFY_REFERENCE_UNUSABLE,
    M_VERIFY_REFERENCE_CHART,
    M_CHART_DEVICE_VALUES_CLAMPED, M_CHART_PATCH_LINE_UNREADABLE,
    M_IMPORT_DONE_PROFILING,
    M_IMPORT_DEVICE_FROM_CHART,
    M_VERIFY_SAVED, M_HOW_PRINTED,
    M_NO_INSTRUMENT, M_NO_INSTRUMENT_FAST, M_NO_INSTRUMENT_NONE,
    M_OVERLAY_NO_MEASUREMENT, M_ALL_STRIPS_PATCHES_LEFT, M_END_WRITTEN,
    M_UNREAD_NEXT_OR_JUMP_STRIP, M_UNREAD_NEXT_OR_JUMP_PATCH,
    M_STRIP_READ_TWICE, M_STRIP_READ_TWICE_EARLIER,
    M_BUILD_INCOMPLETE, M_BUILD_INCOMPLETE_CAL,
    M_CR_STRIPS, M_CR_START_OVER, M_CR_PRECONDITIONING,
    M_CR_VERIFICATION, M_CR_VERIFICATION_BY_HAND, M_REFINE_VERIFY_DONE,
    M_REFINE_VERIFY_DONE_PATCHES,
    M_REFINE_DONE_NEXT, M_REFINE_DONE_NEXT_PATCHES,
    M_ENGINE_FELL_BACK,
    M_CHART_PATTERN_REFUSED, M_CHART_LOCATIONS_UNREADABLE,
    M_CHART_LEGACY_STOCK, M_CHART_LEGACY_ENDED,
    M_AUTOSAVE_NOT_SAVED,
    M_BUILD_ENGINE_FALLBACK, M_QUIT_DURING_BUILD,
    M_AUTOSAVE_RETRYING,
    M_PATCHSET_MISSING,
    M_CHART_ENGINE_FAILED, M_CHART_ENGINE_REDRAW_FAILED,
    M_FD9_CHART_UNDETECTABLE, M_FD9_CHART_UNDETECTABLE_LABEL,
    M_FD9_CHART_UNDETECTABLE_BOTH, M_FD9_CHART_UNDETECTABLE_EACH,
    M_FD9_EDGE_MARKS_NOT_PRINTED,
    M_FD9_EDGE_SHEET_TEXT_NOT_PRINTED, M_FD9_EDGE_SHEET_TEXT_PARTS,
    M_PATCHSET_KEPT_UNCHECKED,
    M_VERIFY_NO_CONTROL_STRIP, M_VERIFY_PREFLIGHT,
    M_VERIFY_UNCHECKED_METRICS, M_VERIFY_SOLIDS_REASON,
    M_REPORT_PATCH_COUNTS_DIFFER,
    M_PROJECT_EXISTS,
    M_PROJECT_REPLACE_CONFIRM,
    M_PROJECT_REPLACE_FAILED,
    M_PROFILE_INSTALL_REPLACE,
    M_PROJECT_FOLDER_RENAMED, M_PROJECT_FOLDER_RENAME_FAILED,
    M_CR30_STOCK_READER,
    M_CR30_READ_ENDED, M_CR30_INSTRUMENT_GONE, M_CR30_PATCH_GAVE_UP,
    M_CR30_CALIBRATE, M_CR30_CALIBRATE_BLACK, M_CR30_MAGNET,
    M_CR30_HOW_TO_MEASURE, M_CR30_READ_FAILED,
    M_CR30_LEARN_TILE, M_CR30_TRIGGER_NOT_ARMED,
    M_INSTRUMENT_BUSY,
    M_I1IO_NOT_YET, M_I1IO_NOT_YET_BY_HAND, M_I1IO_NOT_YET_SIDE_FILE,
    M_I1IO_NOT_YET_SIDE_FILE_BY_HAND, M_I1IO_SUPPORT_OFF,
    M_I1IO_MEASURE_CHART, M_I1IO_MEASURE_CHART_PARTS,
    M_I1IO_MEASURE_CHART_OTHER_WAY, M_IMPORT_I1IO_REASONS,
    M_IMPORT_I1IO_CANNOT_CHECK, M_IMPORT_I1IO_CANNOT_CHECK_PARTS,
    M_IMPORT_I1IO_AIM_UNCHECKED,
    M_IMPORT_I1IO_FILED, M_IMPORT_ISIS_COLOURS, M_IMPORT_ISIS_FILES,
    M_IMPORT_ISIS_PARTIAL,
    M_IMPORT_ISIS_ORDER_UNKNOWN,
    M_IMPORT_ISIS_PAGES_MISSING,
    M_IMPORT_ISIS_PAGES_MIXED,
    M_IMPORT_ISIS_PAGES_FORM,
    M_IMPORT_ISIS_PAGES_GRID,
    M_IMPORT_ISIS_PAGES_CANNOT_CHECK,
    M_IMPORT_ISIS_CANNOT_CHECK, M_IMPORT_ISIS_CANNOT_CHECK_PARTS,
    M_IMPORT_I1IO_REFUSED,
    M_I1IO_MEASURE_CHART_PAGES, M_I1IO_MEASURE_CHART_PAGES_PARTS,
    M_IMPORT_I1IO_PAGES_REASONS, M_IMPORT_I1IO_WHICH_PAGE,
    M_IMPORT_I1IO_PAGE_REPLACE, M_IMPORT_I1IO_PAGE_SAME,
    M_IMPORT_I1IO_PAGE_FILED, M_IMPORT_I1IO_PAGE_FILED_PARTS,
    M_PROFILE_I1IO_PAGES_MISSING, M_I1IO_PAGES_PANEL,
    M_ISIS_NOT_YET, M_ISIS_SUPPORT_OFF, M_ISIS_SHEET_CHECK, M_ISIS_NO_TXF,
    M_ISIS_ROW_NUMBERS_NO_ROOM,
    M_ISIS_PIECES_INFO, M_ISIS_PIECES_REFUSED, M_ISIS_PRINT_PIECES,
    M_BARBIERI_STEPS, M_BARBIERI_SUPPORT_OFF,
    M_IMPORT_BARBIERI_REASONS, M_IMPORT_BARBIERI_REFUSED,
    M_IMPORT_BARBIERI_CANNOT_CHECK, M_IMPORT_BARBIERI_CANNOT_CHECK_PARTS,
    M_IMPORT_BARBIERI_COLOURS_DIFFER, M_IMPORT_BARBIERI_NOTES,
    M_GUIDED_SET_PAGES,
    M_I1IO_AIM_CORNERS, M_I1IO_AIM_CORNERS_UNLABELLED,
    M_I1IO_AIM_UNKNOWN, M_I1IO_AIM_PAGE_PARTS,
    M_I1IO_EDGE_MARKS_NOT_PRINTED, M_I1IO_EDGE_TEXT_NOT_PRINTED,
    M_I1IO_EDGE_TEXT_PARTS, M_I1IO_FURNITURE_PARTS,
    M_I1IO_SHEET_CHECK_PARTS,
    M_PAGE_OUTPUT_PARTS,
    M_FD9_SUPPORT_OFF, M_FD9_NO_ADDRESS, M_FD9_INSERT_SHEET, M_FD9_NEXT_PAGE,
    M_FD9_NO_CONNECTION, M_FD9_WRONG_FIRMWARE, M_FD9_MARKS_NOT_FOUND,
    M_FD9_SHEET_STILL_INSIDE, M_FD9_RESUME_REFUSED, M_FD9_FAILED,
    M_FD9_SHEET_TURNED, M_FD9_WRONG_SHEET, M_FD9_STILL_WAITING,
    M_FD9_SHEET_TURNED_ASK, M_FD9_SHEET_TURNED_ASK_PARTIAL,
    M_FD9_WRONG_SHEET_ASK, M_FD9_WRONG_SHEET_ASK_PARTIAL,
    M_CAL_REQUESTED, M_CAL_REQUESTED_DONE, M_CAL_REQUESTED_FAILED,
    M_CAL_DONE_UNDERLAY,
    M_REPORT_NOT_SAVED,
    M_CAL_REPLACE_CHART, M_CAL_REPLACE_MEASURED, M_CAL_ARCHIVED_HERE,
    M_SPOT_CLEAR, M_SPOT_UNSAVED, M_SPOT_CR30_GONE, M_SPOT_CR30_EARLY_PRESS,
    M_SPOT_CAL_TOO_LIGHT, M_SPOT_CAL_SATURATED, M_SPOT_CAL_TIP,
    M_SPOT_CONDITION_NOT_I1PRO3, M_SPOT_AVERAGE_CONDITIONS,
    M_SPOT_CAL_CONDITION_M1, M_SPOT_SAVE_CONDITION_FILES,
    M_SPOT_ALL_CONDITIONS, M_SPOT_DUAL_CALIBRATE, M_SPOT_CONDITIONS_ENDED,
    M_SPOT_DUAL_SKIP_CAL, M_SPOT_DUAL_CAL_TILE, M_SPOT_CONDITION_FALLBACK,
    M_SPOT_CAL_FAILED, M_SPOT_DUAL_HINT,
    M_SCAN_REF_SHORT, M_SCAN_REF_DISAGREES, M_SCAN_CLIPPED,
    M_SCAN_LOADED, M_SCAN_DIAGNOSTIC,
    M_SCAN_SHOT_EMPTY, M_SCAN_TARGET_CHANGED,
    M_SCAN_DARK, M_SCAN_FIT_UNSUPPORTED, M_SCAN_SELFCHECK_UNUSABLE,
    M_SCAN_ALIGN_AMBIGUOUS, M_SCAN_ALIGN_NO_MATCH,
    M_SCAN_ALIGN_NOT_FOUND, M_SCAN_ALIGN_NOT_FOUND_HEX, M_SCAN_ALIGN_NO_FIT,
    M_SCAN_ALIGN_OFF_PATCHES, M_SCAN_ALIGN_REPEATS,
    M_SCAN_ALIGN_NO_GEOMETRY, M_SCAN_ALIGN_NO_BETTER, M_SCAN_ALIGN_NOT_SEATED,
    M_SCAN_ALIGN_PLACED_UNCHECKED, M_SCAN_ALIGN_PLACED_NOT_SEATED,
    M_SCAN_ALIGN_DONE, M_SCAN_ALIGN_NO_INPUT,
    M_SCAN_CONVERTED, M_SCAN_FIT_TOO_FAR,
    M_SCAN_PROFILE_ARCHIVED,
    M_SCAN_WP_DEFAULT,
    M_CHART_SLOW_NO_PROFILE,
    M_HELP_COLOUR_VIEW_SEAMS, M_HELP_COLOUR_VIEW_LEGEND,
    M_CHART_STRIP_LABELS_CROWDED,
    M_CHART_STRIP_LABELS_X_HELD_EDGE, M_CHART_STRIP_LABELS_X_NEAR_NEIGHBOUR,
    M_CHART_STRIP_LABELS_PAST_T, M_CHART_CLIP_LINES_CUT,
    M_CHART_CLIP_LINE_PART_CUT, M_CHART_CLIP_LINES_NOT_PRINTED,
    M_PRINT_PS_ASK_EXPLAINED, M_PRINT_PS_FORM_CHOICE_EXPLAINED,
    M_PRINT_PS_FORM_HELP_PROJECT_EXPLAINED, M_PRINT_DIALOG_COLOUR_MATCHING,
    *CONVERT_MESSAGES,
    *STRIP_FAILED_MESSAGES,
    M_RESUME_LAYOUT_DIFFERS, M_REFINE_REBUILD,
    *I1IO_DRIVE_MESSAGES,
)}

#: Paragraphs appended to another message rather than shown on their own.
#: They have an ID in the model and are quoted in the demo guide, so they are
#: listed here too — a lookup that missed them would call a real ID unknown.
FRAGMENTS = {
    "M-DUPLICATE-BLOCKED": M_DUPLICATE_BLOCKED,
}

#: Every ID the model defines, message or fragment.
ALL_IDS = tuple(sorted(set(CATALOGUE) | set(FRAGMENTS)))

#: The IDs the reviewed model has not approved yet — listed on the issue.
PROPOSED = tuple(sorted(m.id for m in CATALOGUE.values() if not m.approved))


def edge_note(printer: str, edges, loss) -> "str | None":
    """M-EDGE-NOT-PRINTED for *loss* (`workflow.printer_edges.Loss`) on
    *printer* with *edges*, or None when nothing falls into the edge."""
    if loss is None or not loss.any():
        return None
    where = {"top": tr(_EDGE_AT_TOP), "bottom": tr(_EDGE_AT_BOTTOM),
             "left": tr(_EDGE_ON_LEFT), "right": tr(_EDGE_ON_RIGHT)}
    order = ("top", "bottom", "left", "right")

    def f(v):
        # the reader's decimal mark, as every other note beside it writes
        # it (review of 4.3.14: "3.0 mm" in German beside "11,0 mm")
        from core.i18n import decimal_text
        return decimal_text(float(v), 1)
    vals = [edges.left, edges.right, edges.top, edges.bottom]
    if max(vals) - min(vals) < 0.05:
        edge_txt = tr(_EDGE_ALL_ROUND).format(mm=f(edges.left))
    else:
        edge_txt = tr(_EDGE_PER_SIDE).format(
            left=f(edges.left), right=f(edges.right), top=f(edges.top),
            bottom=f(edges.bottom))
    source = tr({"driver": _EDGE_SRC_DRIVER, "ppd": _EDGE_SRC_PPD}.get(
        edges.source, _EDGE_SRC_OVERRIDE))
    # AN i1iO CHART'S CROSSES, LETTERS AND NAME LINE (review r3 m3): its own
    # words, never advice that names a control an i1iO chart greys.
    io_marks = list(getattr(loss, "i1io_marks", []) or [])
    if io_marks:
        _t, body = (M_I1IO_EDGE_MARKS_OF_PIECES if getattr(
            loss, "i1io_pieces", False)
            else M_I1IO_EDGE_MARKS_NOT_PRINTED).render(
            printer=printer, edges=edge_txt, source=source,
            where=", ".join(where[s] for s in order if s in io_marks))
        return body
    io_text = list(getattr(loss, "i1io_text", []) or [])
    io_lost = ([tr(_I1IO_EDGE_LOST_TEXT).format(
        where=", ".join(where[s] for s in order if s in io_text))]
        if io_text else [])
    io_fixes = [tr(_I1IO_EDGE_FIX_TEXT)] if io_text else []
    if io_lost and not (loss.patches or loss.markers or loss.caption
                        or loss.text):
        _t, body = M_I1IO_EDGE_TEXT_NOT_PRINTED.render(
            printer=printer, edges=edge_txt, source=source,
            lost="; ".join(io_lost), fix=" ".join(io_fixes))
        return body
    fd9 = list(getattr(loss, "fd9_marks", []) or [])
    if fd9:
        # The FD-9's own words: its marks are what it measures by, and no
        # control of the chart can move them (F6).
        _t, body = M_FD9_EDGE_MARKS_NOT_PRINTED.render(
            printer=printer, edges=edge_txt, source=source,
            where=", ".join(where[s] for s in order if s in fd9))
        return body
    # THE FD-9 SHEET'S PAGE NUMBER AND CLIP BORDER (4.3.25 review, L1): their
    # own words and their own advice, never "printed text".
    label = list(getattr(loss, "fd9_page_label", []) or [])
    clip = list(getattr(loss, "fd9_clip", []) or [])
    fd9_lost, fd9_fixes = [], []
    if label:
        fd9_lost.append(tr(_FD9_EDGE_LOST_LABEL).format(
            where=", ".join(where[s] for s in order if s in label)))
        fd9_fixes.append(tr(_FD9_EDGE_FIX_LABEL))
    if clip:
        fd9_lost.append(tr(_FD9_EDGE_LOST_CLIP).format(
            where=", ".join(where[s] for s in order if s in clip)))
        fd9_fixes.append(tr(_FD9_EDGE_FIX_CLIP))
    if fd9_lost and not (loss.patches or loss.markers or loss.caption
                         or loss.text):
        _t, body = M_FD9_EDGE_SHEET_TEXT_NOT_PRINTED.render(
            printer=printer, edges=edge_txt, source=source,
            lost="; ".join(fd9_lost), fix=" ".join(fd9_fixes))
        return body
    lost: list = []
    patches = list(getattr(loss, "patches", []) or [])
    for side in order:
        if side in patches:
            lost.append(tr(_EDGE_LOST_PATCHES).format(where=where[side]))
    for side in order:
        n = loss.markers.get(side)
        if n:
            lost.append(tr(_EDGE_LOST_MARKERS).format(n=n, where=where[side]))
    for side in order:
        if side in loss.caption:
            lost.append(tr(_EDGE_LOST_CAPTION).format(where=where[side]))
    for side in order:
        v = loss.text.get(side)
        if v:
            lost.append(tr(_EDGE_LOST_TEXT).format(mm=f(v), where=where[side]))
    # EACH FIX SAYS WHAT IT NEEDS (review of 4.3.14): one amount, the
    # deepest of all, told the text to move 5 mm when it was 1 mm into the
    # edge. Rounded UP to half a millimetre, so "at least" stays true.
    import math
    worst = max([float(v) for v in loss.needed_mm.values()] or [0.0])

    def need(v) -> float:
        v = float(v or 0.0) or worst
        return max(0.5, math.ceil(v * 2.0 - 1e-9) / 2.0)
    fixes = []
    if patches:
        fixes.append(tr(_EDGE_FIX_PATCHES).format(
            mm=f(need(getattr(loss, "need_patches", 0.0)))))
    if loss.markers:
        fixes.append(tr(_EDGE_FIX_MARKERS).format(
            mm=f(need(getattr(loss, "need_markers", 0.0)))))
    if loss.text:
        fixes.append(tr(_EDGE_FIX_TEXT).format(
            mm=f(need(getattr(loss, "need_text", 0.0)))))
    if loss.caption:
        fixes.append(tr(_EDGE_FIX_CAPTION))
    # …and, beside other losses, the FD-9 sheet's own parts with their fixes.
    lost.extend(fd9_lost)
    fixes.extend(fd9_fixes)
    lost.extend(io_lost)
    fixes.extend(io_fixes)
    if getattr(loss, "isis_pieces", False):
        # a sheet of i1iSis pieces: the margins are each piece's own
        fixes.append(tr(_ISIS_EDGE_PIECES))
    _t, body = M_EDGE_NOT_PRINTED.render(
        printer=printer, edges=edge_txt, source=source, lost="; ".join(lost),
        safe=tr(_EDGE_SAFE_NOT if patches else _EDGE_SAFE),
        fix=" ".join(fixes))
    return body
