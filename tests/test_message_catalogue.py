"""Every window's text is the text the model approved — checked, not claimed.

Knut, #130 beta.125: *"the message which starts with 'This run holds work made
with the chart you are about to replace' I cannot find in the Unified
Measurement Management model. Where is it? […] Only approved message text shall
be used in any of the windows. Verify that ALL message windows in the code for
the Measurement Management model conforms with the defined and reviewed Unified
Measurement Management model."*

He was right: the implementation had written its own sentences. The fix is
structural rather than a promise — the reviewed §M catalogue lives in
``workflow/measurement_messages.py``, every window renders from it, and this
file parses §M out of the design document and fails when the two disagree.

So there are three things to hold together, and a test for each link:

1. the design document's §M  ↔  ``measurement_messages.CATALOGUE``
2. ``CATALOGUE``  ↔  what the windows actually display
3. nothing displayed anywhere that is not in the catalogue
"""
from __future__ import annotations

import inspect
import os
import re
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from workflow import measurement_messages as M      # noqa: E402

SPEC = Path(__file__).resolve().parent.parent / "docs" / "design" / \
    "unified_measurement_management.md"


def _spec_messages() -> "dict[str, str]":
    """{ID: headline} for every message defined in §M of the document."""
    text = SPEC.read_text(encoding="utf-8")
    body = text[text.index("## M. The message catalogue"):]
    body = body[:body.index("### M-x.")]
    out = {}
    for block in re.finditer(
            r"^### (M-[A-Z0-9-]+)[^\n]*\n(.*?)(?=^### |\Z)",
            body, re.M | re.S):
        mid, rest = block.group(1), block.group(2)
        headline = re.search(r"^> \*\*(.+?)\*\*\s*$", rest, re.M)
        if headline:
            out[mid] = headline.group(1).strip()
    return out


# ---- 1. the document and the catalogue agree -----------------------------
def test_the_document_defines_messages_at_all():
    spec = _spec_messages()
    assert len(spec) >= 10, f"only found {sorted(spec)}"


def test_every_message_in_the_document_exists_in_the_code():
    spec = _spec_messages()
    missing = sorted(set(spec) - set(M.CATALOGUE))
    # M-END, M-END-EMPTY, M-TI3-EMPTY and M-TI3-SHRANK belong to the measuring
    # session, which builds its text in the Measure tab; they are checked by
    # test_unified_ending.py against the same document.
    session = {"M-END", "M-END-EMPTY", "M-TI3-EMPTY", "M-TI3-SHRANK"}
    assert not (set(missing) - session), missing


def test_every_headline_is_the_documents_headline():
    """Word for word. A "corrected" headline is a changed model."""
    spec = _spec_messages()
    for mid, msg in sorted(M.CATALOGUE.items()):
        if not msg.approved:
            continue
        assert mid in spec, f"{mid} is marked approved but is not in the model"
        assert msg.title == spec[mid], (
            f"{mid}\n  code: {msg.title!r}\n  model: {spec[mid]!r}")


def test_proposed_messages_are_marked_as_such_in_the_document():
    """A message the reviewer has not seen must be visibly flagged, both in the
    code and in the document, so it cannot pass for approved."""
    text = SPEC.read_text(encoding="utf-8")
    for mid in M.PROPOSED:
        # The heading that DEFINES it, not the first place it is mentioned —
        # a proposed message may well be referenced in the prose above.
        heading = f"### {mid} ·"
        assert heading in text, f"{mid} has no definition in the design document"
        block = text[text.index(heading):]
        assert "PROPOSED" in block[:300], \
            f"{mid} is defined in the document but not flagged as awaiting approval"


#: Messages written but not yet approved, named one by one. Changing this set
#: is the decision — write the message in the document's §M-PROPOSED, list it
#: on the issue, and change this line in the same commit, so a message can
#: never reach a user unreviewed by accident.
#:
#: Feature A (2026-08-09): two REVISIONS — the approved wording instructed
#: "(with colour management on)", which the app prevents on every print path,
#: so the print step now names the Print Chart tab's "Colour" row instead —
#: and the two new failure windows of the print-time conversion (§6 S9/S10).
# M-VERIFY-NO-CONTROL-STRIP left this set on 2026-09-19: Knut was asked for
# the wording and answered "Yes, message text approved." A message leaves
# here only that way, which is the whole point of pinning the set.
# K33 (Knut, #182 5816565326, 2026-09-24): "All messages under 'C. Message
# texts waiting for your approval' are approved." Twelve of the C list left
# this set with that answer. Six stay: M-REPORT-UPDATE-OR-NEW and
# M-REPORT-UNCHANGED-UPDATE-OR-NEW (reordered for K32), M-REPORT-DELETE-FAILED
# and M-REPORT-NOT-WRITABLE (re-challenge R2), M-VERIFY-UNCHECKED-METRICS
# (K31) and M-THRESHOLDS-NOT-CERTIFICATION (B8-978) were each revised after
# the post he answered, so the words he approved are not the words shipped.
# The first two were then approved as reordered, #182 5818037438.
# M-VERIFY-SOLIDS-REASON (beta 44 challenge 8, C5, B8-1373) left this set on
# 2026-09-26: Knut, #182 5848287278, "Regarding 'For your approval
# (M-VERIFY-SOLIDS-REASON)' Answer: Approved."
# M-NO-INSTRUMENT-NONE (beta 8) left this set on 2026-10-04: Knut, #182
# 5979780372, "all are ok" (question 1 of 5979436912, its wording).
# M-PATCH-SIMILAR joined on 2026-10-15 (4.3.5 beta 8): Knut confirmed the
# similar-patch rule for both tests (#182 6196599132); its card texts are ours.
AWAITING_APPROVAL: "set[str]" = {
    "M-DUAL-SOUND-TIP",  # 2026-12-30, 4.3.140
    "M-CR30-READ-FAILED-SPACE",  # 2026-12-30, 4.3.140
    # 2026-12-30, 4.3.139: reading speed on short patches
    "M-CHART-PATCHES-NO-ROOM", "M-CHART-PATCHES-NO-ROOM-PANEL",
    "M-CHART-PATCHES-READINGS", "M-CHART-PATCHES-READINGS-PANEL",
    "M-DUAL-PASS-PACE-QUICK-1", "M-DUAL-PASS-PACE-QUICK-2",
    "M-DUAL-PASS-PACE-QUICK-BOTH", "M-DUAL-PASS-PACE-PLAIN",
    "M-DUAL-ON-PATCH",  # 2026-12-28, 4.3.135
    "M-DUAL-BEFORE-START-PATCH",  # 2026-12-28, 4.3.135
    "M-DUAL-PASS-NOT-LINED-UP-HAS",  # 2026-12-28
    "M-DUAL-CONTINUE-FILL-PATCH",  # 2026-12-28
    "M-DUAL-STRIP-KEPT-M0",  # 2026-12-28
    "M-DUAL-PASS-NOT-LINED-UP-AGAIN",  # 2026-12-28
    "M-DUAL-PASS-NOT-LINED-UP",  # 2026-12-28
    "M-DUAL-FIXED-ORDER",  # 2026-12-28
    "M-DUAL-CONTINUES-OFF",  # 2026-12-28
    # 2026-12-27, 4.3.132: Measure tab windows that were older than the catalogue
    "M-BIDIR-FIXED-ORDER", "M-SENSOR-WRONG-POSITION",
    "M-CHART-NOT-FULLY-MEASURED", "M-CAL-DONE-GUIDED",
    "M-CAL-DONE-MANUAL", "M-VERIFY-ALL-STRIPS-READ",
    "M-CAL-ALL-STRIPS-READ", "M-ALL-STRIPS-READ-AGAIN",
    "M-INSTRUMENT-IN-VM", "M-INSTRUMENT-IN-USE",
    "M-INSTRUMENT-NOT-INITIALISED",
    "M-VERIFY-ALL-PATCHES-READ",  # approved 2026-10-15; names the Measurement report since 4.3.132
    "M-PRINT-DIALOG-COLOUR-MATCHING-SHORT",
    # 2026-12-26, 4.3.131: a measurement brighter than paper can be
    "M-TOO-BRIGHT", "M-BUILD-TOO-BRIGHT", "M-BUILD-TOO-BRIGHT-CAL",
    "M-TOO-BRIGHT-VERIFICATION",
    "M-STRIP-FAILED-OLD-USB-DRIVER",  # 2026-12-20, #226: Windows, strip timed out with a libusb0.sys ChromIQ no longer installs
    # 2026-12-22, #129: the i1iO table's small aiming window
    "M-I1IO-DRIVE-AIM-SMALL", "M-I1IO-DRIVE-AIM-SMALL-NOT-NOW", "M-I1IO-DRIVE-AIM-CLOSE",
    "M-I1IO-DRIVE-AIM-REUSE-SMALL", "M-I1IO-DRIVE-AIM-REUSE-SMALL-PIECE",
    # 2026-12-20, #129: the i1iO table offers the last measurement's aiming points again
    "M-I1IO-DRIVE-AIM-REUSE", "M-I1IO-DRIVE-REUSE-CHECK-FAILED",
    "M-I1IO-DRIVE-REUSE-CHECK-ROW-FAILED", "M-I1IO-DRIVE-AIM-REUSE-DUAL",
    "M-I1IO-DRIVE-REUSE-CHECK-AIM-AGAIN", "M-I1IO-DRIVE-AIM-REUSE-PIECE",
    "M-I1IO-DRIVE-AIM-REUSE-DUAL-PIECE", "M-I1IO-DRIVE-REUSE-CHECK-FAILED-PIECE",
    "M-I1IO-DRIVE-REUSE-CHECK-ROW-FAILED-PIECE",
    # 2026-12-21, 4.3.118's release walkthrough: the check row's own page, a calibration Refine
    "M-I1IO-DRIVE-REUSE-CHECK-ROW-UNREAD", "M-I1IO-DRIVE-REUSE-CHECK-ROW-UNREAD-PIECE",
    # 2026-12-21 (after 4.3.118): the same on hexagonal charts, after eight check patches.
    "M-I1IO-DRIVE-AIM-REUSE-PATCHES", "M-I1IO-DRIVE-AIM-REUSE-PATCHES-PIECE",
    "M-I1IO-DRIVE-REUSE-CHECK-PATCHES-FAILED", "M-I1IO-DRIVE-REUSE-CHECK-PATCHES-FAILED-PIECE",
    "M-I1IO-DRIVE-REUSE-CHECK-PATCHES-UNREAD", "M-I1IO-DRIVE-REUSE-CHECK-PATCHES-UNREAD-PIECE",
    "M-I1IO-DRIVE-REUSE-CHECK-PATCHES-AIM-AGAIN",
    "M-REFINE-REBUILD-CAL", "M-REFINE-DONE-NEXT-CAL", "M-REFINE-DONE-NEXT-CAL-PATCHES",
    "M-I1IO-DRIVE-REFINE-DONE-NEXT-CAL",
    # 2026-12-20, #226 (4.3.118): the guided restart and the open that does not answer
    "M-DUAL-RESTART", "M-INSTRUMENT-NO-ANSWER", "M-DUAL-RESTART-DROPPED",
    "M-DUAL-RESTART-CAL-DONE",
    "M-CAL-START-FAILED",  # 2026-12-19, #226: the calibration at the start failed (was "Instrument Failed to Initialize")
    "M-REPLACE-COMPLETE-NO-PROFILE",  # 2026-12-18, Basti "Two variants": no profile sentences when the run has none
    # 2026-12-18, #226: the i1Pro 2 dual scan asks for a calibration only when one can help
    "M-DUAL-CAL-CANNOT", "M-DUAL-ENDED-INSTRUMENT", "M-DUAL-ENDED-VALUES",
    "M-NO-INSTRUMENT-WINDOWS-DRIVER",  # 2026-12-17, #225: Windows only, ArgyllCMS's own USB driver
    # 2026-12-24, 4.3.126: Save and stop on the original chartread needs the person
    "M-SAVE-NOT-FINISHED", "M-SAVE-ONLY-AFTER-LAST-SHEET",
    "M-END-UNCOUNTED",  # 2026-12-24, 4.3.127: a reading may be there that ChromIQ has not counted
    # 2026-12-25, 4.3.129: pages an older version drew that do not match their chart file
    "M-OLD-PAGES-FOUND", "M-OLD-PAGES-PRINT", "M-OLD-PAGES-NOTICE",
    "M-OLD-PAGES-NOT-DRAWN", "M-OLD-PAGES-NOT-PLACED",
    "M-DRAWING-PAGES",  # 2026-12-25, 4.3.128: the small window while missing pages are drawn
    "M-CHART-WITHOUT-PAGES",  # 2026-12-25, 4.3.128: the empty preview of a chart file without pages
    "M-CAL-FAILED-TRY-AGAIN",  # 2026-12-24, 4.3.127: the original chartread's calibration failed, its window is back
    "M-SAVE-NEEDS-CALIBRATION",  # 2026-12-24, 4.3.126: Save and stop at the original chartread's calibration prompt
    "M-SCAN-PRINTER-TO-RUN",  # 2026-12-10, #221: the scanner's printer measurement goes to its run
    "M-SCAN-PRINTER-RUN-HAS-MEASUREMENT",  # 2026-12-10, #221: asked before replacing
    "M-SCAN-PRINTER-RUN-KEPT",  # 2026-12-10, #221
    "M-SCAN-PRINTER-RUN-REPLACED",  # 2026-12-10, #221
    "M-SCAN-PRINTER-RUN-BUSY",  # 2026-12-10, #221, review point 1
    "M-SCAN-DCP-SAVED",  # 2026-12-11, #223: DCP camera profiles Beta
    "M-SCAN-DCP-SAVED-INSTALL",  # 2026-12-13, 4.3.105 review B8: points to the Install DCP button
    "M-SCAN-RAW-ICC-NOTE",  # 2026-12-13, 4.3.105 review A2: which programs the raw ICC fits
    "M-CAMPRINT-NEED-REFERENCE",  # 2026-12-13, 4.3.107: printer profile measured with a camera (Beta)
    "M-CAMPRINT-REF-NOT-DEVICE",  # 2026-12-13, 4.3.107: printer profile measured with a camera (Beta)
    "M-CAMPRINT-REF-NOT-DEVICE-PARTS",  # 2026-12-13, 4.3.107: printer profile measured with a camera (Beta)
    "M-CAMPRINT-FEW-PATCHES",  # 2026-12-13, 4.3.107: printer profile measured with a camera (Beta)
    "M-CAMPRINT-FEW-PATCHES-MILD",  # 2026-12-13, 4.3.107: printer profile measured with a camera (Beta)
    "M-CAMPRINT-GENERIC",  # 2026-12-13, 4.3.107: printer profile measured with a camera (Beta)
    "M-CAMPRINT-SETUP-DIFFERS",  # 2026-12-13, 4.3.107: printer profile measured with a camera (Beta)
    "M-CAMPRINT-LENS-SETTING",  # 2026-12-13, 4.3.107: printer profile measured with a camera (Beta)
    "M-CAMPRINT-LIGHT-CHANGED",  # 2026-12-13, 4.3.107: printer profile measured with a camera (Beta)
    "M-CAMPRINT-NO-EXIF",  # 2026-12-13, 4.3.107: printer profile measured with a camera (Beta)
    "M-CAMPRINT-NO-LIGHT",  # 2026-12-13, 4.3.107: printer profile measured with a camera (Beta)
    "M-CAMPRINT-OTHER-PAPER",  # 2026-12-13, 4.3.107: printer profile measured with a camera (Beta)
    "M-CAMPRINT-HALOGEN",  # 2026-12-13, 4.3.107: printer profile measured with a camera (Beta)
    "M-CAMPRINT-CLIPPED",  # 2026-12-13, 4.3.107: printer profile measured with a camera (Beta)
    "M-CAMPRINT-DARK",  # 2026-12-13, 4.3.107: printer profile measured with a camera (Beta)
    "M-CAMPRINT-EXPOSURE-EVENED",  # 2026-12-13, 4.3.107: printer profile measured with a camera (Beta)
    "M-CAMPRINT-EXPOSURE-PARTS",  # 2026-12-13, 4.3.107: printer profile measured with a camera (Beta)
    "M-CAMPRINT-NO-FALLOFF",  # 2026-12-13, 4.3.107: printer profile measured with a camera (Beta)
    "M-CAMPRINT-FALLOFF-DIFFERS",  # 2026-12-13, 4.3.107: printer profile measured with a camera (Beta)
    "M-CAMPRINT-PATCH-PX",  # 2026-12-13, 4.3.107: printer profile measured with a camera (Beta)
    "M-CAMPRINT-REF-RESULT",  # 2026-12-13, 4.3.107: printer profile measured with a camera (Beta)
    "M-CAMPRINT-REF-RESULT-PARTS",  # 2026-12-13, 4.3.107: printer profile measured with a camera (Beta)
    "M-CAMPRINT-REF-SAVED",  # 2026-12-13, 4.3.107: printer profile measured with a camera (Beta)
    "M-CAMPRINT-MEASURED",  # 2026-12-13, 4.3.107: printer profile measured with a camera (Beta)
    "M-CAMPRINT-OBA",  # 2026-12-13, 4.3.107: printer profile measured with a camera (Beta)
    "M-CAMPRINT-REF-STALE",  # 2026-12-13, 4.3.107: printer profile measured with a camera (Beta)
    "M-CAMPRINT-OUTSIDE",  # 2026-12-13, 4.3.107: printer profile measured with a camera (Beta)
    "M-CAMPRINT-LIMITS-SHORT",
    "M-CAMPRINT-RUN-HAS-MEASUREMENT", "M-CAMPRINT-RUN-KEPT",
    "M-CAMPRINT-RUN-BUSY", "M-CAMPRINT-REFERENCE-RUN",
    "M-CAMPRINT-NOT-THIS-CHART",  # 2026-12-13, 4.3.107: printer profile measured with a camera (Beta)
    "M-CAMPRINT-REF-RUN-BUSY",  # 2026-12-13, 4.3.107: printer profile measured with a camera (Beta)
    "M-CAMPRINT-REF-FROM-CAMERA",  # 2026-12-13, 4.3.107: printer profile measured with a camera (Beta)
    "M-CAMPRINT-REF-NOT-INPUT",  # 2026-12-13, 4.3.107: printer profile measured with a camera (Beta)
    "M-SCAN-TCA-HINT",  # 2026-12-13, 4.3.106: patches too small for the lens's colour fringes (TCA)
    "M-SCAN-B2A-OPTION",  # 2026-12-13, 4.3.107: the reverse table only when asked for
    "M-SCAN-LONG-BUILD",  # 2026-12-13, 4.3.107: a long scanner / camera cLUT build starts
    "M-SCAN-LONG-BUILD-RAW",  # 2026-12-13, 4.3.107: the same from a raw photo ChromIQ read
    "M-SCAN-LONG-BUILD-B2A",  # 2026-12-13, 4.3.107: its reverse table is running
    "M-SCAN-DCP-NO-CAMERA",  # 2026-12-11, #223: DCP camera profiles Beta
    "M-SCAN-DCP-NOT-LINEAR",  # 2026-12-11, #223: DCP camera profiles Beta
    "M-SCAN-DCP-TOO-FEW-PATCHES",  # 2026-12-11, #223: DCP camera profiles Beta
    "M-SCAN-DCP-FAILED",  # 2026-12-11, #223: DCP camera profiles Beta
    "M-SCAN-RAW-READ",  # 2026-12-11, #223: DCP Beta, the raw reader
    "M-SCAN-RAW-UNSUPPORTED",  # 2026-12-11, #223: DCP Beta, the raw reader
    "M-SCAN-RAW-CONVERTER-FAILED",  # 2026-12-11, #223: DCP Beta, the raw reader
    "M-SCAN-RAW-UNREADABLE",  # 2026-12-11, #223: DCP Beta, the raw reader
    "M-SCAN-RAW-NO-READER",  # 2026-12-11, #223: DCP Beta, the raw reader
    "M-SCAN-RAW-LIBRARY-SKIPPED",  # 2026-12-11, #223: DCP Beta, the raw reader
    "M-SCAN-DCP-LIGHTS-CLOSE",  # 2026-12-11, #223: DCP Beta, two or three lights
    "M-SCAN-RAW-FAILED",  # 2026-12-11, #223: DCP Beta, the raw reader (review)
    "M-SCAN-RAW-READER-CRASHED",  # 2026-12-11, #223: DCP Beta round 3, separate reading process
    "M-ISIS-DRIVE-INSERT",  # 2026-12-04, ChromIQ drives the i1iSis (Beta sub-option, first try)
    "M-ISIS-DRIVE-MODEL-WIDTH",  # 2026-12-04, ChromIQ drives the i1iSis (Beta sub-option, first try)
    "M-ISIS-DRIVE-OTHER-DEVICE",  # 2026-12-04, ChromIQ drives the i1iSis (Beta sub-option, first try)
    "M-ISIS-DRIVE-NOT-FOUND",  # 2026-12-04, ChromIQ drives the i1iSis (Beta sub-option, first try)
    "M-ISIS-DRIVE-DRIVER",  # 2026-12-05, the i1iSis in the Instrument drivers window (Windows)
    "M-ISIS-DRIVE-DRIVER-FILE",  # 2026-12-05, the i1iSis in the Instrument drivers window (Windows)
    "M-ISIS-DRIVE-DRIVER-UNKNOWN",  # 2026-12-05, review of 4.3.93 M2: an i1iSis model not known
    "M-ISIS-DRIVE-ENDED",  # 2026-12-04, ChromIQ drives the i1iSis (Beta sub-option, first try)
    "M-ISIS-DRIVE-STOPPED",  # 2026-12-04, ChromIQ drives the i1iSis (Beta sub-option, first try)
    "M-ISIS-DRIVE-DONE",  # 2026-12-04, ChromIQ drives the i1iSis (Beta sub-option, first try)
    "M-ISIS-DRIVE-STOPPED-BETWEEN",  # 2026-12-04, i1iSis drive fix round 1
    "M-ISIS-DRIVE-STOPPED-EARLY",  # 2026-12-04, i1iSis drive fix round 1
    "M-ISIS-DRIVE-PAGES-KEPT",  # 2026-12-04, i1iSis drive fix round 1
    "M-ISIS-DRIVE-RESUME",  # 2026-12-04, i1iSis drive fix round 1
    "M-CHART-STRIP-LABELS-PAST-SIDES-LEFT",  # 2026-12-01, the i1iO redesign: Left twin of PAST-T
    "M-CHART-STRIP-LABELS-Y-HELD-EDGE-LEFT",  # 2026-12-01, the i1iO redesign: Left twin of X-HELD-EDGE
    "M-CHART-STRIP-LABELS-Y-NEAR-NEIGHBOUR-LEFT",  # 2026-12-01, the i1iO redesign: Left twin of X-NEAR-NEIGHBOUR
    "M-CAL-DONE-STEPS-PATCH-SPECTROSCAN",  # 2026-12-01, Calibration Complete fitted to the instrument
    "M-CAL-DONE-DUAL-STEPS",  # 2026-12-01, Calibration Complete fitted to the instrument
    "M-CAL-DONE-BEEP-COLORMUNKI",  # 2026-12-01, Calibration Complete fitted to the instrument
    "M-RUN-DELETE-BUSY",  # 2026-11-30, Delete run refused while busy / unfinished
    "M-RUN-DELETE-FOLDER-IN-THE-WAY",  # 2026-11-30, Delete run: a folder in the way
    "M-RUN-ORDER-NOT-SAVED",  # 2026-12-01, Change Order: project.json not written
    "M-RUN-ORDER-RESET",  # 2026-12-01, Change Order: the order no longer fits
    "M-VERIFY-MODE-LINE",  # 2026-11-30, F1a (verification starts on its profile's mode)
    "M-VERIFY-MODE-LINE-SET",  # 2026-11-30, F1a (verification starts on its profile's mode)
    "M-VERIFY-MODE-LINE-UNKNOWN",  # 2026-11-30, F1a (verification starts on its profile's mode)
    "M-VERIFY-MODE-LINE-MIXED",  # 2026-11-30, F1a (verification starts on its profile's mode)
    "M-VERIFY-MODE-LINE-CANNOT",  # 2026-11-30, F1a (verification starts on its profile's mode)
    "M-VERIFY-MODE-LINE-IMPORTED",  # 2026-11-30, F1a (verification starts on its profile's mode)
    "M-VERIFY-MODE-INFO",  # 2026-11-30, F1a (verification starts on its profile's mode)
    "M-VERIFY-MODE-DIFFERS",  # 2026-11-30, F1a (verification starts on its profile's mode)
    "M-VERIFY-MODE-DIFFERS-START",  # 2026-11-30, F1a (verification starts on its profile's mode)
    "M-VERIFY-MODE-START-SET",  # 2026-11-30, F1a (verification starts on its profile's mode)
    "M-VERIFY-MODE-START-GUIDED",  # 2026-11-30, F1a (verification starts on its profile's mode)
    "M-VERIFY-MODE-START-DUAL-OFF",  # 2026-11-30, F1a (verification starts on its profile's mode)
    "M-VERIFY-MODE-START-TABLE",  # 2026-11-30, F1a (verification starts on its profile's mode)
    "M-VERIFY-MODE-MAYBE-KEPT",  # 2026-11-30, F1a (verification starts on its profile's mode)
    "M-I1IO-HEX-PATCH-BY-PATCH",                # 2026-11-29, item 80d (i1iO hexagonal patches)
    "M-I1IO-DRIVE-AIM-BRACKET",                 # 2026-11-29, item 80d (i1iO hexagonal patches)
    "M-I1IO-AIM-BRACKETS",                      # 2026-11-29, item 80d (i1iO hexagonal patches)
    "M-I1IO-CHART-HAS-CROSSES",                 # 2026-12-01, i1iO corner brackets: a cross chart
    "M-I1IO-DRIVE-STRIP-AUTO-PATCH",            # 2026-11-29, item 80b (i1iO table)
    "M-I1IO-DRIVE-ROW-FAILED-AFTER-AUTO",       # 2026-11-29, item 80b (i1iO table)
    "M-I1IO-DRIVE-AUTO-PATCH-DONE",             # 2026-11-29, item 80b fix round (i1iO table)
    "M-I1IO-DRIVE-AIM-CORNER",                 # 2026-11-29, Aim at: outer patch corners (i1iO table)
    "M-I1IO-DRIVE-AIM-BUTTON-CORNER",          # 2026-11-29, Aim at: outer patch corners (i1iO table)
    "M-I1IO-DRIVE-AIMS-WERE-CENTRES",          # 2026-11-29, Aim at: outer patch corners (i1iO table)
    "M-I1IO-DRIVE-AIMS-WERE-CORNERS",          # 2026-11-29, Aim at: outer patch corners (i1iO table)
    "M-I1IO-DRIVE-AIM-AT-CORNERS-START",       # 2026-11-29, Aim at: outer patch corners (i1iO table)
    "M-I1IO-AIM-CORNERS-OUTER",                # 2026-11-29, Aim at: outer patch corners (i1iO table)
    "M-I1IO-AIM-CORNERS-OUTER-UNLABELLED",     # 2026-11-29, Aim at: outer patch corners (i1iO table)
    "M-I1IO-AIM-CORNERS-CHOICE",               # 2026-11-29, Aim at: outer patch corners (i1iO table)
    "M-I1IO-DRIVE-PREPARE-ONE-PAGE",               # 2026-11-29, safety review of Only these strips
    "M-I1IO-DRIVE-PREPARE-SOME-PAGES",             # 2026-11-29, safety review of Only these strips
    "M-I1IO-DRIVE-PREPARE-ONE-PIECE",              # 2026-11-29, safety review of Only these strips
    "M-I1IO-DRIVE-PREPARE-SOME-PIECES",            # 2026-11-29, safety review of Only these strips
    "M-I1IO-DRIVE-REFINE-DONE-NEXT-NO-PROFILE",    # 2026-11-29, safety review of Only these strips
    "M-I1IO-DRIVE-STRIPS-REFUSED",             # 2026-11-29, Only these strips (i1iO table, wish A)
    "M-I1IO-DRIVE-STRIPS-START",               # 2026-11-29, Only these strips (i1iO table, wish A)
    "M-I1IO-DRIVE-STRIPS-START-NEW",           # 2026-11-29, Only these strips (i1iO table, wish A)
    "M-I1IO-DRIVE-STRIPS-LONE",                # 2026-11-29, Only these strips (i1iO table, wish A)
    "M-I1IO-DRIVE-STRIPS-UNCHECKED",           # 2026-11-29, Only these strips (i1iO table, wish A)
    "M-I1IO-DRIVE-STRIPS-SAVED",               # 2026-11-29, Only these strips (i1iO table, wish A)
    "M-I1IO-DRIVE-STRIPS-AVERAGED",            # 2026-11-29, Only these strips (i1iO table, wish A)
    "M-I1IO-DRIVE-ROW-NOT-IN-PLACE-SPOT-PIECE",                 # the new i1iO chart layout, 2026-11-25
    "M-I1IO-DRIVE-ROW-NOT-IN-PLACE-PIECE",                 # the new i1iO chart layout, 2026-11-25
    "M-I1IO-DRIVE-END-CHOICES-AIM-AGAIN",                 # the new i1iO chart layout, 2026-11-25
    "M-I1IO-DRIVE-ROW-AIM-AGAIN-PIECE",                 # the new i1iO chart layout, 2026-11-25
    "M-I1IO-DRIVE-ROW-AIM-AGAIN",                 # the new i1iO chart layout, 2026-11-25
    "M-I1IO-CHART-NEWER",                 # the new i1iO chart layout, 2026-11-25
    "M-I1IO-DRIVE-ROW-PLACEMENT-REST-PIECE",                 # the new i1iO chart layout, 2026-11-25
    "M-I1IO-DRIVE-ROW-M0-ONLY-STRIP-PIECE",                 # the new i1iO chart layout, 2026-11-25
    "M-I1IO-DRIVE-ROW-M0-ONLY-PIECE",                 # the new i1iO chart layout, 2026-11-25
    "M-I1IO-DRIVE-ROW-FAILED-STRIP-PIECE",                 # the new i1iO chart layout, 2026-11-25
    "M-I1IO-DRIVE-ROW-FAILED-PIECE",                 # the new i1iO chart layout, 2026-11-25
    "M-I1IO-DRIVE-OTHER-OF-PIECES",                 # the new i1iO chart layout, 2026-11-25
    "M-I1IO-DRIVE-NEXT-PIECE",                 # the new i1iO chart layout, 2026-11-25
    "M-I1IO-DRIVE-SHEET-LAID-PIECE",                 # the new i1iO chart layout, 2026-11-25
    "M-I1IO-DRIVE-PREPARE-PIECES",                 # the new i1iO chart layout, 2026-11-25
    "M-I1IO-EDGE-MARKS-OF-PIECES",                 # the new i1iO chart layout, 2026-11-25
    "M-I1IO-NOTE-CUT",                 # the new i1iO chart layout, 2026-11-25
    "M-I1IO-PIECES-REBUILD",                 # the new i1iO chart layout, 2026-11-25
    "M-I1IO-PRINT-PIECES",                 # the new i1iO chart layout, 2026-11-25
    "M-I1IO-PIECES-RECORD",                 # the new i1iO chart layout, 2026-11-25
    "M-I1IO-PIECES-INFO",                 # the new i1iO chart layout, 2026-11-25
    "M-I1IO-DRIVE-ROW-FAILED-UNSURE",                 # rows read before a refused row, 2026-12-22
    "M-I1IO-DRIVE-ROWS-UNSURE-FAILED",                 # rows read before a refused row, 2026-12-22
    "M-I1IO-DRIVE-ROWS-UNSURE",                 # rows read before a refused row, 2026-12-22
    "M-I1IO-DRIVE-ROWS-UNSURE-LOST",                 # rows read before a refused row, 2026-12-22
    "M-I1IO-DRIVE-ROWS-UNSURE-END",                 # rows read before a refused row, 2026-12-22
    "M-I1IO-DRIVE-ROWS-NOT-KEPT",                 # rows read before a refused row, 2026-12-22
    "M-I1IO-DRIVE-ROWS-UNSURE-HOME",
    "M-I1IO-DRIVE-ROWS-UNSURE-UNKNOWN",
    "M-I1IO-DRIVE-PROBLEM-UNSURE",
    "M-I1IO-DRIVE-SWITCH-OFF-UNSURE",
    "M-I1IO-DRIVE-STOPPED-UNSURE",
    "M-I1IO-DRIVE-LINK-LOST-UNSURE",
    "M-I1IO-DRIVE-LINK-LOST-SWITCH-OFF-UNSURE",
    "M-I1IO-DRIVE-PROBLEM-NONE-KEPT",
    "M-I1IO-DRIVE-SWITCH-OFF-NONE-KEPT",
    "M-I1IO-DRIVE-STOPPED-NONE-KEPT",
    "M-I1IO-DRIVE-LINK-LOST-NONE-KEPT",
    "M-I1IO-DRIVE-LINK-LOST-SWITCH-OFF-NONE-KEPT",
    "M-I1IO-DRIVE-ROW-OLD-READINGS",              # what a row keeps, with a refine list, 2026-12-22
    "M-I1IO-DRIVE-ROWS-OLD-READINGS",
    "M-I1IO-DRIVE-END-CHOICES-OVER", "M-I1IO-DRIVE-END-CHOICES-LIST-OVER",
        "M-I1IO-DRIVE-END-OVER",      # 4.3.122: nothing more can be sent
    "M-I1IO-DRIVE-END-ONLY-HOME", "M-I1IO-DRIVE-ENDING-CLOSED-OVER",
    "M-I1IO-DRIVE-ENDING-CLOSED-OVER-HOME",
    "M-I1IO-DRIVE-ROWS-UNSURE-SEVERAL", "M-I1IO-DRIVE-ROWS-UNSURE-LOST-SEVERAL",
    "M-I1IO-DRIVE-ROWS-UNSURE-END-SEVERAL", "M-I1IO-DRIVE-ROWS-UNSURE-HOME-SEVERAL",
        "M-I1IO-DRIVE-END-CHOICES-LIST",
    "M-I1IO-DRIVE-END-CHOICES-LIST-AIM-AGAIN",
    "M-I1IO-DRIVE-ROWS-NOT-JUDGED",                 # the new i1iO chart layout, 2026-11-25
    "M-I1IO-SPOT-PATCH",                 # the new i1iO chart layout, 2026-11-25
    "M-I1IO-ROW-SPEED-NOT-USED",                 # the new i1iO chart layout, 2026-11-25
    "M-I1IO-COMPACT-INFO",                 # the new i1iO chart layout, 2026-11-25
    "M-I1IO-DRIVE-ROW-NOT-IN-PLACE-SPOT",                 # the new i1iO chart layout, 2026-11-25
    "M-I1IO-DRIVE-PAGE-BESIDE",                           # 4.3.69, item 76, the page blend check
    "M-I1IO-DRIVE-PAGE-BESIDE-HEX",                       # 4.3.121, the same on hexagonal patches
    "M-I1IO-DRIVE-ROWS-BESIDE-TWICE",                     # 4.3.121, again after new aims: kept, named
    "M-I1IO-DRIVE-ROWS-BESIDE-EARLIER",                   # 4.3.121, the same over earlier readings
    "M-I1IO-DRIVE-ROWS-BESIDE-LOG",                       # 4.3.121, the same, its line in the log
    "M-I1IO-DRIVE-ROW-FAILED-BESIDE",                     # 4.3.69, safety review 81, S2
    "M-I1IO-DRIVE-ROW-FAILED-BESIDE-PIECE",               # the same, a chart in pieces
    "M-I1IO-DRIVE-ROW-NOT-IN-PLACE",                 # the new i1iO chart layout, 2026-11-25
    "M-I1IO-DRIVE-OTHER-SHEET",                 # the new i1iO chart layout, 2026-11-25
    "M-I1IO-DRIVE-OTHER-PIECE",                 # the new i1iO chart layout, 2026-11-25
    "M-I1IO-DRIVE-STRIP-PATCHES-SHORT",                 # the new i1iO chart layout, 2026-11-25
    "M-I1IO-OLD-SIZE-REPLACED",                 # the new i1iO chart layout, 2026-11-25
    "M-I1IO-SHORT-PATCH",                 # the new i1iO chart layout, 2026-11-25
    "M-I1IO-SMALL-PATCH",                 # the new i1iO chart layout, 2026-11-25
    # 2026-11-21, after 4.3.54: the pace of a hand dual strip
    "M-DUAL-PASS-PACE",
    "M-DUAL-PASS-TOO-FAST",
    "M-DUAL-PASS-TOO-FAST-UNEVEN",
    "M-DUAL-PASS-TOO-FAST-EVEN",
    "M-DUAL-PASS-TOO-FAST-LINE",
    "M-DUAL-PASS-SHIFTED",
    # 2026-12-28, 4.3.134: the whole second pass beside the first
    "M-DUAL-PASS-BESIDE",
    "M-DUAL-PASS-BESIDE-SPEED-FINE",
    # 2026-12-25, 4.3.129 (E): just above the limit; the unexpected colour window
    "M-DUAL-PASS-FEW-STEADY",
    "M-UNEXPECTED-COLOUR",
    # 2026-11-20, 4.3.54: the dual scan's notes before START (when it runs)
    "M-I1IO-ROW-SPEED-END",
    "M-DUAL-OLD-FILE",
    "M-DUAL-BEFORE-START-TABLE",
    "M-DUAL-SINGLE-CONTINUES",
    "M-DUAL-NOT-I1PRO2",
    "M-DUAL-NOT-THIS-CHART",
    "M-DUAL-NO-ENGINE",
    "M-DUAL-HIGHRES-NOTE",
    "M-DUAL-NOCAL-NOTE",
    "M-DUAL-FILTER-NOTE",
    "M-DUAL-CANNOT-CONTINUE",
    "M-DUAL-LAST-CANNOT",
    # 2026-11-17: build step 9 of the i1iO table drive (the Measure tab's
    # window that drives an i1iO 2 table, inside the Beta "X-Rite i1iO
    # support"): every text of the window, shown as proposed texts.
    "M-I1IO-DRIVE-CONSENT",
    "M-I1IO-DRIVE-PREPARE",
    "M-I1IO-DRIVE-READY",
    "M-I1IO-DRIVE-EARLIER",
    "M-I1IO-DRIVE-OPTIONS",
    "M-I1IO-DRIVE-OPTION-REFUSED",
    "M-I1IO-DRIVE-OPTIONS-FIELDS",
    "M-I1IO-DRIVE-MARKER",
    "M-I1IO-DRIVE-START-UP",
    "M-I1IO-DRIVE-GO",
    "M-I1IO-DRIVE-SHEET-LAID",
    "M-I1IO-DRIVE-ARM-FELT",
    "M-I1IO-DRIVE-FRONT",
    "M-I1IO-DRIVE-FIRST-VISIT",
    "M-I1IO-DRIVE-READER-CONSENT",
    "M-I1IO-DRIVE-READER-CONSENT-MAC",
    "M-I1IO-DRIVE-CAL-PLACE",
    "M-I1IO-DRIVE-STORED-WHITE-REFUSED",
    "M-I1IO-DRIVE-FIRST-I1PRO",            # 4.3.122
    "M-I1IO-DRIVE-FIRST-I1PRO-FIRST-ROW",
    "M-I1IO-DRIVE-FIRST-I1PRO-NO-ROWS",
    "M-I1IO-DRIVE-ANOTHER-STANDARD", "M-MERGE-NOT-ALIKE-ASK", "M-MERGE-NOT-ALIKE-LINE",
    "M-DUPLICATE-NOT-EVERY-FILE",             # 2026-12-28, 4.3.134
    "M-RUN-DUPLICATED-CHART-ONLY", "M-I1IO-DRIVE-CAL-NOT-SEATED", "M-I1IO-DRIVE-READINGS-SAFE",
    # 4.3.124: Report a problem with no reading to keep; the last page below the text of a stop
    "M-I1IO-DRIVE-PROBLEM-NO-READINGS", "M-I1IO-DRIVE-DONE-AFTER-A-STOP",
    # 4.3.124: a flagged patch read again on the i1iO table's same aiming points
    "M-PATCH-SAME-AIMS",
    # 4.3.126: why the neighbour check's figures differ from the card's ΔE
    "M-PATCH-NEIGHBOUR-CHART-VALUES",
    # review 14 (the last fix round before 4.3.45): M-1, then M-2
    "M-I1IO-DRIVE-AFTER-PROBLEM-OUT",
    "M-I1IO-DRIVE-WHITE-LATER-REFUSED",
    "M-I1IO-DRIVE-WHITE-BASE-STORED",
    "M-I1IO-DRIVE-WHITE-BASE-OWN",
    "M-I1IO-DRIVE-CAL-OWN-TILE",
    "M-I1IO-DRIVE-CAL-RESEAT",
    "M-I1IO-DRIVE-ROW-FAILED",
    "M-I1IO-DRIVE-ROW-NOT-AGAIN",
    "M-I1IO-DRIVE-REPORT",
    "M-I1IO-DRIVE-PROBLEM",
    "M-I1IO-DRIVE-NOTE",
    "M-I1IO-DRIVE-NEXT-PAGE",
    "M-I1IO-DRIVE-STOPPED-BY-YOU",
    "M-I1IO-DRIVE-REFUSED",
    # 4.3.49 fix round (safety review 449, SHOULD-3): the page after the creep met the front end
    "M-I1IO-DRIVE-FRONT-END",
    # 4.3.50 (safety review 449, SHOULD-2): a creep step answered with an error, refused, or
    # not answered
    "M-I1IO-DRIVE-FRONT-STOPPED",
    # 4.3.50 b: the homing that is part of the ending, the table's own dual fill notes, the
    # table chart window when its side file is there
    "M-I1IO-DRIVE-HOME-AT-END",
    # 4.3.50 fix round (independent review of 20 Nov 2026, MUST-1): "Not now" keeps the way home
    # open; the last page and the next START's page say what is true about an arm left out
    "M-I1IO-DRIVE-HOME-NOT-NOW",
    "M-I1IO-DRIVE-LEFT-OUT",
    "M-I1IO-DRIVE-STILL-AIMING",
    "M-I1IO-DRIVE-STOPPED-AT-OPENING",
    # 4.3.50 integration (table re-review, MUST-A): the held arm moved before the ending's homing
    "M-I1IO-DRIVE-HOME-ARM-MOVED",
    # 2026-11-20, 4.3.52: the two sub-options of the i1iO Beta (guidance off, the log)
    "M-I1IO-DRIVE-COUNTDOWN", "M-I1IO-DRIVE-START-UP-ARM", "M-I1IO-DRIVE-CONSENT-GUIDANCE",
    "M-I1IO-LOG-HELP",      # (M-I1IO-GUIDED-HELP removed 2026-12-01 with its option)
    # 2026-11-20, 4.3.51: ONE rule at a START for an arm away from its resting place (4.3.52:
    # ARM-OUT-AT-START, -AT-START-AREA, -NOT-HERE and -TRY WITHDRAWN by the owner's ruling of
    # 2026-11-20: the START rule by state, one page, HOME-AT-START; ARM-OUT-BACK for the back
    # strip, the one place nothing is offered)
    "M-I1IO-DRIVE-HOME-AT-START", "M-I1IO-DRIVE-ARM-OUT-BACK",
    # 2026-11-21: the table found in its aiming mode, put right at START (no i1Profiler)
    "M-I1IO-DRIVE-REPAIR-AT-START", "M-I1IO-DRIVE-START-UP-AIMING",
    "M-I1IO-DRIVE-REPAIR-MIXED", "M-I1IO-DRIVE-START-UP-UNKNOWN",
    "M-I1IO-DRIVE-HOME-AT-START-DONE",
    # 4.3.57 (item 21): the homing question asked again after the held arm moved
    "M-I1IO-DRIVE-ARM-MOVED-ASK-AGAIN",
    # 2026-11-20, 4.3.51, the owner's decision: when it does not work
    "M-I1IO-DRIVE-HOME-TRY-FAILED",
    "M-I1IO-DRIVE-ARM-WAY-OUT", "M-I1IO-DRIVE-I1PROFILER-LIMIT",
    # 2026-11-20, 4.3.52 review 2 (S-1): the done page's way home, power switch first
    "M-I1IO-DRIVE-ARM-WAY-OUT-ENDED",
    "M-I1IO-DRIVE-DUAL-CONTINUE-FILL",
    "M-I1IO-DRIVE-DUAL-FILL-OFFER",
    "M-I1IO-NOT-YET-SIDE-FILE",
    "M-I1IO-NOT-YET-SIDE-FILE-BY-HAND",
    "M-I1IO-DRIVE-HOME-OFFERED",
    "M-I1IO-DRIVE-SWITCH-OFF",
    "M-I1IO-DRIVE-STOPPED",
    "M-I1IO-DRIVE-LINK-LOST",
    "M-I1IO-DRIVE-LINK-LOST-SWITCH-OFF",
    "M-I1IO-DRIVE-COLD",
    "M-I1IO-DRIVE-COLD-WAY-OUT",
    "M-I1IO-DRIVE-FREE-LEFT",
    # 4.3.47: the stopped page while the measurement is still open (End measurement first)
    "M-I1IO-DRIVE-STOPPED-END-FIRST",
    "M-I1IO-DRIVE-HOME-AFTER-STOP",
    "M-I1IO-DRIVE-HOME-AFTER-STOP-DONE",
    "M-I1IO-DRIVE-END",
    "M-I1IO-DRIVE-DONE",
    "M-I1IO-DRIVE-NOT-I1IO2",
    "M-I1IO-DRIVE-NOT-I1PRO2",
    "M-I1IO-DRIVE-BUSY",
    "M-I1IO-DRIVE-I1PROFILER-OPEN",
    "M-I1IO-DRIVE-USB-MISSING",
    "M-I1IO-DRIVE-USB-NOT-ON-THIS-SYSTEM",
    "M-I1IO-DRIVE-USB-WINDOWS-DRIVER",
    "M-I1IO-DRIVE-TABLE-DRIVER",
    # release after 4.3.45 (the owner, 2026-11-18): the i1Pro 2 in the table's arm without the
    # Windows driver, offered the install like any instrument
    "M-I1IO-DRIVE-I1PRO2-DRIVER",
    # review 446, W-S3: the table's driver listed by Windows, its libusb0.dll missing
    "M-I1IO-DRIVE-TABLE-DRIVER-FILE",
    "M-I1IO-DRIVE-USB-LINUX-PERMISSION",
    "M-I1IO-DRIVE-USB-LINUX-KERNEL-DRIVER",
    "M-I1IO-DRIVE-USB-GONE",
    "M-I1IO-DRIVE-USB-UNEXPECTED",
    "M-I1IO-DRIVE-TABLE-NOT-FOUND",
    "M-I1IO-DRIVE-SEVERAL-TABLES",
    "M-I1IO-DRIVE-AFTER-PROBLEM",
    "M-I1IO-DRIVE-ENDING-CLOSED",
    "M-I1IO-DRIVE-REFINE-DONE-NEXT",
    # 2026-11-17, round B of the i1iO table drive: the instrument's button as Aimed
    "M-I1IO-DRIVE-AIM-BUTTON",
    "M-I1IO-DRIVE-AIM-BUTTON-NOT-NOW",
    # 2026-11-18, the i1Pro 2 dual scan on the i1iO 2 table, a first try (the owner's ruling)
    "M-I1IO-DRIVE-DUAL-ROWS",
    "M-I1IO-DRIVE-DUAL-SPOT",
    "M-I1IO-DRIVE-DUAL-PATCHES-TOO-SHORT",
    # 2026-11-17, round B: strip rows, a first try
    "M-I1IO-DRIVE-STRIP-OPTION",
    "M-I1IO-DRIVE-STRIP-FIRST-TRY",
    "M-I1IO-DRIVE-STRIP-TOO-LONG",
    # 2026-11-20, 4.3.53: the true reason a strip row is read patch by patch
    "M-I1IO-DRIVE-STRIP-OUTSIDE-AREA",
    "M-I1IO-DRIVE-STRIP-NOT-POSSIBLE",
    # 2026-11-18, final fix round: a chart without aiming crosses (the owner)
    "M-I1IO-DRIVE-AIM-PATCH",
    "M-I1IO-DRIVE-AIM-BUTTON-PATCH",
    # 2026-11-18, final fix round: the offer to make strips the table's default (the owner)
    "M-I1IO-DRIVE-STRIP-DEFAULT-OFFER",
    "M-I1IO-DRIVE-ROW-FAILED-STRIP",
    # 2026-11-25: the same when that attempt moved nothing (item 68)
    # 2026-11-25: items 70 / 71
    "M-I1IO-DRIVE-REPAIR-COUNTDOWN", "M-I1IO-DRIVE-AIMS-SCALED", "M-I1IO-DRIVE-DUAL-SPOT-WHOLE",
    "M-I1IO-DRIVE-ROW-M1-M2-NOT-WRITTEN",
    "M-I1IO-DRIVE-ROW-M1-M2-NOT-WRITTEN-PIECE",
    "M-I1IO-DRIVE-ROW-FAILED-STRIP-NOT-MOVED",
    "M-I1IO-DRIVE-ROW-FAILED-STRIP-NOT-MOVED-PIECE",
    # 4.3.50: a dual row on the table with M0 only (its second pass failed), as by hand
    "M-I1IO-DRIVE-ROW-M0-ONLY-STRIP",
    "M-I1IO-DRIVE-ROW-M0-ONLY",
    # 4.3.54: the rest of a page patch by patch, after its second row the row placement check
    # refused
    "M-I1IO-DRIVE-ROW-PLACEMENT-REST",
    "M-I1IO-DRIVE-REFINE-NOT-ON-CHART",
    # 4.3.120: a list of strips to refine says what is, and was, really read
    "M-I1IO-DRIVE-REFINE-PARTIAL", "M-I1IO-DRIVE-REFINE-SOME-READ",
    "M-I1IO-DRIVE-REFINE-NOW-COMPLETE", "M-I1IO-DRIVE-REFINE-LIST-LEFT",
    "M-I1IO-DRIVE-EARLIER-ELSEWHERE",  # review 12 of the i1iO table drive (2026-11-17)
    "M-I1IO-DRIVE-RESUME",
    "M-I1IO-DRIVE-REFINE",
    "M-I1IO-DRIVE-MARKER-APP-ENDED",
    "M-I1IO-DRIVE-END-CHOICES",
    # 4.3.45 (dpreview #349): the instrument refused the -F choice.
    "M-FILTER-REFUSED",
    # 2026-11-18: the X-Rite i1Pro 2 dual scan's UI step (Preferences >
    # Beta), the hand measurement in the Measure tab
    "M-DUAL-FILTER-OFF",
    "M-DUAL-FILTER-NOT-DUAL",
    "M-DUAL-BEFORE-START",
    "M-DUAL-CAL-TILE",
    "M-DUAL-CAL-DONE",
    "M-DUAL-CAL-REFUSED",
    "M-DUAL-PASS-ONE",
    "M-DUAL-PASS-TWO",
    "M-DUAL-PASS-TWO-UNREAD",
    # 4.3.58 (item 17): a refused first pass asks for no second pass
    "M-DUAL-PASS-ONE-REFUSED",
    # 4.3.130 (2026-12-25, the owner's wish): the opt-in red light at once
    "M-DUAL-PASS-ONE-REFUSED-RED", "M-DUAL-RED-REPLUG",
    "M-DUAL-PASS-ONE-AGAIN",
    # 2026-12-31 (issue 228): a first pass that looks wrong is said at once
    "M-DUAL-PASS-ONE-DOUBT", "M-DUAL-PASS-ONE-AGAIN-DOUBT",
    # 4.3.72 (helper 2026-11-29a): a Stop while that press is due waits for it
    "M-DUAL-PRESS-TO-END",
    "M-DUAL-REPLUG",
    # 2026-11-29 (option A of the wavelength study): why table readings can differ a little
    # from i1Profiler's (the (i) of the table's calibration place)
    "M-I1IO-WAVELENGTH-HELP",
    "M-DUAL-PASS-FAILED",
    # 4.3.149 (2027-01-02): the ruler shows a patch passed over
    "M-DUAL-PASS-ONE-SKIPPED", "M-STRIP-SKIPPED-PATCH",
    "M-DUAL-SPOT-FAILED",
    "M-DUAL-ENDED",
    "M-DUAL-ON",
    "M-DUAL-PASS-NOTE",
    "M-DUAL-START-REFUSED",
    "M-DUAL-CONTINUE-M0",
    "M-DUAL-NOCAL-REFUSED",
    "M-DUAL-PASS-ONE-NO-CAL",
    # 4.3.49 (2026-11-19): the hand dual scan's gaps; M-DUAL-PASS-TWO-NO-CAL
    # was withdrawn (no second pass is asked for after such a calibration)
    "M-DUAL-CAL-AGAIN",
    "M-DUAL-PASS-HELD",
    "M-DUAL-PRESS-FIRST",          # 2026-12-31: one press is due, not a second pass
    "M-DUAL-HIGHRES-REFUSED",
    # 4.3.49 review round: the prompt once "calibrate again" was said
    "M-DUAL-PASS-ONE-NO-CAL-KEPT",
    # 4.3.49 (Basti, 2026-11-19): strips with M0 only are completed
    "M-DUAL-CONTINUE-FILL",
    "M-DUAL-FILL-OFFER",
    # 4.3.49 review SHOULD-1: the same with no M1 / M2 kept at all
    "M-DUAL-CONTINUE-FILL-ALL",
    "M-DUAL-FILL-OFFER-ALL",
    # 4.3.49 review SHOULD-4: the instrument known before the read
    "M-DUAL-FILL-NOT-NOW",
    "M-COND-FILL-NOT-NOW",
    "M-COND-CONTINUE-FILL",
    "M-COND-FILL-OFFER",
    "M-DUAL-ENDED-KEPT",
    "M-DUAL-MODEL-ASK",
    "M-DUAL-MODEL-CORRECTED",
    "M-DUAL-MODEL-NOTED",
    # 4.3.45: Windows, switch the driver's colour management off first.
    "M-PRINT-WIN-DRIVER-CM",
    # 2026-11-16: the Beta "Custom page size in inches or pixels, and high
    # resolution" (#215).
    "M-PAGE-OUTPUT-PARTS",
    # the frame for camera photos (a Beta, #223, 2026-12-11)
    "M-EDGE-FRAME-PARTS", "M-SCAN-LIGHT-PARTS", "M-SCAN-FALL-OFF-PARTS",
    # lens distortion and the lens database (the same Beta, 4.3.105)
    "M-SCAN-LENS-PARTS",
    # colprof's rare "CAM clip" stop: the scanner window builds once more
    # without the optional B2A table (4.3.105)
    "M-SCAN-COLPROF-NO-B2A-RETRY", "M-SCAN-COLPROF-NO-B2A-FAILED",
    # Check alignment's corner advice when the grid is too far off (4.3.105
    # walkthrough)
    "M-SCAN-CHECK-CORNERS-PARTS",
    # 2026-11-16: an i1iO chart of several pages, one Measure Chart file per
    # sheet (the i1iO Beta).
    "M-I1IO-MEASURE-CHART-PAGES", "M-I1IO-MEASURE-CHART-PAGES-PARTS",
    "M-IMPORT-I1IO-PAGES-REASONS", "M-IMPORT-I1IO-WHICH-PAGE",
    "M-IMPORT-I1IO-PAGE-REPLACE", "M-IMPORT-I1IO-PAGE-SAME",
    "M-IMPORT-I1IO-PAGE-FILED", "M-IMPORT-I1IO-PAGE-FILED-PARTS",
    "M-PROFILE-I1IO-PAGES-MISSING", "M-I1IO-PAGES-PANEL",
    # 4.3.39 integration: a Measure Chart import whose aim the checks could
    # not prove says so after filing; the i1iSis row numbers without room.
    "M-IMPORT-I1IO-AIM-UNCHECKED", "M-ISIS-ROW-NUMBERS-NO-ROOM",
    # combined review of 4.3.39, MAJOR-2: the calm short-patch line.
    "M-CHART-PATCHES-SHORT-AUTO",
    # 2026-12-01: i1Pro family from 7.0 mm, the calm line about reading
    # pace (Knut approved the 7.0 mm threshold; the wording is proposed).
    "M-CHART-PATCHES-PACE",
    # 4.3.39 (R2, jctay 150222 / 150236): the back-to-front question with
    # "Turn this strip round", and the log line once it is done.
    "M-STRIP-REVERSED-TURN", "M-STRIP-TURNED", "M-PRESS-BEHIND-WINDOW",
    # 4.3.39 (R3, jctay 150236): the same strip refused again as inconsistent.
    "M-STRIP-FAILED-INCONSISTENT-AGAIN",
    # 4.3.39 (R6): patches shorter than ArgyllCMS's minimum, a note only.
    "M-CHART-PATCHES-SHORT", "M-MEASURE-PATCHES-SHORT",
    # 4.3.39 (R7): Create Chart kept very dark patches from very light ones.
    "M-CHART-NEIGHBOURS-MOVED", "M-CHART-NEIGHBOURS-LEFT",
    # 4.3.39 review (R4): resuming a normal-mode M0 file with -F set.
    "M-RESUME-CONDITION-DEFAULT",
    # 4.3.39 review (R6): the Extra-high density words and the panel line.
    "M-CHART-PATCHES-SHORT-EXTRA", "M-CHART-PATCHES-SHORT-PANEL",
    "M-MEASURE-PATCHES-SHORT-EXTRA",
    # Owner's question 2026-11-15: no spacers, neighbours nothing tells apart.
    "M-CHART-ALIKE-NO-SPACER", "M-CHART-ALIKE-NO-SPACER-PANEL",
    # 4.3.36, 2026-11-14: the technical line under a communication failure
    # (which USB step failed), for a report.
    "M-STRIP-FAILED-COMS-DETAIL",
    # 4.3.116, issue 226: a USB timeout with no broken connection asks for
    # Retry first, not for a reconnect.
    "M-READ-FAILED-CONNECTION-LOST", "M-READ-FAILED-CONNECTION-LOST-CHARTREAD",
    "M-STRIP-FAILED-COMS-TIMEOUT",
    # 4.3.37: Refine / resume at another spectral resolution (-H).
    "M-RESUME-RESOLUTION",
    # 4.3.37 review (M4): the same, with an instrument without high resolution.
    "M-RESUME-RESOLUTION-INSTRUMENT",
    # 4.3.37: the ruler and the filing disagree about a strip's direction.
    "M-STRIP-RULER-DIRECTION",
    "M-STRIP-RULER-DIRECTION-COLOURS",
    # The ruler check (Preferences > Beta), 2026-11-14: an accepted strip
    # the instrument's ruler says was clearly not read all the way.
    "M-STRIP-RULER-NOT-COVERED",
    # The i1Pro 2 lights (Preferences > Beta), 2026-11-13: at Start, the
    # lights of the last session may still be on; replug before connecting.
    "M-I1PRO2-LIGHTS-LEFT-ON",
    # Tools > Inspect a measurement compares with another reading of the same
    # chart, and refuses two files it cannot pair (jctay, forum 2026-11-10;
    # Basti 2026-11-11 "do both"), 4.3.32.
    "M-READINGS-NOT-SAME-CHART", "M-READINGS-UNUSABLE",
    # A turned measurement on another grid filed because its colours agree
    # with the chart (jctay, forum 2026-11-10), 4.3.32.
    "M-IMPORT-TURNED-GRID-COLOURS",
    # The new profile engine (Preferences > Beta), 2026-11-10: a build that
    # went to colprof because colprof could not give the engine its
    # reference, and the question on quitting while the engine builds.
    "M-BUILD-ENGINE-FALLBACK", "M-QUIT-DURING-BUILD",
    # Tools > Verify against reference takes a measurement or other CGATS
    # file as the reference, and refuses one of another chart or with no
    # colour values (found driving 4.3.29 on screen, 2026-11-11), 4.3.30.
    "M-VERIFY-REFERENCE-MISMATCH", "M-VERIFY-REFERENCE-UNUSABLE",
    "M-VERIFY-REFERENCE-CHART",
    # The reason a measurement whose colours do not follow the chart is
    # refused, translated and with the way out for a patch list another
    # program reordered (jctay, printerknowledge forum), 4.3.26.
    "M-IMPORT-IDENTITY-REASON",
    # Values outside 0 to 100 in a loaded patch set (jctay), 4.3.26.
    "M-CHART-DEVICE-VALUES-CLAMPED",
    # A patch-set line that does not match its format (review r1 L6).
    "M-CHART-PATCH-LINE-UNREADABLE",
    # A measurement of the turned i1Profiler chart on another grid (4.3.19,
    # Basti 2026-10-27 approved building it; the wording waits here).
    "M-IMPORT-TURNED-GRID",
    # "Label offset" X: held on the paper, or nearer the next strip (Basti
    # 2026-10-24), 4.3.13.
    "M-CHART-STRIP-LABELS-X-HELD-EDGE", "M-CHART-STRIP-LABELS-X-NEAR-NEIGHBOUR",
    # (-X-IN-PATH and -X-IN-PATH-NO-ROOM were withdrawn, Basti 2026-10-25.)
    # The strip letters against "T", and clip-border lines cut off across
    # the band (Knut, forum 149832, 2026-10-25), 4.3.15.
    "M-CHART-STRIP-LABELS-PAST-T", "M-CHART-CLIP-LINES-CUT",
    "M-CHART-CLIP-LINE-PART-CUT", "M-CHART-CLIP-LINES-NOT-PRINTED",
    # The instrument's button shortcuts (jctay 149841, Basti 2026-10-25),
    # 4.3.14: the status line; the wording waits here.
    "M-GESTURE-STATUS",
    # The pause between pages (jctay 149802, Basti 2026-10-23), 4.3.10.
    "M-PAGE-PAUSE", "M-PAGE-PAUSE-END", "M-PAGE-PAUSE-OTHER-PAGES",
    "M-PAGE-PAUSE-BUTTON", "M-PAGE-PAUSE-FOUND", "M-PAGE-PAUSE-CONTROLS",
    "M-PAGE-PAUSE-HELP",
    # ...and in the box since 4.3.141 (Basti 2026-12-30).
    "M-PAGE-PAUSE-END-BUTTON", "M-PAGE-PAUSE-FOUND-SHORT",
    # A chart a little larger than its paper (jctay 149803, Basti 2026-10-23).
    "M-PRINT-CHART-CUT", "M-PRINT-CHART-CUT-PARTS",
    "M-EDGE-NOT-PRINTED", "M-EDGE-NOT-PRINTED-PARTS",
    # Which measurement condition of an i1Profiler CxF to import (jctay,
    # forum 2026-11-03; Basti 2026-11-03: "ChromIQ offers a choice of
    # condition"), 4.3.23.
    "M-IMPORT-CXF-CONDITION", "M-IMPORT-CXF-CONDITION-PARTS",
    # A condition the i1Profiler file holds no readings for (4.3.24).
    "M-CONVERT-CXF-CONDITION-ABSENT",
    "M-CONVERT-CXF-SPECTRUM-NOT-A-NUMBER", "M-CONVERT-CXF-TOO-FEW-BANDS",
    "M-CONVERT-CXF-SPECTRUM-NOT-A-NUMBER-PARTS",
    # Merges of measurements of different conditions are refused (Basti,
    # 2026-11-03, 4.3.23 review round 1, S3).
    "M-MERGE-CONDITION", "M-MERGE-CONDITION-TOOLS",
    # Review round 2, part A (Basti, 2026-11-03): averaging follows the merge
    # rule, "not recorded" against M1/M2/M3 is asked about, and a resume
    # under another condition is refused.
    "M-AVERAGE-CONDITION", "M-MERGE-CONDITION-ASK", "M-AVERAGE-CONDITION-ASK",
    "M-CONDITION-ASK-PARTS", "M-CONDITION-NOT-ASKED", "M-RESUME-CONDITION",
    "M-RESUME-CONDITION-PARTS",
    # Forum post 149786 (4.3.10): part of a strip read one patch out, warned
    # about while measuring and named in the report. Proposed 2026-10-22.
    "M-STRIP-PART-SLIPPED-LATE", "M-STRIP-PART-SLIPPED-EARLY",
    "M-REPORT-STRIP-SHIFTED-LATE", "M-REPORT-STRIP-SHIFTED-EARLY",
    # Agent 14's review, approved by Basti 2026-10-22: the whole strip, and a
    # strip filed back to front (the wording waits here).
    "M-STRIP-WHOLE-SLIPPED-LATE", "M-STRIP-WHOLE-SLIPPED-EARLY",
    # 4.3.11, agent 35: the engine's whole-strip net, a strip two patches out
    "M-STRIP-WHOLE-SLIPPED-TWO-LATE", "M-STRIP-WHOLE-SLIPPED-TWO-EARLY",
    # 4.3.11, agent 35: the profiling re-read window names its buttons
    "M-REFINE-DONE-NEXT", "M-REFINE-DONE-NEXT-PATCHES",
    "M-STRIP-REVERSED", "M-REPORT-STRIP-REVERSED",
    # Agent 19's short-slip study, approved by Basti 2026-10-23: the words for
    # a slip of one patch, a slip inside the strip, and one up to its end.
    "M-STRIP-ONE-SLIPPED-LATE", "M-STRIP-ONE-SLIPPED-EARLY",
    "M-STRIP-END-SLIPPED-EARLY", "M-STRIP-MID-SLIPPED-LATE",
    "M-STRIP-MID-SLIPPED-EARLY",
    # 4.3.50 (2026-11-20): the same question when the shift score finds the
    # readings at one end of a strip moved by one place
    "M-STRIP-ENDS-SHIFTED-LATE", "M-STRIP-ENDS-SHIFTED-EARLY",
    "M-STRIP-END-PAPER-LATE", "M-STRIP-END-PAPER-EARLY",
    "M-REPORT-PATCH-SHIFTED-LATE", "M-REPORT-PATCH-SHIFTED-EARLY",
    # Basti's rulings of 2026-10-23 (4.3.10, forum 149811): the evenness rows
    # ask for the patch block's spread in each direction, and the grey rows'
    # sentence names the darkest and lightest neutral aim (wording waits here).
    "M-REPORT-EVENNESS-SPREAD", "M-REPORT-NEUTRAL-AIMS-BUNCHED",
    # Knut's report, Basti's ruling of 2026-10-22: Check & Refine on a dated
    # verification (the wording waits here).
    "M-CR-VERIFICATION", "M-CR-VERIFICATION-BY-HAND", "M-REFINE-VERIFY-DONE",
    "M-REFINE-VERIFY-DONE-PATCHES",
    # Basti's rulings of 2026-10-21 (4.3.8 beta 4): "I read strip B" gives the
    # strip back its earlier reading, and a build from a partial measurement
    # asks first
    "M-STRIP-READ-TWICE-EARLIER", "M-BUILD-INCOMPLETE", "M-BUILD-INCOMPLETE-CAL",
    # B1/M1 (4.3.8): the Strip Read Failed window, one text per error, and
    # the instrument's button as Retry. Basti approved the behaviour on
    # 2026-10-21; the wording is ours and waits here.
    "M-STRIP-FAILED-TOO-MANY", "M-STRIP-FAILED-TOO-FEW",
    # 4.3.149 (2027-01-02): plain reasons the ruler shows
    "M-STRIP-FAILED-SHEET", "M-STRIP-FAILED-ENDS", "M-STRIP-FAILED-UNEVEN",
    "M-STRIP-FAILED-INCONSISTENT", "M-STRIP-FAILED-EDGES",
    "M-STRIP-FAILED-TOO-FAST", "M-STRIP-FAILED-OTHER", "M-STRIP-FAILED-BUTTON",
    # "Reading is too short" gets its own text (Basti, 2026-10-21)
    "M-STRIP-FAILED-TOO-SHORT",
    # M3 (4.3.8 beta 3): the engine could not save the readings, proposed 2026-10-21
    "M-AUTOSAVE-NOT-SAVED",
    # M3 (4.3.8 beta 3): the line under the chart while a save failed, 2026-10-21
    "M-AUTOSAVE-RETRYING",
    # #205 (4.3.8): the Windows print route, proposed 2026-10-20
    "M-PRINT-WIN-INKS-NOT-POSTSCRIPT", "M-PRINT-WIN-DIALOG-NOT-RGB",
    "M-PRINT-WIN-DIALOG-TOO-BIG", "M-PRINT-WIN-SPOOLER-FAILED",
    "M-PRINT-WIN-DIALOG-OTHER-PRINTER",
    "M-PATCH-SIMILAR",
                                 # (M-PRINT-VERIFY-PS-EARLIER-ASK, the P18
                                 # window's own wording, sat here for one
                                 # round: Basti approved it on 2026-10-20.)
                                 "M-VERIFY-NO-PROFILE", "M-VERIFY-NO-CHART",
                                 # #211, 2026-10-15: a resume whose readings
                                 # do not fit the chart's layout is refused
                                 # before measuring, and a refinement says the
                                 # profile does not update by itself.
                                 "M-RESUME-LAYOUT-DIFFERS", "M-REFINE-REBUILD",
                                 # #159, 2026-08-30. The magnet guard used to
                                 # recognise ONE unit's stored white-tile value
                                 # because it was hard-coded from that unit, so
                                 # every other owner had none; it is now learned
                                 # from a single capped press. And a reading
                                 # taken from the keyboard cannot report the
                                 # magnet gate, so it is refused until that
                                 # instrument's tile is known.
                                 "M-CR30-LEARN-TILE",
                                 # Create Chart, a rename or a delete that fails and a file
                                 # an option names that is gone (4.3.136).
                                 "M-PROJECT-RENAME-FAILED",
                                 "M-PROJECT-RENAME-HALF-DONE",
                                 "M-PROJECT-DELETE-OLD-FAILED",
                                 "M-CHART-FILE-MISSING",
                                 "M-CHART-FILE-IN-OLD-PROJECT",
                                 "M-CHART-REPLACES-ITS-FILE",
                                 # …and a chart's files that cannot be set
                                 # aside or put back (4.3.136).
                                 "M-VERIFY-CHART-NO-COPY",
                                 "M-CHART-FILES-NOT-PUT-BACK",
                                 # charts for the printer's black and white
                                 # mode, a Beta (4.3.138)
                                 "M-BW-CHART-INFO",
                                 "M-BW-CHART-NOT-VERIFICATION",
                                 "M-BW-CHART-NO-CALIBRATION",
                                 "M-BW-PRINT",
                                 "M-BW-STANDS-OUT",
                                 "M-BW-NOT-BUILT",
                                 "M-BW-NOT-SAVED",
                                 "M-BW-NOT-CHECKED",
                                 "M-BW-NO-VERIFICATION",
                                 "M-BW-NO-PROFILE",
                                 "M-BW-ALREADY-CORRECTED",
                                 "M-BW-COPY-NOT-SAVED",
                                 "M-BW-ICC-INSTALLED",
                                 "M-BW-ICC-NOT-INSTALLED",
                                 "M-CR30-TRIGGER-NOT-ARMED",
                                 # Create Chart's two patch-set endings, both
                                 # of which used to happen in silence. Basti
                                 # approved adding them 2026-08-25; the WORDING
                                 # still goes through §M-PROPOSED.
                                 # M-PATCHSET-DROPPED was WITHDRAWN 2026-08-26
                                 # without ever being approved: ticking "Edit
                                 # patch recipe (override preset)" already warns
                                 # that the loaded patches will be replaced, and
                                 # that box is shown for a user-loaded patch set
                                 # too — so a second window at Generate time
                                 # interrupted a decision already made.
                                 "M-PATCHSET-MISSING",
                                 # B8-1460, beta 45: an older chart whose patch
                                 # set targen could not be asked about keeps
                                 # it; the log line saying so is new wording.
                                 "M-PATCHSET-KEPT-UNCHECKED",
                                 # #182, beta 22: ChromIQ now writes a
                                 # control-strip declaration beside every
                                 # verification chart it creates, and Knut
                                 # asked to be told when a chart cannot carry
                                 # one. The WINDOW is his request; the wording
                                 # waits here.
                                 # #182, 2026-09-08: the Measurement Report is
                                 # judged against a limit set bound to the run.
                                 # The strip for rows the chart cannot supply
                                 # (Knut D25) and the not-certification note at
                                 # the foot of the Report limits window (D11,
                                 # D24); the wording waits for Knut (K-g).
                                 # #182, 2026-09-21: the verification
                                 # pre-flight. Knut specified the WINDOW and
                                 # asked for the text to be drafted and
                                 # shipped so he can review it as a working
                                 # example, so it is a proposal for him and
                                 # not settled wording.
                                 # #182, 2026-09-22, the same conversation.
                                 # Knut asked for two more pieces of text: one
                                 # telling a reader BEFORE printing that a
                                 # metric the chart cannot answer still appears
                                 # in the report and how to take it out, and
                                 # one telling a reader of a report that its
                                 # sheets do not all carry the same number of
                                 # patches. Both are his request and neither is
                                 # his wording, so both wait here.
                                 "M-VERIFY-UNCHECKED-METRICS",
                                 # beta 37, round B M7: the same strip when
                                 # only the evenness rows are short.
                                 # beta 40 challenge B (B8-942): the strip's
                                 # closing without the grey-ramp lever.
                                 "M-REPORT-CHART-MISMATCH-NO-GREY",
                                 "M-THRESHOLDS-NOT-CERTIFICATION",
                                 # #182, 2026-09-16: the design authority asked
                                 # for a way to select and delete saved reports
                                 # before a non-beta. Nothing in the model
                                 # governs removing a report, so the window and
                                 # its one refusal wait here.
                                 # #182 K26, 2026-09-23: Knut ruled that a
                                 # project opened from a folder not named what
                                 # its files carry is offered the rename
                                 # chooser. His behaviour, our words.
                                 # (M-REPORT-NOT-FOR-CALIBRATION, proposed
                                 # with them, was WITHDRAWN for beta 39: Knut
                                 # retracted "no reports under Calibration",
                                 # 5794078008.)
                                 # Challenge C of beta 39, 2026-09-23: an
                                 # Update never drops a covered measurement
                                 # in silence (refused when nobody can find
                                 # it, asked when it is gone from disk), a
                                 # Delete that cannot move says so in words,
                                 # and a refused press names the folder.
                                 # The behaviour is the safe one; the words
                                 # are ours.
                                 # Re-challenge R1 of beta 39: an Update that
                                 # would leave a report of nothing is refused.
                                 "M-REPORT-UPDATE-NOTHING-LEFT",
                                 # (B8-1655's M-CAL-FOUND-ENGINE was
                                 # APPROVED by Knut, #182 5865088296, and
                                 # left this list.)
                                 # (B8-1500's M-REPORT-NOT-WORKED-OUT was
                                 # APPROVED by Knut, #182 5858874320, and
                                 # left this list.)
                                 # Beta 15, Basti 2026-10-08: the chart prints
                                 # in the state a Photoshop print gets, and the
                                 # job is read back from CUPS. The window when
                                 # the job is not what was sent (not approved
                                 # as worded), its variant when only the paper
                                 # profile is missing, and the window for a
                                 # model whose paper profiles ChromIQ does not
                                 # know are our words. (The confirmation
                                 # window's colour rows and the status line
                                 # were APPROVED by Sebastian, 2026-10-08, and
                                 # left this list.)
                                 "M-PRINT-JOB-NOT-AS-SENT",
                                 "M-PRINT-JOB-UNTAGGED",
                                 "M-PRINT-PAPER-PROFILE-UNKNOWN",
                                 # (4.3.5: the Print Chart tab's note that a
                                 # driver works in CMYK, M-PRINT-CMYK-RASTER-
                                 # ROUTE, was APPROVED by Basti, 2026-10-10,
                                 # with his own last sentences, every one
                                 # checked by B2, and left this list.)
                                 # 4.3.5 B2 (Basti, 2026-10-10): a chart that
                                 # is not RGB on a queue that converts its
                                 # inks, or may print its extra inks as a mix.
                                 # Our words.
                                 # M-PRINT-INKS-CONVERTED: approved by Basti,
                                 # 2026-10-11 (combined review of 4.3.5).
                                 # APPROXIMATE was approved "if true" and one
                                 # statement was not: corrected, waiting.
                                 # (B3, 2026-10-10, Knut 6095262115: what a
                                 # verification print needs, M-PRINT-VERIFY-
                                 # ROUTE, and the status line for a chart
                                 # tagged with the job's own profile on a
                                 # PostScript queue, M-PRINT-JOB-TAGGED-
                                 # INTENT, were APPROVED by Basti, 2026-10-10,
                                 # in review R3's words, and left this list.)
                                 # (B5's two Epson colour-matching texts,
                                 # M-PRINT-JOB-EPSON-MATCHING-RESET and
                                 # M-PRINT-JOB-EPSON-MATCHING, were APPROVED by
                                 # Basti, 2026-10-10, and left this list.)
                                 # (beta 16, 2026-10-09: the quality row's note
                                 # and marks, M-PRINT-QUALITY, were APPROVED
                                 # by Sebastian, 2026-10-09,
                                 # DECISIONS_beta16_quality.md rows 1-4, and
                                 # left this list.)
                                 "M-REPORT-DELETE-FAILED",
                                 "M-REPORT-NOT-WRITABLE",
                                 # (#182 K49, (b2): the two notes on the
                                 # paper and solid rows,
                                 # M-REPORT-SOLIDS-PREDICTED and
                                 # M-REPORT-PAPER-AGAINST-PROFILE, were
                                 # APPROVED by Knut in 5845588201 and left
                                 # this set.)
                                 # Re-challenge R2 of beta 39: the run-delete
                                 # refusal about reports it cannot renumber
                                 # had no headline and a list heading that
                                 # was false. Our words.
                                 "M-RUN-DELETE-REPORTS-LOCKED",
                                 # (K59, #182 5849392788, option C and
                                 # "change" for "drift": the fourteen
                                 # M-REPORT-RAW-* texts and
                                 # M-REPORT-MIXED-OPENING were APPROVED by
                                 # Knut in 5850164956, "All messages under
                                 # "B. PROPOSED, FOR YOUR APPROVAL (14 texts,
                                 # all shown before approval)" are
                                 # approved.", and left this set; with them
                                 # M-REPORT-MIXED-OPENING-RUNS, his D2
                                 # "Accepted.", arrived approved.)
                                 # (#182 A6 and A10: M-REPORT-SCOPE-RUN-
                                 # DELETED and M-REPORT-NO-PAPER-PATCH were
                                 # APPROVED by Knut in 5820871320, K36-3 and
                                 # K36-4, and left this set.)
                                 # #182 K37 (Knut, 5822758830, answer 1): a
                                 # white-mapped sheet whose chart has no
                                 # paper patch is judged against its
                                 # profile's paper white, (e), with a note;
                                 # (b) absolute Lab with a note only when no
                                 # profile can be read. His behaviour, our
                                 # words.
                                 # (The four K37 notes were APPROVED by Knut
                                 # in 5824834975 once "sheet" was reworded,
                                 # and left this set.)
                                 # K37 (i) (Knut, 5823088098 "Yes do so"): a
                                 # FROM PROFILE GAMUT sheet's strip corners
                                 # against the profile's prediction; the note
                                 # our post promised, in our words.
                                 # (K39-2 and K39-3,
                                 # M-REPORT-WORKED-OUT-DIFFERENTLY-UPDATE-OR-NEW
                                 # and M-REPORT-NEW-REPORT-SETTINGS, were
                                 # APPROVED by Knut in 5832385126 and left
                                 # this set.)
                                 # (Challenge 5 of beta 42, M1, B8-1091:
                                 # M-REPORT-WORKED-OUT-EARLIER was APPROVED
                                 # by Knut in 5831246553 once its UI
                                 # reference was removed, K39-1, and left
                                 # this set.)
                                 # #182, 2026-09-19: Knut overruled his own
                                 # K.1 ("Generate report always creates a new
                                 # report"). Pressed with a report selected and
                                 # one of its five settings changed, the button
                                 # now asks. He wrote the question himself and
                                 # ended it "(or similar)", so the WORDING is
                                 # his and waits here for him to confirm it.
                                 # K4 (Knut, beta 34): the same question when
                                 # NOTHING was changed; new wording, ours.
                                 "M-CM-NO-CCTIFF", "M-CM-CONVERT-FAILED",
                                 "M-CM-PROFCHECK-CONVERTED",
                                 # B7 / C1, 2026-10-02 (#182 5959070209):
                                 # Sebastian approved the behaviour; the
                                 # wording is ours and waits here.
                                 "M-CM-K-CHART-THROUGH", "M-CM-RAW-UNCALIBRATED",
                                 "M-CAL-APPLIED-TWICE", "M-CAL-CALIBRATED-TWICE",
                                 # Issue 217, 2026-11-21: Basti approved the
                                 # behaviour (the check follows the profile's
                                 # colour settings, and warns); the wording is
                                 # ours and waits here.
                                 "M-CR-COLOUR-SETTINGS-DIFFER",
                                 "M-CR-COLOUR-SETTINGS-INSISTED",
                                 # Beta 7, 2026-10-03 (the CMYK/CR30 forum
                                 # report): Basti ruled that a measurement
                                 # whose calibration table the earlier engine
                                 # wrote damaged is repaired in place from its
                                 # chart. The behaviour is his; the wording is
                                 # ours and waits here.
                                 "M-CAL-TABLE-REPAIRED", "M-CAL-TABLE-DAMAGED",
                                 # Beta 7, the same report: a bound patch set
                                 # the printer calibration does not fit names
                                 # the override box, and every RGB-only view
                                 # says so in one line for a CMYK/multi-ink
                                 # measurement. Basti approved the behaviour;
                                 # the wording is ours and waits here.
                                 "M-PATCHSET-CAL-INKS", "M-VIEW-RGB-ONLY",
                                 # #182 k10, 2026-10-02: the colour-range rule
                                 # was approved (Knut 5961180259, Sebastian);
                                 # the card lines beyond the post's one are
                                 # ours and wait here.
                                 "M-PATCH-COLOUR-RANGE",
                                 # #182, 2026-10-03: Knut approved showing
                                 # "expected: profile prediction" on the card
                                 # (5964173774, answer 4); the exact words
                                 # wait here.
                                 # Feature B — wording agreed verbatim with
                                 # Sebastian on #133 (2026-08-02); listed for
                                 # the formal record.
                                 "M-VERIFY-CREATE-NO-PROFILE",
                                 # (M-GAMUT-NO-PROFILE was here until Knut
                                 # approved it, #182 6152691121, 2026-10-13.)
                                 # The Measure tab's IMPORT module. M-IMPORT-
                                 # DONE was approved by Sebastian on 2026-08-10
                                 # (seen live: "messages were good").
                                 "M-IMPORT-MISMATCH", "M-IMPORT-DATE-TAKEN",
                                 # 2026-09-15: the same module now files into a
                                 # PROFILING run as well (Katrina at Red River
                                 # Paper looked for it on the Measurement tab
                                 # and found it only on Build ICC profile;
                                 # Sebastian ruled "add it, do not move it").
                                 # M-IMPORT-DONE is approved and speaks only of
                                 # verifications and of a dated folder a
                                 # profiling run does not have, so its twin is
                                 # new wording and waits here.
                                 "M-IMPORT-DONE-PROFILING",
                                 # 2026-09-12: an i1Profiler export of a chart
                                 # i1Profiler did not generate carries no
                                 # device values at all, so the patch-identity
                                 # check has nothing to compare. ChromIQ pairs
                                 # it by patch name and says plainly what it
                                 # cannot check, rather than refusing a
                                 # complete measurement of its own chart.
                                 "M-IMPORT-DEVICE-FROM-CHART",
                                 # W5 rework after the same session: the old
                                 # text ignored the per-date chart snapshots.
                                 "M-CHART-VERIFY",
                                 # Pairing 3 (2026-08-10): the measure-time
                                 # question for verification sheets ChromIQ
                                 # did not print itself.
                                 "M-HOW-PRINTED",
                                 # 2026-08-13: the no-instrument window while
                                 # "Faster instrument connection" is on —
                                 # Knut's ColorMunki was invisible on a 2019
                                 # MacBook until that shortcut was switched
                                 # off, so the window names it and carries it.
                                 "M-NO-INSTRUMENT-FAST",
                                 # #155 / #156, 2026-08-14. Both bug fixes are
                                 # in the code and speak through the log; the
                                 # WINDOWS are new wording and wait here, after
                                 # Knut objected to text being invented rather
                                 # than proposed.
                                 # M-OVERLAY-NO-MEASUREMENT was approved by
                                 # Knut on 2026-08-14 and is now in §M.
                                 # #159, 2026-08-28. The owner unplugged the
                                 # CR30 mid-measurement and the app said
                                 # nothing, then froze for three minutes on
                                 # Stop. Both windows are new wording and wait
                                 # here.
                                 # 2026-08-28, #159: Basti ruled that ChromIQ
                                 # triggers the white calibration itself, on
                                 # both transports, after EXP-BLE-012 disproved
                                 # the belief that Bluetooth could not do it.
                                 "M-CR30-CALIBRATE",
                                 # 2026-08-29, #159. The dark reference, taken
                                 # against air — the vendor's own second step,
                                 # whose command was captured from its app.
                                 "M-CR30-CALIBRATE-BLACK",
                                 # 2026-08-30, #159. A magnet recalibrated his
                                 # instrument mid-chart — a MacBook under the
                                 # paper — and the session carried on.
                                 "M-CR30-MAGNET",
                                 "M-CR30-INSTRUMENT-GONE",
                                 "M-CR30-PATCH-GAVE-UP",
                                 # #148, 2026-08-14. Knut asked for this one
                                 # outright: the engine falling back to stock
                                 # chartread is announced only in the log, and
                                 # it silences ChromIQ's sounds without saying
                                 # so — which is half of why the sound feature
                                 # looked broken.
                                 # Knut, #182 6181524471 (2026-10-15): the
                                 # beeps sentence out, and a list of what
                                 # does not work while ArgyllCMS measures,
                                 # verified in the code: revised, and
                                 # APPROVED by Knut 2026-10-15 (#182
                                 # 6191537939, "message accepted"); it left
                                 # this set.
                                 # 2026-10-03, forum report: the strip pattern
                                 # "0-9" made a chart neither reader could
                                 # read. Create Chart refuses such a pattern
                                 # for a new layout, and Measure says so before
                                 # any reader starts. Our words, waiting here.
                                 "M-CHART-PATTERN-REFUSED",
                                 "M-CHART-LOCATIONS-UNREADABLE",
                                 # 4.3.94 (crismi2 #129, review S1 and S3):
                                 # patch names the reader cannot follow.
                                 "M-CHART-NAME-TOO-LONG",
                                 "M-CHART-NAMES-SPACED-HAND",
                                 # re-review R1: its engine run ended, and
                                 # stock chartread is never tried on it.
                                 "M-CHART-NAMES-SPACED-ENDED",
                                 # …and Knut's Q2 (#182 5965589190): a sheet
                                 # printed with ChromIQ's old labels is read by
                                 # the engine; stock chartread users are told.
                                 "M-CHART-LEGACY-STOCK", "M-CHART-LEGACY-ENDED",
                                 # 2026-08-27, Knut: a typed project name that
                                 # already names a project on disk was adopted
                                 # in silence. No section of the model governed
                                 # it — §4 governs what a RUN holds, not which
                                 # PROJECT a name lands on. Basti ruled on when
                                 # it may appear and what it offers; the WORDING
                                 # waits here.
                                 "M-PROJECT-EXISTS",
                                 # …and the window for the case where that
                                 # window's own promise cannot be kept.
                                 "M-PROJECT-REPLACE-FAILED",
                                 # …and the second look before it runs, which
                                 # Basti asked for on 2026-08-27.
                                 "M-PROJECT-REPLACE-CONFIRM",
                                 # #159, 2026-08-28: a CR30 chart carries the
                                 # honest name the device reports for itself,
                                 # which stock ArgyllCMS chartread refuses. The
                                 # window names the Preferences control that
                                 # fixes it. New WORDING, so it waits here.
                                 "M-CR30-STOCK-READER",
                                 # #159, 2026-08-28: the engine run failed and
                                 # there is no second reader to try, because
                                 # stock chartread refuses a CR30 chart. The
                                 # other two fallback messages promise a rescue
                                 # that cannot happen here.
                                 "M-CR30-READ-ENDED",
                                 # #159, 2026-08-28: under -x the helper opens
                                 # no instrument, so `calibration_done` -- the
                                 # only route to the "how to measure" window --
                                 # can never fire, and a CR30 user got a spot
                                 # session with no instruction at all.
                                 "M-CR30-HOW-TO-MEASURE",
                                 # #159, 2026-08-30: a refused reading was
                                 # announced only in the log. Basti, with a
                                 # screenshot: "a message like this would be
                                 # better in a pop up so the user is aware of
                                 # it instead of ruining a whole measurement
                                 # session when this is unnoticed".
                                 "M-CR30-READ-FAILED",
                                 # 2026-08-31: an import landing on a name that
                                 # is already a project. The loaders asked this
                                 # in their own words AND with their own
                                 # consequence — one destroyed the project
                                 # outright, the other archived it. Basti ruled
                                 # the consequence and the vocabulary are shared
                                 # with §S4.7 while the window stays theirs.
                                 "M-IMPORT-REPLACE-CONFIRM",
                                 "M-IMPORT-REPLACE-PROJECT-CONFIRM",
                                 # …and where the replaced project went, which
                                 # nothing anywhere recorded.
                                 "M-IMPORT-REPLACED-KEPT",
                                 # #159, 2026-09-02: Tools ▸ Read single
                                 # patches now reads a CR30 with ChromIQ's own
                                 # driver, so two windows can reach for one
                                 # instrument for the first time. No existing
                                 # guard could see it — they all answer from
                                 # process state, and this reader is not a
                                 # process.
                                 "M-INSTRUMENT-BUSY",
                                 # 2026-11-03, PR #213 (lessbones): the
                                 # Konica Minolta FD-9 Beta. ChromIQ drives
                                 # the FD-9 itself, so its windows are its
                                 # own; shown from the beta that proposes them.
                                 # 2026-11-13: the X-Rite i1iO table Beta
                                 # (charts only; measuring comes later).
                                 "M-I1IO-NOT-YET", "M-I1IO-SUPPORT-OFF",
                                 # 2026-11-15: the i1iO Measure Chart import
                                 # (Start's steps, the refusals, the
                                 # question, the log line) and the i1iSis
                                 # colour guard.
                                 "M-I1IO-MEASURE-CHART",
                                 "M-I1IO-MEASURE-CHART-PARTS",
                                 "M-I1IO-MEASURE-CHART-OTHER-WAY",
                                 "M-IMPORT-I1IO-REASONS",
                                 "M-IMPORT-I1IO-CANNOT-CHECK",
                                 "M-IMPORT-I1IO-CANNOT-CHECK-PARTS",
                                 "M-IMPORT-I1IO-FILED",
                                 "M-IMPORT-ISIS-COLOURS",
                                 # 2026-11-25 (item 63): an i1iSis measurement
                                 # of a chart that is not randomised
                                 "M-IMPORT-ISIS-FILES",
                                 "M-IMPORT-ISIS-PARTIAL",
                                 # 2026-11-27: an i1iSis measurement of
                                 # several pages (the pieces work, part 1)
                                 "M-IMPORT-ISIS-ORDER-UNKNOWN",
                                 "M-IMPORT-ISIS-PAGES-MISSING",
                                 "M-IMPORT-ISIS-PAGES-MIXED",
                                 "M-IMPORT-ISIS-PAGES-FORM",
                                 "M-IMPORT-ISIS-PAGES-GRID",
                                 "M-IMPORT-ISIS-PAGES-CANNOT-CHECK",
                                 "M-IMPORT-ISIS-CANNOT-CHECK",
                                 "M-IMPORT-ISIS-CANNOT-CHECK-PARTS",
                                 "M-IMPORT-I1IO-REFUSED",
                                 # 2026-11-14: the X-Rite i1iSis chart Beta
                                 # (charts measured in i1Profiler): Start's
                                 # two windows and the layout refusal.
                                 "M-ISIS-NOT-YET", "M-ISIS-SUPPORT-OFF",
                                 "M-ISIS-SHEET-CHECK", "M-ISIS-NO-TXF",
                                 # 2026-11-29: i1iSis charts in pieces
                                 "M-ISIS-PIECES-INFO", "M-ISIS-PIECES-REFUSED",
                                 "M-ISIS-PRINT-PIECES",
                                 # 2026-11-24: the Barbieri Spectro 100xy
                                 # chart Beta (charts measured in Spectro32):
                                 # Start's two windows.
                                 "M-BARBIERI-STEPS", "M-BARBIERI-SUPPORT-OFF",
                                 # 2026-11-24: its Spectro32 import (step 2)
                                 "M-IMPORT-BARBIERI-REASONS",
                                 "M-IMPORT-BARBIERI-REFUSED",
                                 "M-IMPORT-BARBIERI-CANNOT-CHECK",
                                 "M-IMPORT-BARBIERI-CANNOT-CHECK-PARTS",
                                 "M-IMPORT-BARBIERI-COLOURS-DIFFER",
                                 "M-IMPORT-BARBIERI-NOTES",
                                 "M-GUIDED-SET-PAGES",
                                 # 2026-12-30: a pre-conditioning profile
                                 # ticked by hand beside a patch set
                                 "M-GUIDED-SET-PRECOND",
                                 # the same for a verification or a
                                 # calibration chart made for the table
                                 "M-I1IO-NOT-YET-BY-HAND",
                                 # the "Aiming marks" option: what to aim
                                 # at, by what the chart records
                                 "M-I1IO-AIM-CORNERS",
                                 "M-I1IO-AIM-UNKNOWN",
                                 "M-I1IO-AIM-CORNERS-UNLABELLED",
                                 "M-I1IO-AIM-PAGE-PARTS",
                                 # review r3 m3: its crosses and lettering
                                 # in a printer's unprinted edge.
                                 "M-I1IO-EDGE-MARKS-NOT-PRINTED",
                                 "M-I1IO-EDGE-TEXT-NOT-PRINTED",
                                 "M-I1IO-EDGE-TEXT-PARTS",
                                 # review 3, items 2 and 5: its letters and
                                 # numbers where the options put them.
                                 "M-I1IO-FURNITURE-PARTS",
                                 # review 5: the sheet's own check
                                 "M-I1IO-SHEET-CHECK-PARTS",
                                 "M-FD9-SUPPORT-OFF", "M-FD9-NO-ADDRESS",
                                 "M-FD9-INSERT-SHEET", "M-FD9-NEXT-PAGE", "M-FD9-NO-CONNECTION",
                                 "M-FD9-WRONG-FIRMWARE",
                                 "M-FD9-MARKS-NOT-FOUND",
                                 "M-FD9-SHEET-STILL-INSIDE",
                                 "M-FD9-RESUME-REFUSED", "M-FD9-FAILED",
                                 # 4.3.24, review of #214 (M4): the sheet
                                 # check after each FD-9 sheet.
                                 "M-FD9-SHEET-TURNED", "M-FD9-WRONG-SHEET",
                                 # review r1 M2: a minute with no
                                 # insertion screen between FD-9 pages.
                                 "M-FD9-STILL-WAITING",
                                 # 4.3.24, review of #214 (Q4): a layout
                                 # engine failure reached only the log.
                                 "M-CHART-ENGINE-FAILED",
                                 "M-CHART-ENGINE-REDRAW-FAILED",
                                 # 4.3.25 (F4): an FD-9 page the FD-9 would
                                 # not find, refused at Generate.
                                 "M-FD9-CHART-UNDETECTABLE",
                                 "M-FD9-CHART-UNDETECTABLE-LABEL",
                                 "M-FD9-CHART-UNDETECTABLE-BOTH",
                                 "M-FD9-CHART-UNDETECTABLE-EACH",
                                 # 4.3.25 (F6): an FD-9 chart's marks in the
                                 # printer's unprinted edge.
                                 "M-FD9-EDGE-MARKS-NOT-PRINTED",
                                 # 4.3.25 (final review, L1): its page
                                 # number or clip border in that edge.
                                 "M-FD9-EDGE-SHEET-TEXT-NOT-PRINTED",
                                 "M-FD9-EDGE-SHEET-TEXT-PARTS",
                                 # 4.3.25 (F7): the sheet check asks.
                                 "M-FD9-SHEET-TURNED-ASK",
                                 "M-FD9-SHEET-TURNED-ASK-PARTIAL",
                                 "M-FD9-WRONG-SHEET-ASK",
                                 "M-FD9-WRONG-SHEET-ASK-PARTIAL",
                                 # 2026-09-03, review 3. Tools ▸ Read single
                                 # patches could bin a whole session in silence
                                 # by two routes: Clear had no question and no
                                 # undo, and Close / the red button / Escape
                                 # discarded the readings without a word. Knut
                                 # found the first by pressing the spacebar,
                                 # which is the Measure tab's reading trigger.
                                 "M-SPOT-CLEAR", "M-SPOT-UNSAVED",
                                 # 4.3.60, item 41: Read single patches says
                                 # when a calibration was probably too weak.
                                 "M-SPOT-CAL-TOO-LIGHT", "M-SPOT-CAL-SATURATED",
                                 "M-SPOT-CAL-TIP",
                                 # item 43: the measurement condition in
                                 # Read single patches (i1Pro 3)
                                 "M-SPOT-CONDITION-NOT-I1PRO3",
                                 "M-SPOT-AVERAGE-CONDITIONS",
                                 "M-SPOT-CAL-CONDITION-M1",
                                 "M-SPOT-SAVE-CONDITION-FILES",
                                 # item 43 steps 2-3: every condition per
                                 # reading (ChromIQ's own spot session)
                                 "M-SPOT-ALL-CONDITIONS",
                                 "M-SPOT-DUAL-CALIBRATE",
                                 "M-SPOT-CONDITIONS-ENDED",
                                 "M-SPOT-DUAL-SKIP-CAL",
                                 "M-SPOT-DUAL-CAL-TILE",
                                 "M-SPOT-CONDITION-FALLBACK",
                                 "M-SPOT-CAL-FAILED",
                                 # #224: ambient light readings
                                 "M-SPOT-AMBIENT-READY",
                                 "M-SPOT-AMBIENT-UNSUPPORTED",
                                 "M-SPOT-AMBIENT-DIAL",
                                 "M-SPOT-AMBIENT-ADAPTER",
                                 "M-SPOT-AMBIENT-FILTER",
                                 "M-SPOT-AMBIENT-SETUP",
                                 "M-SPOT-AMBIENT-HEAD",
                                 "M-SPOT-AMBIENT-CAL-DONE-DIAL",
                                 "M-SPOT-AMBIENT-CAL-DONE-HEAD",
                                 "M-SPOT-AMBIENT-CAL-DONE-OTHER",
                                 "M-SPOT-AMBIENT-LUX-DARK",
                                 "M-SPOT-AMBIENT-LUX-P2",
                                 "M-SPOT-AMBIENT-LUX-BETWEEN",
                                 "M-SPOT-AMBIENT-LUX-P1",
                                 "M-SPOT-AMBIENT-LUX-BRIGHT",
                                 "M-SPOT-AMBIENT-CCT",
                                 "M-SPOT-AMBIENT-MONO",
                                 "M-SPOT-AMBIENT-BAD-CCT",
                                 "M-SPOT-AMBIENT-NO-AVERAGE",
                                 "M-SPOT-AMBIENT-COLOUR-KEPT",
                                 "M-SPOT-AMBIENT-LIGHT-KEPT",
                                 "M-SPOT-AMBIENT-RA-CAUTION",
                                 "M-SPOT-AMBIENT-CAL-DONE-HEAD-ON",
                                 # 4.3.113: the homemade diffuser
                                 "M-SPOT-DIFFUSER-ASK",
                                 "M-SPOT-DIFFUSER-MODE",
                                 "M-SPOT-DIFFUSER-FORGOTTEN",
                                 "M-SPOT-DIFFUSER-READY",
                                 "M-SPOT-DIFFUSER-CAL-DONE",
                                 "M-SPOT-DIFFUSER-NOTE",
                                 "M-SPOT-DIFFUSER-NO-LUX",
                                 "M-SPOT-DIFFUSER-CCT",
                                 # (beta 17: M-SPOT-CR30-GONE, the CR30
                                 # stopped answering in a spot session, was
                                 # APPROVED by Basti, 2026-10-10, and left
                                 # this list.)
                                 # (Beta 17 review: M-SPOT-CR30-EARLY-PRESS,
                                 # a press from before the spot window said
                                 # Ready is not used and its log says so,
                                 # was APPROVED by Basti, 2026-10-10, and
                                 # left this list.)
                                 # 2026-09-03, review 5. Tools > Build
                                 # profile with scanner or camera builds
                                 # a profile from data that is not the
                                 # chart it thinks it is, with every
                                 # indicator green: a reference holding a
                                 # correct SUBSET of the target builds
                                 # from a sixth of the sheet and scores
                                 # BETTER on colprof's self-check than
                                 # the correct build; an upside-down scan
                                 # passes every pre-build check; a scan
                                 # with 39 % of its patches clipped to
                                 # white builds clean and silent. The
                                 # mechanisms are in the code and can ship
                                 # ahead of the wording. The fourth says
                                 # where a rebuilt profile's predecessor
                                 # went, now that it is archived rather
                                 # than overwritten in place.
                                 # 2026-09-05, AGENT BQ. The scanner
                                 # white-point default moved to "Scale white
                                 # to a perfect white surface" (-u -R) and
                                 # Basti ruled that existing remembered
                                 # settings adopt it. The migration announces
                                 # itself once, in the log, because a change
                                 # of meaning nobody is told about is the
                                 # thing CLAUDE.md's principle 10 exists to
                                 # prevent. The WORDING waits here.
                                 "M-SCAN-WP-DEFAULT",
                                 "M-SCAN-REF-SHORT",
                                 "M-SCAN-REF-DISAGREES",
                                 "M-SCAN-CLIPPED",
                                 "M-SCAN-PROFILE-ARCHIVED",
                                 # 2026-09-04, beta 8 items B8-01 and B8-03 —
                                 # the two places where that same window tells
                                 # the user a bad profile is a good one. Every
                                 # guard in it is scale-invariant and an
                                 # exposure slip is pure scale, so a scan
                                 # darkened 30 % passes all of them in silence
                                 # and builds a profile 21.7 dE out; and
                                 # colprof's self-check is measured against the
                                 # rows it was fitted to, so a one-colour
                                 # reference scores a perfect 0.007 and a
                                 # profile whose white point is nan is not
                                 # checked at all.
                                 "M-SCAN-DARK",
                                 "M-SCAN-FIT-UNSUPPORTED",
                                 "M-SCAN-SELFCHECK-UNUSABLE",
                                 # beta 8, 2026-09-03, items B8-16 and B8-15. The same
                                 # window says nothing at all when a scan is loaded — a
                                 # 24-patch photograph under a 288-patch target left an
                                 # empty log and a live Run button — and it accepted one of
                                 # ArgyllCMS's own diagnostic images as a scan, which Knut
                                 # did in his own beta.7 log, then reported a misplacement
                                 # that was not real about a read that had been fine.
                                 "M-SCAN-LOADED",
                                 # beta 8, agent L: the photograph path. Argyll
                                 # reads TIFF only and a camera writes JPEG, so
                                 # a photograph aligned perfectly on screen and
                                 # then failed inside scanin; and a sheet that
                                 # is bowed AND photographed at an angle is read
                                 # wrongly at its own corners (measured: each
                                 # distortion alone costs nothing, the two
                                 # together put 102 patches over 1 dE00).
                                 "M-SCAN-CONVERTED",
                                 # ...and the one of that button's own five
                                 # refusals that survived B8-42's merge, with
                                 # its arithmetic corrected: it said "more than
                                 # half a patch" of a limit that is three
                                 # quarters. M-SCAN-FIT-DONE, -NO-BETTER,
                                 # -NOTHING and -NOT-SEATED were WITHDRAWN on
                                 # 2026-09-04 without ever being approved --
                                 # the separate "Fit to the patches" button is
                                 # gone, and every ending the merged button has
                                 # is told in Auto align's own approved words.
                                 "M-SCAN-FIT-TOO-FAR",
                                 # ...and one APPROVED message whose body B8-42
                                 # rewrote, so it is back in the queue with its
                                 # approved headline unchanged. It used to be
                                 # the recogniser's own ending; the merged
                                 # button reaches it only when the search AND
                                 # the reshaping have both declined, and it now
                                 # names "Check alignment" -- the one check
                                 # that can see a grid a whole patch out, which
                                 # this ending cannot.
                                 "M-SCAN-ALIGN-NO-BETTER",
                                 "M-SCAN-DIAGNOSTIC",
                                 # 2026-09-04, beta 8 item B8-02: Auto
                                 # align's seventh refusal, and the first
                                 # about GEOMETRY rather than colour — the
                                 # quad it can return is always a rotated
                                 # rectangle, so a sheet photographed off
                                 # square gets a grid that is systematically
                                 # wrong while every colour check passes it.
                                 "M-SCAN-ALIGN-NOT-SEATED",
                                 # beta 8, 2026-09-04, item B8-32. Two silences
                                 # in the scanner window that the regression
                                 # sweep drove into the open: an averaging slot
                                 # left empty is dropped without a word, so the
                                 # shot bar reads "Scan 2 of 2" while the build
                                 # reads one scan and averages nothing; and
                                 # changing the Target type discards the loaded
                                 # scan, its placement and every other shot on
                                 # the page, into a log cleared in the same
                                 # block.
                                 "M-SCAN-SHOT-EMPTY",
                                 "M-SCAN-TARGET-CHANGED",
                                 # 2026-09-11, 4.2.4. Auto align cannot find a
                                 # honeycomb chart and never could -- measured
                                 # on Knut's own CR30 chart against a
                                 # rectangular one of the same 648 colours, it
                                 # moves 0.0 px from every start while the
                                 # rectangle lands 0.6 px from truth, and only
                                 # the SEARCH stage declines. The refusal was
                                 # already safe; the sentence sent the user to
                                 # narrow a search that will find nothing
                                 # however narrow it is. Behaviour unchanged,
                                 # WORDING new, so it waits here.
                                 "M-SCAN-ALIGN-NOT-FOUND-HEX",
                                 # 4.3.18, Knut: scanin put its rectangle
                                 # whole strips beside a ChromIQ chart's
                                 # patches and he was told the chart "looks
                                 # the same whichever way round it is
                                 # turned". Auto align now slides the
                                 # rectangle by whole patches; this is what it
                                 # says when even that reads nothing.
                                 "M-SCAN-ALIGN-OFF-PATCHES",
                                 # 4.3.18, review r4 (SF-2, N-2): the
                                 # chart's colours read just as well in more
                                 # than one position, so they cannot say
                                 # where the grid belongs.
                                 "M-SCAN-ALIGN-REPEATS",
                                 # 4.3.104 (review of the #223 guide
                                 # pictures): approved 2026-09-03, its body
                                 # now says "under the picture", not "below".
                                 "M-SCAN-ALIGN-DONE",
                                 # #182, 2026-09-11. Knut ruled that Auto
                                 # align must "place its best attempt and tell
                                 # user to check it" instead of leaving the
                                 # corners alone, so the two endings that HAVE
                                 # a best attempt stop being refusals and need
                                 # their own words.
                                 "M-SCAN-ALIGN-PLACED-UNCHECKED",
                                 "M-SCAN-ALIGN-PLACED-NOT-SEATED",
                                 # 2026-09-11, #182. The chooser that
                                 # says .ti2 hides everything else in
                                 # its list, but its NAME BOX takes a
                                 # typed name whatever it ends in, and
                                 # the import copied whatever it was
                                 # handed into a new project AS that
                                 # project's chart -- a page bitmap
                                 # became <project>.ti2, in a project
                                 # that cannot be printed, measured or
                                 # built from, in silence. The guard is
                                 # new and so is the WORDING.

                                 # #182, 2026-09-21. The note a bracketed
                                 # limit points at, asked for by Knut in the
                                 # message that retired COND as a row word.
                                 # The WORDING is new and unreviewed; what he
                                 # ruled on is that such a note must exist.
                                 # 2026-09-20, #182 (B8-591). Knut removed
                                 # "Show all measurement runs" from the design
                                 # with the feature behind it, and most of the
                                 # conflicts between that box and the ticked
                                 # measurements went with it. ONE survives,
                                 # because it belongs to the report TYPE: a
                                 # one-page colour summary is a page about one
                                 # measurement. He reported the silent
                                 # correction from both ends -- "This
                                 # unselected all but the last measurement
                                 # without a warning" and "the measurement I
                                 # had ticked was unticked and the last
                                 # measurement in the list was automatically
                                 # ticked (I did not ask for that)" -- so
                                 # Generate now stops and says so and moves no
                                 # tick. The BEHAVIOUR is his ruling; the
                                 # WORDING is new and waits here.
                                 # #182, 2026-10-03: the Check & Refine
                                 # redesign and the live "strip read twice"
                                 # check. Knut approved the DESIGN on the
                                 # pictures (5963903650); the words the
                                 # pictures showed, and the few they did not,
                                 # wait here for his word on the wording.
                                 "M-STRIP-READ-TWICE",
                                 "M-CR-STRIPS",
                                 "M-CR-START-OVER",
                                 "M-CR-PRECONDITIONING",
                                 # Calibrate during a measurement (K, the
                                 # Calibrate button): Knut #182 5965478577 /
                                 # 5965735823, Basti 5965500670 approved the
                                 # behaviour; the wording is ours.
                                 "M-CAL-REQUESTED",
                                 "M-CAL-REQUESTED-DONE",
                                 "M-CAL-REQUESTED-FAILED",
                                 # #182, UMM §6f (Knut 5964384250,
                                 # 5965626117): the behaviour is his, the
                                 # wording ours. M-PROFILE-VERIFY is a
                                 # revision: a rebuild archives the profile
                                 # only, and "printed through" was untrue.
                                 "M-PROFILE-VERIFY",
                                 "M-VERIFY-EARLIER-PROFILE",
                                 "M-VERIFY-EARLIER-PROFILE-KEEP-CHART",
                                 "M-VERIFY-EARLIER-PROFILE-NO-CHART",
                                 "M-VERIFY-CHART-EARLIER-PROFILE",
                                 "M-VERIFY-EARLIER-ARCHIVED-HERE",
                                 # #182 beta 17: Knut approved the card's
                                 # neighbour lines (6078174421, 6084176226,
                                 # M-PATCH-NEIGHBOUR); two lines the mock-ups
                                 # did not show, and the closing window's
                                 # summary, are our words. (The two lines'
                                 # English was approved by Basti, 2026-10-10;
                                 # they wait for Knut.)
                                 "M-PATCH-NEIGHBOUR-VARIANTS",
                                 "M-MEASURED-SUSPECTS",
                                 # (4.3.5 beta 4, Knut #182 6154440320: the
                                 # verification's red neighbour line and one
                                 # set of to-do points in both Calibration
                                 # Complete windows, M-MEASURED-SUSPECTS-
                                 # VERIFY and M-CAL-DONE-STEPS, were here
                                 # until Knut approved them 2026-10-14,
                                 # #182 6166519230.) Their patch-by-patch
                                 # variants he asked for in the same post,
                                 # and the help cards' PostScript note in the
                                 # project rule's words (4.3.5 beta 5):
                                 # 4.3.5 beta 7: the calibration loader
                                 # could not SAVE the converted file and
                                 # said it could not read it. Our words,
                                 # APPROVED by Knut 2026-10-15 (#182
                                 # 6191537939); it left this set.
                                 # 4.3.5 beta 8 (#210): a paper patch read
                                 # much darker than its sheet. Our words.
                                 "M-REPORT-PAPER-WHITE-DOUBT",
                                 # (Their patch-by-patch variants, the help
                                 # cards' PostScript note, M-END-WRITTEN,
                                 # M-ALL-STRIPS-PATCHES-LEFT under its 4.3.5
                                 # beta 5 headline (#182 6181524471) and the
                                 # eleven M-CONVERT-* texts of beta 6 (#182
                                 # 6181598560) were approved by Knut on
                                 # 2026-10-15 and left this set.)
                                 # (M-PATCH-CARD-PLAIN, 4.3.5 beta 2, was
                                 # here until Knut and Basti approved it
                                 # 2026-10-13, without "only".)
                                 # (M-CAL-DONE-UNDERLAY, 4.3.5 beta 2, was
                                 # here until Basti approved it 2026-10-13.)
                                 # Knut approved the green outline and its
                                 # words (5984277558); the limit's middle line
                                 # and the one-patch summary line are ours.
                                 "M-PATCH-CORRECTED-VARIANTS",
                                 # beta 12, Knut 6045500910 (10.10a)
                                 "M-PATCH-UNSETTLED",
                                 "M-REPORT-THROUGH-PROFILE",
                                 # beta 12, Knut 6045500910 Q4, Basti
                                 # 6045468325: the preview's indicator
                                 "M-PREVIEW-AS-PRINTED",
                                 # beta 12: the slow-chart window of a chart
                                 # built without a pre-conditioning profile
                                 "M-CHART-SLOW-NO-PROFILE",
                                 # 4.3.5, k82: two paragraphs of the FROM
                                 # PROFILE GAMUT count help (approved by Basti
                                 # 2026-10-11; one statement untrue, corrected)
                                 # 4.3.5, k81: the dialog route of a
                                 # verification print. AS-IS, THROUGH and
                                 # DEVICE-RGB approved by Basti 2026-10-11;
                                 # PS-EARLIER approved but one statement
                                 # untrue, corrected and waiting.
                                 # 4.3.5 beta 2: the five M-PRINT-PS-* texts
                                 # of the "Print like" choice were approved by
                                 # Basti on 2026-10-13 and left this set.
                                 # M-PRINT-PS-ASK and -FORM-APPLIES too, the
                                 # same day. Still ours, waiting: the help's
                                 # headline Basti asked for, and the question
                                 # before a "Preview" run goes by the direct
                                 # route (2026-10-13).
                                 # M-PRINT-PS-FORM-HELP-TITLE and
                                 # M-PRINT-DIRECT-LIKE-PREVIEW were approved by
                                 # Basti on 2026-10-13 and left this set (final
                                 # review of beta 2). Proposed by that review:
                                 # the help and the line under the row in the
                                 # project rule's words.
                                 # (Their project-rule help and line, and
                                 # the nine 4.3.5 beta 3 texts: the 3D
                                 # colour key and "Show:" help, the strip
                                 # letters, the dialog's colour profile, the
                                 # PostScript question, its choices and the
                                 # merged help, were approved by Knut on
                                 # 2026-10-13, #182 6152691121, and left this
                                 # set. -HELP-EXPLAINED and -HELP-PROJECT were
                                 # superseded by -HELP-PROJECT-EXPLAINED.)
                                 }
# Round 2 of the import-door review added four and Basti approved all four on
# 2026-09-02, so they never sat in this set for longer than one branch:
# M-IMPORT-NOT-OPENED, M-IMPORT-FOLDER-EXISTS, M-IMPORT-REPLACE-FOLDER-CONFIRM
# and M-IMPORT-REPLACE-FOLDER-FAILED are in §M with his name against each.


def test_nothing_is_quietly_proposed():
    """The proposed set is deliberate — if it grows, it is because someone
    added a message rather than getting one approved."""
    assert set(M.PROPOSED) == AWAITING_APPROVAL, M.PROPOSED


# ---- 1b. approval flows the other way too --------------------------------
# Knut approved two messages on 2026-08-04 and the code was updated, but the
# document went on filing them under "§M-PROPOSED. Messages awaiting review"
# with "· PROPOSED ·" in their headings — so the next review round would have
# been asked to approve them a second time. The three tests below make that
# impossible in either direction.

def _proposed_section(text: str) -> str:
    """The text of §M-PROPOSED, which is the only place a message awaiting
    review may be defined."""
    start = text.index("## M-PROPOSED.")
    return text[start:text.index("### M-x.", start)]


def _defining_headings(section: str) -> "set[str]":
    return set(re.findall(r"^### (M-[A-Z0-9-]+) ·", section, re.M))


def test_an_approved_message_is_not_still_headed_proposed():
    """The mirror of the test above: once Knut approves a message, its heading
    must stop saying PROPOSED, or he is asked to approve it again."""
    text = SPEC.read_text(encoding="utf-8")
    for mid, msg in sorted(M.CATALOGUE.items()):
        if not msg.approved:
            continue
        heading = f"### {mid} ·"
        if heading not in text:      # covered by the headline test above
            continue
        line = text[text.index(heading):].split("\n", 1)[0]
        assert "PROPOSED" not in line, (
            f"{mid} is approved in the code but its heading in the model still "
            f"reads as awaiting review:\n  {line}")


def test_the_awaiting_review_section_holds_exactly_the_proposed_messages():
    """§M-PROPOSED is the review queue. A message that has been approved must
    move out of it into §M, and one that has not must be in it."""
    section = _proposed_section(SPEC.read_text(encoding="utf-8"))
    assert _defining_headings(section) == set(M.PROPOSED), (
        "§M-PROPOSED defines "
        f"{sorted(_defining_headings(section))}, the code proposes "
        f"{sorted(M.PROPOSED)}")


def test_the_map_names_no_message_the_code_does_not_have():
    """§M-x is the map from table to message. An ID in it that the code has
    never heard of is a row nobody can follow."""
    text = SPEC.read_text(encoding="utf-8")
    mx = text[text.index("### M-x."):]
    mx = mx[:mx.index("## S.")]
    named = set(re.findall(r"\*\*(M-[A-Z0-9-]+)\*\*", mx))
    # The measuring session builds its own four in the Measure tab — see
    # test_every_message_in_the_document_exists_in_the_code above.
    session = {"M-END", "M-END-EMPTY", "M-TI3-EMPTY", "M-TI3-SHRANK"}
    assert not (named - set(M.ALL_IDS) - session), sorted(named - set(M.ALL_IDS) - session)


def test_the_revision_note_names_what_awaits_review():
    """The note at the top of the document is what Knut reads first, so it is
    checked too — it once said "four messages" when the code had one."""
    text = SPEC.read_text(encoding="utf-8")
    note = re.search(r"^> \*\*Awaiting review:\*\* (.+?)\.?\s*$", text, re.M)
    assert note, ('the document must open with a line of the form '
                  '"> **Awaiting review:** M-…", so the review queue is stated '
                  'where it is read — "none" when it is empty')
    named = set(re.findall(r"M-[A-Z0-9-]+", note.group(1)))
    if not M.PROPOSED:
        assert note.group(1).strip().lower().startswith("none"), (
            "nothing awaits review, so the note must say so in as many words: "
            f"it says {note.group(1)!r}")
    assert named == set(M.PROPOSED), (
        f"the revision note names {sorted(named)}, the code proposes "
        f"{sorted(M.PROPOSED)}")


# ---- 2. the windows render from the catalogue ----------------------------
WINDOW_SOURCES = [
    # 2026-12-10, #221: the scanner window asks before it replaces a run's
    # measurement with the printer measurement of that run's chart.
    ("ui.dialogs.scanin_dialog", "ScannerProfileDialog",
     "_ask_replace_run_measurement"),
    # 2026-11-13: the X-Rite i1iO table Beta's two Start windows.
    ("ui.tabs.tab_measure", "TabMeasure", "_i1io_not_yet_window"),
    ("ui.tabs.tab_measure", "TabMeasure", "_i1io_support_off_window"),
    # 2026-11-14: the X-Rite i1iSis chart Beta's two Start windows.
    ("ui.tabs.tab_measure", "TabMeasure", "_isis_not_yet_window"),
    ("ui.tabs.tab_measure", "TabMeasure", "_isis_support_off_window"),
    # 2026-11-24: the Barbieri Spectro 100xy chart Beta's two Start windows.
    ("ui.tabs.tab_measure", "TabMeasure", "_barbieri_steps_window"),
    ("ui.tabs.tab_measure", "TabMeasure", "_barbieri_support_off_window"),
    # 4.3.23: which measurement condition of an i1Profiler CxF to import.
    ("ui.dialogs.cxf_condition_dialog", "CxfConditionDialog", "__init__"),
    ("ui.tabs.tab_measure", "TabMeasure", "_replace_message"),
    ("ui.tabs.tab_chart", "TabChart", "_profiling_chart_message"),
    ("ui.tabs.tab_chart", "TabChart", "_verify_chart_message"),
    ("ui.tabs.tab_chart", "TabChart", "_pages_paragraph"),
    ("ui.tabs.tab_chart", "TabChart", "_duplicate_blocked_note"),
    ("ui.tabs.tab_profile", "TabProfile", "_confirm_rebuild_over_verifications"),
    ("ui.tabs.tab_print", "TabPrint", "_show_cm_error"),
    # Beta 15: the confirmation window's colour rows, the status line after a
    # job is read back, and the window when it is not what was sent.
    ("ui.tabs.tab_print", "TabPrint", "_colour_rows"),
    ("ui.tabs.tab_print", "TabPrint", "_report_job_ticket"),
    ("ui.tabs.tab_print", "TabPrint", "_show_job_not_as_sent"),
    # 4.3.5 beta 2 (Basti, 2026-10-13): the PostScript question after the
    # dialog, and the CMYK raster hint after the job.
    ("ui.tabs.tab_print", "TabPrint", "_ask_ps_form"),
    ("ui.tabs.tab_print", "TabPrint", "_tell_cmyk_raster_once"),
    ("ui.tabs.tab_check_refine", "TabCheckRefine", "_warn_converted_measurement"),
    # B7 / C1 (#182 5959070209): the printer calibration windows.
    ("ui.tabs.tab_print", "TabPrint", "_confirm_raw_uncalibrated"),
    ("ui.tabs.tab_print", "TabPrint", "_show_k_chart_refusal"),
    ("ui.tabs.tab_profile", "TabProfile", "_confirm_not_calibrated_twice"),
    ("ui.tabs.tab_check_refine", "TabCheckRefine", "_warn_calibrated_twice"),
    ("ui.tabs.tab_measure", "TabMeasure", "_show_import_refusal"),
    ("ui.tabs.tab_measure", "TabMeasure", "_show_import_done"),
    ("ui.tabs.tab_measure", "TabMeasure", "_show_import_done_profiling"),
    ("ui.tabs.tab_measure", "TabMeasure", "_show_verification_saved"),
    ("ui.tabs.tab_measure", "TabMeasure", "_ask_how_printed"),
    ("ui.tabs.tab_chart", "TabChart", "_patchset_missing_message"),
    ("ui.tabs.tab_chart", "TabChart", "_say_patch_set_kept_unchecked"),
    ("ui.tabs.tab_chart", "TabChart", "_project_exists_message"),
    ("ui.tabs.tab_measure", "TabMeasure", "_cr30_stock_reader_window"),
    # PR #213 (lessbones), the FD-9 Beta: every FD-9 window renders M-FD9-*.
    ("ui.tabs.tab_measure", "TabMeasure", "_fd9_support_off_window"),
    ("ui.fd9_measurement", "FD9MeasureMixin", "_fd9_window"),
    ("ui.fd9_measurement", "FD9MeasureMixin", "_fd9_show_insert_window"),
    ("ui.fd9_measurement", "FD9MeasureMixin", "_fd9_explain_error"),
    ("ui.fd9_measurement", "FD9MeasureMixin", "_fd9_page_requested"),
    ("ui.fd9_measurement", "FD9MeasureMixin", "_fd9_still_waiting"),
    # Forum report, 2026-10-03: a chart whose locations its patterns cannot
    # read, before any reader starts and from the engine's typed event.
    ("ui.tabs.tab_measure", "TabMeasure", "_chart_unreadable_window"),
    ("ui.tabs.tab_measure", "TabMeasure", "_on_chart_unreadable"),
    ("ui.tabs.tab_measure", "TabMeasure", "_chart_legacy_stock_window"),
    ("ui.tabs.tab_measure", "TabMeasure", "_on_legacy_chart_read_ended"),
    ("ui.tabs.tab_measure", "TabMeasure", "_on_spaced_names_read_ended"),
    ("ui.tabs.tab_chart", "TabChart", "_refresh_pattern_gate"),
    # #182 5958921500: Continue to next / Jump to unread.
    ("ui.tabs.tab_measure", "TabMeasure", "_unread_choice_window"),
    # The i1Pro 2 lights (Beta), 2026-11-13: replug before connecting.
    ("ui.tabs.tab_measure", "TabMeasure", "_i1pro2_lights_left_on_window"),
    # 4.3.45 (dpreview #349): the -F choice refused.
    ("ui.tabs.tab_measure", "TabMeasure", "_filter_refused_window"),
    # 4.3.45: Windows, the driver's colour management, before the dialog.
    ("ui.tabs.tab_print", "TabPrint", "_confirm_driver_colour_off"),
    # #182 5963903650 Q5: "Was a strip read twice?"
    ("ui.tabs.tab_measure", "TabMeasure", "_strip_read_twice_window"),
    # The pause between pages (jctay 149802, Basti 2026-10-23).
    ("ui.tabs.tab_measure", "TabMeasure", "_page_pause_texts"),
    # The verification pre-flight (#182, Knut, 2026-09-21). Its frame is
    # M-VERIFY-PREFLIGHT; the metric list under it is the presets window's own
    # `summary_lines`, which is not prose this method writes.
    # k65: the blocks the plain and the rich-text window are both made of
    ("ui.tabs.tab_measure", "TabMeasure", "_verification_preflight_blocks"),
    ("ui.tabs.tab_chart", "TabChart", "_calibration_replace_message"),
    ("ui.dialogs.spot_read_dialog", "SpotReadDialog", "_confirm_clear"),
    ("ui.dialogs.spot_read_dialog", "SpotReadDialog", "_on_calibration_suspect"),
    ("ui.dialogs.spot_read_dialog", "SpotReadDialog", "_may_close"),
    ("ui.dialogs.spot_read_dialog", "SpotReadDialog", "_on_cr30_lost"),
    ("ui.dialogs.spot_read_dialog", "SpotReadDialog", "_may_write_condition_files"),
    # Auto align. Not a modal window but the window's own log, which is where
    # a placement message belongs — and the same two rules apply: the text is
    # the catalogue's, and the method writes no prose of its own. That second
    # rule is the one that matters here, because what it replaced was a
    # sentence with an internal reason code formatted into the middle of it.
    ("ui.dialogs.scanin_dialog", "ScannerProfileDialog", "_on_auto_align"),
    ("ui.dialogs.scanin_dialog", "ScannerProfileDialog", "_auto_align_done"),
    # The dated report that could not be saved. Also not a modal — the Measure
    # tab's own log and its status line, which is where the SUCCESS of the same
    # operation is already announced. Same two rules: the catalogue's text, and
    # no prose of its own.
    ("ui.tabs.tab_measure", "TabMeasure", "_say_report_not_saved"),
    # Beta 7: a measurement's damaged calibration table was put back.
    ("ui.main_window", "MainWindow", "_show_cal_tables_repaired"),
    # #182, UMM §6f: verifications from an earlier profile. The window's
    # text, and the log lines after its answer.
    ("ui.earlier_profile_offer", "EarlierProfileOffer", "_message"),
    ("ui.earlier_profile_offer", "EarlierProfileOffer", "_carry_out"),
]

#: Measurement windows that are NOT yet in §M, listed so the gap is visible.
#:
#: WINDOW_SOURCES is an allow-list, and that is its weakness: a window nobody
#: added to it can invent its own wording and this file stays green. That is
#: exactly how new text reached the overlay-failure window in #155 — Knut:
#: *"You are inventing new messages and new functions at your own initiative,
#: which is NOT allowed for an app that is released for users."*
#:
#: Naming them here does not approve them. It records the debt so the next
#: person can see it, and the test below fails if the list grows.
UNCATALOGUED_MEASUREMENT_WINDOWS = [
    ("ui.tabs.tab_measure", "TabMeasure", "_on_overlay_toggled"),
]


@pytest.mark.parametrize("module,cls,method", WINDOW_SOURCES)
def test_the_window_takes_its_text_from_the_catalogue(module, cls, method):
    mod = __import__(module, fromlist=[cls])
    src = inspect.getsource(getattr(getattr(mod, cls), method))
    assert "measurement_messages" in src, \
        f"{cls}.{method} does not use the catalogue"


def _translated_literals(src: str) -> "list[str]":
    """Every literal string handed to ``tr()`` in *src*.

    Parsed rather than matched with a regular expression, so a docstring or a
    comment that happens to contain a sentence is not mistaken for one that
    reaches the screen — which is the whole distinction this test is about.
    """
    import ast
    import textwrap

    out = []
    tree = ast.parse(textwrap.dedent(src))
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "tr" and node.args):
            arg = node.args[0]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                out.append(arg.value)
    return out


@pytest.mark.parametrize("module,cls,method", WINDOW_SOURCES)
def test_the_window_writes_no_prose_of_its_own(module, cls, method):
    """A window may translate a *reference* to the catalogue; it may not
    contain a sentence of its own. Anything long enough to be prose is one
    somebody wrote outside the reviewed model."""
    mod = __import__(module, fromlist=[cls])
    src = inspect.getsource(getattr(getattr(mod, cls), method))
    for literal in _translated_literals(src):
        assert len(literal) < 60, (
            f"{cls}.{method} shows a sentence that is not in the catalogue:\n"
            f"  {literal[:120]}…")


# ---- 3. what reaches the screen -----------------------------------------
def test_no_message_reaches_the_screen_with_a_placeholder_left():
    """Every message, rendered with its real arguments."""
    rendered = [
        M.M_REPLACE_PARTIAL.render(c=38, a=224, path="/x/y.ti3"),
        M.M_REPLACE_COMPLETE.render(a=224, path="/x/y.ti3"),
        M.M_TI3_MISMATCH.render(c=9, a=224, extra="", stem="y", path="/x"),
        M.M_REPLACE_UNCOUNTABLE.render(path="/x/y.ti3"),
        M.M_CHART_PROFILING.render(items="•  a measurement of 3 patches",
                                   folder="/x/old"),
        M.M_CHART_W4.render(c=224, v=4, folder="/x/old"),
        M.M_CHART_VERIFY.render(v=4),
        M.M_CHART_NOPAGES.render(pages="…"),
        M.M_CHART_CORRUPT.render(),
        M.M_PREVIEW_PAUSED.render(),
        M.M_PROFILE_VERIFY.render(n=4, date="2026-03-14", blocked=""),
        M.M_PROFILE_VERIFY.render(n=1, date="2026-03-14", blocked=""),
        M.M_VERIFY_EARLIER_PROFILE.render(n=3, date="2026-03-14",
                                          profile_when="2026-10-03 00:39"),
        M.M_VERIFY_EARLIER_PROFILE.render(n=1, date="2026-03-14",
                                          profile_when="2026-10-03 00:39"),
        M.M_VERIFY_EARLIER_PROFILE_KEEP_CHART.render(
            n=3, date="2026-03-14", profile_when="2026-10-03 00:39"),
        M.M_VERIFY_EARLIER_PROFILE_KEEP_CHART.render(
            n=1, date="2026-03-14", profile_when="2026-10-03 00:39"),
        M.M_VERIFY_CHART_EARLIER_PROFILE.render(
            profile_when="2026-10-03 00:39"),
        M.M_VERIFY_EARLIER_ARCHIVED_HERE.render(
            n=2, folder="/x/verifications/old/2026-10-03_120000"),
        M.M_CM_NO_CCTIFF.render(),
        M.M_CM_CONVERT_FAILED.render(n=2, total=3, reason="…"),
        M.M_CAL_REPLACE_CHART.render(),
        M.M_CAL_REPLACE_MEASURED.render(runs_line=""),
        M.M_CAL_REPLACE_MEASURED.render(
            runs_line=M.calibration_runs_phrase(["Run 3"])),
        M.M_CAL_REPLACE_MEASURED.render(
            runs_line=M.calibration_runs_phrase(["Run 3", "Run 5", "Run 6"])),
        M.M_CAL_ARCHIVED_HERE.render(folder="/x/cal/old/2026-09-02_120000"),
        M.M_SCAN_ALIGN_DONE.render(rho="0.97"),
        M.M_SCAN_ALIGN_NO_INPUT.render(),
        M.M_REPORT_NOT_SAVED.render(),
        M.M_SPOT_CR30_GONE.render(),
        M.M_SPOT_CR30_EARLY_PRESS.render(n=1),
        M.M_SPOT_CR30_EARLY_PRESS.render(n=3),
        M.M_SCAN_DIAGNOSTIC.render(),
        M.M_SCAN_LOADED.render(file="scan.tif", w=2078, h=1470,
                               target="Wolf Faust IT8", n=288),
    ] + [m.render(ref_row="Target reference data", chart_row="Target type")
         for m in M.SCAN_ALIGN_REFUSALS.values()]
    for title, body in rendered:
        for text in (title, body):
            assert "{" not in text and "}" not in text, text[:120]


def test_every_message_has_a_headline_and_a_body():
    for mid, msg in sorted(M.CATALOGUE.items()):
        assert msg.title and msg.body, mid
        assert not msg.title.endswith("."), \
            f"{mid}: a headline is not a sentence"


def test_no_message_carries_markdown_that_would_reach_the_screen():
    """These windows show plain text. `**bold**` renders as asterisks.

    Found by rendering M-CHART-CORRUPT rather than by reading it: the model
    sets one sentence of it in bold, which is right for a document and wrong
    for a QMessageBox that never calls ``setTextFormat``. Emphasis in these
    messages is carried by the words.
    """
    import re
    strings = []
    for mid, msg in sorted(M.CATALOGUE.items()):
        strings += [(mid, msg.title), (mid, msg.body), (mid, msg.body_one or ""),
                    (mid, getattr(msg, "body_two", None) or "")]
    strings += list(M.FRAGMENTS.items())
    strings += [(k, v) for k, v in vars(M).items()
                if k.startswith("M_") and isinstance(v, str)]
    for mid, text in strings:
        found = re.findall(r"\*\*[^*]+\*\*|`[^`]+`", text)
        assert not found, f"{mid} would show Markdown on screen: {found}"


#: Messages whose "(s)" is the DESIGN AUTHORITY'S OWN WORDING, each with where
#: he gave it. Not a licence: the house rule stands for every other message,
#: and an entry here needs his words, not ours.
#:
#: M-REPORT-DELETE: Knut, #182 comment 5789263863 (K25, Q5), *"You could say
#: 'the measurement(s) it describes', to make it simple."* The message counts
#: FILES ({n}); a report of several measurements is one document file since
#: K23, so {n} cannot choose between "measurement" and "measurements".
_BRACKETED_PLURAL_BY_RULING = {"M-REPORT-DELETE": "the measurement(s) it describes"}


def test_no_message_uses_a_bracketed_plural():
    """House rule, and the model follows it too. An entry in
    `_BRACKETED_PLURAL_BY_RULING` may carry exactly the phrase he gave and no
    other "(s)"."""
    for mid, msg in sorted(M.CATALOGUE.items()):
        text = msg.title + msg.body + (getattr(msg, "body_one", "") or "")
        ruled = _BRACKETED_PLURAL_BY_RULING.get(mid)
        if ruled:
            text = text.replace(ruled, "")
        assert "(s)" not in text, mid


def test_the_uncatalogued_window_list_does_not_grow():
    """A measurement window whose text is not in §M is a debt, not a licence.

    The catalogue test guards an allow-list, so anything absent from it could
    always invent wording freely — which is how #155 happened. Pinning the known
    exceptions means adding another one is a deliberate act that shows up in a
    diff, instead of something nobody notices.
    """
    assert len(UNCATALOGUED_MEASUREMENT_WINDOWS) == 1, (
        "a new measurement window appeared outside §M — propose its text in "
        "§M-PROPOSED and add it to WINDOW_SOURCES instead")


def test_every_catalogued_window_still_uses_the_catalogue():
    """Belt and braces: the allow-list must not shrink either."""
    assert len(WINDOW_SOURCES) >= 12


# ---- 2b. the windows WINDOW_SOURCES cannot express -----------------------
#
# WINDOW_SOURCES is a (module, class, method) allow-list, and both loaders say
# in as many words that it "cannot express a module-level function — text
# written straight into this file is invisible to every check we have". Four
# messages approved on 2026-09-02 (round 2 of the import-door review) are shown
# from exactly such functions, so approving them would have moved four messages
# into §M with the prose rule looking at none of them. Same two assertions,
# addressed by (module, function).
MODULE_LEVEL_WINDOW_SOURCES = [
    ("ui.measurement_filing", "say_filed_but_not_opened"),   # M-IMPORT-NOT-OPENED
    ("ui.ti2_loader", "_say_the_replace_failed"),            # M-IMPORT-REPLACE-FOLDER-FAILED
    ("ui.txt_loader", "_say_the_replace_failed"),            # …and its twin
    # B1/M1: the Strip Read Failed window's advice and its button paragraph
    ("ui.tabs.tab_measure", "_strip_failed_advice_html"),
    ("ui.tabs.tab_measure", "_strip_failed_button_html"),
]


@pytest.mark.parametrize("module,func", MODULE_LEVEL_WINDOW_SOURCES)
def test_the_module_level_window_takes_its_text_from_the_catalogue(module, func):
    mod = __import__(module, fromlist=[func])
    src = inspect.getsource(getattr(mod, func))
    assert "measurement_messages" in src, f"{module}.{func} does not use the catalogue"


@pytest.mark.parametrize("module,func", MODULE_LEVEL_WINDOW_SOURCES)
def test_the_module_level_window_writes_no_prose_of_its_own(module, func):
    mod = __import__(module, fromlist=[func])
    src = inspect.getsource(getattr(mod, func))
    for literal in _translated_literals(src):
        assert len(literal) < 60, (
            f"{module}.{func} shows a sentence that is not in the catalogue:\n"
            f"  {literal[:120]}…")


#: The four approved on 2026-09-02. Two of them are rendered from inside
#: `_ask_profile_name`, which is neither a method nor free of older prose, so
#: neither allow-list can reach them — and the property that actually matters
#: is the same one either way: the words on screen come from §M and exist
#: nowhere else.
ROUND2_IMPORT_MESSAGES = ("M-IMPORT-NOT-OPENED", "M-IMPORT-FOLDER-EXISTS",
                          "M-IMPORT-REPLACE-FOLDER-CONFIRM",
                          "M-IMPORT-REPLACE-FOLDER-FAILED")


def test_the_approved_import_messages_are_approved_and_in_the_model():
    for mid in ROUND2_IMPORT_MESSAGES:
        assert mid in M.CATALOGUE, mid
        assert M.CATALOGUE[mid].approved, f"{mid} is in §M but still marked proposed"
        assert mid not in M.PROPOSED, mid


def _searchable_forms(path: Path) -> "list[str]":
    """The module's text in both the forms a copied sentence can take.

    The raw file catches a sentence pasted into a docstring or a comment. The
    DECODED string constants catch the other form, and it is the likelier one:
    the catalogue writes its curly quotes as ``\\u201c`` escapes, so anything
    copied out of it arrives escaped and a raw-text probe walks straight past
    it. Found by a mutation that stayed green — the mutation was the faulty
    thing, and the blind spot behind it was real.
    """
    import ast
    raw = path.read_text(encoding="utf-8")
    forms = [raw]
    try:
        tree = ast.parse(raw)
    except SyntaxError:                       # not ours to judge
        return forms
    forms += [n.value for n in ast.walk(tree)
              if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    return forms


def test_no_ui_module_carries_its_own_copy_of_an_approved_message():
    """A second copy of an approved sentence is how a window drifts from §M.

    The catalogue is the one place these words live; the loaders and the import
    door reference them.
    """
    root = Path(__file__).resolve().parent.parent
    offenders = []
    probed: "dict[str, int]" = {}
    for mid in ROUND2_IMPORT_MESSAGES:
        msg = M.CATALOGUE[mid]
        for text in (msg.title, msg.body):
            probe = text.split("\n")[0].strip()
            # Short fragments are skipped: "ChromIQ found it here:" is 22
            # characters and would match unrelated prose all over the tree.
            if len(probe) < 40:
                continue
            probed[mid] = probed.get(mid, 0) + 1
            for path in sorted((root / "ui").rglob("*.py")):
                if "__pycache__" in path.parts:
                    continue
                if any(probe in form for form in _searchable_forms(path)):
                    offenders.append(f"{mid} → {path.relative_to(root).as_posix()}")
    # …AND THE SKIP MUST NOT SWALLOW A WHOLE MESSAGE. Two of the four have a
    # title under 40 characters and one has a short first body line, so which
    # field carries the probe differs between them. If a re-wording ever left a
    # message with no probe at all, this test would pass while looking at
    # nothing — which is the failure mode it was written to prevent elsewhere.
    unprobed = [mid for mid in ROUND2_IMPORT_MESSAGES if not probed.get(mid)]
    assert not unprobed, (
        "these messages are no longer checked for duplicate copies at all — "
        f"every field is under 40 characters: {unprobed}")
    assert not offenders, (
        "an approved message's own words are written into a UI module as well "
        "as the catalogue:\n  " + "\n  ".join(offenders))
