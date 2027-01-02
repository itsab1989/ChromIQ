"""Orchestrates chartread for interactive measurement."""
from __future__ import annotations

import json
import re
import shlex
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Callable

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from core.logger import get_logger
from core.strip_utils import letter_to_idx
from core.i18n import decimal_text, tr

if TYPE_CHECKING:
    from core.argyll_runner import ArgyllRunner

#: 4.3.72: how long the engine waits for the press of an i1Pro 2 dual strip
#: after a Stop before it ends anyway (chromiq_chartread.c CQ_DD_END_PRESS_MS)
DUAL_END_PRESS_S = 60.0

log = get_logger(__name__)

from core.i1pro2_lights_quiet import (  # noqa: E402  (4.3.52)
    DEFAULT_MS as LIGHTS_QUIET_DEFAULT_MS, DEFAULT_S as LIGHTS_QUIET_DEFAULT_S,
    to_ms as lights_quiet_ms)

# Regex to detect which strip chartread is currently asking for.
# Handles formats:
#   "Ready to read strip pass A"   (Argyll 3.x default)
#   "Scanning strip 'A01'"
#   "Strip ID: B"
_STRIP_RE = re.compile(
    r"[Ss]trip\s+(?:pass\s+|ID:\s*'?|'?)([A-Za-z]{1,3}\d*)(?:')?(?![A-Za-z0-9])"
)
# chartread's own announcement, "Ready to read strip pass %s" (chartread.c
# 1539), names the strip with ITS label, which follows the chart's strip
# pattern: "12" on a chart numbered by strip is as valid as "AB" (Knut, #182
# 5965589190). _STRIP_RE above only sees letters, so this one is asked first.
_STRIP_PASS_RE = re.compile(r"[Ss]trip\s+pass\s+'?([^\s'(]+)'?")

# The strip menu's own line — "Ready to read strip pass A". Distinct from
# _STRIP_RE, which also matches "Scanning strip" and other progress chatter:
# this one means chartread is sitting at the menu, waiting for a command.
_STRIP_MENU_RE         = re.compile(r"Ready\s+to\s+read\s+strip",                re.IGNORECASE)

#: Stock chartread's "every patch has a reading": strip mode's menu suffix
#: "(!! ALL ROWS READ !!)" (chartread.c 1539) and patch by patch's prompt
#: suffix "(All patches read!)" (2115, 2146). The second was never matched,
#: so a stock patch-by-patch read never reached its "All Patches Read"
#: window (review of 4.3.5 beta 7).
_ALL_DONE_RE           = re.compile(r"ALL\s+ROWS\s+READ|All\s+patches\s+read!", re.IGNORECASE)
_CALIBRATION_RE        = re.compile(r"Calibration\s+complete",                   re.IGNORECASE)
_CALIBRATION_PROMPT_RE = re.compile(r"Set\s+instrument\s+sensor\s+to\s+calibration\s+position", re.IGNORECASE)
# chartread prints "Strip read failed …" from the shared path even patch by
# patch, but its own unexpected-error line says "Patch read failed due
# unexpected error :'…' (…)" (chartread.c:2278). Matching only "Strip" meant
# the wrong-sensor-position case raised no window at all reading patch by patch
# on stock chartread — Knut, beta.135.
#: ArgyllCMS's words for a failure that carries no device error code
#: (`interp_error` of a bare `inst_misread`). The reading helper reports
#: every refused dual pass that way, so the Measure log said "Strip read
#: failed due to misread (No device error)" each time, as if the device had
#: failed (4.3.57, item 16). The log and the windows leave it out; a real
#: device error, which has words of its own, is shown as it was.
NO_DEVICE_ERROR = "No device error"


def shown_reason(reason: str) -> str:
    """Why a reading or the engine failed, as the person reads it.

    ChromIQ's own words are kept in English while they travel (they are
    compared, logged and classified) and are put into the app's language only
    here, where a text shows them. What the reader or the instrument's driver
    said itself is not in the list and stays as it is."""
    ours = {
        "the measurement being continued was taken at another spectral "
        "resolution (High resolution spectral mode, -H)":
            tr("the measurement being continued was taken at another spectral "
               "resolution (High resolution spectral mode, -H)"),
        "the patch locations do not fit the chart's patterns":
            tr("the patch locations do not fit the chart's patterns"),
        "communication problem": tr("communication problem"),
        "no instrument detected": tr("no instrument detected"),
        "calibration failed": tr("calibration failed"),
        "read error": tr("read error"),
        "misread": tr("misread"),
        "unknown error": tr("unknown error"),
    }
    return ours.get(str(reason or "").strip(), reason)


def without_no_device_error(text: str) -> str:
    """*text* without ArgyllCMS's "(No device error)" (or the bare phrase,
    when it is the whole detail)."""
    if not text:
        return text
    if text.strip() == NO_DEVICE_ERROR:
        return ""
    return text.replace(f" ({NO_DEVICE_ERROR})", "")


#: What both readers print with every strip menu. In ChromIQ the same keys
#: lead to ChromIQ's own question, so the log says that instead (4.3.126). The
#: reader's lines are English in every language, and so is this one.
_READER_QUIT_LINE = "Esc or 'q' to quit without saving."
_CHROMIQ_QUIT_LINE = ("Esc or 'q' to stop (ChromIQ asks whether to keep what "
                      "you have measured).")


def reader_prose(line: str) -> str:
    """A line the reader printed, as the log shows it."""
    return without_no_device_error(line).replace(
        _READER_QUIT_LINE, _CHROMIQ_QUIT_LINE)


_STRIP_ERROR_RE        = re.compile(r"(?:Strip|Patch)\s+read\s+failed[^(]*\(([^)]+)\)", re.IGNORECASE)
# chartread.c 3.5.0 L1671/L2238: a comms failure mid-strip. Unlike the misread
# and unexpected-error variants it prints no "(reason)" in parentheses, so
# _STRIP_ERROR_RE never matches it — hence this dedicated pattern. The prompt
# ("any other key to retry") returns to the strip menu just like a misread, so
# it routes through the same strip_error signal / dialog (Retry/Skip/Save).
_STRIP_COMS_FAIL_RE    = re.compile(r"Strip\s+read\s+failed\s+due\s+to\s+communication\s+problem", re.IGNORECASE)
_USB_ERROR_RE          = re.compile(r"ReadPipeAsync\s+failed",                   re.IGNORECASE)
_DEVICE_BUSY_RE        = re.compile(r"Device being used",                        re.IGNORECASE)
# + Argyll's "Error - No instrument at port N" (#225: nothing in its list)
from core.instrument_port import NO_INSTRUMENT_LINE_RE as _NO_INSTRUMENT_RE  # noqa: E402
_WRONG_STRIP_RE        = re.compile(r"Seem to have read strip pass (\w+) rather than (\w+)", re.IGNORECASE)
_UNEXPECTED_RESP_RE    = re.compile(r"unexpected response.*\(DeltaE\s*([\d.]+)\)",            re.IGNORECASE)
#: A successful read, in EITHER of stock chartread's two modes. It prints
#: " Strip read OK" per strip and " Patch read OK" per patch, and matching only
#: the first meant patch-by-patch never recorded that anything had been read
#: (Knut, #130 beta.120). The consequence was severe rather than cosmetic:
#: `has_unsaved_readings` stayed False, so Stop skipped the "keep what you have
#: measured?" window entirely and killed chartread — which holds its readings in
#: memory and writes the .ti3 only on a clean exit. The patches were simply
#: gone, with "[ERROR] Measurement failed" as the only clue.
_STRIP_OK_RE           = re.compile(r"(?:strip|patch)\s+read\s+ok",                          re.IGNORECASE)
#: chartread.c:1644, printed in STRIP mode: "Spot read failed due to the sensor
#: being in the wrong position\n(Sensor should be in surface position)". It says
#: "Spot" whatever the mode, and it carries no "(reason)" on the same line, so
#: neither _STRIP_ERROR_RE nor the ierror pattern sees it. Until beta.136 this
#: pattern was defined and never used, which is why the dial being in the wrong
#: position was silent in strip mode while patch-by-patch got a window
#: (Knut, beta.135).
_SENSOR_POSITION_RE    = re.compile(r"sensor.*wrong\s+position|sensor should be in surface", re.IGNORECASE)
_USB_VM_RE             = re.compile(r"Failed to get piif for USB device",                    re.IGNORECASE)
# chartread asks this when 'd' (done) is pressed with unread patches remaining;
# answering 'y' writes the partial .ti3, 'n' returns to the strip menu.
_ARE_YOU_SURE_RE       = re.compile(r"Are\s+you\s+sure\s+\[y/n\]",                          re.IGNORECASE)

# --- A. Mid-measurement recovery prompts ---------------------------------
# chartread.c 3.5.0 L1608: user hit the instrument switch / Ctrl-C mid-strip.
# The instrument line stock chartread prints under -v. Identical in
# wording to spotread's, verified from Knut's terminal on both tools.
_INST_TYPE_RE      = re.compile(r"Instrument Type:\s*(.+?)\s*$", re.IGNORECASE)
# …and "Spot read stopped at user request!" in patch-by-patch mode, which is
# the same prompt for the same reason. Matching only "Strip" meant the second
# 'q' of Save and stop was never sent there, so the session sat at
# "Hit Esc or 'q' to give up" until the user pressed q by hand (Knut,
# beta.133, engine + patch-by-patch).
_STRIP_INTERRUPTED_RE  = re.compile(r"(?:Strip|Spot) read stopped at user request", re.IGNORECASE)
# chartread.c 3.5.0 L1593: user pressed 'd' while patches are still unread.
# Captures the "id, loc" payload so we can show the user which patch is missing.
_UNREAD_CONFIRM_RE     = re.compile(r"Done\s*\?\s*-\s*At least one unread patch \(([^)]+)\)", re.IGNORECASE)
# chartread.c 3.5.0 L396: generic ierror() — transient instrument error outside the strip-read fast path.
_GENERIC_IERROR_RE     = re.compile(r"Got\s+'([^']+)'\s*\(([^)]+)\)\s+error\.", re.IGNORECASE)
#: Argyll's `numsup` fatal, as the helper prints it on stderr before exiting:
#: `chromiq-chartread: Error - <sentence>`. It is prose, not a JSON event, so
#: nothing had ever captured it and the reason rendered as "unknown error"
#: (#159). Captured for the reason string only — see `_engine_failure_reason`.
_HELPER_FATAL_RE       = re.compile(r"^\s*\S*chartread\S*\s*:\s*Error\s*[-–]\s*(.+)$",
                                    re.IGNORECASE)

# --- B. Startup / config failure messages --------------------------------
_INIT_COMS_FAIL_RE     = re.compile(r"Establishing communications with instrument failed with message\s+'([^']+)'", re.IGNORECASE)
_INIT_INST_FAIL_RE     = re.compile(r"Initialising instrument failed with message\s+'([^']+)'", re.IGNORECASE)
_CAPABILITY_FAIL_RE    = re.compile(r"Need (reflection|transmission|emissive)\s[^\n]*?reading capability", re.IGNORECASE)
_CCMX_FAIL_RE          = re.compile(
    r"Setting Colorimeter Correction Matrix failed"
    r"|Reading CCMX/CCSS File\s+'[^']+' failed"
    r"|Instrument doesn't have Colorimeter Correction Matrix capability"
    r"|Instrument doesn't have Colorimeter Calibration Spectral Sample capability",
    re.IGNORECASE,
)
_MODE_SET_FAIL_RE      = re.compile(r"Setting instrument mode failed with error\s*:?\s*'([^']+)'", re.IGNORECASE)
#: The "Spectral filter type (-F)" choice refused (dpreview #349, an i1Pro 2):
#: ArgyllCMS 3.5.0 spectro/chartread.c:705, and the helper's copy of the same
#: code (native/chartread_helper/chromiq_chartread.c), print exactly this on
#: stdout and exit -1 when `inst_opt_set_filter` is not `inst_ok`; i1pro.c and
#: munki.c accept no filter at all, i1pro3.c not "p" without a polariser.
_FILTER_REFUSED_RE     = re.compile(
    r"Setting requested filter not supported by instrument", re.IGNORECASE)

# --- B-status. Informational lines surfaced as status-bar messages -------
_INFO_CHART_INST_MISMATCH_RE = re.compile(r"Warning:\s*chart is for\s+(\S+),\s*using instrument\s+(\S+)", re.IGNORECASE)
# Battery level fires at the start of every chartread session on i1Pro and
# Spectro2 — surfacing it would be noisy. Logged via the normal log line, not
# flashed as a status message.
_INFO_BATTERY_RE             = re.compile(r"(?!x)x", re.IGNORECASE)   # disabled
_INFO_NO_SPECTRAL_RE         = re.compile(r"Instrument isn't capable of spectral measurement", re.IGNORECASE)
_INFO_HIGHRES_IGNORED_RE     = re.compile(r"high resolution ignored", re.IGNORECASE)
_INFO_UV_IGNORED_RE          = re.compile(r"UV measurement mode requested, but instrument doesn't support", re.IGNORECASE)
_INFO_SCAN_TOL_IGNORED_RE    = re.compile(r"Modified patch consistency tolerance ignored", re.IGNORECASE)

# --- D. Spot / XY mode defensive handlers --------------------------------
_XY_PLACE_SHEET_RE     = re.compile(r"Please place sheet\s+(\d+)\s+of\s+(\d+)\s+on table", re.IGNORECASE)
_XY_SHEET_OK_RE        = re.compile(r"Sheet\s+(\d+)\s+of\s+(\d+)\s+read OK", re.IGNORECASE)
_SPOT_READY_RE         = re.compile(r"Ready to read patch\s+'([^']+)'", re.IGNORECASE)
#: The same prompt's location, "Ready to read patch '66' at 'A2'"
#: (chartread.c 2146): the patch a following " Patch read OK" belongs to.
_SPOT_AT_RE            = re.compile(r"Ready to read patch\s+'[^']*'\s+at\s+'([^']+)'", re.IGNORECASE)
#: Stock chartread's give-up prompts, every one of them (chartread.c 398, 1610,
#: 1653, 1672, 1716, 1856, 1888): any key but Esc / q goes back to the menu.
_GIVE_UP_PROMPT_RE     = re.compile(r"give up.*any other key to retry|any other key to retry.*give up", re.IGNORECASE)
#: Its calibration prompts (instappsup.c, inst_handle_calibrate): any key but
#: Esc / q calibrates, and only a calibration that works leads to the menu.
_CAL_KEY_PROMPT_RE     = re.compile(r"hit any key to (?:continue|retry)", re.IGNORECASE)
#: A calibration that did not work: what chartread prints (instappsup.c), and
#: the prompt it then waits at.
_CAL_FAILED_RE         = re.compile(r"Calibration failed with '(.*?)'(?:\s*(\(.*\)))?\s*$", re.IGNORECASE)
_CAL_RETRY_PROMPT_RE   = re.compile(r"hit any key to retry", re.IGNORECASE)
#: Patch by patch's 'g' (chartread.c 2074): a location is typed, then Return.
_GOTO_PROMPT_RE        = re.compile(r"Enter patch to go to", re.IGNORECASE)
#: Whole sheets on an XY table (chartread.c 1126, 1196): any key but Esc / q
#: goes on, and the file is written only after the last sheet.
_SHEET_PROMPT_RE       = re.compile(r"hit return to continue, Esc or 'q' to give up", re.IGNORECASE)
#: Values typed in (-x): the menu takes a whole line (chartread.c 2124).
_LINE_INPUT_RE         = re.compile(r"then press <return>", re.IGNORECASE)
_ABORT_CONFIRM_RE      = re.compile(r"Abort\s*\?\s*-\s*Are you sure\s*\?\s*\[y/n\]", re.IGNORECASE)
_PATCH_NOT_FOUND_RE    = re.compile(r"Patch\s+'([^']+)'\s+not found", re.IGNORECASE)


#: The ICOM error bits (native/instlib/icoms.h) in words, for the technical
#: line of a communication failure (4.3.36).
_ICOM_BITS = (
    (0x004000, "timed out"), (0x008000, "short"), (0x010000, "cancelled"),
    (0x000100, "USB read error"), (0x000200, "USB write error"),
    (0x020000, "system error"), (0x040000, "driver version"),
    (0x001000, "not supported"), (0x002000, "size"),
)

#: The steps the helper's USB watch names (chromiq_usbwatch.c), in words.
_USB_STEPS = {
    "measure_trigger": "measure trigger",
    "measurement_read": "measurement data read",
    "button_read": "button read",
    "light": "light command",
    "ruler_read": "ruler read",
}


def _icom_words(code: object) -> str:
    try:
        n = int(str(code), 16)
    except (TypeError, ValueError):
        return "?"
    words = [w for bit, w in _ICOM_BITS if n & bit]
    return " + ".join(words) if words else ("OK" if n == 0 else "other")


def coms_failure_detail(ev: dict) -> str:
    """The technical line for a report, from the engine's coms event (4.3.36).

    The helper's read-only USB watch (native/chartread_helper/
    chromiq_usbwatch.c) names the first transfer that failed in the reading:
    the measure trigger, the measurement data read, the button read, a light
    command or the ruler read; for an i1Pro or i1Pro 2 the trigger number
    also says which part of the strip it was (1: the dark reading the
    instrument takes at the start of every strip, a calibration step; 2: the
    scan). Technical on purpose and not translated: it is for a bug report.
    "" when the event carries nothing beyond the old two fields."""
    parts: "list[str]" = []
    usb = [f for f in (ev.get("usb") if isinstance(ev.get("usb"), list)
                       else []) if isinstance(f, dict)]
    last_trig = None
    for k, f in enumerate(usb[:2]):
        step = str(f.get("step") or "")
        name = _USB_STEPS.get(step, step or "USB transfer")
        code = str(f.get("code") or "?")
        bits = [f"USB {f.get('kind') or ''} {code}".replace("  ", " ")]
        trig = f.get("trigger")
        if (code in ("0xD4", "0xC0", "0x82") and isinstance(trig, int)
                and trig > 0 and trig != last_trig):
            bits.append(f"trigger {trig} ("
                        + ("dark reading at strip start" if trig == 1
                           else "the scan") + ")")
            last_trig = trig
        bits.append(f"ICOM {f.get('icom')} {_icom_words(f.get('icom'))}")
        if isinstance(f.get("bytes"), int) and f.get("bytes") >= 0 \
                and f.get("asked"):
            bits.append(f"{f.get('bytes')}/{f.get('asked')} bytes")
        bits.append(f"{f.get('took_ms')} of {f.get('tout_ms')} ms")
        parts.append(("" if k == 0 else "then ") + f"{name} failed: "
                     + ", ".join(bits))
    try:
        more = int(ev.get("usb_failures") or 0) - len(usb[:2])
    except (TypeError, ValueError):
        more = 0
    if more > 0:
        parts.append(f"+{more} more")
    if not usb and str(ev.get("usb_step") or "") == "none":
        parts.append("no failed USB transfer seen")
    light = ev.get("light")
    if light:
        ms = ev.get("light_to_trigger_ms")
        # The helper gives trigger 1's time minus the light's: negative when
        # the light was sent after the reading's first trigger.
        if not isinstance(ms, int) or isinstance(ms, bool):
            when = ""
        elif ms > 0:
            when = f" {ms} ms before trigger 1"
        elif ms < 0:
            when = f" {-ms} ms after trigger 1"
        else:
            when = " at trigger 1"
        parts.append(f"light {light}{when}")
    drv = str(ev.get("driver") or "").strip()
    code = str(ev.get("inst_code") or "").strip()
    if drv or code:
        parts.append(" ".join(x for x in ("driver", code, drv) if x))
    return "; ".join(parts)


#: The ICOM bits a transfer that merely ran out of time may carry
#: (native/instlib/icoms.h): timed out, plus "short" or "cancelled", which the
#: USB layers add to a timed-out transfer they had to cancel.
_ICOM_TIMEOUT = 0x004000
_ICOM_TIMEOUT_COMPANIONS = 0x004000 | 0x008000 | 0x010000


def coms_failure_is_timeout(ev: dict) -> bool:
    """True when the engine's coms event is a USB TIMEOUT, not a broken link
    (4.3.116, issue 226).

    The helper's USB watch (chromiq_usbwatch.c) gives the ICOM code of every
    failed transfer. A device that vanished, a pulled cable or a driver error
    fails with a USB read / write or system error (ICOM_USBR, ICOM_USBW,
    ICOM_SYS: usbio_w0.c, usbio_ox.c, usbio_lx.c); a transfer the instrument
    simply did not answer in time carries ICOM_TO alone. A tester's i1Pro 2
    (Windows) timed out on the measurement data read about one strip in three
    while its other transfers went on, and a plain Retry read the strip every
    time. So: every failed transfer the event names timed out, and none had
    any other error. Nothing named (an older helper, "no failed USB transfer
    seen") is not a timeout: the window then says what it always said."""
    usb = ev.get("usb") if isinstance(ev.get("usb"), list) else []
    usb = [f for f in usb if isinstance(f, dict)]
    if not usb:
        return False
    # The helper lists at most CQ_UW_KEEP (4) failed transfers and counts
    # all of them in usb_failures (chromiq_usbwatch.c). A failure that is
    # counted but not listed may be a USB error: not a timeout (review L1).
    total = ev.get("usb_failures")
    if not isinstance(total, int) or isinstance(total, bool) \
            or total > len(usb):
        return False
    for f in usb:
        try:
            n = int(str(f.get("icom")), 16)
        except (TypeError, ValueError):
            return False
        if not n & _ICOM_TIMEOUT or n & ~_ICOM_TIMEOUT_COMPANIONS:
            return False
    return True


def _instrument_text(raw: object) -> str:
    """An instrument-supplied instruction, or ``""`` when it isn't real text.

    chartread's calibration call fills a "condition identifier" buffer that is
    only meaningful for some conditions — stock Argyll prints it solely for
    ``inst_calc_message``. The engine helper serialises it either way, so for a
    condition that carries no identifier the buffer is whatever was on the stack:
    a real ColorMunki asking for its calibration position sends
    ``"4k2\\ufffd\\u0001"``. Showing that to someone is worse than showing
    nothing, so anything that doesn't look like a human sentence is dropped and
    the dialog falls back to its own wording.
    """
    text = str(raw or "").strip()
    if len(text) < 4:                       # too short to be an instruction
        return ""
    if "�" in text:                    # arrived as undecodable bytes
        return ""
    if any(ch != "\n" and ch != "\t" and not ch.isprintable() for ch in text):
        return ""
    if not any(ch.isalpha() for ch in text):
        return ""
    return text


# Automatic calibration retries (mavtop). An ageing bus-powered instrument can
# fail its calibration simply because the lamp strike browses out the USB rail,
# then succeed moments later — retrying costs seconds and often gets the user
# through. Also load-bearing: the engine BLOCKS waiting for an answer after a
# failed calibration, so something must always reply or the run deadlocks.
CAL_AUTO_RETRIES = 3            # attempts after the first = 4 tries in total
CAL_RETRY_PAUSE_MS = 2000       # let a sagging USB rail recover before retrying
CAL_AUTO_RETRIES_MAX = 20       # ceiling on the user-set count, so it can't loop


def _condition_end_reasons() -> "dict[str, str]":
    """Why the i1Pro 3 Beta's other two conditions end for a sitting, as the
    Measure log says it (``MeasureManager._on_conditions_event``)."""
    from core.i18n import tr
    return {
        "mode": tr(
            "they are kept only when strips or single patches are "
            "measured by hand"),
        "filter": tr(
            "the polarising filter (M3) is measured on its own"),
        "resume": tr(
            "this measurement was started without them, or changed "
            "since, so the readings already made have no M0, M1 and M2 "
            "to continue"),
        "record": tr(
            "the instrument did not give all three for a reading"),
        "write": tr("they could not be saved"),
        "memory": tr("there was not enough memory"),
        "files": tr("there is no folder to save them in"),
    }


@dataclass
class MeasureParams:
    ti1_path: Path
    instrument: str = "1"
    disable_bidir: bool = False
    force_bidir: bool = False
    suppress_warnings: bool = True      # -S: the unexpected colour question (stock: both)
    #: 4.3.129: ask when another strip of the chart fits the reading clearly better. Only
    #: ChromIQ's own reading helper knows it apart from -S (``--wrong-strip``).
    wrong_strip_check: bool = True
    disable_initial_cal: bool = False
    patch_by_patch: bool = False
    high_res: bool = False
    resume: bool = False
    extra_args: str = ""
    # ChromIQ chart-reading engine (#126). When set, `engine_helper` is the
    # absolute path of the chromiq-chartread binary and chartread's console
    # is replaced by the JSON event/command protocol. Patch-by-patch mode
    # always uses stock chartread (the engine covers strip reading only).
    engine_helper: Path | None = None
    # Dev/testing: replay script path — no instrument needed.
    engine_replay: Path | None = None
    # Opt-in misalignment safety net (#50): pass --safenet to the helper so it
    # warns when a strip would fit dramatically better shifted by a patch.
    engine_safenet: bool = False
    # Opt-in (Settings → Beta): let the engine drive XY (SpectroScan) and chart
    # (i1iSis/DTP70) reading too. Off by default → those modes fall back to
    # stock chartread. Passed as --xychart.
    engine_xy_chart: bool = False
    #: Preferences > Beta, the X-Rite i1Pro 2's indicator lights (2026-11-13):
    #: pass --i1pro2-lights, and only to a helper that says it knows the flag
    #: (``helper_caps``). Off: the command line is exactly the one it was.
    engine_i1pro2_lights: bool = False
    #: ...and its two choices (2026-11-13; the i1Pro 3 too since 2026-11-14): result signals
    #: (--lights-signals) and the lights left on during a reading
    #: (--lights-during-reading). Passed only with --i1pro2-lights and only to
    #: a helper whose caps name them; both off = exactly 4.3.33's command line.
    engine_lights_signals: bool = False
    engine_lights_during_reading: bool = False
    #: ...and (4.3.52) the i1Pro 2's quiet time before a reading, in seconds
    #: (Preferences > Beta, 0 to 10). Passed as --lights-quiet-ms only when it
    #: is not 4.3.37's 2.1 s, with --i1pro2-lights, and only to a helper whose
    #: caps name "lights_quiet": at 2.1 s the command line stays as it was.
    engine_lights_quiet_s: float = LIGHTS_QUIET_DEFAULT_S
    #: ...and (4.3.130, opt-in, off): red at once after a refused first pass of
    #: an i1Pro 2 dual scan. Passed as --lights-red-at-once only together with
    #: --lights-signals and the dual scan, to a helper whose caps name the short
    #: red (i1pro2_red_short, 4.3.131; an older one would send 4.3.130's).
    engine_lights_red_at_once: bool = False
    #: ...and (4.3.53) every wait around a reading, in ms, by name
    #: (core/instrument_waits.py: lights_quiet, blue_quiet, blue_after,
    #: lamp_off); None = the table's defaults. Passed to a helper whose caps
    #: name "instrument_waits", every wait that applies, also at its default.
    engine_waits_ms: "dict | None" = None
    #: Preferences > Beta, the ruler check (2026-11-14; stage 1, check only):
    #: pass --ruler, and only to a helper whose caps name "ruler_check". Off:
    #: the command line is exactly the one it was.
    engine_ruler_check: bool = False
    #: Preferences > Beta, the margin tolerance (2026-11-16): passed only
    #: together with --ruler (it needs the ruler's record).
    engine_margin_tolerance: bool = False
    #: "X-Rite i1Pro 3 and i1Pro 2: keep M0, M1 and M2" (Beta): the run's conditions/
    #: folder, or None (off, or not a profiling run): no --condition-dir.
    engine_condition_dir: "Path | None" = None
    #: The X-Rite i1Pro 2 dual scan (Preferences > Measurement, 2026-11-18): the
    #: engine's --dual-* arguments (`workflow.dual_scan.session.Plan.args`),
    #: passed only beside --condition-dir and only to a helper whose caps
    #: name both dual words. Empty: the command line is exactly the one it was.
    engine_dual_args: "list[str] | None" = None
    #: Preferences ▸ Measurement ▸ "Pause after each page so I can check it"
    #: (jctay, forum 149802; Basti 2026-10-23). Off by default. Engine strip
    #: reading only: the manager asks the engine to hold after a strip
    #: (``hold_after``) and the Measure tab decides whether that is a pause.
    page_pause: bool = False
    #: Instrument button shortcuts (Basti, 2026-10-25): the engine's
    #: ``--gestures <ms>:<counts>``, from `workflow.button_gestures.
    #: engine_args`. Empty when the option is off, which starts the engine
    #: with exactly the command line it had before.
    gesture_args: list = field(default_factory=list)
    # How many times to retry a failed calibration automatically before giving
    # up (mavtop's i1Pro1 lamp can need several strikes to burn in). Falls back
    # to CAL_AUTO_RETRIES when the caller doesn't set it.
    cal_auto_retries: int | None = None
    #: This chart names an instrument that stock ArgyllCMS chartread REFUSES
    #: outright (#159, the CR30: `inst_enum()` returns `instUnknown`, so it
    #: errors with "Unrecognised chart target instrument" before the first
    #: patch). Every engine→stock fallback below is therefore guaranteed to
    #: fail, and it fails with a more confusing message than the one the user
    #: already had. Set by the tab from the CHART, never from a preference or a
    #: connected device — see `TabMeasure._chart_is_cr30`.
    stock_reader_cannot_read: bool = False
    #: ChromIQ supplies the readings itself over its own transport, so the
    #: helper opens NO instrument and takes its values from the JSON command
    #: channel (#159, the CR30). Sent as `-xx` — XYZ, because `workflow/cr30`
    #: produces XYZ and `-xl` would make the helper run icmLab2XYZ over a
    #: conversion ChromIQ had already done.
    external_values: bool = False
    #: Why stock ArgyllCMS chartread cannot read THIS chart, when ChromIQ's
    #: engine can: a sheet printed with ChromIQ's labels from before
    #: 4.3.3-beta.7 (Knut, #182 5965589190 Q2). Set by the tab from its
    #: pre-check; every fallback to stock chartread is withheld.
    stock_cannot_read_chart: str = ""
    #: 4.3.94 (crismi2 #129, re-review R1): the first patch name with a space
    #: in it, when the chart has one. Such a chart is started by hand only
    #: patch by patch with the engine (M-CHART-NAMES-SPACED-HAND), because
    #: ArgyllCMS chartread could file the readings under the wrong patches;
    #: so when the engine stops, none of the three fallbacks to stock
    #: chartread is made (M-CHART-NAMES-SPACED-ENDED). Set by the tab.
    stock_cannot_follow_names: str = ""


def _labels_or_default(cl):
    if cl is None:
        from workflow.layout_engine.labels import ChartLabels
        cl = ChartLabels()
    return cl


def _strip_name_of(cl, text: str) -> str:
    """The strip a reader's announcement names, as the chart labels it.

    A strip label stands for itself; a whole location ("A12", "12C") stands
    for its strip (#182 5965589190: strips may be numbered). Anything else
    falls back to the letters in it, which is what this read before."""
    text = str(text or "").strip()
    cl = _labels_or_default(cl)
    i = cl.strip_index(text)
    if i >= 0:
        return cl.strip(i) or text
    sp = cl.split(text)
    if sp is not None:
        return cl.strip(sp[0]) or ""
    return "".join(c for c in text if c.isalpha()).upper()


def _strip_order_of(cl, label: str) -> int:
    """Where a strip label sits on the chart, for "forward or back"."""
    i = _labels_or_default(cl).strip_index(str(label or "").strip())
    if i >= 0:
        return i
    letters = "".join(c for c in str(label or "") if c.isalpha())
    return letter_to_idx(letters) if letters else -1


def _keeps_the_computer_awake(start):
    """Keep the computer awake for as long as a measurement session runs
    (Basti, #182 6015495063; ``core/keep_awake.py``).

    Wraps ``MeasureManager.start``: held when the session starts, released by
    the session's own finish, which every ending reaches (done, failed,
    stopped, refused, a reader that never started: ``ArgyllRunner`` calls
    ``on_finish`` for each), and by a start that raises.

    RELEASED BEFORE THE CALLER'S FINISH RUNS, not after it (beta-12 review).
    The Measure tab's finish opens its end-of-measurement windows with
    ``exec()`` (no instrument, instrument disconnected, the closing summary),
    and a hold released only after them would keep the display and the Mac
    awake for as long as such a window waits, all night for a user who walked
    away from a failed read. A finish that starts the next session at once
    holds again in that start. The app quitting ends it too (atexit, and on macOS
    caffeinate's ``-w`` on ChromIQ's pid). A decorator, so the session's own
    code (and the tests that read it) stay exactly as they were.
    """
    import functools

    @functools.wraps(start)
    def wrapper(self, params, on_line, on_finish):
        from core import keep_awake as _ka
        guard = _ka.keep_awake
        guard.hold()

        def _finish_and_let_sleep(code: int, _outer=on_finish) -> None:
            guard.release()
            _outer(code)

        try:
            return start(self, params, on_line, _finish_and_let_sleep)
        except BaseException:
            guard.release()
            raise
    return wrapper


#: 4.3.115 (issue 226): the factory-table values a refused dual calibration
#: carries, and their app-log line: ``workflow.chartread_engine`` (shared with
#: the i1iO table's reader since the review of 2026-12-18)
from workflow.chartread_engine import (  # noqa: E402
    DUAL_TABLE_KEYS as _DUAL_TABLE_KEYS,
    log_dual_factory_tables as _log_dual_factory_tables,
)


class MeasureManager(QObject):
    #: 4.3.52: the i1Pro 2's quiet time in use, ms (set at every Start)
    _lights_quiet_ms = LIGHTS_QUIET_DEFAULT_MS
    _waits_ms = None      # 4.3.53: the waits passed (ms by name), None = none
    stripe_changed         = pyqtSignal(str)  # emits strip ID string e.g. "A01"
    all_stripes_done       = pyqtSignal()    # emitted when chartread reports all rows read
    # Emitted when the instrument asks to be calibrated, carrying what it
    # actually asked for: (condition, the instrument's own instruction, optional).
    # The engine reports all three; stock chartread only has the bare prompt, so
    # it sends ("", "", False) and the dialog falls back to its own wording.
    calibration_prompt     = pyqtSignal(str, str, bool)
    #: The ORIGINAL chartread only: the calibration its window asked for did
    #: not succeed and chartread waits to try again (what it reported).
    calibration_wanted_again = pyqtSignal(str)
    # The engine could not use the instrument, so the run was restarted on stock
    # ArgyllCMS chartread. Carries the reason, for the log/status line.
    engine_fell_back       = pyqtSignal(str)
    # Like engine_fell_back, but the engine had ALREADY measured part of the
    # chart when it failed (#134): the run continues on stock chartread
    # RESUMING from the autosaved .ti3 (-r), so nothing measured is lost.
    # Carries the reason, for a reassuring status line.
    engine_fell_back_resumed = pyqtSignal(str)
    # #159: the engine run failed AND the chart names an instrument stock
    # ArgyllCMS chartread refuses outright, so there is no fallback to make.
    # The run ends here; this carries the reason so the tab can say the ONE
    # true thing instead of promising a rescue that cannot happen.
    engine_fallback_refused = pyqtSignal(str)
    # Forum report, 2026-10-03: the chart's locations do not fit its own strip
    # and patch patterns, so NO reader can measure it (stock chartread parses
    # them exactly as the engine does). Raised from the engine's typed
    # `{"event":"error","kind":"chart_unreadable"}`; carries the detail. Every
    # fallback to stock chartread is withheld for this reason, and only this.
    chart_unreadable = pyqtSignal(str)
    # A sheet only the engine can read (stock_cannot_read_chart) ended its
    # engine run with an error; there is no second reader. Carries the reason.
    legacy_chart_read_ended = pyqtSignal(str)
    # A chart with spaced patch names (stock_cannot_follow_names) ended its
    # engine run with an error; stock chartread is never tried on it.
    # Carries (the first spaced name, the reason).
    spaced_names_read_ended = pyqtSignal(str, str)
    # A failed calibration is being retried automatically: (attempt, of_total).
    calibration_retrying   = pyqtSignal(int, int)
    calibration_done       = pyqtSignal()    # emitted when instrument calibration completes
    # Every typed (JSON) event the engine helper prints, carrying its kind.
    # The tab's no-response watchdog counts it as an answer: the helper
    # answers a calibration with events only (cal_done, dual_calibration),
    # never with a prose line, so a watchdog reset by prose alone warned
    # "No response from chartread" 12 s after every successful calibration
    # (seen 8 times in a tester's logs, 4.3.58).
    engine_event_seen      = pyqtSignal(str)
    # A calibration the USER asked for (K or the Calibrate button), engine
    # only: the instrument asks to be placed, carrying the same three values
    # as calibration_prompt. A separate signal, because its window differs in
    # what Cancel does (it keeps measuring), and in its sound (none).
    calibration_requested_prompt = pyqtSignal(str, str, bool)
    # …and how it ended, once per request: (result, damaged, detail,
    # prompted). result is "done", "cancelled", "failed" or "unavailable";
    # damaged means reading is locked until a calibration succeeds.
    calibration_request_result = pyqtSignal(str, bool, str, bool)
    # The request could not go out yet (a swipe or a question was in
    # progress); it runs at the next strip or patch prompt.
    calibration_request_held = pyqtSignal()
    strip_error            = pyqtSignal(str) # emitted on strip read failure; carries the reason string
    #: B1 (Basti, 2026-10-21): the instrument's button was pressed while the
    #: engine waited at the misread prompt ({"event":"switch"}). The engine
    #: reports it only there; the Strip Read Failed window decides whether it
    #: is its Retry. See also :attr:`misread_button_retry`.
    instrument_button      = pyqtSignal()
    #: The pause between pages (jctay 149802, Basti 2026-10-23): the engine
    #: read and accepted *strip* and is holding before the next one, as it was
    #: asked to (``hold_after``). (strip, the instrument's button can answer).
    #: The tab decides whether this is a pause; if not it resumes at once.
    engine_held            = pyqtSignal(str, bool)
    #: ...and the engine has left the hold: it offered a strip again.
    engine_released        = pyqtSignal()
    #: The instrument's button was pressed while the reader holds for a window
    #: that is open: nothing was read, and the tab says so there.
    press_behind_window    = pyqtSignal()
    #: Instrument button shortcuts (Basti, 2026-10-25): the engine recognised
    #: a double or triple press of the instrument's button. Carries the
    #: engine's event: presses, gaps_ms, where ("strip"/"patch": it holds at
    #: that strip or patch and waits for a command; "prompt": at the Strip
    #: Read Failed prompt; "held": in a hold). Never during a scan, a
    #: calibration, or while a window that finishes the measurement is open.
    instrument_gesture     = pyqtSignal(dict)
    #: ...and the reader has moved because of one: (presses, action, unit,
    #: the strip or patch it is on now), for the status line.
    gesture_moved          = pyqtSignal(int, str, str, str)
    #: The engine left the hold it made after a shortcut (it offered a strip
    #: or patch again, for whatever reason).
    gesture_released       = pyqtSignal()
    #: True only while strip_error is being delivered for an engine misread
    #: whose instrument can answer it with its button ("button_retry").
    misread_button_retry: bool = False
    #: 4.3.149: in the same moment, why the ruler says the strip was refused
    #: (`workflow.strip_reasons.refusal`), or None.
    misread_refusal: "dict | None" = None
    #: 4.3.149: the ruler record of the reading just made, until the next strip.
    _strip_look: "dict | None" = None
    #: 4.3.36: the technical line of the last engine communication failure
    #: (`coms_failure_detail`), "" when it said nothing more. The Strip Read
    #: Failed window shows it as M-STRIP-FAILED-COMS-DETAIL.
    last_coms_detail: str = ""
    #: 4.3.116 (issue 226): the last engine communication failure was a USB
    #: timeout with no other error (`coms_failure_is_timeout`): the Strip Read
    #: Failed window then asks for Retry, not for a reconnect.
    last_coms_timeout: bool = False
    #: The pause between pages, per session (see :meth:`start`).
    _page_pause_on: bool = False
    _engine_holds: bool = False
    _engine_held: "dict | None" = None
    #: The hold while a window about the measurement is open
    #: (``{"cmd":"hold"}``, see :meth:`hold_for_window`): None, ``"wanted"``
    #: (to be sent at the strip menu) or ``"asked"`` (sent).
    _engine_holds_here: bool = False
    #: ...and at the patch menu too, patch by patch (agent 33, 2026-10-23).
    _engine_holds_here_patch: bool = False
    _window_hold: "str | None" = None
    _window_hold_mark: int = 0
    #: How many open windows want the hold (one can lead to the next: Strip
    #: Read Quickly, then All Strips Read). The last one to close lets go.
    _window_hold_depth: int = 0
    #: A hold went out since the last scan: the strip offered again after it
    #: is the same offer, nothing was read (`_is_a_reoffer`).
    _held_since_scan: bool = False
    _offered_now: str = ""
    #: Menus on their way: the one after a read, the one after a resume.
    _menus_owed: int = 0
    #: The strip the engine was asked to hold after (the pause between pages).
    _hold_after_for: str = ""
    #: The last command whose strip or patch menu has not come back yet
    #: ({"target", "skip"}). The engine keeps ONE waiting command, so a hold
    #: is never written while one may still be waiting there.
    _cmd_in_flight: "dict | None" = None
    #: Button shortcuts: the engine announced them for this session
    #: ({"event":"gestures","active":true}), and the strip or patch it holds
    #: at after one ({"where", "label"}), until it offers one again.
    gestures_active: bool = False
    gesture_unit: str = "strip"
    #: The i1Pro 2 lights (Beta): the engine said this session uses them,
    #: and whether a light request failed in it (said once, not twice).
    lights_active: bool = False
    _lights_failed: bool = False
    #: 4.3.130, the opt-in red at once: being written / its closing press is due
    _red_at_once_writing: bool = False
    _red_at_once_waits: bool = False
    _lights_option: bool = False
    _lights_marker_live: bool = False
    #: The result signals (2026-11-13): the number of the strip whose result
    #: the engine is waiting for ({"event":"lights_owed"}), None when none is.
    _lights_owed_n: "int | None" = None
    _gesture_held: "dict | None" = None
    _gesture_moving: "dict | None" = None
    _in_strip_ready: bool = False
    instrument_disconnected = pyqtSignal()   # emitted on USB communication failure
    device_busy             = pyqtSignal()   # emitted when instrument is held by another process
    no_instrument           = pyqtSignal()     # emitted when no instrument is detected at startup
    wrong_strip             = pyqtSignal(str, str)  # (read_strip, expected_strip)
    unexpected_response     = pyqtSignal(str)       # carries the DeltaE value string
    # #50 safety net: (strip, offset, base_de_str, best_de_str)
    strip_misaligned        = pyqtSignal(str, int, str, str)
    # Forum post 149786: part of a strip read one patch out, the rest in step,
    # which the engine's whole-strip net cannot see (workflow/slipped_strip);
    # also a whole strip the net missed, and a strip filed back to front
    # (agent 14's review, 4.3.10). One dict, `_check_part_of_strip_slipped`:
    # {"strip", "offset", "reversed", "whole", "first", "last", "lead",
    #  "lead_paper", "base", "best"} (base/best: mean ΔE00, floats).
    strip_partly_misaligned = pyqtSignal(dict)
    sensor_wrong_position   = pyqtSignal()          # emitted when instrument is in calibration position during scan
    usb_claimed_by_vm       = pyqtSignal()          # emitted when USB device is held exclusively by a VM

    # A. Mid-measurement recovery prompts
    strip_interrupted          = pyqtSignal()       # chartread reports the strip read was interrupted by user
    unread_confirm             = pyqtSignal(str)    # user pressed 'd' with unread patches; carries "id, loc"
    generic_instrument_error   = pyqtSignal(str, str)  # (friendly_msg, technical_detail) from ierror()

    # B. Startup / config failures (terminal — chartread exits)
    coms_init_failed           = pyqtSignal(str)    # serial/USB init failed
    inst_init_failed           = pyqtSignal(str)    # init_inst() failed
    #: 4.3.117 (issue 226): the instrument opened, but its calibration failed
    #: and the run ends (the automatic retries used up, or none allowed).
    #: (the instrument's reason, the number of attempts made). Not
    #: inst_init_failed: that window says the instrument could not be opened
    #: and asks for a replug, which is the wrong cause and the wrong advice.
    calibration_failed         = pyqtSignal(str, int)
    instrument_wrong_type      = pyqtSignal(str)    # instrument can't do reflection/transmission/emissive as needed
    ccmx_load_failed           = pyqtSignal(str)    # CCMX/CCSS load failed
    mode_set_failed            = pyqtSignal(str)    # setting instrument mode failed
    filter_refused             = pyqtSignal(str)    # -F refused (M-FILTER-REFUSED)
    # The X-Rite i1Pro 2 dual scan (Preferences > Measurement, 2026-11-18): the
    # engine's own events, as it emits them (chromiq_dualdev.c,
    # chromiq_chartread.c); never a reading, only what the tab says.
    dual_session               = pyqtSignal(dict)   # conditions active, dual
    dual_ended                 = pyqtSignal(str)    # conditions inactive, why dual_*
    dual_calibration           = pyqtSignal(dict)   # after every calibration
    dual_pass                  = pyqtSignal(dict)   # pass 2 of 2 is due
    dual_pass_result           = pyqtSignal(dict)   # a pass's verdict
    dual_start_refused         = pyqtSignal(str)    # mixed_scan_kind / mixed_factor
    dual_pass_held             = pyqtSignal(str)    # a move held while pass 2 is due (strip)
    # 4.3.72 (helper 2026-11-29a): a Stop or an End measurement during that
    # wait is kept until the press that closes the instrument's ruler stream
    dual_press_to_end          = pyqtSignal(dict)   # the press is wanted first
    dual_end_without_press     = pyqtSignal(dict)   # none came: unplug and plug in again
    dual_strip_m0              = pyqtSignal(dict)   # 2026-12-28: "keep M0 only" was taken for a strip
    dual_red_replug            = pyqtSignal(dict)   # 4.3.130: the opt-in red's safety net ended it

    # B-status. Non-blocking informational messages
    info_message               = pyqtSignal(str, str)  # (category, text)
    #: Save and stop on the ORIGINAL chartread cannot go on by itself:
    #: "calibration" (it wants one first), "unfinished" (no end in sight) or
    #: "sheets" (it writes only after the last sheet of an XY table).
    save_needs_you             = pyqtSignal(str)

    # D. Spot / XY mode (defensive coverage — won't fire in strip mode)
    xy_place_sheet             = pyqtSignal(int, int)  # (sheet_n, total_sheets)
    xy_locate                  = pyqtSignal(str)       # the patch to bring the table's sight over
    spot_ready                 = pyqtSignal(str)       # patch id
    abort_confirm              = pyqtSignal()

    # E. ChromIQ chart-reading engine (#126) — only fire when the engine is
    # active; the stock chartread path never emits them.
    session_map                = pyqtSignal(list)      # [{strip, sheet, read, verifiable}, …]
    strip_measured             = pyqtSignal(dict)      # full strip_read event payload
    #: the instrument fired — the swipe begins now (#131). In strip mode the
    #: instrument hands back the whole strip at once, so this and strip_measured
    #: are the only two moments from which reading pace can be judged at all.
    scan_started               = pyqtSignal()
    #: the instrument is ready and sampling: the moment Argyll beeps, about
    #: 0.7 s after the button on an i1Pro (200 ms + 0.5 s lamp warm-up). A
    #: strip is timed from here (Knut, #202 5943245399); scan_started stays
    #: the fallback for a device that never sends it.
    scan_ready                 = pyqtSignal()
    #: the model the instrument reported when it was opened, e.g.
    #: "X-Rite i1 Pro2" — Argyll distinguishes the i1Pro generations, which a
    #: chart's TARGET_INSTRUMENT does not (#131 Phase 2)
    instrument_detected        = pyqtSignal(str)
    #: 4.3.118 (issue 226): the engine began a session and the instrument has
    #: not opened within OPEN_WAIT_MS (seconds waited so far). The tab asks
    #: Keep Waiting (`keep_waiting_for_instrument`) or Stop (`abort`).
    instrument_no_answer       = pyqtSignal(int)
    #: 4.3.118: the wait above is over (the instrument answered, or the read
    #: ended): a "does not answer" window still open closes by itself
    instrument_open_settled    = pyqtSignal()
    readings_saved             = pyqtSignal(str, int)  # (.ti3 path, patches on disk)
    #: The engine's automatic save failed (M3): (.ti3 path, kept temp, code).
    #: The next save that works emits `readings_saved` again.
    autosave_failed            = pyqtSignal(str, str, str)
    # Engine spot (patch-by-patch) mode: the patch to read next, and a patch's
    # measured result — the single-patch analogues of stripe_changed/strip_measured.
    patch_ready                = pyqtSignal(dict)      # {id, loc, read, all_done, exyz}
    patch_measured             = pyqtSignal(dict)      # {id, loc, xyz, exyz, de}
    # XY/chart modes read many patches at once: {patches:[…]} — whole chart or
    # one XY sheet. `chart_reading` announces an autonomous chart read is running.
    chart_measured             = pyqtSignal(dict)      # {patches:[…]}
    chart_reading              = pyqtSignal()          # autonomous whole-chart read started
    #: Knut, #182 5958921500: after a read, the next strip/patch and the
    #: nearest unread one differ and nobody has said which to take yet.
    #: (patches still unread, "strip" | "patch"). See _after_a_read.
    unread_choice_wanted       = pyqtSignal(int, str)
    #: #182 (Knut 5963903650 Q5): the strip just read (as the engine filed
    #: it) looks like a strip already measured — (strip, like). See
    #: workflow/strip_read_twice.py and _check_read_twice.
    strip_read_twice           = pyqtSignal(str, str)
    #: "I read strip B" (Knut, #182 6102031563): the engine has moved the
    #: reading it filed under another strip onto B. The event has the shape
    #: of a strip_read for B (its patches under B's locations, with B's
    #: expected colours), so it is judged as a reading of B. See
    #: answer_read_twice.
    strip_filed_as             = pyqtSignal(dict)
    #: R2 (4.3.39): "Turn this strip round", carried out by the engine
    #: ({"cmd":"turn"}): the strip's readings in the reverse order, in the
    #: shape of a strip_read of that strip (its locations, its expected
    #: colours), judged again as such. See turn_strip.
    strip_turned               = pyqtSignal(dict)
    #: Basti, 2026-10-21: "I read strip B" was meant to give the strip the
    #: reading came off its earlier reading back (earlier_reading_comes_back),
    #: and it did not (the engine refused the move, had no earlier reading,
    #: or the measurement ended first). That strip is unread after all: the
    #: tab clears it as after Re-read.
    earlier_reading_lost       = pyqtSignal(str)
    #: Stock ArgyllCMS chartread read a strip (``{"strip", "patches": [{"loc"}]}``,
    #: every location of that strip in the chart) or one patch (``{"loc"}``).
    #: It reports no values, only that the read was accepted, and chartread
    #: always reads a strip whole, a resumed one too. Without these the
    #: progress and the unread count stayed at the session's start on stock
    #: chartread, so every fresh chart ended on "N patches still have no
    #: reading" (4.3.5 beta 7).
    stock_strip_read           = pyqtSignal(dict)
    stock_patch_read           = pyqtSignal(dict)

    def __init__(self, runner: "ArgyllRunner", parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._runner         = runner
        self._is_resume:     bool = False
        #: whether a strip has been read in THIS session. On a resume the chart
        #: is already complete, so chartread reports "all done" the moment it
        #: offers the strip menu — and the completion window came up before the
        #: user had re-read anything (Knut, #131 2026-07-27).
        self._read_something: bool = False
        #: How many patches this session has read — see readings_this_session.
        self._readings_count: int = 0
        self._spot_mode: bool = False
        #: whether every strip already held a reading when the session opened.
        self._chart_was_complete: bool = False
        #: Strips read during THIS session, and the chart's full strip list, so
        #: a complete re-measurement can be told from a single-strip touch-up.
        #: Defaulted here as well as per run: the manager is driven directly by
        #: tests (and by the stock path) without going through `start`.
        self._strips_read_this_session: set = set()
        self._session_strips: list = []
        #: Every strip already counted as read when the session opened (a
        #: resume of a chart whose gaps are single patches) — see
        #: :meth:`patches_left_is_news`.
        self._strips_all_read_at_start: bool = False
        self._guided_strips: list[str] = []
        self._guided_menu_pending: bool = False
        self._guided_idx:    int  = 0
        # "disabled" until strips are actually given: everywhere else the rule
        # is "idle if there are strips, else disabled", and an "idle" default
        # with no strips would index an empty list on the first strip event.
        self._guided_state:  str  = "disabled"   # | "idle" | "navigating" | "waiting"
        #: #211: True when `_guided_strips` holds PATCH locations, for guided
        #: refinement in patch-by-patch mode (`set_guided_patches`).
        self._guided_by_patch: bool = False
        self._guided_on_line: "Callable[[str], None] | None" = None
        # Queued key dispatched once chartread returns to the strip menu after
        # a misread retry — see send_post_retry_key().
        self._pending_post_retry_key: str | None = None
        #: The strip the engine has just reported read, until its menu comes
        #: back — see _after_a_read. Any command sent in between (a
        #: window's "read it again", a click on another strip, guided
        #: refinement) clears it, because then the next strip has been chosen.
        self._just_read_strip: str | None = None
        #: The decision after a read, held while a question window is open or
        #: while the user is being asked which way to go — see _after_a_read.
        self._held_after_read: "dict | None" = None
        #: The patch the engine has just reported read (patch-by-patch), until
        #: the spot_ready that follows it. The same rule as _just_read_strip.
        self._just_read_patch: str | None = None
        #: The user's answer to M-UNREAD-NEXT-OR-JUMP-*: "next" or "unread",
        #: or None until asked. Kept for the whole measurement (Knut, #182
        #: 5958921500: "the behaviour chosen by the user is continued until
        #: the measurement is stopped") and reset only by start().
        self._unread_policy: str | None = None
        #: The live "strip read twice" check (#182, Knut 5963903650 Q5): every
        #: strip measured so far as L*a*b* in strip order, the chart's design
        #: (device) values per strip, the question waiting to be asked as
        #: (strip, like), and whether the engine's own wrong-strip prompt
        #: already asked about the read in progress.
        self._measured_strips: dict = {}
        self._design_strips: dict = {}
        #: The chart's expected XYZ per strip, in strip order, and its
        #: brightest expected colour (the paper), for the shift score of the
        #: misaligned-strip check (`_check_part_of_strip_slipped`, 4.3.50).
        self._design_xyz_rows: dict = {}
        self._design_paper_xyz = None
        #: The questions waiting, oldest first: [(strip, like), ...]. The one
        #: on screen is always the first, and a later read never replaces it
        #: (review of 6de015eb): an instrument reads while a window is open,
        #: so a second alarm waits its turn instead of taking over the answer.
        self._read_twice_pending: "list[tuple[str, str]]" = []
        #: Whether the engine understands {"cmd":"file_as"} (its session_start
        #: says so): "I read strip B" then moves the reading onto B.
        self._engine_files_as: bool = False
        #: file_as answers waiting for the engine's strip menu, as
        #: [(strip, as)] (see answer_read_twice).
        self._held_file_as: "list[tuple[str, str]]" = []
        #: R2 (4.3.39): whether the engine understands {"cmd":"turn"} (its
        #: session_start says "turn"), and the turns waiting for its strip
        #: menu, oldest first.
        self._engine_turns: bool = False
        self._held_turns: "list[str]" = []
        #: R4 (4.3.39): the filter the engine's driver reads through (its
        #: "filter" event), and the model its "instrument" event named.
        self.engine_filter: "str | None" = None
        self._engine_model: str = ""
        #: Basti, 2026-10-21 (Knut's run 1 of 2026-10-20): did the strip have
        #: a VALID reading before its latest swipe? {strip: bool}, learnt at
        #: each strip_read before the read map changes. "I read strip B" then
        #: asks the engine to give that strip its earlier reading back.
        self._had_valid_reading: "dict[str, bool]" = {}
        #: Whether this build of the engine can do that (session_start says
        #: "file_as_keeps_earlier").
        self._engine_keeps_earlier: bool = False
        #: Strips whose earlier reading was asked back from the engine and has
        #: not come back yet (the answer is sent or held).
        self._earlier_back: "set[str]" = set()
        #: Commands sent so far: a held file_as goes out only at a strip menu
        #: where nothing else was sent, because the engine keeps ONE pending
        #: key and a second command would overwrite the first.
        self._commands_sent: int = 0
        #: Strips whose latest reading was asked about and not kept, as
        #: {strip: the strip it looked like}. Such a reading is very likely
        #: ANOTHER strip's (Knut, #182 5969949735: strip B swiped with the
        #: reader on A was filed as A), so it is never compared with again:
        #: comparing with it made the re-read of B, on B, ask "Strip B looks
        #: very like strip A" every time. Cleared when the strip is read
        #: again or the reading is kept.
        self._suspect_strips: "dict[str, str]" = {}
        self._wrong_strip_warned: bool = False
        #: Every chart location in reading order (strip, then place in the
        #: strip), the strip each one is on, the fill-up squares, and the
        #: locations that still have no reading. Built at session_start.
        self._read_order: list = []
        self._loc_strip: dict = {}
        self._padding_locs: set = set()
        self._unread_locs: set = set()
        #: How many patches the reader reads in EVERY strip of this chart, the
        #: padded last one included (session_start); 0 while it is not known.
        self.steps_per_pass: int = 0
        #: Called with a location before every patch goto ChromIQ sends by
        #: itself, so the CR30 bridge knows a jump is outstanding (#159 B.4).
        self._before_goto_patch: "Callable[[str], None] | None" = None
        self._goto_patch_refused: "Callable[[str], None] | None" = None
        #: Asked before moving on by itself: True while a window is asking the
        #: user something (Strip Read Quickly, Strip may be misaligned …), whose
        #: answer may be "read this strip again". Set by the Measure tab.
        self._question_open: "Callable[[], bool] | None" = None
        #: True while the wrong-dial-position window is on screen, so the
        #: two lines chartread prints for it raise one window, not two.
        self._sensor_warning_open: bool = False
        #: Whether this session has seen its first spot_ready yet — the
        #: event that says whether the chart was already complete.
        self._saw_spot_ready: bool = False
        #: True once an ending has been answered, so the second form of the
        #: give-up prompt cannot re-ask about an ending already decided.
        self._ending_already_answered: bool = False
        #: The user chose to stop from a failure window and the key has
        #: gone out. Strip mode may need a second one — see
        #: `mark_stop_requested`.
        self._stop_requested: bool = False
        # True while the helper is blocked on a failure prompt ("Hit Esc or 'q'
        # to give up, any other key to retry"). Whatever we send there is spent
        # as that "any other key", so a navigation command sent while this is
        # True never navigates — it retries. skip_current_strip() branches on
        # it; see that docstring for Knut's log (#131, 2026-07-28).
        self._at_retry_prompt: bool = False
        # True while the reader is blocked on its OWN "Done ? - At least one
        # unread patch (…), Are you sure [y/n]" prompt, raised because the USER
        # pressed 'd'. It is not a retry prompt and it is not the menu: the only
        # key that saves from here is 'y', and every other key returns to the
        # read loop having saved nothing. `send_save_partial_and_quit` has to
        # know, because the sequence it would otherwise send waits for a prompt
        # that has already been printed and will never be printed again.
        self._at_unread_prompt: bool = False
        # Two-step state for "Save and stop" from the misread dialog:
        #   None             — idle
        self._save_partial_state: str | None = None
        # ChromIQ chart-reading engine (#126): True while a --json helper
        # session is running; send_key() then translates keys to commands.
        self._engine_active: bool = False
        # True while the run supplies its own values (chartread -x) rather than
        # opening an instrument. The two are independent: the CR30 is read by
        # ChromIQ and handed to the engine helper, so both are set at once.
        # It decides how a partial read is saved — see save_partial_and_quit().
        self._external_values: bool = False
        # Engine → stock-chartread safety net (#126, mavtop): the instrument
        # failure the engine reported, whether it ever read anything, whether
        # the user stopped it, and whether we already retried once.
        self._engine_fatal: str | None = None
        self._engine_error_prose: "str | None" = None
        self._stock_reader_cannot_read: bool = False
        #: The reason the chart's locations cannot be read by any reader, from
        #: the engine's typed event (forum report, 2026-10-03), or None.
        self._chart_unreadable: "str | None" = None
        self._stock_cannot_read_chart: str = ""
        self._stock_cannot_follow_names: str = ""
        self._engine_progress: bool = False
        self._engine_saw_event: bool = False
        self._engine_fallback_used: bool = False
        self._engine_mode_fallback: bool = False
        self._user_quit: bool = False
        self._cal_auto_retries: int = CAL_AUTO_RETRIES
        self._cal_retries_left: int = CAL_AUTO_RETRIES
        self._reset_requested_calibration()

    def _reset_requested_calibration(self) -> None:
        """Per-session state of the calibration the user asks for (K)."""

        #: The instrument fired and the strip has not come back yet.
        self._scan_in_progress: bool = False
        #: A dual strip's second pass is due (4.3.49, `_dual_pass_holds`).
        self._dual_pass_due: str = ""
        #: 2026-12-31: a dual strip's first pass as the engine compared it with
        #: the chart (event dual_pass_one), until its dual_pass (`_pass_one_doubt`).
        self._pass_one_ev: "dict | None" = None
        #: The dual scan by hand is on and its last calibration can give M1 /
        #: M2, so a strip's first pass is the first of two (4.3.49 review,
        #: S4: a move during that pass is held too).
        self._dual_on: bool = False
        self._dual_cal_ok: bool = False
        #: 4.3.49: the last end of M1 / M2 kept the record ("kept").
        self._dual_end_kept: bool = False
        #: The strip at the last strip prompt ("" patch by patch).
        self._dual_strip_now: str = ""
        #: the strip the ruler's record named since the last scan began
        self._ruler_strip_now: str = ""
        #: A move held during a first pass: said when the UV wait begins.
        self._dual_held_early: str = ""
        #: K was pressed while it could not go out; sent at the next prompt.
        self._cal_request_held: bool = False
        #: A calibrate command is out and its cal_result has not come back.
        self._cal_request_pending: bool = False
        #: A requested calibration FAILED: the helper reads nothing until one
        #: succeeds (the instrument may hold a calibration measured off its
        #: tile). Cleared by a successful one.
        self._cal_locked: bool = False
        #: Any request this session. Both stock fallbacks stand down for it:
        #: a session in which the user calibrated is never silently restarted
        #: on stock chartread (the brief: "never falls back to stock").
        self._cal_request_used: bool = False
        #: The next strip_ready is the same strip re-offered after a
        #: calibration, not news (see the strip_ready branch).
        self._rearmed_after_calibration: bool = False
        #: The reader has offered a strip or a patch this session, so its read
        #: loop (the only place a request is acted on) is running.
        self._saw_reader_prompt: bool = False
        #: XY / chart mode: the whole-sheet loop, which a requested
        #: calibration must never reach (challenge 1g). Learned from the
        #: reader's own events, NOT from --xychart, which a strip reader is
        #: given too when "Also read the SpectroScan with the engine" is on.
        self._whole_sheet: bool = False

    # ------------------------------------------------------------------

    def _chart_labels(self):
        """The strip and patch labels of the chart being read (see
        `workflow.layout_engine.labels`): letters or numbers on either side,
        as ArgyllCMS allows, or ChromIQ's old rule on a chart printed with it."""
        return _labels_or_default(getattr(self, "_labels", None))

    def _strip_name(self, text: str) -> str:
        return _strip_name_of(getattr(self, "_labels", None), text)

    def _strip_order(self, label: str) -> int:
        return _strip_order_of(getattr(self, "_labels", None), label)

    @_keeps_the_computer_awake
    def start(
        self,
        params: MeasureParams,
        on_line: Callable[[str], None],
        on_finish: Callable[[int], None],
    ) -> None:
        args = self._build_args(params)
        #: 4.3.59: a -H read; the wavelength log line says its offset is not recorded
        self._high_res = bool(getattr(params, "high_res", False))
        # M2 (Knut's missing i1Pro 2 ready beep): the beep is the macOS system
        # alert, so log how its volume and device were set. One background
        # thread per start, never on the GUI thread, never per strip.
        try:
            from core.alert_sound import log_alert_sound_state_async
            log_alert_sound_state_async()
        except Exception:      # noqa: BLE001 — a log line never blocks a read
            log.debug("alert sound state not logged", exc_info=True)
        # Issue 226: which USB driver Windows has bound to the instrument, and the
        # version of the libusb0.sys it loads, into the app log (Windows only; a few
        # registry reads; never raises, never blocks a read).
        try:
            from core.usb_driver_report import log_usb_drivers
            log_usb_drivers("measurement start")
        except Exception:      # noqa: BLE001 — a log line never blocks a read
            log.debug("USB driver lines not logged", exc_info=True)
        #: The system port a refused start would have opened, or None. The
        #: tab reads it to tell "no instrument is connected" (nothing was
        #: asked of any instrument) from "the instrument did not answer".
        self.start_refused_port: "str | None" = None
        try:
            from workflow.layout_engine.labels import labels_for_chart
            _t = Path(params.ti1_path)
            self._labels = labels_for_chart(
                _t if _t.suffix.lower() == ".ti2" else _t.with_suffix(".ti2"))
        except Exception:      # noqa: BLE001 — labels never block a read
            self._labels = None
        _t1 = Path(params.ti1_path)
        self._chart_ti2 = _t1 if _t1.suffix.lower() == ".ti2" else _t1.with_suffix(".ti2")
        self._stock_locs: "dict[str, list[str]]" = {}
        self._stock_strip = ""
        self._stock_patch = ""
        self._stock_all_read_at_start = False
        cwd  = params.ti1_path.parent
        if params.resume:
            # chartread -r (stock and the engine alike) loads the .ti3 it
            # resumes, so a damaged calibration table is put right first.
            from workflow.cal_repair import repair_embedded_cal
            repair_embedded_cal(params.ti1_path.with_suffix(".ti3"),
                                params.ti1_path.with_suffix(".ti2"))
        self._is_resume      = params.resume
        #: "Warn me if a strip looks misaligned" (#50, on by default since
        #: #210): the engine's whole-strip net is passed --safenet below, and
        #: the part-of-a-strip check in `_check_part_of_strip_slipped` asks
        #: the same switch (forum post 149786).
        self._safenet_on     = bool(getattr(params, "engine_safenet", False))
        #: The pause between pages: asked for, and the engine can hold
        #: (learnt from session_start), and where it holds now.
        self._page_pause_on  = bool(getattr(params, "page_pause", False))
        self._engine_holds   = False
        self._engine_held: "dict | None" = None
        self._engine_holds_here = False
        self._engine_holds_here_patch = False
        self._window_hold = None
        self._window_hold_mark = 0
        self._window_hold_depth = 0
        self._abort_asked = self._ending_already_answered = False
        self._done_key_at = 0.0
        self._held_since_scan = False
        self._offered_now = ""
        self._menus_owed = 0
        self._hold_after_for = ""
        self._cmd_in_flight = None
        self._read_something = False
        self._stock_unsure = self._stock_uncounted = False
        self._readings_count = 0
        self._stock_line_input = False
        self._stop_requested = False
        self._stock_sheets = False
        self._stock_seen_prompt = False
        self._stock_prompt = "menu"
        self._stock_goal_over()
        self._spot_patch_now = ""
        #: patch-by-patch (spot) reading, which answers keys differently — see
        #: :meth:`skip_current_strip`.
        self._spot_mode      = bool(params.patch_by_patch)
        self._chart_was_complete = False
        #: Strips this session has actually read, and the chart's full
        #: strip list, so a re-measurement can be told from a touch-up.
        self._strips_read_this_session: set = set()
        self._session_strips: list = []
        self._strips_all_read_at_start = False
        self._guided_on_line = on_line
        # Reset guided state for this run
        self._guided_idx   = 0
        self._guided_state = "idle" if self._guided_strips else "disabled"
        #: chartread has re-announced the strip we are waiting on, so its
        #: menu is already up and no further event is coming.
        self._guided_menu_pending = False
        #: How many jumps the guide has asked the engine for to reach the
        #: strip it is heading to now (engine strip mode only), reset on
        #: arrival. See `_guided_strip_unreachable`.
        self._guided_jumps_for: "tuple[str, int]" = ("", 0)
        self._just_read_strip = None
        self._just_read_patch = None
        self._held_after_read = None
        #: The answer to "Continue to next / Jump to unread" lasts for one
        #: measurement: a resume or a re-measurement asks again.
        self._unread_policy = None
        #: The tab has shown (or answered in the log) the window that closes
        #: the chart in THIS session: every "all done" after it is the engine
        #: re-arming a strip of a finished chart, not news (4.3.5 beta 4).
        self._completion_shown = False
        #: A3 (4.3.50): the app log's one line per strip (attempts, seconds)
        from workflow.measure_log import StripLog
        self._strip_log = StripLog()
        self.steps_per_pass = 0
        self._read_order = []
        self._loc_strip = {}
        self._padding_locs = set()
        self._unread_locs = set()
        self._measured_strips = {}
        self._design_strips = {}
        self._read_twice_pending = []
        self._suspect_strips = {}
        self._wrong_strip_warned = False
        # Learnt again from this session's session_start (an engine without
        # file_as never says so, and must not inherit the last one's word).
        self._engine_files_as = False
        self._held_file_as = []
        self._engine_turns = False
        self._held_turns = []
        self.engine_filter = None
        self._engine_model = ""
        self._had_valid_reading = {}
        self._engine_keeps_earlier = False
        self._earlier_back = set()
        # The engine now covers patch-by-patch (spot) mode too — the spot loop
        # speaks the same JSON protocol as the strip loop (#126 follow-up).
        self._engine_active = params.engine_helper is not None
        #: The i1Pro 2 lights (Beta): whether this session's helper was given
        #: --i1pro2-lights, and whether its "lights may still be on" marker is
        #: written and not yet cleared (core/i1pro2_lights_marker.py).
        self._lights_option = False
        self._lights_marker_live = False
        self._lights_owed_n = None
        #: "i1pro2" or "i1pro3": the instrument whose lights this session uses.
        self._lights_instrument = "i1pro2"
        #: 4.3.37: the i1Pro 2's driver held a trigger for the quiet time; the
        #: Measure log says so once per session.
        self._lights_held_said = False
        self._red_at_once_writing = False
        self._red_at_once_waits = False
        self._lights_quiet_ms = LIGHTS_QUIET_DEFAULT_MS
        self._waits_ms = None      # 4.3.53: set where the helper takes them
        #: External values (-x): ChromIQ reads the instrument itself and the
        #: helper opens none. Kept because the SAVE-AND-STOP path differs — see
        #: `save_partial_and_quit`.
        self._external_values = bool(getattr(params, "external_values", False))
        #: 4.3.118 (issue 226): the open watchdog (`_arm_open_wait`), and the
        #: strip whose second pass could not be READ (the helper's
        #: dual_uv_read_failed): the tab's guided restart asks for it.
        self._open_wait_armed = False
        self._open_waited_s = 0
        self._open_wait_replay = params.engine_replay is not None
        self.dual_uv_read_failed_strip = ""
        # Engine → stock-chartread safety net (#126, mavtop). Reset per run.
        self._engine_fatal = None
        self._engine_progress = False
        self._engine_saw_event = False
        self._engine_fallback_used = False
        self._engine_mode_fallback = False
        #: #159: stock chartread cannot read THIS chart, so no fallback to it
        #: may happen — see :attr:`MeasureParams.stock_reader_cannot_read`.
        self._stock_reader_cannot_read = bool(params.stock_reader_cannot_read)
        self._chart_unreadable = None
        self._stock_cannot_read_chart = str(
            getattr(params, "stock_cannot_read_chart", "") or "")
        self._stock_cannot_follow_names = str(
            getattr(params, "stock_cannot_follow_names", "") or "")
        #: The helper's own last error sentence, printed as PROSE on stderr and
        #: outside the JSON channel. Nothing captured it, which is why the log
        #: said "(unknown error)" while the helper had said exactly what was
        #: wrong. Used ONLY for the reason string — never to decide a fallback,
        #: because `_engine_fatal is not None` is a fallback trigger and this
        #: must not change behaviour for any other instrument.
        self._engine_error_prose = None
        #: 4.3.37: the reader stopped because a resumed file's spectra differ
        #: from the new readings ("The resumed spectral type seems to have
        #: changed!"). Never a lost connection, and never a reason to fall
        #: back: stock chartread stops the same way at the end.
        self._resume_spectral_changed = False
        #: 4.3.45: the instrument refused the -F choice
        #: (`_check_startup_failures`); stock chartread refuses it the same
        #: way, so never a reason to fall back.
        self._filter_refused = False
        self._dual_refused = ""
        #: the engine was given the i1Pro 2 dual scan's arguments
        self._dual_requested = False
        self._applog_conditions = False
        self._user_quit = self._quit_is_final = False
        self._patch_wait = ""
        self._reset_requested_calibration()
        # The user can raise this for an ageing instrument (Settings → Beta);
        # clamp so a bad value can't disable retries or loop for ever.
        want = params.cal_auto_retries
        self._cal_auto_retries = (CAL_AUTO_RETRIES if want is None
                                  else max(0, min(int(want), CAL_AUTO_RETRIES_MAX)))
        self._cal_retries_left = self._cal_auto_retries

        #: The i1Pro 2 dual scan: parameters to start again with,
        #: before anything was read (`relaunch_before_reading`).
        self._relaunch: "MeasureParams | None" = None

        def _on_finish(code: int) -> None:
            self._disarm_open_wait()
            # a reader that ended before it named its instrument
            self._drop_empty_condition_folder()
            self._lights_session_ended(code)
            self._ruler_session_ended(on_line)
            # S2 (4.3.50): the end-of-measurement summary reads the files, so
            # it waits until the tab's end of session has moved and stamped
            # them (flush_measure_end_log); a fallback timer writes it if no
            # tab does
            self._queue_measure_end_log(params, code)
            relaunch = getattr(self, "_relaunch", None)
            if relaunch is not None and self._user_quit:
                # 4.3.116 review (M1): Stop, or the app quitting, during the
                # clean quit's wait (up to RELAUNCH_QUIT_MS) ends the session:
                # no new helper for an ended session or behind a closing app.
                self._relaunch = None
                relaunch = None
                log.info("start again dropped: the session was ended while "
                         "the helper was being asked to quit")
            if relaunch is not None:
                # the instrument reported another model than START assumed
                # (the owner, 2026-11-18: its report wins): the same read
                # again, the right way, before anything was read. Never a
                # fallback and never an ending: the tab sees one session.
                self._relaunch = None
                log.info("measurement started again for the instrument it "
                         "really is (exit %s of the first start)", code)
                self.start(relaunch, on_line, on_finish)
                return
            self._pending_post_retry_key = None
            self._engine_held = None
            self._window_hold = None
            self._cmd_in_flight = None
            self._at_retry_prompt = False
            self._at_unread_prompt = False
            self._save_partial_state = None
            self._stock_goal_over()
            was_engine = self._engine_active
            self._engine_active = False
            if (was_engine and self._chart_unreadable is not None
                    and code != 0 and not self._user_quit):
                # Forum report, 2026-10-03. The engine says, in a typed event,
                # that the chart's locations do not fit its own patterns. Stock
                # chartread parses them with the same ArgyllCMS code, so ALL
                # THREE fallbacks below (whole-sheet mode, the mid-run -r
                # resume, the immediate restart) could only fail again, or file
                # readings under the wrong patches. End here and say so once.
                # Only on positive identification: a helper that never spoke
                # (no exec bit, quarantine) still falls back below.
                log.warning("the chart's locations do not fit its patterns "
                            "(%s), not falling back", self._chart_unreadable)
                self.chart_unreadable.emit(self._chart_unreadable)
                on_finish(code)
                return
            if (was_engine and self._stock_cannot_read_chart
                    and code != 0 and not self._user_quit):
                # Knut, #182 5965589190 Q2: a sheet printed with ChromIQ's
                # old labels is read by the engine; stock chartread would
                # refuse it or misfile the readings, so none of the three
                # fallbacks below may run, whatever made the engine stop.
                reason = self._engine_failure_reason()
                log.warning("engine run on a sheet stock chartread cannot "
                            "read ended (%s), not falling back", reason)
                self.legacy_chart_read_ended.emit(reason)
                on_finish(code)
                return
            spaced = getattr(self, "_stock_cannot_follow_names", "")
            if (was_engine and spaced and not self._user_quit
                    and (code != 0 or self._engine_mode_fallback)):
                # 4.3.94, re-review R1: a chart whose patch names contain a
                # space was started only because the engine reads it patch
                # by patch (M-CHART-NAMES-SPACED-HAND). Stock chartread could
                # file the readings under the wrong patches, so none of the
                # three fallbacks below (whole-sheet mode, the mid-run -r
                # resume, the immediate restart) may run. The engine's
                # autosave keeps every patch already read on disk.
                reason = self._engine_failure_reason()
                log.warning("engine run on a chart with spaced patch names "
                            "ended (%s), not falling back", reason)
                self.spaced_names_read_ended.emit(spaced, reason)
                on_finish(code)
                return
            if (was_engine and self._engine_mode_fallback
                    and not self._stock_reader_cannot_read
                    and not self._stock_cannot_read_chart
                    and not getattr(self, "_stock_cannot_follow_names", "")):
                # XY/chart mode with the engine opt-in off: silently re-run on
                # stock chartread (over a PTY, where those modes' console
                # prompts work). Not an error — no scary wording.
                self._engine_fallback_used = True
                on_line(tr("[Engine] This instrument reads whole sheets; "
                           "using ArgyllCMS chartread for it."))
                self._launch_stock(
                    self._without_resume_when_nothing_to_resume(
                        args, params.ti1_path), cwd, on_line, _on_finish)
                return
            if was_engine and not self._stock_reader_cannot_read:
                partial = self._resumable_partial_ti3(params.ti1_path)
                if partial is not None and self._engine_should_resume_fallback(code):
                    # The instrument failed PARTWAY through the chart, but the
                    # strips already read are saved on disk (#134). Continue on
                    # stock chartread resuming from that .ti3 (-r) instead of
                    # discarding the session — after backing the file up first,
                    # so the readings survive even if the resume misbehaves.
                    self._engine_fallback_used = True
                    reason = self._engine_failure_reason()
                    log.warning("engine failed mid-measurement (%s) — resuming "
                                "on stock chartread with -r", reason)
                    self._backup_partial_ti3(partial)
                    resume_args = args if "-r" in args else ["-r", *args]
                    on_line(tr(
                        "[Engine] ChromIQ's own chart-reading engine had a "
                        "problem with your instrument ({reason}) in the "
                        "middle of the chart. Every strip you have measured "
                        "has been saved and is kept. ChromIQ now goes on with "
                        "ArgyllCMS's chartread from where you stopped, so "
                        "just read the remaining strips. If this happens "
                        "often, you can switch the ChromIQ engine off in "
                        "Preferences."
                    ).format(reason=shown_reason(reason)))
                    self.engine_fell_back_resumed.emit(reason)
                    self._launch_stock(resume_args, cwd, on_line, _on_finish)
                    return
            if (was_engine and self._stock_reader_cannot_read
                    and code != 0 and not self._user_quit):
                # #159. Stock chartread refuses this chart's TARGET_INSTRUMENT
                # before the first patch, so all three fallbacks below can only
                # replace one failure with a second, more confusing one — and
                # the resume path promises "every strip you have already
                # measured has been saved and will be kept" on its way there.
                # End on the helper's own exit and say the true thing once.
                reason = self._engine_failure_reason()
                log.warning("the chart's instrument is one stock chartread "
                            "cannot read (%s) — not falling back", reason)
                self.engine_fallback_refused.emit(reason)
                on_finish(code)
                return
            if was_engine and self._engine_should_fall_back(code):
                self._engine_fallback_used = True
                reason = self._engine_failure_reason()
                log.warning("engine could not use the instrument (%s) — "
                            "restarting on stock chartread", reason)
                on_line(tr(
                    "[Engine] ChromIQ's own chart-reading engine could not "
                    "use your instrument ({reason}). ChromIQ starts again "
                    "with ArgyllCMS's chartread, so just measure as usual."
                ).format(reason=shown_reason(reason)))
                self.engine_fell_back.emit(reason)
                # This is the path Knut's log took at 19:09 (#148): the engine
                # refused the missing resume file, and the fallback re-launched
                # with the same -r and failed identically.
                self._launch_stock(
                    self._without_resume_when_nothing_to_resume(
                        args, params.ti1_path), cwd, on_line, _on_finish)
                return
            on_finish(code)

        # A PORT THAT IS NOT AN INSTRUMENT IS NEVER OPENED (core/instrument_port).
        # With nothing plugged in, port 1 is macOS's Bluetooth incoming port,
        # and opening it could block in the kernel for ever: the scan exclusion
        # does not cover the open that -c asks for. Ended exactly as a reader
        # that found no instrument ends, so the tab shows its own window.
        if params.engine_replay is None and self._refuse_system_port(
                params.engine_helper or "chartread", args, on_finish):
            return

        if self._engine_active:
            eargs = ["--json"]
            if params.engine_safenet:
                eargs += ["--safenet"]
            from workflow.chartread_engine import helper_caps as _wcaps
            known = _wcaps(params.engine_helper)
            if "wrong_strip_switch" in known:
                eargs += ["--wrong-strip",
                          "on" if params.wrong_strip_check else "off"]
            if "expected_d65" in known:
                # 4.3.129: targen's estimate for RGB charts is under D65, the
                # readings are under D50. The helper converts it for its two
                # questions, never for a chart whose colours are D50 already.
                from workflow.measurement_report import chart_design_is_d65
                if chart_design_is_d65(params.ti1_path):
                    eargs += ["--expected-d65"]
            if params.engine_xy_chart:
                eargs += ["--xychart"]
            # 4.3.53: the waits (core/instrument_waits.py), every one that
            # applies, from the one table, to a helper that takes them
            from core import instrument_waits as _iw
            from workflow.chartread_engine import helper_caps as _hcaps
            waits_ms = dict(_iw.from_settings(lambda _k, d: d))
            waits_ms.update(params.engine_waits_ms or {})
            if params.engine_i1pro2_lights:
                # the 4.3.52 field stays the quiet time's source
                waits_ms[_iw.LIGHTS_QUIET.name] = lights_quiet_ms(
                    params.engine_lights_quiet_s)
            self._waits_ms = None
            waits_lights = False
            if params.engine_i1pro2_lights:
                from workflow.chartread_engine import helper_caps
                caps = helper_caps(params.engine_helper)
                if "i1pro2_lights" in caps:
                    eargs += ["--i1pro2-lights"]
                    self._lights_option = True
                    # The two choices: nothing more when both are off, so
                    # the command line stays 4.3.33's.
                    if (params.engine_lights_signals
                            and "lights_signals" in caps):
                        eargs += ["--lights-signals"]
                        if (params.engine_lights_red_at_once
                                and params.engine_dual_args
                                and "i1pro2_red_short" in caps):
                            # 4.3.130, opt-in: never without it
                            eargs += ["--lights-red-at-once"]
                    if (params.engine_lights_during_reading
                            and "lights_during_reading" in caps):
                        eargs += ["--lights-during-reading"]
                    # 4.3.52: the user's quiet time, only when not the default
                    quiet_ms = lights_quiet_ms(params.engine_lights_quiet_s)
                    self._lights_quiet_ms = LIGHTS_QUIET_DEFAULT_MS
                    waits_lights = True
                    if "instrument_waits" in caps:
                        # 4.3.53: passed with the other waits, below
                        self._lights_quiet_ms = quiet_ms
                    elif quiet_ms != LIGHTS_QUIET_DEFAULT_MS:
                        if "lights_quiet" in caps:
                            eargs += ["--lights-quiet-ms", str(quiet_ms)]
                            self._lights_quiet_ms = quiet_ms
                        else:
                            log.info("i1Pro 2 lights: this helper does not know "
                                     "--lights-quiet-ms; the quiet time stays "
                                     "%s s", LIGHTS_QUIET_DEFAULT_S)
                else:
                    log.info("i1Pro 2 lights: this helper does not know "
                             "--i1pro2-lights; not passed")
            if "instrument_waits" in _hcaps(params.engine_helper):
                # after 4.3.54: the i1Pro 2's own lamp wait, to a helper that takes it
                _i1p2 = _iw.CAP_I1PRO2 in _hcaps(params.engine_helper)
                self._lamp_i1pro2_taken = _i1p2
                eargs += _iw.helper_args(waits_ms, lights=waits_lights, i1pro2=_i1p2)
                _lamps = {_iw.LAMP_OFF.name} | ({_iw.I1PRO2_LAMP_OFF.name} if _i1p2 else set())
                self._waits_ms = {k: v for k, v in waits_ms.items()
                                  if waits_lights or k in _lamps}
                if not _i1p2:
                    self._waits_ms.pop(_iw.I1PRO2_LAMP_OFF.name, None)
            else:
                log.info("instrument waits: this helper does not take them; "
                         "its own compiled waits are used")
            self._ruler = None
            if params.engine_ruler_check:
                from workflow.chartread_engine import helper_caps
                if "ruler_check" in helper_caps(params.engine_helper):
                    from workflow.chartread_engine import helper_build
                    from workflow.measurement_condition import (
                        condition_for_filter, filter_code_from_args)
                    from workflow.ruler_session import RulerSession
                    eargs += ["--ruler"]
                    if params.engine_margin_tolerance:
                        if "margin_tolerance" in helper_caps(
                                params.engine_helper):
                            eargs += ["--margin-tolerance"]
                        else:
                            log.info("margin tolerance: this helper does "
                                     "not know --margin-tolerance; not "
                                     "passed")
                    self._ruler = RulerSession(
                        ti1_path=Path(params.ti1_path),
                        verification="verifications" in Path(
                            params.ti1_path).parts,
                        # 4.3.37: the engine's build and the condition chosen
                        # go into the diagnostics file
                        helper_build=helper_build(params.engine_helper),
                        condition=condition_for_filter(filter_code_from_args(
                            params.extra_args)),
                        lights=bool(params.engine_i1pro2_lights),
                        dual=bool(params.engine_dual_args))
                else:
                    log.info("ruler check: this helper does not know --ruler; "
                             "not passed")
            elif params.engine_margin_tolerance:
                log.info("margin tolerance: needs the ruler check, which is "
                         "off; not passed")
            #: 4.3.148 (issue 230): a refused strip's light along the row, for
            #: every instrument and every run type
            self._strip_lights = self._new_strip_lights(params)
            if params.engine_condition_dir is not None:
                self._conditions_verify = False
                from workflow.chartread_engine import helper_caps
                from workflow.i1pro3_conditions import CAPABILITY
                if CAPABILITY in helper_caps(params.engine_helper):
                    try:
                        # review F7: a folder made here for an instrument
                        # that turns out not to be an i1Pro 3 is taken away
                        # again (`_on_conditions_event`)
                        self._conditions_made_dir = (
                            None if Path(params.engine_condition_dir).exists()
                            else Path(params.engine_condition_dir))
                        Path(params.engine_condition_dir).mkdir(
                            parents=True, exist_ok=True)
                        eargs += ["--condition-dir",
                                  str(params.engine_condition_dir)]
                        self._conditions_verify = (
                            Path(params.engine_condition_dir).parent.name
                            == "verifications")
                        # The i1Pro 2 dual scan (2026-11-18): only
                        # beside --condition-dir, only to a helper that names
                        # both dual words; nothing at all otherwise.
                        if params.engine_dual_args:
                            from workflow.dual_scan.session import helper_can
                            if helper_can(helper_caps(params.engine_helper)):
                                eargs += list(params.engine_dual_args)
                                self._dual_requested = True
                            else:
                                log.info("dual scan: this helper cannot do "
                                         "it; not passed")
                    except OSError as exc:
                        log.warning("M0/M1/M2: no folder %s (%s); not passed",
                                    params.engine_condition_dir, exc)
                else:
                    log.info("M0/M1/M2: this helper does not know "
                             "--condition-dir; not passed")
            if params.engine_replay is not None:
                eargs += ["--replay", str(params.engine_replay)]
            eargs += list(params.gesture_args or [])
            eargs += args
            log.info("chromiq-chartread: %s  [cwd=%s]", " ".join(eargs), cwd)
            self._log_measure_start(params, eargs)
            self._runner.run(
                str(params.engine_helper),
                eargs,
                cwd,
                on_line=lambda line: self._handle_engine_line(line, on_line),
                on_finish=_on_finish,
                use_pty=False,          # JSON over plain pipes — no PTY
            )
            return

        self._log_measure_start(params, None)
        self._launch_stock(args, cwd, on_line, _on_finish)

    def _log_strip_read(self, ev, strip, patches, net0, part, twice, asked,
                        answer) -> None:
        """A3 (4.3.50): the app log's line for an accepted strip: every check's
        verdict with its score and limit. Never raises."""
        try:
            sl = getattr(self, "_strip_log", None)
            if sl is None:
                return
            from workflow import slipped_strip as _ss
            from workflow import strip_read_twice as _rt
            checks: dict = {"mode": "strip", **self._worst_de_both(ev),
                            "patches": len(patches) if isinstance(patches, list) else patches,
                            "reversed": bool(ev.get("reversed")) or None}
            try:
                net = int(net0 or 0)
            except (TypeError, ValueError):
                net = 0
            checks["engine_net"] = ("misaligned" if net else
                                    "ok" if self._safenet_on else "off")
            if net:
                checks["engine_net_offset"] = net
            if part is not None:
                finder = ("skipped_patch" if part.get("kind") == "skipped" else
                          f"shift_score_{part.get('kind')}_{part.get('shift_k')}"
                          if part.get("shift_k") else
                          "reversed" if part.get("reversed") else "slipped_run")
                checks["slip"] = "found"
                checks["slip_finder"] = finder
                checks["slip_patches"] = f"{part.get('first')}-{part.get('last')}"
                checks["slip_offset"] = part.get("offset")
                checks["slip_de00_as_read"] = part.get("base")
                checks["slip_de00_shifted"] = part.get("best")
                checks["slip_limits_de76"] = f"trigger>{_ss.TRIGGER_DE},fit<{_ss.GOOD_DE}"
            else:
                checks["slip"] = "ok" if self._safenet_on else "off"
            if twice is not None:
                checks["read_twice"] = f"like_{twice.like}"
                checks["read_twice_median_de76"] = twice.median_de76
                checks["read_twice_limit_de76"] = _rt.THRESHOLD_DE76
            else:
                checks["read_twice"] = "ok"
            r = ev.get("ruler") if isinstance(ev.get("ruler"), dict) else None
            if r is not None:
                checks["ruler"] = ("asks_not_covered" if r.get("ask") else
                                   "asks_direction" if r.get("ask_direction") else
                                   "ok" if r.get("usable") else "not_usable")
                checks["ruler_coverage_steps"] = r.get("coverage_steps")
                checks["ruler_span_steps"] = r.get("span_steps")
                checks["ruler_travel_mm"] = r.get("travel_mm")
                if answer:
                    checks["ruler_answer"] = answer
            if asked and answer == "reread":
                result = "reread"
            elif net or part is not None or twice is not None or asked:
                result = "asked"
            else:
                result = "kept"
            sl.decided(strip or "?", result, **checks)
        except Exception:      # noqa: BLE001
            log.debug("strip line not written", exc_info=True)

    def _strip_decided(self, *args, **kwargs) -> None:
        """S1 (4.3.50): the strip's app-log line; a fault in it can never
        stand between an event and its handling (the line is written before
        a command goes out on some paths)."""
        try:
            self._strip_log.decided(*args, **kwargs)
        except Exception:      # noqa: BLE001
            pass

    #: S2: how long the end-of-measurement summary waits for the tab's end of
    #: session before it is written anyway (a path that has none)
    END_LOG_FALLBACK_MS = 20000

    def _queue_measure_end_log(self, params, code) -> None:
        """S2 (4.3.50): hold the summary until the files are final. An older
        one still held is written first. Never raises."""
        try:
            self.flush_measure_end_log()
            self._end_log_pending = (params, code)
            # 4.3.51 (review of 4.3.50): ONE fallback timer, a child of this manager (it goes
            # with it), stopped as soon as the line is written; a bare singleShot could not be
            # stopped, and an old one wrote the NEXT measurement's line before its tab had
            # finished with its files
            t = getattr(self, "_end_log_timer", None)
            if t is None:
                from PyQt6.QtCore import QTimer
                t = QTimer(self)
                t.setSingleShot(True)
                t.timeout.connect(self.flush_measure_end_log)
                self._end_log_timer = t
            t.start(int(self.END_LOG_FALLBACK_MS))
        except Exception:      # noqa: BLE001
            log.debug("measure end line not queued", exc_info=True)

    def cancel_measure_end_fallback(self) -> None:
        """Stop the fallback timer (the line was written, or nobody will want it any more).
        The held line itself stays for flush_measure_end_log. Never raises."""
        try:
            t = getattr(self, "_end_log_timer", None)
            if t is not None:
                t.stop()
        except Exception:      # noqa: BLE001
            pass

    def flush_measure_end_log(self) -> None:
        """Write the held end-of-measurement summary (on its thread), once.
        The Measure tab calls this when its end of session has finished with
        the files (moved to old/, condition recorded, provenance stamped).
        Never raises."""
        self.cancel_measure_end_fallback()
        try:
            pending = getattr(self, "_end_log_pending", None)
            self._end_log_pending = None
            if pending is not None:
                self._log_measure_end(*pending)
        except Exception:      # noqa: BLE001
            log.debug("measure end line not written", exc_info=True)

    def _log_measure_end(self, params, code) -> None:
        """A7 + A8 (4.3.50): the measurement's files and, with M0/M1/M2 kept,
        the strips that have all three; read on a background thread."""
        try:
            from workflow.measure_log import log_measurement_end
            sl = getattr(self, "_strip_log", None)
            log_measurement_end(
                Path(params.ti1_path).with_suffix(".ti3"), code=code,
                conditions=bool(getattr(self, "_applog_conditions", False)),
                dual=bool(getattr(self, "_dual_requested", False)),
                strips_logged=sl.lines if sl is not None else 0)
        except Exception:      # noqa: BLE001
            log.debug("measure end line not written", exc_info=True)

    def _log_measure_start(self, params, eargs) -> None:
        """A2 (4.3.50): the one app-log line with what is in effect for this
        measurement. Reads only what the start already decided and the
        helper's build from the cache (never starts the helper). Never raises."""
        try:
            from workflow.measure_log import log_start
            if eargs is None:
                #: A10: who reads, for the .ti3's CHROMIQ_HELPER_BUILD
                self.applog_helper_build = "stock chartread"
                log_start(params, reader="stock")
                return
            from workflow.chartread_engine import helper_build_cached
            self.applog_helper_build = helper_build_cached(params.engine_helper) or None
            if params.engine_dual_args:
                dual = "on" if self._dual_requested else "off(helper_cannot_or_no_condition_dir)"
            else:
                dual = "off"
            log_start(params, reader="engine",
                      helper_build=helper_build_cached(params.engine_helper),
                      ruler=getattr(self, "_ruler", None) is not None, dual=dual,
                      lights=bool(self._lights_option),
                      lights_quiet_s=(getattr(self, "_lights_quiet_ms",
                                              LIGHTS_QUIET_DEFAULT_MS) / 1000.0
                                      if self._lights_option else None),
                      waits_ms=getattr(self, "_waits_ms", None),
                      red_at_once="--lights-red-at-once" in eargs,
                      conditions=("on" if "--condition-dir" in eargs else
                                  "off" if params.engine_condition_dir is None else
                                  "off(helper_cannot)"))
            self._applog_conditions = "--condition-dir" in eargs
            if "--condition-dir" in eargs:
                from core.app_log import line
                line("conditions start", folder=str(params.engine_condition_dir),
                     dual_scan=self._dual_requested,
                     dual_args=" ".join(params.engine_dual_args or ()) or None)
        except Exception:      # noqa: BLE001
            log.debug("measure start line not written", exc_info=True)

    def _refuse_system_port(self, tool: "str | Path", args: list[str],
                            on_finish: Callable[[int], None]) -> bool:
        """True (and nothing launched) when *args* would open a system port.

        Reported the way stock chartread reports "No instrument detected":
        `no_instrument`, then the session's finish with a failure code. Both
        on the next turn of the event loop, never inside this call: the
        Measure tab clears its "no instrument" flag once `start` has returned
        (measured on screen: an emit here was wiped and no window came).
        """
        from core.instrument_port import refused_port
        found = refused_port(str(tool), args)
        if found is None:
            return False
        self.start_refused_port = found
        self._engine_active = False
        self._refused_finish = on_finish
        QTimer.singleShot(0, self._finish_refused_start)
        return True

    def _finish_refused_start(self) -> None:
        """The finish of a start :meth:`_refuse_system_port` refused."""
        finish = getattr(self, "_refused_finish", None)
        self._refused_finish = None
        self.no_instrument.emit()
        if finish is not None:
            finish(1)

    def _launch_stock(self, args: list[str], cwd: Path,
                      on_line: Callable[[str], None],
                      on_finish: Callable[[int], None]) -> None:
        """Run stock ArgyllCMS chartread over a PTY (the classic console path).

        Chaining this from inside a finished-callback is safe: ArgyllRunner
        captures the per-run callbacks before invoking them, precisely so a
        follow-on run can register its own (same pattern as targen→printtarg)."""
        log.info("chartread: %s  [cwd=%s]", " ".join(args), cwd)
        self._prepare_stock_count("-r" in args)

        def finish(code: int) -> None:
            self._stock_take_waiting_key()      # nobody is there to take it
            self._stock_asking = ""
            self._stock_held_over()
            on_finish(code)

        self._runner.run(
            "chartread",
            args,
            cwd,
            on_line=lambda line: self._stock_line(line, on_line),
            on_finish=finish,
            use_pty=True,
        )

    # -- a line of chartread's that arrives in pieces (4.3.127) ------------
    #
    # Most of chartread's prompts end without a newline, so the reader hands a
    # line over after 0.15 s of silence. A computer under load can make that
    # pause in the MIDDLE of a line, for any length of time, and then no piece
    # is the prompt. So a cut piece that is not a whole prompt is shown at once
    # and looked at together with its rest, once, however late the rest comes.

    #: How the prompts end that chartread prints without a newline
    #: (chartread.c and instappsup.c 3.5.0, every line with `fl_end`).
    _STOCK_PROMPT_END_RE = re.compile(
        r"(?:to start reading\.|key to start:|to read:|key to retry:"
        r"|or\s+'q' to give up:|hit return to continue, Esc or 'q' to give up"
        r"|patch to go to:|then press <return>:|\[y/n\]\s*:"
        r"|to abort:|S to skip:)\s*$", re.IGNORECASE)
    #: After this long a piece that already IS a question is answered, should
    #: another chartread end it in other words; its rest is then left alone.
    STOCK_REST_MS = 1000
    _stock_held: str = ""
    _stock_held_on_line: "Callable[[str], None] | None" = None
    _stock_held_known: bool = False
    _stock_rest: "QTimer | None" = None

    def _stock_line(self, line: str, on_line: Callable[[str], None]) -> None:
        shape = getattr(self._runner, "line_shape", None)
        cut, goes_on = shape if isinstance(shape, tuple) else (False, False)
        if cut and line == self._stock_last_key:
            # The terminal shows our key where chartread's line stopped.
            on_line(line)
            return
        if self._stock_rest is not None:
            self._stock_rest.stop()
        if not goes_on:
            self._stock_held_over()
        on_line(reader_prose(line))
        known, self._stock_held_known = self._stock_held_known, False
        if known and goes_on:
            return                      # the end of a question answered already
        whole, self._stock_held = self._stock_held + line, ""
        self._note_stock_output(whole)
        if cut and not self._STOCK_PROMPT_END_RE.search(whole):
            self._stock_held, self._stock_held_on_line = whole, on_line
            self._stock_wait("_stock_rest", self.STOCK_REST_MS,
                             self._stock_no_rest)
            return
        self._recognise_stock(whole, on_line)

    def _stock_no_rest(self) -> None:
        if self._stock_prompt_in(self._stock_held) in (
                "give_up", "abort", "unread", "goto", "sheet"):
            self._stock_held_known = True
            self._stock_held_over()

    def _stock_held_over(self) -> None:
        """The held piece has no rest (a new line began, or chartread has
        ended): look at it as it is."""
        held, self._stock_held = self._stock_held, ""
        if held:
            self._recognise_stock(held, self._stock_held_on_line)

    # -- may something have been read? -------------------------------------
    #
    # "Nothing was measured" ends a session without a question, so it must not
    # hang on one recognised line, "Strip read OK". While chartread waits for
    # the instrument it prints nothing by itself. If it does, with no key of
    # ours that moves in the chart, something was read or failed; until a
    # line says that it failed, a reading may be there, and ending asks.

    _STOCK_START_RE = re.compile(
        r"(?:to start reading\.|key to start:|to read:)\s*$", re.IGNORECASE)
    _STOCK_NO_READING_RE = re.compile(
        r"read failed|read stopped|calibrat|error|wrong position|give up"
        r"|are you sure|seem to have read|unexpected response"
        r"|patch to go to|not found", re.IGNORECASE)
    #: chartread waits for the instrument, and no moving key went out since.
    _stock_listens: bool = False
    #: it has printed something since, and nothing yet says what it was.
    _stock_unsure: bool = False
    #: it went back to its menu, and nothing said that a read had failed.
    _stock_uncounted: bool = False

    def _note_stock_output(self, whole: str) -> None:
        if self._stock_listens and whole.strip():
            self._stock_listens, self._stock_unsure = False, True

    #: A window opens at the FIRST line of chartread's question ("Set
    #: instrument sensor to ...", "Strip read failed ...") and can be answered
    #: before the last one, the prompt itself, is here. Such a key waits for the
    #: prompt. Sent at once, it was taken by a prompt ChromIQ had not seen yet;
    #: the prompt's line then came in as one still open, "Save and stop"
    #: answered it a second time, and at the menu that key started a read
    #: (4.3.129: 63 patches in the file instead of 21).
    STOCK_KEY_MS = 6000
    #: chartread.c: after these lines comes one that waits for a key. Not after
    #: "Spot read failed due to the sensor being in the wrong position", nor
    #: after the unexpected patch of patch by patch.
    _STOCK_ASKS_NEXT_RE = re.compile(
        r"(?:Strip|Patch) read failed due\b|read stopped at user request"
        r"|Seem to have read strip pass|There is at least one patch with an"
        r"|^\s*Got '.*' \(.*\) error\.", re.IGNORECASE)
    #: "calibration" or "give_up": the question that is being printed.
    _stock_asking: str = ""
    _stock_key: str = ""
    _stock_last_key: str = ""
    _stock_key_timer: "QTimer | None" = None

    def _stock_take_waiting_key(self) -> str:
        if self._stock_key_timer is not None:
            self._stock_key_timer.stop()
        key, self._stock_key = self._stock_key, ""
        return key

    def _stock_write(self, key: str) -> None:
        """Every key of ours goes out here: the terminal shows it, and
        `_stock_line` must not take it for a piece of chartread's."""
        self._stock_last_key = key
        self._runner.write_stdin(key)

    def _stock_send_waiting_key(self) -> None:
        self._stock_asking = ""
        key = self._stock_take_waiting_key()
        if key:
            self._stock_prompt = ""          # answered by this key
            self._at_retry_prompt = False
            self._stock_write(key)

    def _recognise_stock(self, whole: str, on_line) -> None:
        prompt = self._stock_prompt_in(whole)
        if self._stock_asking and (self._STOCK_PROMPT_END_RE.search(whole)
                                   or prompt in ("give_up", "menu")):
            if prompt == "menu" and self._stock_asking == "give_up":
                self._stock_take_waiting_key()   # its question never came
            self._recognise_line(whole, on_line)
            self._stock_send_waiting_key()
            return
        if prompt == "calibration" \
                and not self._STOCK_PROMPT_END_RE.search(whole):
            self._stock_asking = "calibration"
        elif self._STOCK_ASKS_NEXT_RE.search(whole) and not prompt:
            self._stock_asking = "give_up"
        if self._stock_unsure:
            if _STRIP_OK_RE.search(whole) \
                    or self._STOCK_NO_READING_RE.search(whole):
                self._stock_unsure = False
            elif self._stock_prompt_in(whole) == "menu" \
                    or self._STOCK_START_RE.search(whole):
                self._stock_unsure, self._stock_uncounted = False, True
                log.warning("chartread is back at its menu and no line said "
                            "how the read went: %r", whole)
        if self._STOCK_START_RE.search(whole):
            self._stock_listens = True
        self._recognise_line(whole, on_line)

    def _prepare_stock_count(self, resume: bool) -> None:
        """The chart's locations, strip by strip, for counting what stock
        chartread reads (`stock_strip_read`).

        Stock chartread says only "Strip read OK", after the menu that named
        the strip, and it always reads a strip whole: on a fresh chart, and
        on a ``-r`` resume, where a strip read again replaces every reading
        in it. So the strip's locations in the ``.ti2`` are what it read.

        Whether every strip already counted as read when the session opened
        is chartread's own rule (chartread.c 1520, 1578): a strip is read
        when its first patch has a reading. That is what
        :meth:`patches_left_is_news` needs on stock chartread, where the
        engine's session map does not exist.
        """
        self._stock_locs = {}
        self._stock_padding = set()
        self._stock_strip = ""
        self._stock_patch = ""
        self._stock_all_read_at_start = False
        self._stock_warned = None
        self._stock_menu_line = ""
        self._stock_held = self._stock_cal_failure = ""
        self._stock_held_known = self._stock_cal_window = False
        self._stock_listens = False
        self._stock_unsure = self._stock_uncounted = False
        self._stock_asking = self._stock_key = self._stock_last_key = ""
        try:
            from workflow.measurement_pairing import chart_locations
            ti2 = getattr(self, "_chart_ti2", None)
            if ti2 is None or not Path(ti2).is_file():
                return
            labels = getattr(self, "_labels", None)
            from workflow.measurement_state import padding_locations
            try:
                self._stock_padding = set(padding_locations(ti2))
            except Exception:      # noqa: BLE001
                self._stock_padding = set()
            for loc in chart_locations(ti2):
                strip = None
                if labels is not None:
                    try:
                        strip = labels.strip_of(loc)
                    except Exception:      # noqa: BLE001
                        strip = None
                strip = strip or _strip_name_of(labels, loc)
                if strip:
                    self._stock_locs.setdefault(strip, []).append(loc)
            if resume and self._stock_locs:
                ti3 = Path(ti2).with_suffix(".ti3")
                held = set(chart_locations(ti3)) if ti3.is_file() else set()
                self._stock_all_read_at_start = all(
                    locs[0] in held for locs in self._stock_locs.values())
            if resume:
                # As the engine learns it at session_start: a resume of a
                # chart whose file is already complete completes nothing
                # until it is read whole again (`_all_done_is_news`). The
                # same question the engine asks, answered in one place:
                # `classify` judges it by LOCATION (every patch of the design
                # has a reading), because ChromIQ's layout engine gives its
                # fill-up squares real ids, chartread writes them, and a file
                # two patches short then holds as many rows as the design has
                # patches.
                self._chart_was_complete = self._measurement_was_complete(
                    str(ti2), [])
        except Exception:      # noqa: BLE001 — a count never blocks a read
            log.warning("could not lay out the chart's strips for stock "
                        "chartread", exc_info=True)
            self._stock_locs = {}

    def _count_stock_read(self, line: str) -> None:
        """One accepted read on stock chartread: which patches it covered."""
        if _SPOT_READY_RE.search(line) is None and \
                re.search(r"patch\s+read\s+ok", line, re.IGNORECASE):
            loc = getattr(self, "_stock_patch", "")
            # printtarg's padding (SAMPLE_ID 0, "(Padding Patch)") is never
            # recorded, so it is no patch read. ChromIQ's layout engine's
            # fill-up squares are patches and count (Knut, #182 6191934889).
            if loc not in (getattr(self, "_stock_padding", set()) or set()):
                self._readings_count += 1
            if loc:
                self.stock_patch_read.emit({"loc": loc})
            return
        strip = getattr(self, "_stock_strip", "")
        locs = (getattr(self, "_stock_locs", {}) or {}).get(strip, [])
        # printtarg's padding (SAMPLE_ID 0) is never recorded, so it is left
        # out of the count; every other square of the strip, the layout
        # engine's fill-up included, is a patch (Knut, #182 6191934889).
        pad = getattr(self, "_stock_padding", set()) or set()
        self._readings_count += (len([x for x in locs if x not in pad])
                                 if locs else 1)
        if strip:
            self._strips_read_this_session.add(strip)
        if locs:
            self.stock_strip_read.emit(
                {"strip": strip, "patches": [{"loc": x} for x in locs]})

    def _stock_kept_after_warning(self, menu_line: str) -> None:
        """Count a strip stock chartread kept after its "very unexpected
        response" question, which says nothing when Return keeps it.

        Called with the strip menu that follows the question. A retry
        returns to the SAME menu line (chartread.c 1898: ``continue``, the
        strip and its "read" mark unchanged); a kept strip moves on to the
        next unread one, or, when none is left, comes back marked "(This row
        has been read)" or "(!! ALL ROWS READ !!)" (1949-1952, 1520). So a
        different menu line means the strip was kept. The one case this
        cannot tell apart, a strip read again on a chart already read whole,
        changes no patch's count and only leaves that re-read out of "You
        have read {n} patches".
        """
        warned = getattr(self, "_stock_warned", None)
        if not warned:
            return
        self._stock_warned = None
        strip, menu_before = warned
        if not strip or menu_line.strip() == menu_before:
            return
        self._read_something = True
        self._stock_strip = strip
        self._count_stock_read(" Strip read OK")

    def _handle_cal_failed(self, detail: str,
                           on_line: Callable[[str], None]) -> None:
        """Answer the engine after a failed calibration, retrying a few times.

        The engine blocks waiting for a reply here (``cq_wait_char``), so this
        must ALWAYS send something — otherwise the run deadlocks: the helper
        waits for a key that never comes, and the failure dialog never appears
        because it only runs once the process has exited.

        Why retry at all: an ageing bus-powered instrument can fail calibration
        because the lamp strike momentarily browns out the USB rail, and succeed
        seconds later (mavtop's i1Pro1 passes roughly one attempt in four). A few
        automatic attempts turn that from a dead end into a short pause. Once the
        attempts are used up the failure is reported as before, and quitting lets
        the run end so the stock-chartread fallback can still take over."""
        attempts = self._cal_auto_retries - self._cal_retries_left + 1
        if self._user_quit:
            # 4.3.117 (review S2): the user pressed Stop while the instrument
            # was calibrating. That ending is theirs and has its own window
            # (Stop's ending); a failure window after it would call their own
            # choice a fault. The log still says what happened.
            log.info("calibration failed (%s) after the measurement was "
                     "stopped (attempt %d); no failure window",
                     detail or "unknown", attempts)
            return
        if not self._engine_active:
            self._report_cal_failure(detail, attempts)
            return

        if self._cal_retries_left <= 0:
            log.warning("calibration failed after %d attempts: %s",
                        self._cal_auto_retries + 1, detail or "unknown")
            on_line(tr(
                "[Engine] Calibration did not succeed after {total} attempts. "
                "Stopping here so you can check the instrument."
            ).format(total=self._cal_auto_retries + 1))
            self._report_cal_failure(detail, self._cal_auto_retries + 1)
            # Sent as a COMMAND, not a key: this is our decision, not the user's,
            # so it must not mark the run as user-aborted — that flag would stop
            # the stock-chartread fallback from getting its turn.
            self.send_command({"cmd": "quit"})
            return

        self._cal_retries_left -= 1
        attempt = self._cal_auto_retries - self._cal_retries_left
        log.info("calibration failed (%s) — automatic retry %d/%d",
                 detail or "unknown", attempt, self._cal_auto_retries)
        on_line(tr(
            "[Engine] Calibration didn't succeed ({detail}). Trying again "
            "automatically — attempt {attempt} of {total}. Leave the instrument "
            "where it is."
        ).format(detail=detail or tr("no reason given"),
                 attempt=attempt, total=self._cal_auto_retries))
        self.calibration_retrying.emit(attempt, CAL_AUTO_RETRIES)
        # A pause gives a sagging USB rail time to recover; a single-shot timer
        # keeps the UI responsive instead of blocking on a sleep.
        QTimer.singleShot(CAL_RETRY_PAUSE_MS, self._send_cal_retry)

    def _report_cal_failure(self, detail: str, attempts: int) -> None:
        """Say that the calibration failed for good (4.3.117, issue 226).

        Before anything was read it is the start's calibration, and the tab
        shows M-CAL-START-FAILED ("nothing was measured"). Once something was
        read the helper is mid-session (a strip asked for a recalibration),
        it writes the readings on our quit, and "nothing was measured" would
        be untrue: that ending stays exactly as in 4.3.116 (review B1)."""
        if self._read_something or self._readings_count:
            log.info("calibration failed mid-session (%s); %d reading(s) "
                     "taken, reported as in 4.3.116",
                     detail or "unknown", self._readings_count)
            self.inst_init_failed.emit(detail)
            return
        self.calibration_failed.emit(detail, attempts)

    def _send_cal_retry(self) -> None:
        """Tell the engine to try the calibration again, unless the run ended."""
        if not self._engine_active or self._user_quit:
            return
        self.send_command({"cmd": "retry"})

    def _engine_failure_reason(self) -> str:
        """The most informative reason available for a failed engine run.

        `_engine_fatal` is only ever set from a typed JSON event, so a helper
        that dies before it emits one leaves it `None` and the log said
        "(unknown error)" — which is what Basti saw on 2026-08-28 while the
        helper had printed a perfectly clear sentence on stderr one line above
        (`chromiq-chartread: Error - The chart was made for 'CR30' …`). That
        text does reach Python: `_handle_engine_line` reads it as prose. So
        capture it and fall back to it here.

        NOT folded into `_engine_fatal`: that attribute is a fallback TRIGGER
        (`_engine_should_fall_back`, `_engine_should_resume_fallback` both test
        `is not None`), and setting it from prose would change the fallback
        behaviour of every instrument. This is presentation only.

        A cleaner fix belongs on the C side — a typed
        `{"event":"error","kind":"chart_refused"}` before the `error()` call —
        and is requested in `docs/cr30_reports/09-impl-measure.md`.
        """
        if getattr(self, "_resume_spectral_changed", False):
            return ("the measurement being continued was taken at another "
                    "spectral resolution (High resolution spectral mode, -H)")
        return (self._engine_fatal
                or self._chart_unreadable
                or self._engine_error_prose
                or "unknown error")

    def _engine_should_fall_back(self, code: int) -> bool:
        """Whether a finished engine run should be retried on stock chartread.

        Only when the engine reported an instrument-level failure and never got
        as far as reading anything: restarting then costs the user nothing and
        rescues instruments the engine can't drive but Argyll can (mavtop's
        i1Pro1, which measures fine under stock chartread and spotread).

        A helper that never spoke at all counts too: if it exits non-zero
        without emitting a single event it never really ran (missing execute
        permission, macOS quarantine, an immediate crash), and stock chartread
        is exactly the right thing to try instead.

        Deliberately NOT retried when the user stopped the run themselves, when
        any reading was already taken (a restart would discard or duplicate it),
        or when a fallback has already been tried — a failing instrument must
        never put us in a restart loop."""
        if code == 0 or self._engine_progress or self._user_quit:
            return False
        if getattr(self, "_resume_spectral_changed", False):
            return False        # 4.3.37: stock chartread stops the same way
        if getattr(self, "_filter_refused", False):
            return False        # 4.3.45: stock chartread refuses -F the same way
        if getattr(self, "_dual_refused", ""):
            # the dual scan (2026-11-18): stock chartread would continue a
            # dual measurement with single scans, which the engine refused
            return False
        if self._engine_fallback_used or self._cal_request_used:
            return False
        if self._chart_unreadable is not None or self._stock_cannot_read_chart:
            return False        # stock chartread reads the chart the same way
        if getattr(self, "_stock_cannot_follow_names", ""):
            return False        # 4.3.94 R1: spaced names, the engine only
        return self._engine_fatal is not None or not self._engine_saw_event

    def _on_autosave_failed(self, ev: dict, on_line) -> None:
        """Say that the engine could not save the readings (M-AUTOSAVE-NOT-SAVED)."""
        from workflow import measurement_messages as M
        path = str(ev.get("detail") or "")
        temp = str(ev.get("temp") or (path + ".cqtmp" if path else ""))
        code = ev.get("code", "?")
        log.warning("engine: the readings could not be saved to %s (error %s); "
                    "kept in %s", path, code, temp)
        try:
            self.autosave_failed.emit(path, temp, str(code))
        except Exception:      # noqa: BLE001 — never stop a read over this
            log.debug("autosave_failed not emitted", exc_info=True)
        try:
            _title, body = M.M_AUTOSAVE_NOT_SAVED.render(
                name=Path(path).name if path else "?",
                temp=Path(temp).name if temp else "?", code=code)
            on_line("[Engine] " + body)
        except Exception:      # noqa: BLE001 — a message must never stop a read
            log.debug("autosave message not rendered", exc_info=True)

    def _resumable_partial_ti3(self, ti1_path: Path) -> Path | None:
        """The engine's autosaved measurement for this chart, if there is one to
        resume from (#134).

        The engine saves readings to ``<stem>.ti3`` as it goes, so if the
        instrument fails partway through, that file holds the strips already
        measured — exactly what stock chartread ``-r`` reads to continue. Returns
        the path only when the file holds at least one readable reading;
        otherwise ``None`` (nothing safe to resume, so the run is handled the
        ordinary way).

        **"Non-empty" is not the same as "resumable".** This used to accept any
        file of non-zero size, and a `.ti3` that carries only a CGATS header is
        several hundred bytes of exactly that — no ``BEGIN_DATA``, no rows, and
        nothing for ``-r`` to continue from. Specification §3a puts that file in
        the *header only* row: *"no measurements — treat as empty"*, giving
        ``C₀ = 0``. The test is now
        :func:`workflow.measurement_state.has_any_readings`, so a fallback can no
        longer hand stock chartread a file it will refuse.

        **Not the stricter `can_resume`, on purpose.** That one implements §3a for
        the user's Refine / resume tick, where a corrupt file must never be
        resumed. Here a refusal throws away strips the user has already measured,
        which is the one thing this rescue exists to prevent — so a damaged
        autosave, exactly what a crash is most likely to leave behind, is still
        handed to chartread rather than abandoned.
        """
        from workflow.measurement_state import (has_any_readings,
                                                recover_engine_autosave)
        ti3 = ti1_path.with_suffix(".ti3")
        try:
            recover_engine_autosave(ti3, ti1_path.with_suffix(".ti2"))
            if has_any_readings(ti3):
                return ti3
        except OSError:
            pass
        return None

    def _without_resume_when_nothing_to_resume(
            self, args: list, ti1_path: Path) -> list:
        """*args* with ``-r`` removed when there is nothing to resume from.

        Belt and braces for the fallback paths. The flag is already withheld at
        source (the Measure tab asks §3a before setting it), but a fallback
        re-launches with whatever the engine was given — and Knut's log shows
        both readers failing on the same missing file, one after the other,
        because the second inherited the first's flag. Anything that re-launches
        should re-check rather than trust the arguments it was handed.
        """
        if "-r" not in args:
            return args
        try:
            if self._resumable_partial_ti3(ti1_path) is not None:
                return args
        except Exception:      # noqa: BLE001 — never block a fallback
            return args
        log.info("dropping -r for the fallback: nothing to resume from")
        return [a for a in args if a != "-r"]

    def _engine_should_resume_fallback(self, code: int) -> bool:
        """Whether a failed engine run that ALREADY read part of the chart should
        continue on stock chartread, resuming from the autosaved .ti3 (#134).

        The mirror of :meth:`_engine_should_fall_back` for the with-progress
        case: the instrument died mid-chart, but the strips already measured are
        on disk, so ArgyllCMS's chartread can pick up where the engine left off
        (``-r``) instead of throwing the whole session away. Caller also checks a
        resumable .ti3 actually exists.

        Never when the run exited cleanly, when the user stopped it themselves
        (a restart would fight a deliberate quit), or when a fallback has already
        happened (no restart loops). Requires a real instrument-level failure —
        an ordinary non-zero exit after normal reading is the run's own business,
        not something to silently retry."""
        if code == 0 or self._user_quit or self._engine_fallback_used:
            return False
        if getattr(self, "_resume_spectral_changed", False):
            return False        # 4.3.37: stock chartread stops the same way
        if getattr(self, "_filter_refused", False):
            return False        # 4.3.45: stock chartread refuses -F the same way
        if self._cal_request_used:
            return False
        if self._chart_unreadable is not None or self._stock_cannot_read_chart:
            return False        # the resume would read the same chart
        if getattr(self, "_stock_cannot_follow_names", ""):
            return False        # 4.3.94 R1: spaced names, the engine only
        return self._engine_fatal is not None and self._engine_progress

    def _backup_partial_ti3(self, ti3: Path) -> None:
        """Copy the engine's partial measurement aside before handing it to stock
        chartread ``-r`` (#134), so the readings are recoverable even if the
        resume misbehaves — the user's measurements must never be lost.

        Best-effort: a failed copy is logged but must not stop the fallback, or a
        full/read-only disk would turn a recoverable hiccup into a dead end."""
        try:
            # The same name core.file_manager.Run.partial_ti3 answers with, so
            # the run knows about this file and can archive or offer it back.
            backup = ti3.parent / (ti3.name + ".engine-partial")
            shutil.copy2(ti3, backup)
            log.info("backed up engine partial measurement to %s", backup)
        except OSError as e:
            log.warning("could not back up engine partial %s: %s", ti3, e)

    def set_guided_strips(self, strips: list[str]) -> None:
        """Configure strips to auto-navigate during the next measurement run."""
        self._guided_strips = list(strips)
        self._guided_by_patch = False
        self._guided_idx    = 0
        self._guided_state  = "idle" if strips else "disabled"
        # A NEW LIST STARTS WITH NO JUMPS COUNTED (review of 4.3.14): a count
        # left from a guide the person stopped (`user_goto_strip`) would
        # otherwise make the first stray announcement of the next session
        # skip a strip the chart does have.
        self._guided_jumps_for = ("", 0)

    def set_guided_patches(self, locs: list[str]) -> None:
        """Guided refinement PATCH BY PATCH (#211, Basti 2026-10-15).

        In patch-by-patch mode the reader is taken to each of *locs* in turn,
        the patches the quality check found above the limit, in chart order,
        never to every patch of their strips: an instrument such as the CR30
        has no strip mode at all. Engine only: it jumps with
        ``{"cmd":"goto","patch":…}``. The same states as the strip guide, in
        the same list (``_guided_strips`` holds locations then)."""
        self._guided_strips = [str(x) for x in locs if str(x).strip()]
        self._guided_by_patch = bool(self._guided_strips)
        self._guided_idx    = 0
        self._guided_state  = "idle" if self._guided_strips else "disabled"
        self._guided_jumps_for = ("", 0)

    @property
    def guided_by_patch(self) -> bool:
        return bool(self._guided_by_patch)

    def _guided_patch_at(self, loc: str, on_line) -> bool:
        """The reader sits on patch *loc* (``spot_ready``): steer it to the
        guided patch it should be on. True when the reader has just ARRIVED
        at the guided patch, so the caller marks the prompt as one the user
        asked for (issue 220, below)."""
        if not loc or not self._guided_strips:
            return False
        from core.i18n import count_phrase, tr
        target = self._guided_strips[self._guided_idx]
        if self._guided_state == "idle":
            self._guided_state = "navigating"
            _n = count_phrase(len(self._guided_strips),
                              tr("1 patch"), tr("{n} patches"))
            on_line(tr(
                "[Guided Refinement] Taking you patch by patch to {patches} "
                "above the limit: {names}, in chart order."
            ).format(patches=_n, names=", ".join(self._guided_strips)))
        if self._guided_state in ("navigating", "waiting"):
            if loc == target:
                if self._guided_state != "waiting":
                    self._guided_state = "waiting"
                    on_line(tr(
                        "[Guided Refinement] Patch {loc} ({i} of {n}): "
                        "please read it now."
                    ).format(loc=target, i=self._guided_idx + 1,
                             n=len(self._guided_strips)))
                    return True
            else:
                self._guided_state = "navigating"
                # THROUGH THE HOOK, like every other patch goto the manager
                # sends itself (issue 220, jiatao99). A plain goto_patch left
                # the CR30 bridge unaware of the jump, so the guided patch
                # arrived as a measured patch nobody had asked for: no reader
                # was armed, the preview highlighted nothing, and the log said
                # "please read it now" over a button connected to nothing.
                self._goto_patch_noting(target)
        return False

    def _guided_patch_missing(self, loc: str) -> bool:
        """The engine refused to jump to *loc* (``patch_not_found``): the
        chart has no such patch. If it is the guided patch the reader is
        being taken to, it is left out of the list; True when that ended
        the list after at least one guided patch was read (the caller
        announces the completion).

        Without this the guide asked again at every ``spot_ready``, and the
        engine answers a jump it cannot make with an error and a
        ``spot_ready`` for the patch it is still on: an endless loop, one
        "Patch not found" after another (review of 4.3.5 beta 8; a
        refinement list that names a patch the chart does not have, from a
        check of another file). The tab already leaves such patches out
        (`TabMeasure._guided_patches`); this is the guard behind it."""
        if (not self._guided_by_patch or not self._guided_strips
                or self._guided_state != "navigating"
                or self._guided_idx >= len(self._guided_strips)):
            return False
        target = self._guided_strips[self._guided_idx]
        if str(loc).strip().lower() != target.strip().lower():
            return False
        log.warning("guided refinement: patch %s is not on this chart, so "
                    "the guide leaves it out", target)
        del self._guided_strips[self._guided_idx]
        if self._guided_idx < len(self._guided_strips):
            return False             # the next spot_ready goes to the next one
        self._guided_state = "idle_done"
        return self._guided_idx > 0

    def _guided_patch_read(self, loc: str, on_line) -> bool:
        """Patch *loc* was read (``patch_read``). True when that finished the
        guided list (the caller announces the completion)."""
        if (not self._guided_by_patch or self._guided_state != "waiting"
                or not self._guided_strips):
            return False
        target = self._guided_strips[self._guided_idx]
        if loc != target:
            return False
        from core.i18n import tr
        self._guided_idx += 1
        if self._guided_idx >= len(self._guided_strips):
            self._guided_state = "idle_done"
            on_line(tr("[Guided Refinement] All {n} patches above the "
                       "limit have been read again.").format(
                           n=len(self._guided_strips))
                    if len(self._guided_strips) > 2 else
                    tr("[Guided Refinement] Both patches above the limit "
                       "have been read again.")
                    if len(self._guided_strips) == 2 else
                    tr("[Guided Refinement] The patch above the limit has "
                       "been read again."))
            return True
        nxt = self._guided_strips[self._guided_idx]
        self._guided_state = "navigating"
        on_line(tr("[Guided Refinement] Patch {loc} done ({i} of {n}). "
                   "Moving to patch {next}\u2026").format(
                       loc=target, i=self._guided_idx,
                       n=len(self._guided_strips), next=nxt))
        return False

    def mark_stop_requested(self) -> None:
        """Record that the user has chosen to stop and the key has gone out.

        In strip mode one key is not always enough — see the ``strip_interrupted``
        branch, which is where this is spent. Cleared at every session start, so
        a stop chosen in one session can never leak into the next.
        """
        self._stop_requested = True

    def mark_ending_answered(self) -> None:
        """Record that the user has already answered how this session ends.

        The reader reports an interruption in its own words a moment after the
        key that caused it — as an event in strip mode and as a printed line in
        patch-by-patch. Without this, a Give Up answered in a failure window
        was followed by "Strip Read Interrupted" asking about the very same
        ending (Knut, beta.141).
        """
        self._ending_already_answered = True

    #: The run is over whatever is pressed now: `abort`, "Discard and stop", the
    #: reader's own "aborted", or ChromIQ closing (`measuring_goes_on`).
    _quit_is_final: bool = False

    def measuring_goes_on(self) -> None:
        """The person chose to go on after Esc, q or Stop (Resume, Keep measuring,
        or a window closed on it). 4.3.140: `send_key` notes Esc and q as "the
        person ends this" before anybody has answered, and that note used to
        stay until the measurement was over. From then on a calibration that
        failed got neither a retry nor a window (the reader waited for ever),
        and a reader that died was not replaced. Nothing is sent, and an ending
        already chosen stays one."""
        if (not self._user_quit or self._quit_is_final
                or self._abort_asked or self._an_ending_is_under_way()
                or getattr(self, "_stock_goal", None) is not None
                or getattr(self, "_relaunch", None) is not None
                or getattr(self._runner, "is_running", True) is False):
            return
        self._user_quit = False
        log.info("the measurement goes on: the Esc or q before it ended nothing")

    def send_key(self, key: str) -> None:
        """Send a keystroke to the running chartread process.

        With the engine active the key is translated to its JSON command —
        same semantics, so every existing call site works on both paths."""
        if key in ("q", "Q", "\x1b"):
            # A deliberate stop, so a non-zero exit must not look like an engine
            # failure worth retrying on stock chartread.
            self._user_quit = True
        elif key in ("d", "D"):
            self._done_key_at = time.monotonic()
        if self._engine_active:
            from workflow.chartread_engine import (command_for_key,
                                                   repeated_command_for_key)
            cmd = command_for_key(key)
            if cmd is not None:
                self.send_command(cmd)
                return
            # 'F' / 'B' move ten at a time. The helper's vocabulary has only
            # single steps, so ten of those go out instead — the same movement.
            repeated = repeated_command_for_key(key)
            if repeated is not None:
                cmd, times = repeated
                for _ in range(times):
                    self.send_command(cmd)
                return
            log.warning("engine: no command mapping for key %r", key)
            return
        calibrating = self._stock_prompt == "calibration"
        if self.stock_ending and not calibrating and not self._ending_sends:
            # ChromIQ is answering chartread's questions towards the ending
            # the person chose; a window left over from before must not.
            log.info("key %r not sent: the ending is under way", key)
            return
        self._answer_done_with_no = False
        self._at_unread_prompt = False       # see send_command
        if self._stock_prompt != "menu":
            self._stock_prompt = ""          # answered by this key
        if calibrating and self._stock_goal == "save":
            # Started by the person. A calibration that fails asks again.
            self._save_asked_calibration = False
            self._start_patience()
        if key[:1] in "fFbBnNgGdDqQkK\x1b":
            self._stock_listens = False      # these print without a reading
        if self._stock_asking:
            # chartread is still printing the question, and empties its
            # keyboard buffer at the end of a calibration's: the key waits.
            self._stock_key = key
            self._stock_wait("_stock_key_timer", self.STOCK_KEY_MS,
                             self._stock_send_waiting_key)
            return
        self._stock_write(key)

    # ------------------------------------------------------------------
    # The ORIGINAL chartread: which question it waits at, and the two endings
    # answered from there (4.3.126; review of 2026-12-24).
    #
    # A key means something else at every prompt, and chartread empties its
    # keyboard buffer at most of them, so a key sent while a strip is still
    # being read may be lost or may answer the next question. So an ending is
    # a GOAL ("save", "discard"), and every prompt chartread prints is answered
    # towards it. After "Save and stop" there are only two outcomes: the file
    # is written, or `save_needs_you` tells the person what is missing.
    #
    # Class attributes, because older tests build the manager with __new__.
    # ------------------------------------------------------------------

    #: menu, give_up, calibration, abort, unread, goto, sheet; "" = answered,
    #: the next prompt has not come yet.
    _stock_prompt: str = "menu"
    _stock_seen_prompt: bool = False
    _stock_line_input: bool = False
    _stock_sheets: bool = False
    _stock_goal: "str | None" = None
    #: The goal's key went out at the menu, where a read may be under way.
    _stock_in_flight: bool = False
    #: Told the person; prompts that lead nowhere are no longer answered.
    _save_paused: bool = False
    _save_rounds: int = 0
    _save_asked_calibration: bool = False
    #: True only while `_send_ending` sends.
    _ending_sends: bool = False
    #: "Keep measuring" after a 'd' that chartread may still take up.
    _answer_done_with_no: bool = False
    _stock_settle: "QTimer | None" = None
    _stock_patience: "QTimer | None" = None

    #: How long a key in flight has to be taken up before the prompt that
    #: came instead is answered (the menu; any other prompt).
    SETTLE_MENU_MS = 1500
    SETTLE_MS = 400
    #: Save and stop: this long without a prompt or a key, and the person is
    #: told. A strip or a calibration takes less.
    SAVE_PATIENCE_MS = 30000
    #: A failing instrument brings the same give-up prompt again and again.
    SAVE_ROUNDS = 3
    #: Discard and stop: chartread closes the instrument itself, or is killed.
    DISCARD_BACKSTOP_MS = 5000

    def _stock_prompt_in(self, line: str) -> str:
        if _GOTO_PROMPT_RE.search(line):
            return "goto"
        if _STRIP_MENU_RE.search(line) or _SPOT_READY_RE.search(line):
            return "menu"
        if _ABORT_CONFIRM_RE.search(line):
            return "abort"
        if _UNREAD_CONFIRM_RE.search(line) or _ARE_YOU_SURE_RE.search(line):
            return "unread"
        if _GIVE_UP_PROMPT_RE.search(line):
            return "give_up"
        if _SHEET_PROMPT_RE.search(line):
            return "sheet"
        if _CAL_KEY_PROMPT_RE.search(line) or _CALIBRATION_PROMPT_RE.search(line):
            return "calibration"
        return ""

    def _note_stock_prompt(self, line: str) -> bool:
        """Which question stock chartread is waiting at, from its own words,
        and the answer to it when an ending was chosen. True = the ending
        deals with this line, so no window is opened about it."""
        if self._engine_active:
            return False
        if _LINE_INPUT_RE.search(line):
            self._stock_line_input = True
        if _SHEET_PROMPT_RE.search(line) or _XY_PLACE_SHEET_RE.search(line):
            self._stock_sheets = True
        prompt = self._stock_prompt_in(line)
        if prompt:
            self._stock_prompt = prompt
            self._stock_seen_prompt = True
            if prompt == "give_up":
                self._at_retry_prompt = True
        if self._stock_goal is None:
            if prompt and self._answer_done_with_no:
                if prompt == "unread":
                    self.send_key("n")
                    return True
                # strip by strip the menu comes first and the 'd' after it
                self._stock_wait("_stock_settle", self.SETTLE_MENU_MS,
                                 self._stock_settled)
            return False
        if prompt:
            if prompt != "give_up":
                self._save_paused = False    # it goes on after all
            self._stock_prompt_arrived(prompt)
        return not self._save_paused

    def _stock_prompt_arrived(self, prompt: str) -> None:
        if self._stock_key:
            return                  # answered already, the key waits
        expected = "unread" if self._stock_goal == "save" else "give_up"
        if self._stock_in_flight and prompt != expected:
            # The key sent during a read: chartread takes it up now, or it is
            # gone (it empties its buffer at most prompts). Wait and see.
            self._stock_wait("_stock_settle", self.SETTLE_MENU_MS
                             if prompt == "menu" else self.SETTLE_MS,
                             self._stock_settled)
        elif prompt == "calibration":
            # printed line by line, and the buffer is emptied after the last
            self._stock_wait("_stock_settle", self.SETTLE_MS, self._stock_settled)
        else:
            self._stock_step()

    def _stock_settled(self) -> None:
        if self._stock_held:
            # The answer to our key has begun and its end is still to come:
            # the key is not lost.
            self._stock_wait("_stock_settle", self.SETTLE_MS, self._stock_settled)
            return
        lost, self._stock_in_flight = self._stock_in_flight, False
        self._answer_done_with_no = False
        if lost and self._stock_goal == "save" and self._stock_prompt == "menu":
            self._save_rounds += 1
            if self._save_paused:
                return
            if self._save_rounds > self.SAVE_ROUNDS:
                self._save_pause()
                return
        self._stock_step()

    def _stock_wait(self, name: str, ms: int, slot: "Callable[[], None]") -> None:
        t = getattr(self, name)
        if t is None:
            try:
                t = QTimer(self)
            except RuntimeError:     # a stand-in built without its QObject
                return
            t.setSingleShot(True)
            t.timeout.connect(slot)
            setattr(self, name, t)
        t.start(ms)

    def _stock_stop_timers(self) -> None:
        for t in (self._stock_settle, self._stock_patience):
            if t is not None:
                t.stop()

    def _stock_goal_over(self) -> None:
        self._stock_goal = None
        self._stock_in_flight = self._save_paused = False
        self._save_asked_calibration = self._answer_done_with_no = False
        self._save_rounds = 0
        self._stock_stop_timers()

    def _send_ending(self, key: str) -> None:
        self._ending_sends = True
        try:
            self.send_key(key)
        finally:
            self._ending_sends = False

    def _stock_step(self) -> None:
        """Answer the prompt chartread waits at, towards the chosen ending."""
        goal, prompt = self._stock_goal, self._stock_prompt
        if goal is None or not prompt:
            return
        if self._stock_settle is not None:
            self._stock_settle.stop()
        if goal == "discard":
            self._stock_in_flight = prompt == "menu"
            self._send_ending({"goto": "\r", "abort": "y", "give_up": "q"}.get(
                prompt, "\x1b"))
            return
        if self._stock_sheets and prompt in ("sheet", "give_up"):
            # one file after the last sheet, and no key that ends it earlier
            self._stock_goal_over()
            self._save_partial_state = None
            self.save_needs_you.emit("sheets")
            return
        if prompt == "calibration":
            # NEVER STARTED FROM HERE: the instrument lies on the chart. The
            # tab's window asks for it to be placed, and its button starts it.
            self._stop_patience()
            if not self._save_asked_calibration:
                self._save_asked_calibration = True
                self._stock_cal_window = True
                self.save_needs_you.emit("calibration")
            return
        if prompt == "give_up":
            if self._save_paused:
                return
            self._save_rounds += 1
            if self._save_rounds > self.SAVE_ROUNDS:
                self._save_pause()
                return
        self._save_partial_state = ("wait_are_you_sure" if prompt == "menu" else
                                    None if prompt == "unread" else
                                    "wait_menu_then_done")
        self._stock_in_flight = prompt == "menu"
        self._start_patience()
        self._send_ending({"menu": "d\r" if self._stock_line_input else "d",
                           "unread": "y", "abort": "n",
                           "goto": "\r"}.get(prompt, "r"))

    def _start_patience(self) -> None:
        self._stock_wait("_stock_patience", self.SAVE_PATIENCE_MS,
                         self._save_pause)

    def _stop_patience(self) -> None:
        if self._stock_patience is not None:
            self._stock_patience.stop()

    def _save_pause(self) -> None:
        """Save and stop does not get to its end: say so, keep the session."""
        if self._stock_goal != "save" or not self._runner.is_running:
            return
        self._save_paused = True
        log.warning("save-and-stop: chartread has not ended (prompt %r, "
                    "%d give-up prompts)", self._stock_prompt, self._save_rounds)
        self.save_needs_you.emit("unfinished")

    def cancel_save(self) -> None:
        """"Keep measuring": a "Save and stop" that still waits is over.
        Nothing on ChromIQ's engine, whose save chain does not wait."""
        if self._stock_goal != "save":
            return
        in_flight = self._stock_in_flight
        self._stock_goal_over()
        self._save_partial_state = None
        self._ending_already_answered = False
        self._answer_done_with_no = in_flight

    def end_without_saving(self) -> None:
        """"Discard and stop". The original chartread is asked to end, so it
        closes the instrument itself (killed there, an i1Pro 2 on Windows
        could not be opened for a while: `ArgyllRunner.end_cleanly`), and is
        killed only when it does not. ChromIQ's engine: :meth:`abort`."""
        if (self._engine_active or not self._stock_seen_prompt
                or not self._runner.is_running):
            self.abort()
            return
        self._user_quit = True
        self._quit_is_final = True
        self._disarm_open_wait()
        if self._stock_take_waiting_key():      # no calibration first
            self._stock_prompt = self._stock_asking or self._stock_prompt
        self._stock_goal_over()
        self._save_partial_state = None
        self._stock_goal = "discard"
        self._stock_wait("_stock_patience", self.DISCARD_BACKSTOP_MS,
                         self._discard_backstop)
        self._stock_step()

    def _discard_backstop(self) -> None:
        if self._runner.is_running:
            log.warning("chartread did not end when asked; ended by ChromIQ")
            self.abort()

    @property
    def stock_ending(self) -> "str | None":
        """"save" or "discard" while the original chartread is being brought
        to its end and the keyboard is not the person's; else None."""
        return None if self._save_paused else self._stock_goal

    @property
    def saving_waits_for_calibration(self) -> bool:
        """Save and stop was chosen and stock chartread wants a calibration
        first."""
        return self._stock_goal == "save" and self._save_asked_calibration \
            and self._stock_prompt == "calibration"

    @property
    def save_waits_for_the_person(self) -> bool:
        """Save and stop cannot finish by itself (`save_needs_you`)."""
        return self._save_paused or self.saving_waits_for_calibration

    @property
    def stock_takes_text(self) -> bool:
        """The original chartread reads a typed line ("Enter patch to go to"):
        letters are letters there, q and K included."""
        return (not self._engine_active and self._stock_goal is None
                and self._stock_prompt == "goto")

    def type_text(self, text: str) -> None:
        """One character of that line. Not :meth:`send_key`: a q is no stop."""
        if text == "\r":
            self._stock_prompt = ""
        self._stock_write(text)

    def dual_press_pending(self) -> bool:
        """True while the engine waits for the press of a hand dual strip
        (its second pass, or the one press after a refused first pass): the
        instrument's ruler stream is open and only that press closes it, so
        the session should not be ended by killing the engine (4.3.72).
        Once only per wait: a second Discard and stop kills as before, so an
        engine that no longer answers can always be ended."""
        if not (self._engine_active and getattr(self, "_dual_pass_due", "")):
            return False
        if getattr(self, "_dual_end_asked", "") == self._dual_pass_due:
            return False
        self._dual_end_asked = self._dual_pass_due
        return True

    #: what moves the reader or changes a strip: held while a dual strip's
    #: second pass is due (4.3.49)
    _DUAL_PASS_HELD_COMMANDS = frozenset({"goto", "forward", "back",
                                          "next_unread", "file_as", "turn"})

    def _dual_pass_holds(self, cmd: dict) -> bool:
        """True (and said, once per command) when *cmd* must not go out now:
        the engine waits for the second pass (UV light) of a hand dual strip.
        Its first pass opened a ruler stream that only the UV pass's trigger
        closes (the one recorded form), so leaving the wait would end M1 and
        M2 for the measurement (DUAL_GAPS.md section 3). The person reads the
        second pass first and then chooses again. Esc, quit, done and every
        answer go out as always; a calibration is held by
        `_calibration_must_wait`. Nothing at all without the dual scan: the
        engine sends ``dual_pass`` only with --dual-scale."""
        if not isinstance(cmd, dict) or \
                cmd.get("cmd") not in self._DUAL_PASS_HELD_COMMANDS:
            return False
        strip = getattr(self, "_dual_pass_due", "")
        if strip:
            log.info("dual scan: %s held, the second pass of strip %s is due",
                     cmd.get("cmd"), strip)
            self.dual_pass_held.emit(strip)
            return True
        # The FIRST pass is under way (the instrument has fired): the helper
        # would take the command only at the UV wait and hold it there, so
        # the tab said "Jumping to strip C" for a jump never made (review of
        # 2026-11-19, S4). Held here too; M-DUAL-PASS-HELD is said when the
        # second pass is asked for (`dual_pass`), when it is true. Not after
        # a calibration that cannot give M1 / M2 (that strip is a plain
        # scan) and not patch by patch.
        strip = getattr(self, "_dual_strip_now", "")
        if (strip and self._scan_in_progress
                and getattr(self, "_dual_on", False)
                and getattr(self, "_dual_cal_ok", False)):
            log.info("dual scan: %s held, the first pass of strip %s is "
                     "being read", cmd.get("cmd"), strip)
            self._dual_held_early = strip
            return True
        return False

    #: Patch by patch on ChromIQ's reader (4.3.140): "waits" while it sits on
    #: a patch and a key would read it; "reading" from Space, Return or the
    #: instrument's own trigger until the next patch, a question, an error or
    #: the end; "" at every other moment (a question, a calibration, strips).
    _patch_wait: str = ""
    #: What ends both: the reader asks something, has failed or has finished.
    _PATCH_WAIT_ENDS = frozenset((
        "session_start", "strip_ready", "strip_interrupted", "strip_warning",
        "strip_misaligned", "unread_confirm", "abort_confirm", "error",
        "cal_required", "cal_message", "cal_result", "cal_done", "held",
        "gesture", "mode_fallback", "xy_place_sheet", "xy_locate", "aborted",
        "saved", "done"))
    #: Keys the reader has no use for while it waits for a patch.
    _PATCH_IGNORES = frozenset(("retry", "yes", "skip"))

    @property
    def patch_wait(self) -> str:
        """See `_patch_wait`. Never on stock chartread (it gets a real space),
        and never on a chart whose readings ChromIQ supplies (CR30)."""
        if not self._engine_active or getattr(self, "_external_values", False):
            return ""
        return self._patch_wait

    def read_the_waiting_patch(self) -> bool:
        """Space, patch by patch. The key itself stays "retry"
        (`KEY_TO_COMMAND`), which is what the failure questions need and what a
        waiting patch has no use for."""
        if self.patch_wait != "waits":
            return False
        self.send_command({"cmd": "read"})
        return True

    def send_command(self, cmd: dict) -> None:
        """Send a raw JSON command to the engine (engine mode only)."""
        import json as _json
        if self._dual_pass_holds(cmd):
            return
        # r, y or s at a waiting patch means nothing to the reader, but it keeps
        # ONE key: sent right after Space or Return it would replace that. A
        # question has ended the wait before anybody can answer it.
        if self.patch_wait and cmd.get("cmd") in self._PATCH_IGNORES:
            log.debug("%s not sent: a patch is waiting", cmd.get("cmd"))
            return
        # a move asked for during a reading waits for its end
        if self._patch_wait == "waits" \
                and cmd.get("cmd") not in self._PATCH_IGNORES:
            self._patch_wait = ("reading" if cmd.get("cmd") in ("read", "ok")
                                else "")
        # ONE CHARACTER ENDS THE UNREAD PROMPT, WHATEVER IT IS.
        #
        # The reader is blocked in a single `cq_wait_char` / `next_con_char`
        # there, so the first thing sent — a navigation key the user typed, a
        # goto, our own 'y' — is consumed by the prompt and the reader moves
        # on. Clearing here (and in send_key, which routes through this on the
        # engine) means the flag can never outlive the prompt it describes.
        self._at_unread_prompt = False
        # Whatever is sent now decides where the reader goes next, so the
        # automatic move after a read (see _after_a_read) stands down. The
        # user's stored answer to the unread question stays.
        self._just_read_strip = None
        self._just_read_patch = None
        self._held_after_read = None
        self._commands_sent += 1
        self._note_cmd_in_flight(cmd)
        self._runner.write_stdin(_json.dumps(cmd) + "\n")

    # ------------------------------------------------------------------
    # Which patches are still unread (Knut, #182 5958921500)
    # ------------------------------------------------------------------

    def _build_read_map(self, chart: "str | None", strips: list) -> None:
        """Learn the chart's patches, in reading order, and which are unread.

        THE PATCH IS THE UNIT, NOT THE STRIP. Knut: *"This window function must
        look at patches not yet measured, not strips, as patch-by-patch
        measurements may have been performed."* The engine cannot be asked: its
        strip loop calls a strip unread only when the strip's FIRST patch is
        (chromiq_chartread.c, the `scols[oroi * stipa]->rr` tests of the
        next-unread search and of `done`), so a strip with its first patch read
        and the rest not is "read" to it. So the map is ours:

        * the order is the engine's own location order: the strips as
          `session_start` lists them, then the place in the strip;
        * a patch is read when the file the engine resumes from holds it,
          ``<chart>.ti3`` (``-r`` only; without it the engine starts empty), and
          a staged verification is copied to exactly that file before the read
          starts (`TabMeasure._stage_verification_for_resume`);
        * printtarg's padding (``SAMPLE_ID`` 0) is never unread, because no
          reader records it (:func:`workflow.measurement_state.padding_locations`);
          the layout engine's fill-up squares are patches and can be unread
          (Knut, #182 6191934889).

        Anything unreadable leaves the map empty, which means "unknown" and
        keeps the beta-4 rule unchanged: no question is ever asked from a guess.
        """
        self._read_order = []
        self._loc_strip = {}
        self._padding_locs = set()
        self._unread_locs = set()
        if not chart:
            return
        try:
            from pathlib import Path as _P

            from workflow.measurement_pairing import (chart_locations,
                                                      measurement_locations)
            from workflow.measurement_state import padding_locations
            ti2 = _P(chart)
            locs = [x for x in chart_locations(ti2) if x]
            if not locs:
                return
            labels = [str(s.get("strip", "")).strip() for s in (strips or [])]
            labels = [x for x in labels if x]
            # THE CHART'S OWN LABELS FIRST (forum report and Knut's ruling,
            # #182 5965589190): "12C" is strip 12 patch C on a chart numbered
            # by strip, which no prefix test can tell. The prefix test below
            # stays for a chart whose locations its labels do not explain.
            from workflow.layout_engine.labels import labels_for_chart
            cl = labels_for_chart(ti2)
            placed = []
            for row, loc in enumerate(locs):
                sp = cl.split(loc)
                if sp is not None and cl.location(*sp) == loc:
                    slab = cl.strip(sp[0]) or ""
                    si = labels.index(slab) if slab in labels else len(labels)
                    placed.append(((si, sp[1], row), loc, slab))
                    continue
                best = None
                for si, lab in enumerate(labels):
                    if not loc.startswith(lab) or len(loc) <= len(lab):
                        continue
                    key = (loc[len(lab):].isdigit(), len(lab))
                    if best is None or key > best[0]:
                        best = (key, si)
                if best is None:
                    placed.append(((len(labels), row, row), loc, ""))
                    continue
                si = best[1]
                rest = loc[len(labels[si]):]
                pos = int(rest) if rest.isdigit() else row
                placed.append(((si, pos, row), loc, labels[si]))
            placed.sort(key=lambda t: t[0])
            self._read_order = [loc for _k, loc, _s in placed]
            self._loc_strip = {loc: s for _k, loc, s in placed}
            self._padding_locs = padding_locations(ti2)
            read: set = set()
            if self._is_resume:
                ti3 = ti2.with_suffix(".ti3")
                if ti3.is_file():
                    read = set(measurement_locations(ti3))
            self._unread_locs = {loc for loc in self._read_order
                                 if loc not in read
                                 and loc not in self._padding_locs}
        except Exception:      # noqa: BLE001 — never block a measurement
            log.warning("could not learn which patches of %s are unread",
                        chart, exc_info=True)
            self._read_order = []
            self._loc_strip = {}
            self._padding_locs = set()
            self._unread_locs = set()

    def _mark_read(self, locs) -> None:
        for loc in locs:
            self._unread_locs.discard(str(loc or "").strip())

    def unread_patch_count(self) -> int:
        """Design patches of this chart that still have no reading."""
        return len(self._unread_locs)

    def _next_loc_after(self, loc: str) -> "str | None":
        """The patch the engine steps to after *loc* (wrapping, fill-up too)."""
        order = self._read_order
        try:
            i = order.index(loc)
        except ValueError:
            return None
        return order[(i + 1) % len(order)]

    def _first_unread_loc_after(self, loc: str) -> "str | None":
        """The first unread patch after *loc*, going forward and wrapping."""
        order = self._read_order
        if not self._unread_locs or loc not in order:
            return None
        i = order.index(loc)
        for k in range(1, len(order) + 1):
            cand = order[(i + k) % len(order)]
            if cand in self._unread_locs:
                return cand
        return None

    def _first_unread_strip_after(self, strip: str) -> "str | None":
        """The first strip after *strip* (wrapping) with an unread patch."""
        labels = [str(s.get("strip", "")).strip()
                  for s in (self._session_strips or [])]
        labels = [x for x in labels if x]
        if not self._unread_locs or strip not in labels:
            return None
        holding = {self._loc_strip.get(loc) for loc in self._unread_locs}
        i = labels.index(strip)
        for k in range(1, len(labels) + 1):
            cand = labels[(i + k) % len(labels)]
            if cand in holding:
                return cand
        return None

    # ------------------------------------------------------------------
    # Moving on after a read (Knut, #182 5956210745 and 5958921500)
    # ------------------------------------------------------------------

    def set_question_probe(self, probe: "Callable[[], bool] | None") -> None:
        """Tell the manager how to ask whether a question window is open."""
        self._question_open = probe

    def set_before_goto_patch(self,
                              hook: "Callable[[str], None] | None") -> None:
        """Called with the location before every patch goto sent by itself."""
        self._before_goto_patch = hook

    def set_goto_patch_refused(self,
                               hook: "Callable[[str], None] | None") -> None:
        """Called with the location when the engine refuses a patch goto
        (``patch_not_found``), so whoever was told about it before it went
        out (`set_before_goto_patch`) stops waiting for it to land."""
        self._goto_patch_refused = hook

    def _next_strip_after(self, strip: str) -> "str | None":
        """The chart's strip after *strip*, or None when it is the last."""
        labels = [str(s.get("strip", "")).strip()
                  for s in (self._session_strips or [])]
        labels = [x for x in labels if x]
        try:
            i = labels.index(strip)
        except ValueError:
            return None
        return labels[i + 1] if i + 1 < len(labels) else None

    def _after_a_read(self, mode: str, at: str, all_done_news: bool,
                      completion_was_shown: "bool | None" = None) -> None:
        """After a strip or patch is read, decide where the reader goes next.

        *mode* is ``"strip"`` (from `strip_ready`) or ``"patch"`` (from the
        `spot_ready` that follows a `patch_read`); *at* is where the engine
        says it now is.

        THREE RULES, BY HOW MUCH OF THE CHART IS STILL UNREAD.

        * **Nothing unread** (or unknown): the beta-4 rule. The engine stays on
          a complete chart after a strip read (`incflag = 2`, a next-unread
          search that finds nothing), so ChromIQ moves to the next strip, and
          stays on the last one. Knut, #182 5956210745: *"the focus should jump
          to the next strip after the one I completed"*; 5958921500, Q1:
          *"Stay at the last strip."* In patch mode the engine already steps to
          the next patch itself (`incflag = 1`).
        * **The next one is also the nearest unread one**: go there. That is
          every ordinary read of a fresh chart, and nobody is asked anything.
        * **They differ**: Knut, 5958921500, Q2: *"re-reading a read strip
          should not jump to next unread, but instead ask with a popup that
          appears only one time per started measurement … then, the behaviour
          chosen by the user is continued until the measurement is stopped"*.
          So the decision is held and `unread_choice_wanted` asks; the answer
          is kept in `_unread_policy` and every later read follows it.

        Never in stock chartread (*"This function only applies to ChromIQ
        measurement engine"*), never in the whole-sheet modes (they report no
        per-strip read), not when the completion window is about to open, not
        under guided refinement, not while a Skip is still being delivered,
        and not once anything else has been sent since the read: a window's
        "read it again", a click on the preview and the user's own f, b and n
        all arrive as commands and clear `_just_read_*`. While a question
        window is open the decision is held, and the tab releases it when the
        window closes (see :meth:`release_held_strip_move`). A goto is never
        sent to where the engine already is.
        """
        if mode == "strip":
            just_read = self._just_read_strip
            self._just_read_strip = None
        else:
            just_read = self._just_read_patch
            self._just_read_patch = None
        at = str(at or "").strip()
        if not just_read or not self._engine_active:
            return
        if self._spot_mode != (mode == "patch"):
            return
        if completion_was_shown is None:
            completion_was_shown = bool(getattr(self, "_completion_shown",
                                                False))
        if all_done_news and not completion_was_shown:
            # Every strip has a reading, but one set aside by "Was a strip
            # read twice?" still holds another strip's colours: the reader
            # goes there, as the window said it would (review of bc038bc7).
            aside = self.set_aside_strips() if mode == "strip" else []
            if aside and not self._read_twice_pending and at != aside[0]:
                log.info("every strip read; strip %s was set aside, so the "
                         "reader goes there", aside[0])
                self.goto_strip(aside[0])
            return
        if self._guided_state not in ("idle_done", "disabled"):
            return
        if self._pending_post_retry_key is not None:
            return
        ctx = {"mode": mode, "read": just_read, "at": at}
        probe = self._question_open
        if (probe is not None and probe()) or self._read_twice_pending:
            # A window is asking, or "Was a strip read twice?" is about to:
            # its "Re-read" answer chooses the next strip itself.
            self._held_after_read = ctx
            return
        self._decide_after_read(ctx)

    def note_completion_shown(self) -> None:
        """The tab has closed the chart for this session: the completion
        window was shown (or its log line written instead).

        Knut, #182 6154440320 (4.3.5 beta 3): after "All Strips Read" he
        chose Re-read Individual Strips, read strip C, and the reader stayed
        on C; every strip after that he had to pick by hand. The engine
        reports ``all_done`` with every read of a complete chart, and that
        was still taken as the news that holds the reader where it is for
        the completion window, which had long been shown. From here on a
        read of the finished chart follows the beta-4 rule like any other:
        the reader goes to the next strip (and stays on the last one).
        Guided refinement keeps its own order (``_guided_state``)."""
        self._completion_shown = True

    def _decide_after_read(self, ctx: dict) -> None:
        """Carry out (or ask about) the move after a read — see _after_a_read."""
        mode, read, at = ctx["mode"], ctx["read"], ctx["at"]
        if mode == "strip":
            nxt = self._next_strip_after(read)
            unread = self._first_unread_strip_after(read)
            if unread is None:
                # The beta-4 rule: only where the engine stayed put.
                if at != read or nxt is None:
                    return
                log.info("strip %s read; moving the reader on to strip %s",
                         read, nxt)
                self.goto_strip(nxt)
                return
            if nxt == unread:
                if at != nxt:
                    log.info("strip %s read; moving the reader on to strip %s",
                             read, nxt)
                    self.goto_strip(nxt)
                return
            choice = self._unread_policy
            if choice is None:
                self._ask_unread_choice(ctx)
                return
            # "Continue to next" on the last strip stays there (Q1), which
            # has to be SENT: the engine has already jumped to an unread one.
            target = (nxt or read) if choice == "next" else unread
            if at != target:
                log.info("strip %s read; %s: moving the reader to strip %s",
                         read, choice, target)
                self.goto_strip(target)
            return
        nxt = self._next_loc_after(read)
        unread = self._first_unread_loc_after(read)
        if unread is None or nxt is None or nxt == unread:
            return                      # the engine's own step is the answer
        choice = self._unread_policy
        if choice is None:
            self._ask_unread_choice(ctx)
            return
        if choice == "unread" and at != unread:
            log.info("patch %s read; jumping the reader to unread patch %s",
                     read, unread)
            self._goto_patch_noting(unread)

    def _ask_unread_choice(self, ctx: dict) -> None:
        self._held_after_read = ctx
        self.unread_choice_wanted.emit(self.unread_patch_count(), ctx["mode"])

    def unread_choice_pending(self) -> bool:
        """Whether a read is waiting for "Continue to next / Jump to unread"."""
        return self._held_after_read is not None and self._unread_policy is None

    def answer_unread_choice(self, choice: "str | None") -> None:
        """Record the answer to M-UNREAD-NEXT-OR-JUMP-*.

        ``"next"`` or ``"unread"`` is kept for the rest of the measurement and
        the held decision is carried out when the window's release comes
        (:meth:`release_held_strip_move`). ``None`` is a dismissal (the X,
        Escape): nothing is stored, the engine's own move stands, and the next
        read that needs an answer asks again. That cannot loop: it asks only
        after another read.
        """
        if choice in ("next", "unread"):
            self._unread_policy = choice
            return
        self._held_after_read = None

    def _goto_patch_noting(self, loc: str) -> None:
        hook = self._before_goto_patch
        if hook is not None:
            try:
                hook(loc)
            except Exception:      # noqa: BLE001 — the jump still has to go
                log.warning("before-goto hook failed for %s", loc,
                            exc_info=True)
        self.goto_patch(loc)

    def release_held_strip_move(self) -> None:
        """Make the decision after a read that a question window held back.

        Called by the tab once its last measurement window has closed. If the
        answer was "read it again", that answer was sent as a command and has
        already cleared the held decision, so nothing happens here. Otherwise
        the decision is made now, which may itself ask: the unread question
        is raised straight from a read or from here, never on top of another
        window.
        """
        ctx = self._held_after_read
        if ctx is None:
            return
        if self._read_twice_pending:
            return                      # "Was a strip read twice?" asks first
        probe = self._question_open
        if probe is not None and probe():
            return                      # another window is still asking
        self._held_after_read = None
        if not self._engine_active or not getattr(self._runner, "is_running",
                                                   True):
            return
        self._decide_after_read(ctx)

    # ------------------------------------------------------------------
    # Was a strip read twice? (#182, Knut 5963903650 Q5)
    # ------------------------------------------------------------------

    def _learn_measured_strips(self, chart: "str | None") -> None:
        """What the read-twice check compares with, at session_start.

        The strips the file being resumed already holds (``<chart>.ti3``, the
        same file `_build_read_map` asks, ``-r`` only), and the chart's design
        values per strip so strips designed alike are never compared. Anything
        unreadable leaves the check with less to compare, never with a guess.
        """
        self._measured_strips = {}
        self._design_strips = {}
        self._design_xyz_rows = {}
        self._design_paper_xyz = None
        self._read_twice_pending = []
        self._suspect_strips = {}
        if not chart or not self._loc_strip:
            return
        from pathlib import Path as _P

        from workflow.strip_read_twice import xyz_to_lab
        from workflow.ti3_analysis import parse_ti3
        ti2 = _P(chart)
        try:
            design = parse_ti3(ti2)
            if len(design.rgb):
                self._design_strips = self._by_strip(
                    {loc: tuple(float(v) for v in dev)
                     for loc, dev in zip(design.sample_locs, design.rgb)})
            self._learn_design_xyz(design)
        except Exception:      # noqa: BLE001 — never block a measurement
            log.warning("read-twice check: no design values from %s", chart,
                        exc_info=True)
        ti3 = ti2.with_suffix(".ti3")
        if not (self._is_resume and ti3.is_file()):
            return
        try:
            data = parse_ti3(ti3)
            self._measured_strips = self._by_strip(
                {loc: xyz_to_lab(xyz)
                 for loc, xyz in zip(data.sample_locs, data.xyz)})
        except Exception:      # noqa: BLE001 — never block a measurement
            log.warning("read-twice check: could not read what %s already "
                        "holds", ti3, exc_info=True)

    def _learn_design_xyz(self, design) -> None:
        """The chart's expected XYZ per strip in the order the strip is read
        (the read map's order, `_build_read_map`) and its brightest expected
        colour, for `slipped_strip.shift_in_strip_read`: the paper the shift
        score compares the end readings with, and the OTHER rows a reading
        must not fit better (a strip swiped in place of another is not a
        shift). Anything missing leaves them empty: the score then takes the
        strip's own brightest colour and skips the other-row guard."""
        xyz = {loc: tuple(float(v) for v in x)
               for loc, x in zip(design.sample_locs, design.xyz)}
        if not xyz:
            return
        rows: dict = {}
        for loc in self._read_order:
            s = self._loc_strip.get(loc)
            if s and loc in xyz:
                rows.setdefault(s, []).append(xyz[loc])
        self._design_xyz_rows = rows
        self._design_paper_xyz = max(xyz.values(), key=lambda v: v[1])

    def _by_strip(self, values: dict) -> dict:
        """{strip: [value, ...]} in place order, from {loc: value}."""
        out: dict = {}
        for loc, strip in self._loc_strip.items():
            if not strip or loc not in values:
                continue
            rest = loc[len(strip):]
            pos = int(rest) if rest.isdigit() else 0
            out.setdefault(strip, []).append((pos, values[loc]))
        return {k: [v for _p, v in sorted(vs, key=lambda t: t[0])]
                for k, vs in out.items()}

    def set_expected_for_slip_check(self, fn) -> None:
        """*fn* maps the engine's strip patches to the same patches with the
        expected colours the Measure tab judges against (its
        `_with_expected`), for `_check_part_of_strip_slipped` and the "Strip
        read OK" line. None: the engine's own."""
        self._expected_for_slip_check = fn

    def _worst_de_as_shown(self, ev: dict) -> float:
        """The strip's worst ΔE for "Strip read OK", counted from the expected
        colours the preview and its cards count from (UMM 10.6b); the engine's
        own figure when they are the same or cannot be asked."""
        worst = ev.get("worst_de", 0)
        adapt = getattr(self, "_expected_for_slip_check", None)
        raw = ev.get("patches")
        if adapt is None or not isinstance(raw, list) or not raw:
            return worst
        try:
            shown = adapt(raw)
            if [p.get("de") for p in shown] != [p.get("de") for p in raw]:
                return max(float(p.get("de", 0)) for p in shown)
        except Exception:      # noqa: BLE001 - a log line, the engine's own then
            log.debug("the strip's worst ΔE could not be counted", exc_info=True)
        return worst

    def _worst_de_both(self, ev: dict) -> dict:
        """The app log's two worst ΔE of a strip: ``worst_de`` as the preview
        and its cards count it, and ``worst_de_chart_values``, the reading
        engine's own figure (since 4.3.129 from the converted estimate too, but
        with the strip's lightness scaled to the chart's), when they differ."""
        shown, own = self._worst_de_as_shown(ev), ev.get("worst_de")
        return ({"worst_de": own} if own is None or shown == own else
                {"worst_de": shown,
                 "worst_de_chart_values": round(float(own), 2)})

    def _check_part_of_strip_slipped(self, ev: dict, patches):
        """Forum post 149786: a run of this strip's readings is shifted by one
        patch while the rest is in step (the reader started on the paper and
        fell back into step where it missed a boundary). The engine's net only
        tries the whole strip, so it cannot see this; `workflow.slipped_strip`
        tries runs of neighbouring patches with the net's own thresholds.

        It also finds a whole strip the net missed (the net judges with the
        chart's design colours, a verification sheet is judged against the
        profile's prediction) and a strip FILED BACK TO FRONT: the engine
        turns a strip round when its colours fit the other direction better,
        which a strip that slipped from end to end can do (agent 14 saw all 13
        patches of one stored reversed, ``"reversed": true``, and nothing
        asked).

        Only with "Warn me if a strip looks misaligned" on, and only when the
        engine's net said nothing about this strip. Marks the event
        ``misaligned`` (so the strip's readings confirm nothing, #210) and
        returns the finding `strip_partly_misaligned` carries, or None."""
        if not getattr(self, "_safenet_on", False):
            return None
        try:
            if int(ev.get("misaligned", 0) or 0) != 0:
                return None
        except (TypeError, ValueError):
            return None
        if not isinstance(patches, list):
            return None
        # THE EXPECTED COLOURS THE PREVIEW JUDGES WITH. On a verification
        # sheet ChromIQ printed, those are the run profile's prediction
        # (`workflow.verify_expected`), and the engine's own are the chart's
        # design colours, which a real print misses by 20 to 50 ΔE: measured
        # on screen with jctay's chart rebuilt, his strip-36 slip fitted its
        # neighbours' design colours at 37 ΔE (the net's bar is 35) and went
        # unseen; against the prediction it fits at 0.2. The tab hands its
        # `_with_expected` over (`set_expected_for_slip_check`).
        raw = patches
        adapt = getattr(self, "_expected_for_slip_check", None)
        if adapt is not None:
            try:
                patches = adapt(patches)
            except Exception:      # noqa: BLE001 - the engine's own then
                log.debug("expected colours for the slip check failed",
                          exc_info=True)
        from workflow.slipped_strip import (shift_in_strip_read,
                                            slipped_run_in_strip_read)
        run = slipped_run_in_strip_read(patches)
        if run is None:
            # 4.3.50: the first (or last) two or three readings scored
            # together (workflow/strip_shift.py), against the chart's own
            # expected colours, which its limits were measured with. The
            # same question as every finding above, never a refusal.
            strip_now = str(ev.get("strip", "?")).strip().upper()
            rows = getattr(self, "_design_xyz_rows", None) or {}
            others = [r for s, r in rows.items()
                      if str(s).strip().upper() != strip_now]
            run = shift_in_strip_read(raw, getattr(self, "_design_paper_xyz",
                                                   None), others)
        if run is None:
            return None
        locs = [str(p.get("loc") or "?") for p in patches]
        first, last = locs[run.first], locs[run.last]
        # Never 0: a strip filed back to front in step has offset 0, and the
        # judge reads ``misaligned`` 0 as "nothing wrong" (#210).
        ev["misaligned"] = run.offset or 1
        ev["slipped_run"] = {"first": first, "last": last,
                             "offset": run.offset,
                             "reversed": run.reversed}
        strip = str(ev.get("strip", "?")).strip().upper()
        return self._slip_finding(strip, locs, run)

    def _slip_finding(self, strip: str, locs: list, run) -> dict:
        """The dict `strip_partly_misaligned` carries, for *run* (a
        `workflow.slipped_strip.SlippedRun`) over the patches *locs*."""
        first, last = locs[run.first], locs[run.last]
        whole = run.covers(len(locs)) and not getattr(run, "shift_k", 0)
        log.warning("strip %s: patches %s to %s look %s (mean dE76 %.1f as "
                    "read, %.1f %s; dE00 %s / %s)%s", strip, first, last,
                    "filed back to front" if run.reversed else
                    f"read {abs(run.offset)} patch(es) "
                    + ("late" if run.offset > 0 else "early"),
                    run.base_de, run.shifted_de,
                    "the other way round" if run.reversed else "shifted",
                    run.base_de00, run.shifted_de00,
                    (f"; shift score at the {run.kind}, {run.shift_k} "
                     "reading(s)") if getattr(run, "shift_k", 0) else "")

        return {
            "strip": strip, "offset": run.offset, "reversed": run.reversed,
            "whole": whole,
            # The patches every number is averaged over, and apart from
            # them the one the slip pushed out of step.
            "first": locs[run.run_first], "last": locs[run.run_last],
            "lead": locs[run.lead] if run.lead is not None else None,
            "lead_paper": run.lead_paper,
            # ...and all of them when there are two (a strip two patches out,
            # review 36), in strip order
            "leads": [locs[i] for i in getattr(run, "leads", ())],
            # A short slip says where it sits (agent 19's study, approved by
            # Basti 2026-10-23): "start" / "end" next to the patch that read
            # the paper, "middle" with the patch read twice, so the question
            # can say what happened there; "single" when the run is one patch.
            "kind": run.kind,
            "twice": locs[run.twice] if run.twice is not None else None,
            "single": run.single,
            # 4.3.50: a finding of the shift score at an end, resting on
            # this many readings there (1, 2 or 3; 0 for the rules above):
            # its own words say only what that score measured.
            "shift_k": int(getattr(run, "shift_k", 0) or 0),
            # ΔE00, the unit of the report's tables (None only if the
            # ΔE00 sums failed, and then the window says "?").
            "base": run.base_de00, "best": run.shifted_de00,
        }

    def _engine_slip_finding(self, ev: dict, readings=None) -> dict:
        """The engine's whole-strip net flagged a strip (``strip_misaligned``:
        ``offset``, ``other_direction``). Its finding, described as the
        part-of-a-strip check describes its own: the patches named, the
        figures ΔE00 averaged over them, and the direction right. When
        ChromIQ's own check finds the slip in these readings, its finding is
        used as it is; otherwise the engine's shift is measured as given
        (`slipped_strip.whole_strip_shift`). Never raises: without the
        strip's readings the patches and figures are "?" and the direction is
        the engine's. *readings*: the strip's patches when no strip_read
        carried them (a dual strip's first pass, `_pass_one_doubt`)."""
        strip = str(ev.get("strip", "?")).strip().upper()
        try:
            off = int(ev.get("offset", 0) or 0)
        except (TypeError, ValueError):
            off = 0
        rev = bool(ev.get("other_direction"))
        fallback = {"strip": strip, "offset": off or 1, "reversed": rev,
                    "whole": True, "engine": True, "shift": abs(off) or 1,
                    "first": None, "last": None, "lead": None,
                    "lead_paper": False, "kind": "", "twice": None,
                    "single": False, "base": None, "best": None}
        held = ((strip, readings) if readings
                else getattr(self, "_last_strip_patches", None))
        if not held or held[0] != strip or not off:
            log.warning("strip %s: the engine's net flagged a shift of %s "
                        "without this strip's readings at hand", strip, off)
            return fallback
        patches = held[1]
        adapt = getattr(self, "_expected_for_slip_check", None)
        if adapt is not None:
            try:
                patches = adapt(patches)
            except Exception:      # noqa: BLE001 - the engine's own then
                log.debug("expected colours for the slip finding failed",
                          exc_info=True)
        try:
            from workflow.slipped_strip import (find_slipped_run,
                                                strip_read_labs,
                                                whole_strip_shift)
            meas, exp = strip_read_labs(patches)
            run = find_slipped_run(meas, exp)
            forced = run is None or (abs(off) > 1 and not run.reversed)
            if forced:
                run = whole_strip_shift(meas, exp, off, rev)
            if run is None:
                return fallback
            locs = [str(p.get("loc") or "?") for p in patches]
            f = self._slip_finding(strip, locs, run)
            if forced:
                f["whole"] = True     # the net's finding is the whole strip
            f["engine"] = True
            f["shift"] = abs(run.offset) or 1
            return f
        except Exception:          # noqa: BLE001 - a question, never a crash
            log.warning("strip %s: could not describe the engine's slip",
                        strip, exc_info=True)
            return fallback

    def _skipped_patch(self, strip: str, ev: "dict | None") -> "dict | None":
        """4.3.149: the finding `strip_partly_misaligned` carries when the ruler shows
        that a patch of *strip* was passed over although ArgyllCMS accepted the strip
        (`workflow.strip_reasons`), or None. *ev*: its strip_read (or the dual_pass_one of
        a dual strip), for the patches' names and the direction. Without a ruler record
        of this very reading always None."""
        look = getattr(self, "_strip_look", None)
        if (not look or not ev or str(look.get("strip") or "").strip() != str(strip).strip()
                or str(ev.get("strip") or "").strip() != str(strip).strip()):
            return None
        from workflow.strip_reasons import skipped_patch
        f = skipped_patch(look, ev.get("patches"), bool(ev.get("reversed")))
        if f is None:
            return None
        log.warning("strip %s: the ruler shows a gap of %s patches between %s and %s: a "
                    "patch was probably skipped", strip, f["pitches"], f["first"], f["last"])
        return {"strip": str(strip).strip(), "kind": "skipped", **f}

    def _refusal_reason(self, strip: "str | None" = None) -> "dict | None":
        """4.3.149: what the ruler record of the refused reading shows about "Not enough
        patches" (`workflow.strip_reasons.refusal`), or None. *strip*: the event's strip,
        when it names one. Never for the second pass of a dual scan: the record is the
        first pass's, and that one was read."""
        look = getattr(self, "_strip_look", None)
        if not look or look.get("result") != "misread":
            return None
        label = str(look.get("strip") or "").strip()
        if strip and str(strip).strip() != label:
            return None
        from workflow.strip_reasons import refusal
        pitch = None
        try:
            lights = getattr(self, "_strip_lights", None)
            if lights is not None:
                pitch = lights.geometry().get(label, {}).get("pitch_mm")
        except Exception:      # noqa: BLE001 - without it "another sheet" is never said
            log.debug("strip %s: no patch spacing of the chart", label, exc_info=True)
        f = refusal(look, pitch)
        if f is not None:
            log.info("strip %s refused (%s): the ruler shows %s, %s of %s patches seen",
                     label, look.get("reason"), f["kind"], f["seen"], f["expected"])
        return f

    def _pass_one_doubt(self, strip: str, skipped: "dict | None" = None) -> "dict | None":
        """What ChromIQ would ask about dual strip *strip* once both its passes
        are read, found from its first pass alone (2026-12-31), or None.

        Only the first (lamp) pass is compared with the chart, before as after
        the second one, so nothing is guessed here: the engine says which strip
        it looks like and whether its misalignment net flags it (event
        dual_pass_one, the same functions as after both passes), and the checks
        below are the ones its strip_read goes through. Nothing is remembered:
        the strip is not read yet. No event (an older helper), an ending under
        way, or anything that goes wrong: None, and the question comes after
        the second pass as before."""
        ev, self._pass_one_ev = getattr(self, "_pass_one_ev", None), None
        if (not ev or str(ev.get("strip") or "") != strip
                or self._an_ending_is_under_way()):
            return None
        try:
            other = str(ev.get("other") or "").strip()
            if other:
                return {"kind": "other", "strip": strip, "like": other}
            patches = ev.get("patches")
            if int(ev.get("misaligned") or 0):
                f = self._engine_slip_finding(ev, patches)
            else:
                f = self._check_part_of_strip_slipped(dict(ev), patches)
            if f is not None:
                return {"kind": "reversed" if f.get("reversed") else "slip",
                        "strip": strip}
            _labs, twice = self._find_read_twice(strip, patches)
            if twice is not None:
                return {"kind": "twice", "strip": strip, "like": twice.like}
            if skipped is not None and getattr(self, "_safenet_on", False):
                return {**skipped, "strip": strip}
        except Exception:      # noqa: BLE001 - asked after pass 2, as before
            log.warning("dual scan: the first pass of strip %s could not be "
                        "checked", strip, exc_info=True)
        return None

    def _find_read_twice(self, strip: str, patches) -> tuple:
        """(the strip's colours, the strip it looks like read again or None).
        Only looks; `_check_read_twice` remembers."""
        from workflow.strip_read_twice import looks_read_twice, xyz_to_lab
        vals = {}
        for p in patches:
            if not isinstance(p, dict):
                continue
            loc, xyz = str(p.get("loc") or "").strip(), p.get("xyz")
            if loc and isinstance(xyz, (list, tuple)) and len(xyz) == 3:
                vals[loc] = xyz_to_lab(xyz)
        labs = self._by_strip(vals).get(strip) or [
            v for _l, v in sorted(vals.items(), key=lambda kv: (
                len(kv[0]), kv[0]))]
        found = None
        if (self._engine_active and not self._spot_mode
                and self._guided_state in ("idle_done", "disabled")
                and not self._wrong_strip_warned):
            # A reading already asked about and not kept is another
            # strip's, filed in the wrong place: never compare with it.
            trusted = {k: v for k, v in self._measured_strips.items()
                       if k not in self._suspect_strips}
            found = looks_read_twice(strip, labs, trusted,
                                     self._design_strips.get)
        return labs, found

    def _check_read_twice(self, strip: str, patches) -> "object | None":
        """Compare the strip just read with the strips already measured.

        Only the ChromIQ engine's strip mode reports a strip with its
        readings; patch by patch and the whole-sheet modes never get here.
        Not under guided refinement, whose own navigation answers what is read
        next, and not when chartread's own wrong-strip prompt has already
        asked about this read. A strip is never compared with itself, so a
        strip read again where the reader is (C re-read on C) is never asked
        about. The reading is remembered either way, as the strip the engine
        filed it under.
        """
        if not strip or not isinstance(patches, list):
            return None
        try:
            labs, found = self._find_read_twice(strip, patches)
            self._measured_strips[strip] = labs
            self._suspect_strips.pop(strip, None)    # a new reading of it
            if found is not None:
                self._suspect_strips[strip] = found.like
        except Exception:      # noqa: BLE001 — never block a measurement
            log.warning("read-twice check failed for strip %s", strip,
                        exc_info=True)
            return None
        if found is not None:
            log.info("strip %s looks like strip %s read again (median "
                     "dE76 %.2f); asking", found.strip, found.like,
                     found.median_de76)
            pair = (found.strip, found.like)
            q = self._read_twice_pending
            # The question on screen (the first) stays as it is; a newer
            # alarm about a strip already WAITING replaces that waiting one,
            # since only the strip's latest reading is still in question.
            rest = [x for x in q[1:] if x[0] != found.strip]
            self._read_twice_pending = q[:1] + rest + [pair] \
                if (not q or q[0] != pair) else q[:1] + rest
        return found

    def read_twice_waiting_strips(self) -> "set[str]":
        """Every strip a question of "Was a strip read twice?" is waiting
        about (on screen or queued): the tab holds those readings unjudged
        until the answer (Knut, #182 6094941512). Only while the strip's
        LATEST reading is the one in question: a newer reading the check did
        not find suspect replaces it in the engine and in the saved file, so
        that one is judged at once (review R1 of 4.3.4 beta 1)."""
        return {str(s) for s, _like in self._read_twice_pending
                if s in self._suspect_strips}

    def read_twice_pending(self) -> "tuple[str, str] | None":
        """(strip, like) of the question to ask (the oldest waiting), or None."""
        return self._read_twice_pending[0] if self._read_twice_pending else None

    def answer_read_twice(self, choice: "str | None") -> None:
        """Record the answer to M-STRIP-READ-TWICE.

        ``"reread"`` sends the reader back to the strip, which also cancels
        the held move after the read (any command does). ``"was_like"`` (the
        reading was the other strip, read on purpose) sends it to that other
        strip instead. Either way the strip's reading is set aside: it is
        never compared with again and the strip counts as unread until it is
        read again. ``"keep"`` and a
        dismissal (None) keep the reading; the held move is then made when the
        window's release comes, which may ask the unread question next.
        """
        if not self._read_twice_pending:
            return
        # Always the pair that was SHOWN: the oldest. Any later one waits and
        # is asked when this window's release comes.
        pending = self._read_twice_pending.pop(0)
        strip, like = pending
        self.note_question_answer(strip, "read_twice", choice or "closed")
        if choice in ("reread", "was_like"):
            # The reading filed under *strip* is not that strip's: until it
            # is read again the strip counts as unread, so the read map steers
            # back to it and the chart is not called complete while it holds
            # another strip's colours (Knut 5969949735: "Re-read strip A",
            # then strip B read instead, left B's readings saved as A).
            self._unread_locs.update(
                loc for loc, s in self._loc_strip.items()
                if s == strip and loc not in self._padding_locs)
            if choice == "was_like" and self._engine_files_as:
                # "I READ STRIP B" (Knut, #182 6102031563): "those values
                # should be counted as strip B values and judged in the
                # neighbour check for the strip B values ... and then focus
                # for next read stays at F, because that is the unread that I
                # was supposed to read". The engine moves the reading onto
                # {like} (it replaces that strip's reading, in the saved file
                # too), leaves {strip} unread and puts the reader on it; its
                # strip_filed_as event (handled in on_event) carries the
                # reading as {like}'s, which the tab judges as {like}.
                log.info("read twice: strip %s's reading is strip %s's; the "
                         "engine files it there, the reader stays on %s",
                         strip, like, strip)
                if self._file_as_must_wait():
                    # THE ENGINE TAKES file_as ONLY AT ITS STRIP MENU (review
                    # of fd8415715). An instrument reads while this window is
                    # open, so the engine can be mid-swipe or at a question
                    # (a misread's retry, an unexpected response, "Done?"),
                    # where the command is consumed and dropped: measured on
                    # the replay instrument, no strip_filed_as, no
                    # file_as_refused, the reading still under {strip} and
                    # {like}'s old one kept. Held, and sent at the next strip
                    # menu (_flush_held_file_as), like a held calibration.
                    self._held_file_as.append((strip, like))
                    log.info("read twice: the engine is not at its strip "
                             "menu; file_as %s -> %s is held until it is",
                             strip, like)
                    if self.earlier_reading_comes_back(strip):
                        self._earlier_back.add(strip)
                    return
                if self.earlier_reading_comes_back(strip):
                    self._earlier_back.add(strip)
                self.send_command(self._file_as_command(strip, like))
                return
            target = strip if choice == "reread" else like
            log.info("read twice: strip %s's reading set aside; reader to "
                     "strip %s (%s)", strip, target, choice)
            self.goto_strip(target)
        else:
            self._suspect_strips.pop(strip, None)
            log.info("read twice: strip %s kept as read (%s)", strip,
                     choice or "dismissed")

    def _file_as_must_wait(self) -> bool:
        """Is the engine anywhere but its strip menu (mid-swipe, or at a
        question), so that a file_as would be swallowed there?"""
        return bool(self._scan_in_progress
                    or self._at_retry_prompt
                    or self._at_unread_prompt
                    or getattr(self, "_sensor_warning_open", False))

    def _flush_held_file_as(self) -> None:
        """Send the oldest held file_as now that the engine is at its strip
        menu. One per menu: the engine answers it with another strip_ready,
        which sends the next."""
        if not self._held_file_as or self._file_as_must_wait():
            return
        if self._an_ending_is_under_way():
            for strip, like in self._held_file_as:
                log.warning("read twice: the measurement is ending; strip "
                            "%s's reading was never filed as strip %s and "
                            "stays set aside", strip, like)
                if strip in self._earlier_back:
                    self._earlier_back.discard(strip)
                    self.earlier_reading_lost.emit(strip)
            self._held_file_as = []
            return
        strip, like = self._held_file_as.pop(0)
        log.info("read twice: the engine is at its strip menu; file_as %s "
                 "-> %s sent", strip, like)
        self.send_command(self._file_as_command(strip, like))

    # ------------------------------------------------------------------
    # "Turn this strip round" (R2, 4.3.39; jctay, forum 150222 / 150236)
    # ------------------------------------------------------------------

    def can_turn_strips(self) -> bool:
        """Can the engine of this session turn a strip's readings round
        ({"cmd":"turn"}, session_start "turn")? An older engine, stock
        chartread and patch-by-patch reading cannot."""
        return bool(self._engine_turns and self._engine_active
                    and not self._spot_mode)

    def turn_strip(self, strip: str) -> bool:
        """The person's answer "Turn this strip round" to M-STRIP-REVERSED:
        ask the engine to reverse the order of the readings it filed under
        *strip* and save them so. Sent at once when the engine is at its strip
        menu, else held for the next one (as "I read strip B" is). Only ever
        called from that button; returns False when it cannot be done."""
        strip = str(strip or "").strip()
        if not strip or not self.can_turn_strips():
            return False
        if self._an_ending_is_under_way():
            log.warning("turn: the measurement is ending; strip %s stays "
                        "as it was filed", strip)
            return False
        log.info("turn: the person asked to turn strip %s's readings round",
                 strip)
        if self._file_as_must_wait():
            self._held_turns.append(strip)
            log.info("turn: held until the engine is at its strip menu")
            return True
        self.send_command({"cmd": "turn", "strip": strip})
        return True

    def _flush_held_turn(self) -> None:
        """Send the oldest held turn now that the engine is at its strip
        menu; one per menu, as the engine answers it with a strip_ready."""
        if not self._held_turns or self._file_as_must_wait():
            return
        if self._an_ending_is_under_way():
            for strip in self._held_turns:
                log.warning("turn: the measurement is ending; strip %s was "
                            "never turned round", strip)
            self._held_turns = []
            return
        strip = self._held_turns.pop(0)
        log.info("turn: the engine is at its strip menu; turn %s sent", strip)
        self.send_command({"cmd": "turn", "strip": strip})

    def _file_as_command(self, strip: str, like: str) -> dict:
        """The engine's file_as for "I read strip *like*", asking it to give
        *strip* its earlier reading back when that one was valid (Basti,
        2026-10-21)."""
        cmd = {"cmd": "file_as", "strip": strip, "as": like}
        if strip in self._earlier_back:
            cmd["earlier"] = "keep"
        return cmd

    def _strip_has_valid_reading(self, strip: str) -> bool:
        """Has *strip* a reading of its own right now: every patch of it read
        (this session or the file being resumed), and none of it set aside by
        "Was a strip read twice?"."""
        locs = [loc for loc, s in self._loc_strip.items()
                if s == strip and loc not in self._padding_locs]
        if not locs or strip in self._suspect_strips:
            return False
        return not any(loc in self._unread_locs for loc in locs)

    def earlier_reading_comes_back(self, strip: str) -> bool:
        """Will "I read strip B" give *strip* (the strip the engine filed the
        reading in question under) back the valid reading it had before that
        swipe? Basti, 2026-10-21: yes, whenever it had one and the engine can;
        a strip that had none stays unread. Asked by the window before it is
        shown (its line for that button says which), and when it is answered.
        """
        return bool(self._engine_files_as and self._engine_keeps_earlier
                    and self._had_valid_reading.get(str(strip), False))

    def set_aside_locs(self) -> "set[str]":
        """Patches whose reading was asked about and NOT kept, and that have
        not been read again since (review of bc038bc7): they hold another
        strip's colours, so they count as unread for the progress figure and
        the completion check, and never reach the saved measurement."""
        return {loc for loc in self._unread_locs
                if self._loc_strip.get(loc) in self._suspect_strips}

    def set_aside_strips(self) -> "list[str]":
        """The strips of :meth:`set_aside_locs`, in reading order."""
        held = {self._loc_strip.get(loc) for loc in self.set_aside_locs()}
        labels = [str(s.get("strip", "")).strip()
                  for s in (self._session_strips or [])]
        return [x for x in labels if x and x in held]

    def take_set_aside_locs(self) -> "set[str]":
        """:meth:`set_aside_locs`, then forget them (the session has ended and
        they are about to be removed from its file)."""
        locs = self.set_aside_locs()
        self._suspect_strips = {}
        return locs

    # ------------------------------------------------------------------
    # The pause between pages (jctay, forum 149802; Basti 2026-10-23)
    # ------------------------------------------------------------------

    def _page_pause_applies(self) -> bool:
        """Engine strip reading of a chart, outside guided re-reading."""
        return bool(self._page_pause_on and self._engine_holds
                    and self._engine_active and not self._spot_mode
                    and not self._whole_sheet and not self._external_values
                    and self._guided_state in ("idle_done", "disabled"))

    def _ask_hold_after(self, strip: str) -> None:
        """At *strip*'s menu: hold after it once it is read. Written straight
        to the engine, not through send_command, because it decides nothing
        about where the reader goes (the move after a read must stand)."""
        strip = str(strip or "").strip()
        if not strip or not self._page_pause_applies():
            return
        if self._an_ending_is_under_way():
            return
        import json as _json
        self._hold_after_for = strip
        self._runner.write_stdin(_json.dumps(
            {"cmd": "hold_after", "strip": strip}) + "\n")

    # ------------------------------------------------------------------
    # The hold while a window about the measurement is open
    # (agent 30, 2026-10-23: Basti's ColorMunki hand test, for the windows
    # that finish it; 4.3.133: for every question about an accepted strip)
    # ------------------------------------------------------------------

    def _window_hold_applies(self) -> bool:
        """Engine strip or patch-by-patch reading, with an engine that can
        hold at that menu.

        PATCH BY PATCH TOO (agent 33, 2026-10-23). On a complete chart the
        engine stays armed at a patch, and a ColorMunki's or i1Pro's button
        triggers a spot reading as it triggers a strip (munki_imp.c:2101-
        2133): a press behind "All Patches Read" replaced an already-read
        patch, and the autosave wrote it at once (replay engine, 4.3.9 and
        4.3.10 before this)."""
        holds = (self._engine_holds_here_patch if self._spot_mode
                 else self._engine_holds_here)
        return bool(self._engine_active and holds
                    and not self._whole_sheet
                    and not self._external_values
                    and self._runner.is_running)

    def hold_for_window(self) -> None:
        """A window is about to open while the engine waits, or is about to
        wait, for the next strip or patch: the engine holds there, so a press
        of the instrument's button behind the window is only reported and
        reads nothing. Without the hold the engine stays armed, and a press
        and a slide read a strip behind the window: that strip again after the
        last one (replay engine, 4.3.9 and 4.3.10), or, while "Strip Read
        Quickly" asks about C, the slide the person means for C as strip D (a
        tester's i1Pro 2, 4.3.131).

        Every call is answered by one :meth:`release_window_hold`, however the
        window closes. Windows nest and follow each other, so the calls are
        counted; the last release lets the engine go. A command sent from the
        window (goto, done, quit) ends the hold by itself."""
        self._window_hold_depth += 1
        if not self._window_hold_applies() or self._an_ending_is_under_way():
            return
        if self._window_hold == "asked":
            return
        self._window_hold = "wanted"
        if not self._in_strip_ready and self._may_hold_now():
            self._send_window_hold()

    def _may_hold_now(self) -> bool:
        """Can a hold go out this moment? Otherwise it waits ("wanted") for
        the next strip or patch menu.

        RIGHT AFTER A READ IT CAN, BEFORE THE MENU HAS ARRIVED HERE, and it
        has to: `strip_read` and the `strip_ready` after it often come in one
        block of output, and the window opened by the first keeps the second
        waiting in `ArgyllRunner._on_ready_read` until it closes. The engine
        keeps the hold and takes it at that menu, before anything can trigger.

        Not over another command (it keeps one), not at a question of the
        engine's own, not during a scan, and not while a dual strip's second
        pass is due: that wait may only be left by the press, and the helper
        would take a hold there for an ending. After a strip it was asked to
        hold after (the pause between pages) the engine holds by itself, and
        in a pause made with the instrument's button it holds already: the
        window's release would end that pause."""
        if (self._scan_in_progress or self._cmd_in_flight is not None
                or self._gesture_held is not None
                or self._at_retry_prompt or self._at_unread_prompt
                or getattr(self, "_dual_pass_due", "")):
            return False
        if self._engine_held is not None and not self._engine_held.get("window"):
            return False
        return not (self._menus_owed and self._hold_after_for)

    def _send_window_hold(self) -> None:
        import json as _json
        self._window_hold = "asked"
        self._window_hold_mark = self._commands_sent
        self._held_since_scan = True
        self._runner.write_stdin(_json.dumps({"cmd": "hold"}) + "\n")

    def _hold_at_this_menu(self, sent_before: int) -> None:
        """The end of a strip or patch menu: a window that wants the reader to
        hold is open (or about to be), so hold here. Only when nothing sent at
        this menu, and nothing still under way, moves the reader; the strip it
        moves to is held instead."""
        if (self._window_hold == "wanted"
                and self._commands_sent == sent_before
                and self._cmd_in_flight is None
                and not self._an_ending_is_under_way()):
            self._send_window_hold()

    def _note_cmd_in_flight(self, cmd: dict) -> None:
        """*cmd* is on its way: remember it until its menu has come back."""
        name = str(cmd.get("cmd") or "")
        if name in ("calibrate", "cal_cancel", "value"):
            return                          # not in the engine's one-key slot
        # Menus that arrive before *cmd* has acted: those on their way, and
        # the one with which the engine leaves a hold for a command the hold
        # does not take itself (cq_hold_wait takes the four moves).
        skip = self._menus_owed
        if (self._window_hold == "asked" and name not in (
                "goto", "forward", "back", "next_unread")):
            skip += 1
        target = str(cmd.get("strip") or cmd.get("patch") or "").strip()
        self._cmd_in_flight = {
            "target": target if name == "goto" else "", "skip": skip}

    def _menu_arrived(self, at: str) -> bool:
        """The engine offers strip or patch *at*. Keeps the hold's books and
        returns True when this is the SAME offer again after a hold: nothing
        was read and nothing moved."""
        at = str(at or "").strip()
        again = bool(self._held_since_scan and at and at == self._offered_now)
        self._offered_now = at
        self._menus_owed = max(0, self._menus_owed - 1)
        self._hold_after_for = ""
        fly = self._cmd_in_flight
        if fly is not None:
            if fly["skip"] <= 0 or (fly["target"] and fly["target"] == at):
                self._cmd_in_flight = None
            else:
                fly["skip"] -= 1
        if (self._window_hold == "asked"
                and self._commands_sent != self._window_hold_mark):
            # the engine left the hold with a command
            self._window_hold = "wanted" if self._window_hold_depth else None
        return again

    def _scan_or_question(self, read: bool = False) -> None:
        """The reader is past its menu: a scan began, a strip was read or
        refused, or the engine asks something. A hold it did not take there is
        asked for again at the next menu while a window still wants it."""
        self._cmd_in_flight = None
        self._held_since_scan = False
        self._offered_now = ""
        self._menus_owed = int(read)
        if (self._window_hold == "asked"
                and self._commands_sent == self._window_hold_mark):
            # A press was faster than the hold. The drivers take no command
            # while they scan, so it would wait in the engine and stop the
            # reader at the next strip, perhaps after the window has closed
            # and with nobody left to let it go. The engine keeps one waiting
            # command: a resume takes the hold's place, and anywhere but in a
            # hold the engine drops it.
            import json as _json
            self._runner.write_stdin(_json.dumps({"cmd": "resume"}) + "\n")
        if self._window_hold == "asked":
            self._window_hold = "wanted" if self._window_hold_depth else None

    def _strip_that_failed(self, ev: dict) -> str:
        """The strip a refused read belongs to, for the app log. The ruler's
        record names the strip it was read as; `_dual_strip_now` is the last
        menu handled HERE, and that can be one strip behind: a window opened
        by a read keeps the menu after it waiting (a tester's log named strip
        C for D's failure, 4.3.131)."""
        return (str(ev.get("strip") or "").strip()
                or (getattr(self, "_spot_patch_now", "")
                    if self._spot_mode else "")
                or getattr(self, "_ruler_strip_now", "")
                or getattr(self, "_dual_strip_now", "") or "?")

    def release_window_hold(self) -> None:
        """The window closed and the measurement goes on (Re-read Individual
        Strips, Keep measuring, Continue Anyway): the engine offers the strip
        again. Nothing is written when the window sent a command of its own
        (goto, done, quit): the engine left the hold with it, and the engine
        keeps one waiting command, so a resume now could only replace it.
        Nor while another window still wants the hold."""
        self._window_hold_depth = max(0, self._window_hold_depth - 1)
        if self._window_hold_depth:
            return
        state = self._window_hold
        self._window_hold = None
        if state != "asked":
            return
        if not self._engine_active or not self._runner.is_running:
            return
        if self._commands_sent != self._window_hold_mark:
            return
        if self._engine_held is not None and not self._engine_held.get("window"):
            return
        import json as _json
        self._menus_owed += 1
        self._runner.write_stdin(_json.dumps({"cmd": "resume"}) + "\n")

    @property
    def held_strip(self) -> "dict | None":
        """``{"strip", "button"}`` while the engine holds, else None."""
        return self._engine_held

    @property
    def gesture_held(self) -> "dict | None":
        """``{"where", "label"}`` while the engine holds after a button
        shortcut, else None."""
        return self._gesture_held

    def _gesture_arrived(self, label: str) -> None:
        """A strip or patch is offered: a shortcut's hold is over, and if a
        shortcut moved the reader, this is where it went."""
        if self._gesture_held is not None:
            self._gesture_held = None
            self.gesture_released.emit()
        gm = self._gesture_moving
        if gm is not None and self._commands_sent > gm["mark"]:
            self._gesture_moving = None
            self.gesture_moved.emit(int(gm["presses"]), str(gm["action"]),
                                    str(gm["unit"]), str(label or "").strip())

    def note_gesture_move(self, presses: int, action: str, unit: str, *,
                          after_ack: bool = False) -> None:
        """Remember that a shortcut is about to move the reader, so the strip
        or patch it lands on can be named. Called BEFORE the command goes
        out; *after_ack* when an acknowledgement goes first (the move is the
        post-retry key of a Strip Read Failed window)."""
        self._gesture_moving = {
            "presses": presses, "action": action, "unit": unit,
            "mark": self._commands_sent + (1 if after_ack else 0)}

    def send_gesture_move(self, action: str) -> None:
        """Answer the engine's hold after a button shortcut with *action*
        ("back", "forward", "next_unread", or "resume" to offer the same
        strip or patch again). The keys are the ones the keyboard sends, so a
        shortcut moves exactly as ←, → or N would."""
        if self._gesture_held is None or not self._engine_active:
            return
        if action == "resume":
            import json as _json
            self._runner.write_stdin(_json.dumps({"cmd": "resume"}) + "\n")
            return
        key = {"back": "b", "forward": "f", "next_unread": "n"}.get(action)
        if key is not None:
            self.send_key(key)

    def resume_after_hold(self) -> None:
        """Let the engine go on from the hold as it would have without it
        (the next unread strip). Written straight to the engine for the same
        reason as the hold itself: the move after the read still applies."""
        if self._engine_held is None or not self._engine_active:
            return
        import json as _json
        self._runner.write_stdin(_json.dumps({"cmd": "resume"}) + "\n")

    def page_of_strip(self, strip: str) -> "int | None":
        """The page (1-based) *strip* is printed on, from session_start."""
        for s in self._session_strips or []:
            if str(s.get("strip", "")).strip() == str(strip or "").strip():
                try:
                    return int(s.get("sheet") or 1)
                except (TypeError, ValueError):
                    return 1
        return None

    def page_count(self) -> int:
        pages = [self.page_of_strip(str(s.get("strip", "")))
                 for s in self._session_strips or []]
        return max([p for p in pages if p] or [1])

    def strips_on_page(self, page: int) -> "list[str]":
        return [str(s.get("strip", "")).strip()
                for s in self._session_strips or []
                if self.page_of_strip(str(s.get("strip", ""))) == page]

    def page_pause_plan(self, read: str) -> "dict | None":
        """After *read* was read: is the next step a page turn, or the end of
        the chart? Mirrors where the reader goes next (`_decide_after_read`).

        * ``{"kind": "page", "page", "next_page", "pages", "strip", "target"}``
          when the strip the reader goes to next is on another page;
        * ``{"kind": "end", "page", "pages", "strip"}`` after the last strip of
          the chart, or the read that completed it;
        * None otherwise, and when the reader's next step is a question
          ("Continue to next / Jump to unread", asked once per measurement):
          the answer decides, and no pause stands in front of it.
        """
        read = str(read or "").strip()
        page = self.page_of_strip(read)
        if page is None:
            return None
        labels = [str(s.get("strip", "")).strip()
                  for s in (self._session_strips or [])]
        labels = [x for x in labels if x]
        pages = self.page_count()
        nxt = self._next_strip_after(read)
        unread = self._first_unread_strip_after(read)
        base = {"page": page, "pages": pages, "strip": read}
        if unread is None:
            news = (self._all_done_is_news()
                    and not getattr(self, "_completion_shown", False))
            if news or (labels and read == labels[-1]):
                return dict(base, kind="end")
            target = nxt
        elif nxt == unread:
            target = nxt
        else:
            policy = self._unread_policy
            if policy is None:
                return None
            target = (nxt or read) if policy == "next" else unread
        if not target or target == read:
            return None
        to_page = self.page_of_strip(target)
        if to_page is None or to_page == page:
            return None
        return dict(base, kind="page", next_page=to_page, target=target)

    def goto_strip(self, strip: str) -> None:
        """Jump the engine directly to `strip` (engine mode only)."""
        if self._engine_active:
            self.send_command({"cmd": "goto", "strip": strip})

    def user_goto_strip(self, strip: str) -> bool:
        """The PERSON chose *strip* (a click on the preview): jump there, and
        if guided refinement was taking them somewhere else, it stops.

        jctay, forum 149834 (4.3.11, Windows): with a refinement list in use
        he clicked strip 10 three times, and each click was taken as "the
        strip the guide was waiting on has been read": the guide said "Strip
        7 is done. Moving on to strip 12…" and jumped away from the strip he
        had chosen, without anything having been read. What he saw was the
        pointer jumping to another strip. A click is the person taking the
        reader, so the guide hands it over instead of fighting it.

        Returns False when no jump goes out (4.3.49: held while a dual
        strip's second pass is due), so the tab does not say it jumps."""
        strip = str(strip or "").strip()
        if not strip:
            return False
        if (getattr(self, "_dual_pass_due", "") or getattr(
                self, "_dual_on", False)) and self._dual_pass_holds(
                    {"cmd": "goto", "strip": strip}):
            return False  # the guide is not handed over for a jump not made
        if (not self._guided_by_patch and self._guided_strips
                and self._guided_state in ("navigating", "waiting")
                and self._guided_idx < len(self._guided_strips)
                and strip != self._guided_strips[self._guided_idx]):
            from core.i18n import tr
            rest = self._guided_strips[self._guided_idx:]
            self._guided_state = "idle_done"
            self._guided_jumps_for = ("", 0)
            log.info("guided refinement: the person chose strip %s, so the "
                     "guide stops (still listed: %s)", strip, ", ".join(rest))
            on_line = getattr(self, "_guided_on_line", None)
            if callable(on_line):
                on_line(tr(
                    "[Guided Refinement] You chose strip {strip} yourself, "
                    "so ChromIQ stops moving the reader for you and leaves "
                    "the choice to you. These strips were still on the "
                    "list to read again: {rest}.").format(
                        strip=strip, rest=", ".join(rest)))
        self.goto_strip(strip)
        return True

    def _guided_strip_unreachable(self, current: str, target: str) -> bool:
        """True when the engine has been asked twice for *target* and is still
        on another strip: the chart has no such strip, so asking again would
        never end.

        jctay, forum 149834: a refinement list from a check of an earlier
        layout of the chart named strip 46 on a chart of 43 strips. The
        engine answers a jump to a strip it does not have by staying where
        it is and announcing that strip again (it sends no error for a
        strip, as it does for a patch), and the guide asked again at every
        announcement: 828 jumps to strip 46 in one second, with the reader
        sitting on strip 37. Stock chartread steps one strip per key, so this
        applies to the engine only."""
        if not self._engine_active:
            return False
        name, n = getattr(self, "_guided_jumps_for", ("", 0))
        if name != target:
            self._guided_jumps_for = (target, 1)
            return False
        if current == target:
            return False
        if n >= 2:
            return True
        self._guided_jumps_for = (target, n + 1)
        return False

    def _skip_unreachable_guided_strip(self, current: str,
                                       on_line: Callable[[str], None]) -> None:
        """Leave the strip the guide cannot reach out of the list, and go on
        to the next one, or finish."""
        from core.i18n import tr
        target = self._guided_strips[self._guided_idx]
        log.warning("guided refinement: strip %s is not on this chart, so "
                    "the guide leaves it out", target)
        on_line(tr(
            "[Guided Refinement] Strip {strip} is on the list to read again, "
            "but this chart has no strip of that name, so it is left out. "
            "The list was probably made for an earlier version of this "
            "chart.").format(strip=target))
        del self._guided_strips[self._guided_idx]
        self._guided_jumps_for = ("", 0)
        if self._guided_idx >= len(self._guided_strips):
            self._guided_state = "idle_done"
            on_line(tr("[Guided Refinement] All the strips to refine have "
                       "been measured."))
            return
        self._navigate_toward(current, self._guided_strips[self._guided_idx])

    def goto_patch(self, loc: str) -> bool:
        """Jump the engine directly to patch `loc` in spot mode (engine only).
        False when nothing went out (4.3.49: held, `_dual_pass_holds`)."""
        if self._engine_active:
            if (getattr(self, "_dual_pass_due", "") or getattr(
                    self, "_dual_on", False)) and self._dual_pass_holds(
                        {"cmd": "goto", "patch": loc}):
                return False
            self.send_command({"cmd": "goto", "patch": loc})
            return True
        return False

    @property
    def engine_active(self) -> bool:
        return self._engine_active

    # ------------------------------------------------------------------
    # A calibration the user asks for during a measurement (K, Calibrate)
    # Knut #182 5965478577 / 5965735823, Basti 5965500670.
    # ------------------------------------------------------------------

    def can_calibrate_on_request(self) -> bool:
        """True when the LIVE reader can take a calibration between reads.

        The live reader, not the preference (challenge 2): after a fallback
        the reader is stock chartread while Preferences still says ChromIQ.
        Never on stock chartread (its patch-mode 'k' ends the program on a
        Cancel, with no .ti3 written), never under -x (the CR30, read by
        ChromIQ itself), never in the whole-sheet loop.
        """
        return (bool(self._engine_active)
                and not self._external_values
                and not self._whole_sheet
                and not self._engine_mode_fallback)

    @property
    def calibration_locked(self) -> bool:
        """A requested calibration failed and nothing is read until one
        succeeds."""
        return bool(self._cal_locked)

    @property
    def calibration_request_busy(self) -> bool:
        """A request is out (or held) and has not been answered yet."""
        return bool(self._cal_request_pending or self._cal_request_held)

    #: `abort` was called for this run.
    _abort_asked: bool = False

    #: When 'd' ("done") last went out. On a complete chart it ends the
    #: reader without a question, and closing the instrument takes a moment.
    #: Only believed for a few seconds: a 'd' that ended nothing must never
    #: keep the window that finishes the chart away.
    _done_key_at: float = 0.0
    DONE_KEY_S = 3.0

    def _an_ending_is_under_way(self) -> bool:
        return bool(getattr(self, "_stop_requested", False)
                    or self._save_partial_state is not None
                    or getattr(self, "_ending_already_answered", False))

    @property
    def ending_under_way(self) -> bool:
        """An ending was chosen and the reader has not gone yet: Save and stop
        or Discard and stop on either reader, or the run being ended now. A
        "Save and stop" that is called off (`cancel_save`) is none. A 'd' the
        person has just pressed counts for `DONE_KEY_S`."""
        return bool(self._an_ending_is_under_way()
                    or getattr(self, "_stock_goal", None) is not None
                    or self._abort_asked
                    or (self._done_key_at > 0
                        and time.monotonic() - self._done_key_at
                        < self.DONE_KEY_S))

    def _calibration_must_wait(self) -> bool:
        """A swipe or a question is in progress, so the request is held.

        The helper would hold it too (it acts only at the next strip or patch
        prompt), but holding it here is what lets the status line say so.
        """
        return bool(not self._saw_reader_prompt
                    or self._scan_in_progress
                    or getattr(self, "_dual_pass_due", "")
                    or self._at_retry_prompt
                    or self._at_unread_prompt
                    or getattr(self, "_sensor_warning_open", False))

    def request_calibration(self) -> str:
        """Ask for a calibration between reads. Returns what happened:

        ``"sent"``, ``"held"`` (it runs at the next strip or patch prompt),
        ``"busy"`` (one is already under way), ``"ending"`` (the session is
        ending; dropped) or ``"unsupported"`` (see can_calibrate_on_request).
        Never touches ``_user_quit`` or ``_engine_fatal``, and never sends a
        key: it is its own command, so no prompt can read it as an answer.
        """
        if not self.can_calibrate_on_request():
            return "unsupported"
        if self._an_ending_is_under_way():
            return "ending"
        if self._cal_locked:
            if self._cal_request_pending:
                return "busy"
            self._send_calibrate()
            return "sent"
        if self._cal_request_pending or self._cal_request_held:
            return "busy"
        self._cal_request_used = True
        if self._calibration_must_wait():
            self._cal_request_held = True
            log.info("calibration requested during a read or a question; it "
                     "runs at the next strip or patch prompt")
            self.calibration_request_held.emit()
            return "held"
        self._send_calibrate()
        return "sent"

    def _send_calibrate(self) -> None:
        self._cal_request_used = True
        self._cal_request_held = False
        self._cal_request_pending = True
        log.info("calibration requested by the user")
        self.send_command({"cmd": "calibrate"})

    def _flush_held_calibration(self) -> None:
        """Send a held request now that the reader is at a prompt again."""
        if not self._cal_request_held:
            return
        if self._an_ending_is_under_way() or not self.can_calibrate_on_request():
            self._cal_request_held = False
            log.info("held calibration dropped: the session is ending")
            return
        self._send_calibrate()

    def cancel_requested_calibration(self) -> None:
        """The placement window's "Cancel calibration": keep measuring.

        Its own command, honoured by the helper only inside that calibration,
        so a late one can never become a strip abort. NOT Esc and NOT quit:
        either would mark the session as ended by the user (`_user_quit`).
        """
        if self._engine_active:
            self.send_command({"cmd": "cal_cancel"})

    def send_post_retry_key(self, key: str) -> None:
        """Acknowledge a misread and queue *key* for the strip menu that follows.

        **The two steps are both necessary, on the engine as much as on stock
        chartread**, and this was verified against the real helper binary rather
        than reasoned about (Knut, #131 2026-07-27, after two failed attempts):

        =========================  ==========================================
        sent at the retry prompt   what the strip menu does next
        =========================  ==========================================
        ``forward`` alone          nothing — the SAME strip is re-armed
        ``ok`` then ``forward``    moves on to the next strip
        =========================  ==========================================

        The reason is in the helper: after a failed strip it waits in
        ``cq_prompt_char()``, where **any key that is not Esc/q means "retry"**.
        A navigation command sent there is simply spent as that "any key" — so
        it reads as retry and the strip never changes. The acknowledgement has
        to be spent on the prompt first; only then is the menu listening.
        """
        self._pending_post_retry_key = key
        if self._engine_active:
            self.send_command({"cmd": "ok"})
            return
        self.send_key("\r")

    def keep_strip_m0(self) -> None:
        """2026-12-28: the answer "keep M0 only" at the failure prompt of a dual
        strip whose two passes could not be lined up (helper caps
        "i1pro2_dual_keep_m0"). The helper takes it as Retry after any other
        failure."""
        self.send_command({"cmd": "keep_m0"})

    def skip_current_strip(self) -> None:
        """Leave the strip that just failed and move on to the next one.

        **"Next unread" is the wrong instruction here**, which is why two
        earlier attempts at this failed: a strip that has just FAILED is itself
        still unread, so "go to the next unread strip" lands back on the strip
        you are trying to leave. On a chart that is already complete it has
        nowhere to go at all. "Forward" is what "skip this one" means, and it is
        right in both cases — confirmed against the real helper.

        **Patch by patch has both cases, and that is what beta.74 got wrong.**
        It is not "spot mode never sits at a retry prompt" — Knut's hardware log
        (#131, 2026-07-28) shows it doing exactly that, and shows why Skip then
        did nothing::

            Patch read failed … 'Wrong Sensor Position'
            Hit Esc or 'q' to give up, any other key to retry:
            send_key '{"cmd": "forward"}'
            {"event":"spot_ready","id":"25","loc":"A5"}     ← the SAME patch

        The ``forward`` was spent as the prompt's "any other key", i.e. as
        *retry*, and the helper looped straight back onto A5. So the real
        distinction is **not** strip vs patch, it is *"is a retry prompt open
        right now"* — and in patch mode both answers happen:

        =============================  =========================================
        where Skip is pressed          what has to be sent
        =============================  =========================================
        at the patch menu (no window)  ``forward`` — moves on, as Knut confirms
        at a failure window            ``retry`` first, then ``forward``
        =============================  =========================================

        The acknowledgement here is ``retry`` (the letter ``r``) and **not**
        ``ok``: ``ok`` is Return, and if it ever reached the patch menu instead
        of the prompt it would *read the patch* rather than acknowledge
        anything. ``r`` means "any other key" at the prompt and is inert at the
        menu, so it is safe whichever one is listening.
        """
        if getattr(self, "_strip_log", None) is not None:
            self._strip_decided(self._strip_that_failed({}),
                                    "skipped", by="person",
                                    mode="patch" if self._spot_mode else "strip")
        if self._engine_active and self._spot_mode:
            if self._at_retry_prompt:
                self._pending_post_retry_key = "f"
                self.send_command({"cmd": "retry"})
            else:
                self.send_command({"cmd": "forward"})
            return
        self.send_post_retry_key("f")

    def note_app_quitting(self) -> None:
        """The application is closing. Treat the ending as deliberate.

        `ArgyllRunner.cleanup()` kills the helper during shutdown, and
        `waitForFinished` then delivers `finished` synchronously — so this
        session's finish handler runs while the window is closing, with exit
        code 9 (SIGKILL) and no idea why.

        Without this the owner saw, on every quit:

            the chart's instrument is one stock chartread cannot read
            (unknown error) — not falling back

        a warning about a failure that never happened. Worse and latent: a
        non-CR30 engine session quit before its first event would RELAUNCH
        stock chartread during shutdown, leaving an orphan process behind the
        closing app.

        Quitting IS a deliberate ending, so saying so is both true and enough:
        `_user_quit` is exactly the flag those branches test. **The finish
        handler still runs**, which matters — it is what reconciles an empty
        `.ti3` (§3b / M-TI3-EMPTY), and an earlier version of this fix silenced
        that by dropping the callbacks outright.
        """
        self._user_quit = True
        self._quit_is_final = True

    def send_save_partial_and_quit(self) -> None:
        """Save what's been scanned so far and exit chartread cleanly.

        **Two 'q' commands, sent separately.** Knut established the protocol by
        hand (#130, 2026-07-30) after three wrong theories from me, and his log is
        unambiguous:

            Trigger instrument switch or any other key to start:
            q →  Strip read stopped at user request!
                 Hit Esc or 'q' to give up, any other key to retry:
            q →  [INFO] Measurement was interrupted — partial readings saved.

        The first 'q' stops the strip that is armed; the second answers the
        give-up prompt, and THAT is what makes chartread write the .ti3 and exit.
        Sending one and waiting for the other prompt is the whole of it.

        The previous chain (Return → strip menu → 'd' → "are you sure" → 'y')
        worked only when the reader happened to be sitting at the strip menu. From
        the misread prompt — the case this button exists for — the Return was
        spent as "retry", the menu never came, and the session hung with the
        instrument waiting. That is what he reported four times.

        **The two-'q' protocol is the ENGINE's, and only the engine's.** It
        works because ChromIQ's helper calls ``cq_write_ti3_atomic()`` before it
        gives up — a ChromIQ extension, marked *"never lose readings"* in
        ``chromiq_chartread.c``. Stock ArgyllCMS chartread has no such call:
        ``chartread.c:1654`` treats ``q`` at a misread prompt as "give up" and
        ``return -1``, and the file is never written.

        So on stock chartread the first 'q' ended the session and threw the
        readings away — Knut, #130 2026-08-01, having read a whole strip::

            [INFO] Measurement stopped — no measurement (.ti3) file was created.

        The path that *does* write on stock chartread is the strip menu's "done"
        question: retry back to the menu, 'd', then 'y' to the "Are you sure"
        prompt. That is what is sent there instead, one prompt at a time.
        """
        # ⚠ ANSWER THE PROMPT THAT IS OPEN, NOT THE ONE THIS CHAIN EXPECTS.
        #
        # Everything below assumes the reader is at a menu or a retry prompt,
        # and works by sending a key that MAKES it ask the saving question. But
        # one route arrives here with that question already on screen: the user
        # pressed 'd' themselves, chartread printed "Done ? - At least one
        # unread patch (…), Are you sure [y/n]" and is blocked on it, and the
        # window that offers "Save and stop" is the one raised BY that prompt
        # (`unread_confirm` → `TabMeasure._on_unread_confirm`). It exists only
        # because the prompt is already open.
        #
        # From there the chains below are not merely wrong, they are silent:
        # the reader takes one character, sees it is not 'y', and drops back
        # into the read loop having saved nothing — no second prompt is ever
        # printed, so the state waiting for one waits for ever. Measured on the
        # real manager, review2/R6-workflow F7: 'd' left it in
        # `wait_are_you_sure`, `{"cmd":"quit"}` in `wait_give_up_prompt`, and
        # the 'y' that writes the file was never sent on either reader. The
        # user met the same window twice and the first answer did nothing.
        #
        # 'y' is what writes the file here, on BOTH readers: stock chartread
        # breaks out of the loop and exits 0 (chartread.c), and the helper does
        # the same at chromiq_chartread.c:2153 (strip) and :3116 (patch), where
        # {"cmd":"yes"} is the mapped command. Nothing further is waited for,
        # because nothing further is printed.
        if self._at_unread_prompt:
            self._at_unread_prompt = False
            self._save_partial_state = None
            if not self._engine_active:
                self._stock_goal_over()
                self._stock_goal = "save"
                self._start_patience()
            log.info("save-and-stop: the reader is at its own unread prompt; "
                     "sending 'y', which is what writes the .ti3 there")
            self._send_ending("y")
            return
        # ⚠ THE TWO-'q' PROTOCOL DOES NOT WORK UNDER -x.
        #
        # It waits for the give-up prompt, and that prompt lives inside the
        # `read_sample` branch of the helper — the branch that drives a real
        # instrument. With external values the helper opens no instrument and
        # never enters it, so the prompt can never come: measured against the
        # real binary AND the real MeasureManager, one 'q' went out,
        # `abort_confirm` came back, and `_save_partial_state` sat in
        # `wait_give_up_prompt` for ever. The tab's Confirm-Abort ->
        # Keep-what-you-measured pair became a loop whose only exit was
        # "Discard and stop", and the helper was left running.
        #
        # The path that DOES write under -x is the one stock chartread uses:
        # 'd' (done) is answered by "at least one unread patch, are you sure",
        # and 'y' there saves and exits 0. Verified end to end: a partial .ti3
        # written this way is byte-identical in form to a completed one and
        # `-r` resumes from it.
        if self._engine_active and not self._external_values:
            self._save_partial_state = "wait_give_up_prompt"
            self.send_key("q")
            return
        if self._external_values:
            self._save_partial_state = "wait_are_you_sure"
            self.send_key("d")
            return
        if self._stock_goal == "save" and not self._save_paused:
            # Already on its way; a calibration it waits for is asked again.
            if self.saving_waits_for_calibration:
                self.save_needs_you.emit("calibration")
            return
        self._stock_goal_over()
        self._stock_goal = "save"
        self._save_partial_state = "wait_menu_then_done"
        if (self._stock_asking == "give_up"
                and self._stock_key not in ("", "q", "Q", "\x1b")):
            # "Retry" or "Use Anyway" was pressed in the window and waits for
            # the prompt. It is the answer; the save goes on after it.
            self._stock_prompt = ""
        elif self._at_retry_prompt and self._stock_prompt == "menu":
            self._stock_prompt = "give_up"
        self._start_patience()
        self._stock_step()

    @property
    def save_partial_in_progress(self) -> bool:
        """True while the Save-Partial-&-Quit prompt chain is still running."""
        return self._save_partial_state is not None

    @property
    def readings_this_session(self) -> int:
        """How many patches this session has read.

        Counted here rather than inferred from the file, because the file does
        not exist yet — chartread holds its readings until it exits (§0). The
        ending window needs the number to say what is at stake.
        """
        return int(getattr(self, "_readings_count", 0) or 0)

    @property
    def has_unsaved_readings(self) -> bool:
        """True when patches have been read that chartread has not written yet.

        chartread holds its readings in memory and writes the ``.ti3`` only on a
        clean exit, so killing the process throws them away. Knut, #130
        2026-08-01, on pressing Stop after reading a strip: *"the measurement
        session is ended without any measurement and the ti3 file is gone"* —
        and on patch-by-patch: *"no ti3 file is saved, even though I did read
        one patch"*. This is what lets Stop offer to keep them.
        """
        return bool(self._read_something or self._stock_unsure
                    or self._stock_uncounted)

    @property
    def ended_by_the_user(self) -> bool:
        """True when this session was ended on purpose rather than by a fault.

        Set by `abort`, by `send_key` for q/Q/Esc, by the quit door and by the
        reader's own ``aborted`` event — every one of them a decision. The
        non-zero exit code that follows a deliberate ending is not evidence of
        anything, and `abort`'s docstring already says so: *"the non-zero exit
        that follows must not be described as one"*. Three branches in this
        module test the flag for exactly that; the Measure tab could not,
        because there was no way to ask.

        A real failure is carried by ``TabMeasure._measure_failed``, which this
        never touches.
        """
        return bool(self._user_quit)

    def _dual_conditions_end(self, ev: dict) -> bool:
        """A conditions event without "dual_" in its reason that still ends
        (or refuses) an i1Pro 2 dual session: the engine was given the dual
        arguments and the instrument is an i1Pro 2 (chromiq_chartread.c
        cq_cond_for_session's "mode", "filter", "files", "resume", and
        cq_cond_lose's "record", "write", "memory"). The tab says it with
        the dual scan's own sentence, never as the i1Pro 3 Beta's line
        (review of 2026-11-18, S-4)."""
        if ev.get("active") or not getattr(self, "_dual_requested", False):
            return False
        from core.measure_pace import model_key
        return model_key(getattr(self, "_engine_model", "")) == "i1pro2"

    def relaunch_before_reading(self, params: MeasureParams) -> bool:
        """End the engine now and start *params* in its place, as one
        session, when nothing has been read yet (the i1Pro 2 dual scan:
        the instrument's own report contradicted what START assumed). False,
        and nothing done, once a reading exists or on stock chartread."""
        if (not self._engine_active or self._read_something
                or self._readings_count or getattr(self, "_relaunch", None)
                is not None or not self._runner.is_running):
            return False
        self._relaunch = params
        log.warning("engine: ended before the first reading, to start again "
                    "for the instrument it reported")
        # 4.3.116 (issue 226): asked to quit, NOT killed. The helper has
        # just opened the instrument; killed there and started again 30 ms
        # later, a tester's i1Pro 2 on Windows could not be opened for about
        # a minute ("Communications failure" three times). {"cmd":"quit"} is
        # Esc at the helper's next poll (chromiq_json.c), which ends its
        # calibration prompt the way stock chartread's Esc does: the
        # instrument is closed (it->del) and nothing is written. The new
        # start waits for that exit (`_on_finish`); a helper that has not
        # ended after RELAUNCH_QUIT_MS is killed as before. A runner without
        # the clean ending (a test double) is aborted as before.
        end = getattr(self._runner, "end_cleanly", None)
        if callable(end):
            end(json.dumps({"cmd": "quit"}) + "\n", self.RELAUNCH_QUIT_MS)
        else:
            self._runner.abort()
        return True

    #: How long a helper asked to quit before a start again may take to close
    #: the instrument and end (`relaunch_before_reading`). At its calibration
    #: prompt it answers within 100 ms; an i1Pro 2 with the lights (Beta) may
    #: hold a trigger for the quiet time, 2.1 s by default.
    RELAUNCH_QUIT_MS = 5000

    def abort(self) -> None:
        """End the run now. Always deliberate — never an engine failure.

        Every caller is a decision, not a malfunction: the user declined to
        measure, chose "Discard and stop", or the instrument was reported gone.
        None of them is a reason to retry the chart on stock chartread, and the
        non-zero exit that follows must not be described as one.

        Without this the user who closed the app mid-measurement was told
        "the chart's instrument is one stock chartread cannot read (unknown
        error)". Nothing had failed; they had quit.
        """
        self._user_quit = self._abort_asked = True
        self._quit_is_final = True
        self._disarm_open_wait()
        self._runner.abort()

    # ------------------------------------------------------------------
    # 4.3.118 (issue 226): never a silent hang while the instrument opens.
    # A tester's i1Pro 2 did not open for 90 s after a failed second pass
    # (no "instrument" event, five clicks ignored, only closing ChromIQ ended
    # it). Its opens take about 1 s; ArgyllCMS's own coms timeout is 15 s.
    # ------------------------------------------------------------------

    #: How long the engine may take from session_start to opening the
    #: instrument before the tab is told (M-INSTRUMENT-NO-ANSWER).
    OPEN_WAIT_MS = 60000

    def _arm_open_wait(self) -> None:
        """At the engine's session_start: start waiting for the instrument.
        ONLY for an i1Pro 2 dual-scan session (the read the guided restart
        starts, and its first open): every other instrument and read is as in
        4.3.117 (a serial instrument's baud search or a first USB detection on
        Windows may take long; review 2026-12-20, ruled by the coordinator).
        Never for the replay instrument or values typed in (-x)."""
        if (not getattr(self, "_dual_requested", False)
                or getattr(self, "_open_wait_replay", False)
                or getattr(self, "_external_values", False)):
            return
        t = getattr(self, "_open_wait_timer", None)
        if t is None:
            t = QTimer(self)
            t.setSingleShot(True)
            t.timeout.connect(self._open_wait_over)
            self._open_wait_timer = t
        self._open_wait_armed = True
        self._open_waited_s = 0
        t.start(self.OPEN_WAIT_MS)

    def _disarm_open_wait(self) -> None:
        if not getattr(self, "_open_wait_armed", False):
            return
        self._open_wait_armed = False
        t = getattr(self, "_open_wait_timer", None)
        if t is not None:
            t.stop()
        self.instrument_open_settled.emit()

    def _open_wait_over(self) -> None:
        if not getattr(self, "_open_wait_armed", False):
            return
        if not self._runner.is_running:
            self._open_wait_armed = False
            return
        self._open_waited_s = (getattr(self, "_open_waited_s", 0)
                               + self.OPEN_WAIT_MS // 1000)
        log.warning("engine: the instrument has not opened %d s after the "
                    "session began (no instrument event); asking the user",
                    self._open_waited_s)
        try:
            from core.app_log import line
            line("instrument open slow", waited_s=self._open_waited_s)
        except Exception:      # noqa: BLE001 - a log line never stops a start
            pass
        self.instrument_no_answer.emit(self._open_waited_s)

    def keep_waiting_for_instrument(self) -> None:
        """Keep Waiting: the same time again, unless it answered meanwhile."""
        if not getattr(self, "_open_wait_armed", False) or not self._runner.is_running:
            return
        log.info("engine: waiting another %d s for the instrument to open",
                 self.OPEN_WAIT_MS // 1000)
        self._open_wait_timer.start(self.OPEN_WAIT_MS)

    def instrument_open_pending(self) -> bool:
        """True while the engine waits for the instrument to open."""
        return bool(getattr(self, "_open_wait_armed", False))

    # ------------------------------------------------------------------

    def _build_args(self, p: MeasureParams) -> list[str]:
        # -v makes stock chartread name the instrument it opened, exactly as
        # spotread does. Until now ChromIQ identified the device ONLY when the
        # ChromIQ engine was driving the read — on stock ArgyllCMS it knew
        # nothing, so anything keyed on the instrument fell back to generic
        # wording. Knut settled that -v changes nothing else by running both
        # forms side by side (#130, 2026-07-31): the only difference is a short
        # header, and "Instrument Type:" is the same line spotread prints.
        args: list[str] = ["-v", "-c", p.instrument]
        if p.external_values:
            # NEVER a bare `-x`: the letter IS the option's argument
            # (chromiq_chartread.c:3559-3569), and `na == NULL` calls usage().
            # `-xx` is XYZ; `-xl` would be L*a*b* and a double conversion.
            #
            # -c, -N, -B/-b and -T all become inert under it — new_icompaths is
            # skipped entirely and calibration lives inside `if (xtern == 0)` —
            # and they are left in place rather than stripped, because removing
            # a flag the helper ignores would only make this list disagree with
            # every other reader of MeasureParams.
            args.append("-xx")
        # -B (disable) and -b (force enable) are mutually exclusive; -B wins
        # if both are somehow set.
        if p.disable_bidir:
            args.append("-B")
        elif p.force_bidir:
            args.append("-b")
        if p.suppress_warnings:
            args.append("-S")
        if p.disable_initial_cal:
            args.append("-N")
        if p.patch_by_patch:
            args.append("-p")
        if p.high_res:
            args.append("-H")
        if p.resume:
            args.append("-r")
        if p.extra_args:
            args += shlex.split(p.extra_args)
        # Base name without extension
        args.append(str(p.ti1_path.with_suffix("")))
        return args

    @staticmethod
    def _measurement_was_complete(chart: "str | None", strips: list) -> bool:
        """Whether the chart's own .ti3 already held every reading.

        Every patch of the chart, fill-up squares included (Knut, #182
        6191934889), judged by location where the files allow it
        (`measurement_state.unread_locations`, inside `classify`).

        Falls back to the strip flags only when there is no chart path to
        resolve — they are coarse (per strip, not per patch) but they are
        better than assuming a fresh start.
        """
        if chart:
            try:
                from pathlib import Path as _P

                from workflow.measurement_state import Ti3State, classify

                ti2 = _P(chart)
                facts = classify(ti2.with_suffix(".ti3"), ti2)
                if facts.state is not Ti3State.UNREADABLE:
                    return facts.state is Ti3State.COMPLETE
            except Exception:      # noqa: BLE001 — never block a measurement
                log.warning("could not judge %s against its measurement",
                            chart, exc_info=True)
        return bool(strips) and all(s.get("read") for s in strips)

    def _all_done_is_news(self) -> bool:
        """Whether "all stripes read" is worth announcing.

        It is news only when the chart **became** complete in this session.

        Opening a chart that was already finished — a refine, or a re-read of a
        measurement you kept — and re-reading one strip does not complete
        anything: it was complete before you started. Announcing it there put
        the completion window in front of Knut every time he answered a strip
        window, as though he had just finished (#131, 2026-07-27/28). Reading the
        last outstanding strip of a partly-measured chart, on the other hand, IS
        a completion, and still says so.

        Verified against the real reading engine: on a complete chart the
        announcement is now silent both at the menu and after a re-read; on a
        chart with one strip left it still arrives when that strip is read.
        """
        if self._chart_was_complete:
            # …UNLESS THIS SESSION READ THE WHOLE CHART AGAIN.
            #
            # Basti, 2026-08-08: he re-measured printer-test end to end — every
            # strip A–F, from zero, with no `-r` — and no completion window
            # offered him Build Profile. His log shows the engine doing its part:
            # `{"strip":"F","read":true,"all_done":true}` and chartread's
            # "(!! ALL ROWS READ !!)".
            #
            # The suppression above is right for what it was written for and
            # says so: *"re-reading ONE strip does not complete anything"*. But
            # it was keyed only on the chart's state at the start, so any chart
            # that already had a finished .ti3 was silenced for ever after,
            # however much of it you read. A full re-measurement is a
            # completion by any reading of that sentence.
            #
            # Asking "did this session read every strip?" keeps Knut's case
            # silent (one strip re-read on a finished chart) and answers Basti's.
            # It does NOT weaken his beta.150 fix: `_chart_was_complete` still
            # comes from the .ti3, because the strip flags are per strip and the
            # gap can be per patch.
            return self._read_the_whole_chart_this_session()
        return bool(self._read_something or not self._is_resume)

    def patches_left_is_news(self) -> bool:
        """Whether "every strip is read, but patches are not" (M-ALL-STRIPS-
        PATCHES-LEFT) describes something THIS session did.

        On a resume whose every strip already counted as read when it opened
        (the gaps are single patches), the first strip read again made the
        engine report the chart complete, and the window opened straight
        after Calibration Complete although the user had read one strip
        (4.3.5 beta 5 regression review). There it waits until this session
        has read every strip; where a strip was still unread at the start,
        reading the last one is the news, as before.
        """
        if (not getattr(self, "_engine_active", True)
                and getattr(self, "_stock_locs", None)):
            # Stock chartread: the same rule from its own reads.
            if not self._stock_all_read_at_start:
                return True
            return set(self._stock_locs) <= self._strips_read_this_session
        if not self._strips_all_read_at_start:
            return True
        return self._read_the_whole_chart_this_session()

    def _read_the_whole_chart_this_session(self) -> bool:
        """Whether every strip of the chart was read during this session."""
        wanted = {str(s.get("strip", "")).strip()
                  for s in (self._session_strips or [])
                  if str(s.get("strip", "")).strip()}
        if not wanted and not getattr(self, "_engine_active", True):
            # Stock chartread has no session map: the chart's own strips.
            wanted = set(getattr(self, "_stock_locs", None) or ())
        if not wanted:
            return False
        return wanted <= self._strips_read_this_session

    #: What ChromIQ sends the helper instead of killing it while the i1Pro 2
    #: lights are in use (`ArgyllRunner.set_kill_courtesy`).
    LIGHTS_OFF_EXIT = '{"cmd":"lights_off_exit"}\n'

    def _on_conditions_event(self, ev: dict,
                             on_line: Callable[[str], None]) -> None:
        """The helper says whether this session keeps the two other
        measurement conditions (only ever seen with --condition-dir)."""
        from workflow.measurement_condition import condition_name
        log.debug("engine: conditions %s", ev)
        if ev.get("active"):
            extra = [str(c) for c in (ev.get("extra") or [])][:2]
            if len(extra) == 2 and getattr(self, "_conditions_verify", False):
                on_line(tr(
                    "[Engine] M0, M1 and M2 from one scan: this "
                    "verification is saved in {main} as usual, and the same "
                    "readings are also kept in {first} and {second}, so it "
                    "can be judged in the condition the run's profile was "
                    "built from. Nothing extra is sent to the "
                    "instrument.").format(
                        main=condition_name(str(ev.get("main") or "M0")),
                        first=condition_name(extra[0]),
                        second=condition_name(extra[1])))
            elif len(extra) == 2:
                on_line(tr(
                    "[Engine] M0, M1 and M2 from one scan: this "
                    "measurement is saved in {main} as usual, and the same "
                    "readings are also kept in {first} and {second}, so Build "
                    "Profile can make the profile from either of them. "
                    "Nothing extra is sent to the instrument.").format(
                        main=condition_name(str(ev.get("main") or "M0")),
                        first=condition_name(extra[0]),
                        second=condition_name(extra[1])))
            if len(extra) == 2 and ev.get("partial"):
                # 4.3.49: a measurement continued with strips that have the
                # main condition only (the Measure tab guides to them)
                on_line(tr(
                    "[Engine] M0, M1 and M2 from one scan: some strips "
                    "of this measurement have {main} only. Read them again "
                    "and they get {first} and {second} as well; the other "
                    "strips keep theirs.").format(
                        main=condition_name(str(ev.get("main") or "M0")),
                        first=condition_name(extra[0]),
                        second=condition_name(extra[1])))
            return
        why = str(ev.get("why") or "")
        def reasons_kept(w):
            return _condition_end_reasons().get(
                w, tr("something unexpected happened"))
        if ev.get("kept"):
            # 4.3.49 (Basti, 2026-11-19): the engine keeps what was read
            on_line(tr(
                "[Engine] M0, M1 and M2 from one scan: from here on "
                "the strips read in this sitting are saved in the condition "
                "chosen in the Measure tab only, because {reason}. The strips "
                "already read keep all three. Continue Measurement can read "
                "the others again later, with all three. Your measurement "
                "itself is not affected.").format(reason=reasons_kept(why)))
            return
        from core.measure_pace import model_key
        model = getattr(self, "_engine_model", "")
        if why == "instrument" or (model and model_key(model) not in (
                "i1pro3", "i1pro3plus")):
            # Review F7: another instrument than an i1Pro 3 (or none) is not
            # a fault of the option, so the Measure log says nothing. By the
            # instrument's own report too: the helper looks at how the chart
            # is read first, and says "mode" for a SpectroScan (4.3.138).
            self._drop_empty_condition_folder()
            return
        reasons = _condition_end_reasons()
        on_line(tr(
            "[Engine] M0, M1 and M2 from one scan: for this "
            "measurement only the condition chosen in the Measure tab is "
            "saved, because {reason}. Your measurement itself is not "
            "affected.").format(reason=reasons.get(
                why, tr("something unexpected happened"))))

    def _drop_empty_condition_folder(self) -> None:
        """The folder made for this session goes again while it is empty."""
        made = getattr(self, "_conditions_made_dir", None)
        self._conditions_made_dir = None
        if made is not None:
            try:
                made.rmdir()
            except OSError:
                pass

    def _on_lights_event(self, ev: dict,
                         on_line: Callable[[str], None]) -> None:
        """The i1Pro 2 and i1Pro 3 lights (Preferences > Beta, 2026-11-13).

        The helper reports once whether this session uses them (and for which
        instrument: "i1pro2" or "i1pro3"), and later if a
        light request failed or the lights were switched off. Only ever seen
        when the option is on (the helper is started with --i1pro2-lights)."""
        from core import i1pro2_lights_marker as _marker
        if "red_at_once" in ev:
            # 4.3.130 (opt-in): every step of the red after a refused first
            # pass, for the app log: the write's begin, end and time, the time
            # to the press, how long its trigger was held, and whether the
            # ruler stream was closed.
            from core.app_log import line as _applog
            _applog("lights", **{k: v for k, v in ev.items() if k != "event"})
            step = ev["red_at_once"]
            # 4.3.130 (review): while the red is being written, a failed light
            # request ends the session; after it was sent, the held press is
            # the closing press and not the start of a slide.
            self._red_at_once_writing = step == "start"
            self._red_at_once_waits = step == "sent"
            return
        if "held_ms" in ev and ev.get("after") == "blue":
            # 4.3.52 fix round: the return pass of a dual scan waited the
            # blue's own quiet time (at most 0.37 s, i1Profiler's shortest
            # recorded gap after the blue), not the user's. App log only: it
            # is shorter than any beep delay the Measure log explains.
            from core.app_log import line as _applog
            _applog("lights", held_ms=ev.get("held_ms"), after="blue",
                    quiet_ms=ev.get("quiet_ms"))
            log.info("i1Pro 2 lights: the second pass waited %s ms after the "
                     "blue (its own quiet time %s ms)", ev.get("held_ms"),
                     ev.get("quiet_ms"))
            return
        if "held_ms" in ev and self._red_at_once_waits:
            # 4.3.130 (review): the press that only closes the ruler stream
            # after the red at once. App log only: "Start sliding at the beep"
            # would be wrong here; the next real wait still explains itself.
            from core.app_log import line as _applog
            _applog("lights", held_ms=ev.get("held_ms"), after="red_at_once")
            return
        if "held_ms" in ev:
            # 4.3.37 (RULE B): a trigger waited until the quiet time after a
            # light write had passed. Every one in the app log; once in the
            # Measure log.
            log.info("i1Pro 2 lights: a measurement waited %s ms for the "
                     "quiet time after a light change (quiet time %s ms)",
                     ev.get("held_ms"), self._lights_quiet_ms)
            if not getattr(self, "_lights_held_said", False):
                self._lights_held_said = True
                if self._lights_quiet_ms != LIGHTS_QUIET_DEFAULT_MS:
                    # 4.3.52: the quiet time the user set in Preferences
                    on_line(tr(
                        "[Engine] Instrument lights (beta): ChromIQ let the "
                        "i1Pro 2 wait a moment before it measured, because its "
                        "light had just changed. You set this wait to "
                        "{seconds} s in Preferences > Beta. After pressing the "
                        "button, keep the instrument still until it beeps. "
                        "Start sliding at the beep.").format(
                            seconds=decimal_text(self._lights_quiet_ms / 1000.0)))
                    return
                on_line(tr(
                    "[Engine] Instrument lights (beta): ChromIQ let the "
                    "i1Pro 2 wait a moment before it measured, because its "
                    "light had just changed. This is on purpose: a tester's "
                    "i1Pro 2 lost readings that started right after a light "
                    "change, so ChromIQ now always leaves about two seconds "
                    "between the two. So after pressing the button, keep the "
                    "instrument still on the white paper before the strip "
                    "until it beeps: with the lights on, the beep can come up "
                    "to about two seconds later than usual. Start sliding at "
                    "the beep."))
            return
        sent = ev.get("sent")
        if sent:
            # Every sequence the i1Pro 2's driver sent (2026-11-13), and every
            # pattern the i1Pro 3's (2026-11-14). The result signals get a
            # line of their own in the Measure log, so a tester can match what
            # the instrument showed with what ChromIQ decided; everything else
            # (the i1Pro 3's own "instrument_green2"/"instrument_red2" of "as
            # in ChromIQ 4.3.33" too) only goes to the app log.
            log.info("instrument lights: sent %s", sent)
            if sent in ("blue", "blue_right"):
                # 4.3.52: i1Profiler's blue between the two passes of a dual
                # scan (the left LED pulsing), sent after pass 1's data.
                # 4.3.53 (helper 2026-11-20e): on the side the second pass moves
                # towards: "blue_right" after a right-to-left first pass; the
                # app log says the side and the ruler count it was decided from
                from core.app_log import line as _applog
                _applog("lights", sent=sent, meaning="second_pass_due",
                        side=ev.get("side", "right" if sent == "blue_right"
                                    else "left"),
                        ruler_net=ev.get("ruler_net"),
                        direction_known=ev.get("direction_known"),
                        quiet_ms=self._lights_quiet_ms)
                on_line(tr(
                    "[Engine] Instrument lights (beta): blue. The second pass "
                    "of this strip is due."))
                return
            if sent == "green2":
                on_line(tr(
                    "[Engine] Instrument lights (beta): green twice. ChromIQ "
                    "accepted this reading."))
            elif sent in ("red2", "red2_short"):    # short: the red at once (4.3.131)
                on_line(tr(
                    "[Engine] Instrument lights (beta): red twice. ChromIQ did "
                    "not accept this reading as it is: please look at the "
                    "screen, and read it again if ChromIQ asks you to."))
            return
        if ev.get("second_pass") == "skipped":
            # 4.3.52: the blue was not sent: the return pass began (or was
            # left) before it was due, or the driver refused it. App log only.
            from core.app_log import line as _applog
            _applog("lights", second_pass="skipped", why=ev.get("why"))
            log.info("i1Pro 2 lights: the blue before the second pass was not "
                     "sent (%s)", ev.get("why"))
            return
        state = ev.get("state")
        if state == "unknown":
            # The helper could not be sure its off reached the instrument (a
            # trigger was still on its way, or the off failed): the "lights
            # may still be on" marker stays for the next Start.
            self._lights_failed = True
            self._runner.set_kill_courtesy(None)
            log.warning("instrument lights: the helper could not confirm the "
                        "lights are off; the marker stays")
            if getattr(self, "_lights_instrument", "i1pro2") == "i1pro3":
                # 2026-11-14: an i1Pro 3 has no marker and no reminder
                # (ArgyllCMS's own open switches its lights off).
                on_line(tr(
                    "[Engine] Instrument lights (beta): ChromIQ could not make "
                    "sure that the instrument's lights went off at the end. "
                    "They go off by themselves the next time ChromIQ or "
                    "ArgyllCMS connects to the instrument, or you can unplug "
                    "it and plug it back in."))
                return
            on_line(tr(
                "[Engine] Instrument lights (beta): ChromIQ could not make "
                "sure that the instrument's lights went off at the end. If "
                "they are still on, unplug the instrument and plug it back in. "
                "While this option is on, ChromIQ reminds you of it the next "
                "time you start a measurement."))
            return
        if state == "failed":
            # The marker stays: after a failed request the lights may still be
            # on, and the close will not try again.
            self._lights_failed = True
            self._runner.set_kill_courtesy(None)
            log.warning("i1Pro 2 lights: the instrument did not accept a "
                        "light request (%s, err %s); not used again in this "
                        "session", ev.get("step"), ev.get("err"))
            if self._red_at_once_writing:
                # 4.3.130 (review): the opt-in red at once did not go out, so
                # the session ends (dual_red_replug): its window says so.
                return
            on_line(tr(
                "[Engine] Instrument lights (beta): the instrument did not "
                "accept a light request, so ChromIQ stops using its lights for this "
                "measurement. Measuring carries on as usual. The lights may "
                "stay as they are now, even while you measure: if they stay "
                "on, unplug the instrument and plug it back in once you have "
                "finished, and compare a reading with the option off."))
            return
        if state == "off":
            self._runner.set_kill_courtesy(None)
            log.info("i1Pro 2 lights: switched off")
            if self._lights_marker_live:
                _marker.note_lights_off(self._lights_option)
                self._lights_marker_live = False
            return
        if ev.get("active"):
            self.lights_active = True
            which = str(ev.get("instrument") or "i1pro2")
            self._lights_instrument = which
            # The "lights may still be on" marker and its replug window are
            # the i1Pro 2's alone: their reason is ArgyllCMS's note about the
            # i1Pro 2's start-up (core/i1pro2_lights_marker.py). An i1Pro 3
            # opens today after i1Profiler left its lights running.
            if self._lights_option and which == "i1pro2":
                _marker.note_white_on(True)
                self._lights_marker_live = True
            self._runner.set_kill_courtesy(self.LIGHTS_OFF_EXIT)
            log.info("instrument lights: in use for this session (%s)", which)
            if which == "i1pro2":
                # 4.3.52: the quiet time the driver uses (2100 = 4.3.37's)
                try:
                    qms = int(ev.get("quiet_ms", LIGHTS_QUIET_DEFAULT_MS))
                except (TypeError, ValueError):
                    qms = LIGHTS_QUIET_DEFAULT_MS
                from core.app_log import line as _applog
                _applog("lights", instrument="i1pro2", quiet_ms=qms,
                        quiet_default=qms == LIGHTS_QUIET_DEFAULT_MS,
                        # fix round: after the dual scan's blue (helper 20b)
                        blue_quiet_ms=ev.get("blue_quiet_ms"))
            signals = bool(ev.get("signals"))
            left_on = str(ev.get("during_reading") or "off") == "on"
            try:
                fw = int(ev.get("firmware", -1))
            except (TypeError, ValueError):
                fw = -1
            if which == "i1pro3":
                # fix round (review S7): the i1Pro 3 has no quiet time; the
                # start line's i1pro2_lights_quiet_s does not apply to it
                from core.app_log import line as _applog
                _applog("lights", instrument="i1pro3", quiet="not_used")
                on_line(self._i1pro3_lights_line(signals, left_on))
                # With either choice, which firmware it has (2026-11-14): the
                # project does not know the recordings' firmware, so a
                # tester's report should say it. Argyll reads it x 100.
                if (signals or left_on) and fw > 0:
                    on_line(tr(
                        "[Engine] Instrument lights (beta): this i1Pro 3 "
                        "reports firmware {fw}. We do not know which firmware "
                        "the i1Pro 3 had on which the light patterns were "
                        "recorded, so if anything looks odd, please tell us "
                        "this number.").format(fw=f"{fw / 100:.2f}"))
            else:
                on_line(self._i1pro2_lights_line(signals, left_on))
                # (4.3.36's "paused" line is gone: since 4.3.37 the helper
                # pauses no lights choice; the i1Pro 2's sequence was rebuilt.)
                # With either choice, which firmware this instrument has: the
                # patterns were recorded on 634 (2026-11-14: no firmware gate,
                # so a tester's report says which one they ran on).
                if (signals or left_on) and fw > 0:
                    on_line(tr(
                        "[Engine] Instrument lights (beta): this i1Pro 2 has "
                        "firmware {fw}. The light patterns were recorded on "
                        "an i1Pro 2 with firmware 634. If anything looks odd, "
                        "please tell us the firmware number.").format(fw=fw))
            return
        why = str(ev.get("why") or "")
        log.info("i1Pro 2 lights: not used for this session (%s)", why)
        if why == "lights" and self._lights_failed:
            return          # the failure has already been said, once
        if why == "instrument":
            on_line(tr(
                "[Engine] Instrument lights (beta): ChromIQ uses the lights "
                "only on an i1Pro 2 or an i1Pro 3, so it leaves this "
                "instrument's lights alone."))
        elif why == "mode":
            on_line(tr(
                "[Engine] Instrument lights (beta): they are only used while "
                "you read strips or single patches by hand, so ChromIQ leaves "
                "them alone for this measurement."))
        else:
            on_line(tr(
                "[Engine] Instrument lights (beta): ChromIQ could not use the "
                "lights of this instrument, so it leaves them alone for this "
                "measurement. Measuring works as usual."))

    @staticmethod
    def _i1pro3_lights_line(signals: bool, left_on: bool) -> str:
        """The Measure log's line when an i1Pro 3 session uses the lights,
        worded for the two choices (2026-11-14). Both off is 4.3.34's
        behaviour: green and red are then the instrument's own verdict."""
        if signals and left_on:
            return tr(
                "[Engine] Instrument lights (beta): on. The i1Pro 3 shows a "
                "slowly blinking white while it waits for you. As X-Rite's "
                "i1Profiler does, ChromIQ sends it no off command before a "
                "reading: the instrument most likely switches its lights off "
                "by itself while it measures. After a reading it blinks green "
                "twice when ChromIQ accepted it, and red twice when ChromIQ "
                "asks you to look at the screen or to read it again. While it "
                "calibrates, its lights are off.")
        if signals:
            return tr(
                "[Engine] Instrument lights (beta): on. The i1Pro 3 shows a "
                "slowly blinking white while it waits for you. After a reading "
                "it blinks green twice when ChromIQ accepted it, and red twice "
                "when ChromIQ asks you to look at the screen or to read it "
                "again. While it calibrates or measures, its lights are off.")
        if left_on:
            return tr(
                "[Engine] Instrument lights (beta): on. The i1Pro 3 shows a "
                "slowly blinking white while it waits for you. As X-Rite's "
                "i1Profiler does, ChromIQ sends it no off command before a "
                "reading: the instrument most likely switches its lights off "
                "by itself while it measures. After every reading the "
                "instrument took it blinks green twice, and red twice when it "
                "could not take one; whether ChromIQ accepts a reading is "
                "shown on screen. While it calibrates, its lights are off.")
        return tr(
            "[Engine] Instrument lights (beta): on. While the i1Pro 3 "
            "calibrates or measures, its lights are off. Afterwards it shows "
            "the patterns X-Rite's i1Profiler uses: after a calibration a "
            "slowly blinking white light, green twice after every reading the "
            "instrument took, and red twice when it could not take one. Green "
            "here only means that the instrument took a reading: whether "
            "ChromIQ accepts it is shown on screen.")

    @staticmethod
    def _i1pro2_lights_line(signals: bool, left_on: bool) -> str:
        """The Measure log's line when an i1Pro 2 session uses the lights
        (4.3.37: i1Profiler's hand-held order; "During a reading" makes no
        difference on an i1Pro 2, so *left_on* is not part of the text)."""
        if signals:
            return tr(
                "[Engine] Instrument lights (beta): on. The i1Pro 2 shows "
                "white when ChromIQ connects to it, its lights go off while "
                "it calibrates, and afterwards it shows a softly pulsing "
                "white. After a reading it blinks green twice when ChromIQ "
                "accepted it, and red twice when ChromIQ asks you to look at "
                "the screen or to read it again. As X-Rite's i1Profiler does, "
                "ChromIQ sends no light command while you read: the "
                "instrument measures with whatever light it shows. After "
                "every light change ChromIQ leaves about two seconds before "
                "the instrument measures.")
        return tr(
            "[Engine] Instrument lights (beta): on. The i1Pro 2 shows white "
            "when ChromIQ connects to it, its lights go off while it "
            "calibrates, and afterwards it shows a softly pulsing white. As "
            "X-Rite's i1Profiler does, ChromIQ sends no light command while "
            "you read: the instrument measures with whatever light it shows, "
            "and afterwards the light stays as the instrument shows it. After "
            "every light change ChromIQ leaves about two seconds before the "
            "instrument measures.")

    def lights_strip_verdict(self, too_fast: bool) -> None:
        """The Measure tab's one verdict on an accepted strip (the strip cue,
        "one strip, one sound", Knut #131): with result signals (the i1Pro 2,
        and since 2026-11-14 the i1Pro 3),
        green when the strip was kept as it is, red when ChromIQ asks about it
        (read too fast). The doubts the manager itself found are sent before
        the tab is asked (`_lights_doubt_first`). No-op unless a result is
        owed, so stock chartread, the choice off and a strip
        moved by "I read strip B" never send anything."""
        self._send_lights_result(not too_fast)

    def _send_lights_result(self, good: bool) -> None:
        n = self._lights_owed_n
        if n is None:
            return
        self._lights_owed_n = None
        import json as _json
        try:
            self._runner.write_stdin(_json.dumps(
                {"cmd": "lights_result", "n": str(n),
                 "result": "good" if good else "bad"}) + "\n")
        except Exception:      # noqa: BLE001 - a light never stops a reading
            log.debug("lights result not sent", exc_info=True)

    #: Exit codes of a helper whose close ran: 0 (the end of a chart), 1 (an
    #: ArgyllCMS error(), whose atexit hook switches the lights off). 4 is the
    #: exit guard on a close that did not come back, 128 + n a signal: after
    #: those the lights may still be on.
    _LIGHTS_CLEAN_EXIT_CODES = (0, 1)

    # ---- the ruler check (Preferences > Beta, 2026-11-14) ------------------
    def _on_ruler_event(self, kind: str, ev: dict, on_line) -> None:
        rs = getattr(self, "_ruler", None)
        if rs is None:
            return
        try:
            lines = rs.on_session(ev) if kind == "ruler" else rs.on_strip(ev)
        except Exception:      # noqa: BLE001 - a check never stops a read
            log.warning("ruler: %s not understood", kind, exc_info=True)
            return
        for ln in lines:
            on_line(" " + ln)

    @staticmethod
    def _new_strip_lights(params):
        """The collector of one measurement (`workflow.strip_light`)."""
        try:
            from workflow.chartread_engine import helper_build
            from workflow.measurement_condition import (
                condition_for_filter, filter_code_from_args)
            from workflow.strip_light import StripLights
            return StripLights(
                ti1_path=params.ti1_path,
                helper_build=helper_build(params.engine_helper),
                verification="verifications" in Path(params.ti1_path).parts,
                condition=condition_for_filter(
                    filter_code_from_args(params.extra_args)))
        except Exception:      # noqa: BLE001 - a record never stops a read
            log.debug("strip light: not collected", exc_info=True)
            return None

    def _on_strip_light(self, ev: dict, on_line) -> None:
        """A refused strip (and the first accepted one) into the run's
        diagnostics file, whether or not the ruler check is on."""
        lights = getattr(self, "_strip_lights", None)
        if lights is None:
            return
        rs = getattr(self, "_ruler", None)
        try:
            lines = lights.on_event(ev, rs.diag if rs is not None else None)
        except Exception:      # noqa: BLE001 - a record never stops a read
            log.warning("strip light: not written", exc_info=True)
            return
        for ln in lines:
            on_line(" " + ln)

    def _ruler_forget(self, strip: str) -> None:
        """A strip's reading was replaced outside a strip_read: its ruler
        vote goes (4.3.40, F3). Nothing without the ruler check."""
        rs = getattr(self, "_ruler", None)
        if rs is None:
            return
        try:
            rs.forget(strip)
        except Exception:      # noqa: BLE001 - a check never stops a read
            log.debug("ruler: vote not forgotten", exc_info=True)

    def _ruler_session_ended(self, on_line) -> None:
        rs = getattr(self, "_ruler", None)
        if rs is None:
            return
        self._ruler = None
        try:
            for ln in rs.on_end():
                on_line(" " + ln)
        except Exception:      # noqa: BLE001
            log.warning("ruler: session end", exc_info=True)

    def ruler_answer(self, strip: str, answer: str) -> None:
        """The person's answer to the ruler question, for the file."""
        if not hasattr(self, "_ruler_answers"):
            self._ruler_answers = {}
        self._ruler_answers[str(strip).strip()] = answer
        rs = getattr(self, "_ruler", None)
        if rs is not None:
            rs.note_answer(strip, answer)

    def note_question_answer(self, strip: str, question: str,
                             answer: str) -> None:
        """R5 (4.3.39): the person's answer to one of ChromIQ's own questions
        about *strip* (a slip or a strip filed back to front, "Was a strip
        read twice?"), for the ruler diagnostics file when there is one."""
        rs = getattr(self, "_ruler", None)
        if rs is not None:
            try:
                rs.note_question_answer(str(strip).strip(), question,
                                        answer or "closed")
            except Exception:  # noqa: BLE001 - never stop a measurement
                log.debug("ruler: answer not noted", exc_info=True)

    def ruler_diagnostics_path(self) -> "Path | None":
        rs = getattr(self, "_ruler", None)
        return rs.diagnostics_path() if rs is not None else None

    def _lights_session_ended(self, code: int) -> None:
        """The helper of a session whose white light was on has ended.

        A normal exit means its close ran, and the close switches the lights
        off first (``del_i1proimp``): the marker goes. A crash, a kill the
        helper did not answer with its own "off", the exit guard or a failed
        light request leave it for the next Start (M-I1PRO2-LIGHTS-LEFT-ON)."""
        if not getattr(self, "_lights_marker_live", False):
            return
        self._lights_marker_live = False
        crashed = getattr(self._runner, "last_exit_crashed", True)
        if (not crashed and code in self._LIGHTS_CLEAN_EXIT_CODES
                and not self._lights_failed):
            from core import i1pro2_lights_marker as _marker
            _marker.note_lights_off(self._lights_option)
            log.info("i1Pro 2 lights: the helper closed normally (%d), so "
                     "its lights were switched off", code)
        else:
            log.warning("i1Pro 2 lights: the helper ended without switching "
                        "the lights off (code %d, crashed %s, failed %s); "
                        "the marker stays for the next Start", code, crashed,
                        self._lights_failed)

    def _handle_engine_line(self, line: str,
                            on_line: Callable[[str], None]) -> None:
        """Engine mode: typed events replace the regex forest. Prose lines
        (chartread's ordinary console output) still go to the log."""
        from workflow.chartread_engine import parse_engine_line

        if getattr(self, "_relaunch", None) is not None:
            # the engine being ended for a new start says nothing. 4.3.116:
            # one exception, so the quit it was sent can finish cleanly: at
            # the menu its Esc asks "Abort? Are you sure?" (nothing read, so
            # the answer closes the instrument and writes nothing).
            ev = parse_engine_line(line)
            if ev is not None and ev.get("event") == "abort_confirm":
                self._runner.write_stdin(json.dumps({"cmd": "yes"}) + "\n")
            return
        ev = parse_engine_line(line)
        if ev is None:
            if line.strip():
                on_line(reader_prose(line))
                # Keep the helper's own fatal sentence, which arrives here as
                # prose. It is the only account of what went wrong when the
                # helper dies before emitting a single event (#159).
                m = _HELPER_FATAL_RE.match(line)
                if m:
                    self._engine_error_prose = m.group(1).strip()
                from workflow.resume_resolution import SPECTRAL_CHANGED_RE
                if SPECTRAL_CHANGED_RE.search(line):
                    self._resume_spectral_changed = True
                # The helper prints chartread's own startup failures as prose,
                # and they have to raise their window here too — this parser is
                # the only one that runs in engine mode (Knut, beta.141).
                self._check_startup_failures(line)
                # Argyll's verbose header, which the helper prints as prose
                # BEFORE its JSON "instrument" event. Only this line says
                # "Plus" for an i1Pro 3 Plus (i1pro3_imp.c:927); the event
                # carries inst_name() without it, so without reading this the
                # engine timed a 3 Plus against the plain 3 (#202). The tab
                # keeps the more specific of the two reports.
                m = _INST_TYPE_RE.search(line)
                if m:
                    self.instrument_detected.emit(m.group(1).strip())
                # …and the notes it prints about settings the instrument
                # dropped, for the same reason: the user is told either way.
                self._check_informational(line)
                # The helper prints chartread's own prose alongside its events,
                # and one sentence in it needs more than the log: the dial being
                # in the wrong position (chartread.c:1644). There is no event for
                # it, so this is the only place it can be caught in engine mode.
                if _SENSOR_POSITION_RE.search(line) \
                        and not self._sensor_warning_open:
                    self._sensor_warning_open = True
                    self._at_retry_prompt = True
                    self.generic_instrument_error.emit(
                        tr("Wrong Sensor Position"),
                        tr("The instrument's dial is not in the measurement "
                           "position. Turn it there and try again."))
                # --- c: the give-up prompt as PROSE, in engine mode ---------
                # The helper answers the first quit with an event in strip mode
                # and with this sentence in patch-by-patch. Only the event was
                # handled, so Save and stop reading patch by patch sent
                # one quit — which is Esc — and the session ended without
                # writing. Knut, beta.136: *"[INFO] Measurement stopped — no
                # measurement (.ti3) file was created"*, with readings on disk.
                if _STRIP_INTERRUPTED_RE.search(line):
                    # A PENDING SAVE IS ANSWERED FIRST — the same ordering the
                    # event path uses, and for the same reason: "Save and stop"
                    # marks the ending as answered, so the guard below used to
                    # eat the very prompt the save chain was waiting for and the
                    # second key never went out (Knut, beta.148).
                    #
                    # ONLY to finish a save-partial. The helper PRINTS this
                    # sentence and, in strip mode, also reports it as an event —
                    # so emitting the window from here as well raised "Strip
                    # Read Interrupted" straight after "Save and stop" had
                    # already been answered. Knut, beta.137: *"This is not the
                    # right window on exit of measurement … After clicking
                    # 'Save and Stop' I have already decided to save and
                    # stop."* The event is the authoritative one, the same rule
                    # the strip-error path already follows.
                    if self._save_partial_state == "wait_give_up_prompt":
                        self._save_partial_state = None
                        self._stop_requested = False
                        self._ending_already_answered = True
                        log.info("save partial: the printed give-up prompt "
                                 "arrived; sending the second key")
                        self.send_key("q")
                        return
                    if self._ending_already_answered:
                        return
            return

        self._engine_saw_event = True
        kind = ev["event"]
        self.engine_event_seen.emit(str(kind))
        if kind == "spot_ready":
            self._patch_wait = "waits"
        elif kind == "scan_started" and self._patch_wait:
            self._patch_wait = "reading"      # the instrument has fired
        elif kind in self._PATCH_WAIT_ENDS:
            self._patch_wait = ""
        if kind in ("session_start", "strip_ready", "strip_read", "error",
                    "spot_ready", "strip_interrupted", "done"):
            # the wait for a dual strip's second pass is over (4.3.49), and
            # a move held during a first pass that asked for none is dropped
            self._dual_pass_due = ""
            if getattr(self, "_dual_held_early", ""):
                log.info("dual scan: the move held during the first pass of "
                         "strip %s is dropped (%s)", self._dual_held_early,
                         kind)
                self._dual_held_early = ""
            if kind == "strip_ready":
                self._dual_strip_now = str(ev.get("strip") or "")
            elif kind == "spot_ready":
                self._dual_strip_now = ""
        if (kind in ("strip_warning", "strip_interrupted", "unread_confirm",
                     "cal_required")
                or (kind == "error" and ev.get("kind") in (
                    "misread", "coms", "read_error", "needs_cal"))):
            self._scan_or_question()
        if kind == "spot_ready":
            # the patch the reader sits on, for the app log's strip lines
            # (4.3.117: a communication failure in patch mode names it)
            self._spot_patch_now = str(ev.get("loc") or ev.get("id") or "")
        if kind in ("strip_ready", "spot_ready") and getattr(self, "_strip_log", None) is not None \
                and self._strip_log.clock is None:
            try:   # S1
                self._strip_log.ready()
            except Exception:      # noqa: BLE001
                pass

        if kind == "session_start":
            self._arm_open_wait()
            self.gestures_active = False
            self.lights_active = False
            self._lights_failed = False
            self._gesture_held = None
            self._saw_spot_ready = False
            self._ending_already_answered = False
            self._stop_requested = False
            self._stop_requested = False
            strips = ev.get("strips", [])
            steps = ev.get("steps_per_pass")
            self.steps_per_pass = steps if isinstance(steps, int) else 0
            # Was there anything left to read when we opened it? That is what
            # decides whether "all strips read" can ever be news in this
            # session — see _all_done_is_news.
            #
            # ASK THE MEASUREMENT FILE, NOT THE STRIP FLAGS. A strip whose last
            # patch is unread still comes back `read: true` — the flags are per
            # strip and the gap is per patch. So a chart missing a few patches
            # looked complete, `_all_done_is_news` stayed False for the whole
            # session, and finishing every strip announced nothing at all: no
            # "All Strips Read" window and no completion sound. Knut, beta.150:
            # *"Started with a ti3 file that had one or a few patches missing in
            # last strip … Finishing all strips, but the concluding 'All Strips
            # Read' window with a Measurement Finished sound does NOT come."*
            #
            # Patch-by-patch had this fixed in beta.137 by asking the first
            # `spot_ready` instead; strip mode has no per-patch event to ask, so
            # it asks the .ti3 — which is the honest answer for both, and the
            # same one §3a uses everywhere else.
            self._chart_was_complete = self._measurement_was_complete(
                ev.get("chart"), strips)
            self._session_strips = list(strips or [])
            self._strips_all_read_at_start = bool(strips) and all(
                st.get("read") for st in strips)
            # "I read strip B" moves the reading onto B in the engine (Knut,
            # #182 6102031563); an engine without the command says nothing.
            self._engine_files_as = bool(ev.get("file_as"))
            self._engine_keeps_earlier = bool(ev.get("file_as_keeps_earlier"))
            self._engine_turns = bool(ev.get("turn"))
            self._engine_holds = bool(ev.get("hold_after"))
            self._engine_holds_here = bool(ev.get("hold_here"))
            self._engine_holds_here_patch = bool(ev.get("hold_here_patch"))
            self._build_read_map(ev.get("chart"), self._session_strips)
            self._learn_measured_strips(ev.get("chart"))
            self.session_map.emit(strips)

        elif kind == "strip_ready":
            strip = ev.get("strip", "")
            self._strip_look = None         # the ruler record of the reading before
            _sent_before = self._commands_sent
            self._gesture_arrived(strip)
            # Offered again after a window's hold: like the strip offered
            # again after a calibration, it completes nothing and moves nobody.
            if self._menu_arrived(strip):
                self._rearmed_after_calibration = True
            if self._engine_held is not None:
                # The engine has left the pause between pages.
                self._engine_held = None
                self.engine_released.emit()
            self._scan_in_progress = False
            self._saw_reader_prompt = True
            self._at_retry_prompt = False        # back at the menu
            self._wrong_strip_warned = False
            # …and the dial warning may be raised again next time. Its one-per-
            # prompt flag was cleared only on chartread's printed menu line,
            # which engine mode never produces — so after the first wrong-dial
            # window the flag stayed set and no further warning ever appeared.
            # Knut, beta.137, strip mode: *"Strip Read Failed window does NOT
            # come! Missing."* — with only the log line to show for it.
            self._sensor_warning_open = False
            self.stripe_changed.emit(strip)
            # A strip re-offered after a calibration completes nothing.
            news = (bool(ev.get("all_done")) and self._all_done_is_news()
                    and not self._rearmed_after_calibration)
            # Whether the completion window had been shown BEFORE this read:
            # the tab notes it as soon as it decides to show the window, from
            # inside the emit below, and the read that completes the chart
            # must not count as a read after it (Basti's ColorMunki,
            # 2026-10-23: the reader went on to strip F, already read, and was
            # armed there behind "All Strips Read").
            _shown_before = bool(getattr(self, "_completion_shown", False))
            if news:
                self._in_strip_ready = True
                try:
                    self.all_stripes_done.emit()
                finally:
                    self._in_strip_ready = False
            # On a complete chart the engine re-arms the strip it has just
            # read; move on to the next one (Knut, #182 5956210745).
            self._after_a_read("strip", strip, news,
                               completion_was_shown=_shown_before)
            # Save-Partial no longer routes through the strip menu: it is two
            # 'q' commands (see send_save_partial_and_quit), which is the
            # sequence Knut verified by hand. Only the post-retry key is left.
            if self._pending_post_retry_key is not None:
                key = self._pending_post_retry_key
                self._pending_post_retry_key = None
                self.send_key(key)
            elif self._rearmed_after_calibration:
                # THE SAME STRIP, OFFERED AGAIN after a calibration the user
                # asked for. Nothing was read and nothing moved, so guided
                # refinement must not take it as "the menu is up after a
                # read" (`_guided_menu_pending`), which would make the next
                # read jump on before the reader's own announcement.
                pass
            elif self._guided_state not in ("idle_done", "disabled"):
                self._guided_step(strip, on_line)
            self._rearmed_after_calibration = False
            # K pressed during the swipe or at a question: the menu is
            # listening again, so it goes out now (challenge 1e).
            self._flush_held_calibration()
            # "I read strip B" answered while the engine was not at this
            # menu: it goes out now, unless this menu already took a key
            # (the engine keeps one; the next strip_ready sends it).
            if self._commands_sent == _sent_before:
                self._flush_held_file_as()
            # "Turn this strip round" (R2) likewise.
            if self._commands_sent == _sent_before:
                self._flush_held_turn()
            # The pause between pages: ask the engine to hold after THIS
            # strip, unless something sent above is about to move it.
            if self._commands_sent == _sent_before:
                self._ask_hold_after(strip)
            # A window that finishes the measurement is open (or about to
            # be): hold here, so the instrument's button reads nothing behind
            # it. Last, and only when nothing above has moved the reader; if
            # something has, the strip it moves to is held instead.
            self._hold_at_this_menu(_sent_before)

        elif kind == "scan_started":
            # The instrument has fired: the swipe starts NOW (#131). In strip
            # mode this is the only true start time — `strip_ready` arrives
            # while the user is still lining the head up.
            # A swipe already under way is on the strip the user chose, so a
            # move held behind a question window is no longer wanted.
            self._held_after_read = None
            self._wrong_strip_warned = False
            self._scan_in_progress = True
            self._ruler_strip_now = ""
            self._scan_or_question()
            # 4.3.118 (review N2): a failed UV read belongs to THIS strip's
            # attempt only, never to a later attempt of the same strip name
            self.dual_uv_read_failed_strip = ""
            self.scan_started.emit()

        elif kind == "switch":
            # B1: a press of the instrument's button at the misread prompt.
            # Only the engine sends it, only while it waits there; the window
            # that is up decides what it means (TabMeasure._on_instrument_button).
            log.debug("engine: the instrument's button was pressed at the "
                      "retry prompt")
            if (self._engine_held is not None
                    and self._engine_held.get("window")):
                log.info("instrument button: pressed while a window is open; "
                         "the reader holds, so nothing is read")
                self.press_behind_window.emit()
                return
            if (self._at_retry_prompt or self._engine_held is not None
                    or self._gesture_held is not None):
                self.instrument_button.emit()

        elif kind == "gestures":
            # Button shortcuts: whether this session's instrument can do them.
            self.gestures_active = bool(ev.get("active"))
            self.gesture_unit = str(ev.get("unit") or "strip")
            log.info("engine: instrument button shortcuts %s (%s mode, wait "
                     "%s ms)", "on" if self.gestures_active else
                     "not available for this instrument", self.gesture_unit,
                     ev.get("wait_ms"))

        elif kind == "lights":
            self._on_lights_event(ev, on_line)

        elif kind == "waits":
            # 4.3.53: the waits the helper took (ms; -1 = its compiled one),
            # and any value it did not take, for the app log only
            try:
                from core.app_log import line as _al_line
                _al_line("helper waits", lamp_off_ms=ev.get("lamp_off_ms"),
                         lamp_off_i1pro2_ms=ev.get("lamp_off_i1pro2_ms"),
                         blue_quiet_ms=ev.get("blue_quiet_ms"),
                         blue_after_ms=ev.get("blue_after_ms"),
                         ignored=ev.get("ignored") or None)
            except Exception:      # noqa: BLE001
                log.info("engine: waits %s", ev)
            if ev.get("ignored"):
                log.warning("engine: the helper did not take %s; it keeps "
                            "its own wait", ev.get("ignored"))

        elif kind == "conditions":
            # "X-Rite i1Pro 3 and i1Pro 2: keep M0, M1 and M2" (Preferences > Beta,
            # 2026-11-15): one line when the session keeps them, one when it
            # stops; never a window, never a reading.
            from workflow.dual_scan import session as _dual
            if _dual.is_dual_conditions_event(ev):
                # the i1Pro 2 dual scan (2026-11-18): the tab says it
                log.info("engine: dual scan on: %s", ev)
                self._dual_on = True
                self.dual_session.emit(dict(ev))
            elif _dual.ends_dual(ev) or self._dual_conditions_end(ev):
                log.warning("engine: dual scan: M1 and M2 end for this "
                            "measurement (%s); M0 goes on", ev.get("why"))
                self._dual_on = False
                # 4.3.49: whether the engine kept the record (the tab's text)
                self._dual_end_kept = bool(ev.get("kept"))
                self.dual_ended.emit(str(ev.get("why") or ""))
            else:
                self._on_conditions_event(ev, on_line)

        elif kind == "dual_calibration":
            # The i1Pro 2 dual scan: the tile read with the UV light after a
            # calibration (chromiq_dualdev.c cq_dd_after_cal); cal_done
            # follows it.
            log.info("engine: dual calibration %s", ev)
            self._dual_cal_ok = bool(ev.get("ok"))
            try:   # S1: a log line never stands between an event and its handling
                from core.app_log import flat, line
                line("dual calibration", **{k: v for k, v in flat(ev).items()
                                            if k not in ("event",) + _DUAL_TABLE_KEYS})
            except Exception:      # noqa: BLE001
                pass
            _log_dual_factory_tables(ev)
            self.dual_calibration.emit(dict(ev))

        elif kind == "dual_pass_one":
            # 2026-12-31: the first pass of a dual strip, compared with the
            # chart at once; its dual_pass follows (`_pass_one_doubt`)
            self._pass_one_ev = dict(ev)

        elif kind == "dual_pass_one_ruler":
            # 4.3.149: the ruler of that pass; its dual_pass follows
            self._strip_look = ev

        elif kind == "dual_pass_one_closed":
            log.info("engine: dual scan, strip %s: one press in place after a "
                     "first pass that looked wrong (%s); pass 1 again",
                     ev.get("strip"), ev.get("was"))

        elif kind == "dual_pass":
            # pass 2 of 2 of a hand strip is due (cq_dd_strip)
            log.info("engine: dual scan, second pass of strip %s due "
                     "(first pass read: %s)", ev.get("strip"), ev.get("lamp_ok"))
            self._dual_pass_due = str(ev.get("strip") or "") or "?"
            self._dual_end_asked = ""     # 4.3.72: a new wait (dual_press_pending)
            ev = dict(ev)
            _s1, _one = str(ev.get("strip") or ""), getattr(self, "_pass_one_ev", None)
            _skip = self._skipped_patch(_s1, _one) if ev.get("lamp_ok", True) else None
            if _skip is not None:
                ev["skipped"] = _skip     # the reason, should pass 2 be refused
            if not ev.get("lamp_ok", True):
                ev["refusal"] = self._refusal_reason(_s1)
                _look = self._strip_look or {}
                if str(_look.get("strip") or "").strip() == _s1.strip():
                    ev["reason"] = str(_look.get("reason") or "")    # ArgyllCMS's words, for the box at once
            _doubt = (self._pass_one_doubt(_s1, _skip)
                      if ev.get("lamp_ok", True) else None)
            if _doubt is not None:
                # said first: the engine then leaves the blue "second pass due"
                # out and takes a press in place as the end of this strip
                log.info("dual scan: the first pass of strip %s looks wrong "
                         "(%s); pass 1 is asked for again", ev.get("strip"),
                         _doubt)
                ev["doubt"] = _doubt
                self._runner.write_stdin(
                    json.dumps({"cmd": "dual_pass_one_wrong"}) + "\n")
            self.dual_pass.emit(ev)
            early, self._dual_held_early = (
                getattr(self, "_dual_held_early", ""), "")
            if early:
                # a move asked for during the first pass: said now, after
                # the second pass's prompt (M-DUAL-PASS-HELD)
                self.dual_pass_held.emit(self._dual_pass_due)

        elif kind == "dual_pass_held":
            # the engine held a command during that wait (4.3.49: one that
            # left here before the dual_pass event arrived)
            log.info("engine: dual scan, %s held during the second pass of "
                     "strip %s", ev.get("cmd"), ev.get("strip"))
            self.dual_pass_held.emit(str(ev.get("strip") or
                                         getattr(self, "_dual_pass_due", "")))

        elif kind == "dual_press_to_end":
            # 4.3.72: a Stop / End measurement reached the engine while pass 2
            # was due. The first pass opened the instrument's ruler stream and
            # only the press closes it, so the engine keeps the key until the
            # press and acts on it then (chromiq_dualdev.c cq_dd_strip). The
            # ending the person chose goes on as always after that.
            log.info("engine: dual scan, %s kept until the button is pressed once "
                     "(strip %s, at most %s s)", ev.get("cmd"), ev.get("strip"),
                     ev.get("within_s"))
            self.dual_press_to_end.emit(dict(ev))

        elif kind == "dual_end_without_press":
            # 4.3.72: no press came within the engine's bound: it ended
            # anyway, and the instrument's ruler stream is still open
            log.warning("engine: dual scan, strip %s ended without the press "
                        "that finishes it; the instrument needs a replug",
                        ev.get("strip"))
            self.dual_end_without_press.emit(dict(ev))

        elif kind == "dual_strip_m0":
            # 2026-12-28: the answer {"cmd":"keep_m0"} to a UV pass that could not
            # be lined up: the strip is filed from its good lamp pass, M0 only
            log.info("engine: dual scan, strip %s kept with M0 only", ev.get("strip"))
            self.dual_strip_m0.emit(dict(ev))

        elif kind == "dual_red_replug":
            # 4.3.130, only with the opt-in red: its write failed, or the
            # press after it did not close the ruler stream. The engine sends
            # nothing more and ends the session, the readings saved.
            log.warning("engine: dual scan, strip %s: the red at once failed "
                        "(%s); the session ends, the instrument needs a "
                        "replug", ev.get("strip"), ev.get("what"))
            self.dual_red_replug.emit(dict(ev))

        elif kind == "dual_uv_read_failed":
            # 4.3.118 (issue 226): what a failed UV pass read really was (its
            # own error code, the ruler stream's end and give-up, the times);
            # the strip's misread that follows says only "No device error".
            # The tab's guided restart asks for the strip.
            from workflow.dual_scan.pace import log_uv_read_failed as _dual_uvf_log
            _dual_uvf_log(ev)
            self.dual_uv_read_failed_strip = str(ev.get("strip") or "")

        elif kind == "dual_pass_windows":
            # 4.3.118 (issue 226): the per-patch UV windows of a cut strip,
            # one app-log line (DEBUG), what a harm judgement needs
            from workflow.dual_scan.pace import log_windows as _dual_win_log
            _dual_win_log(ev)

        elif kind == "dual_pass_result":
            self._dual_pass_due = ""
            log.info("engine: dual scan pass result %s", ev)
            # after 4.3.54: the pace of both passes, one line (lists at DEBUG)
            from workflow.dual_scan.pace import log_result as _dual_pace_log
            _dual_pace_log(ev)
            self.dual_pass_result.emit(dict(ev))
            try:
                self._strip_log.dual[str(ev.get("strip") or "?").strip()] = {
                    "ok": ev.get("ok"), "why": ev.get("why") or None,
                    "pairing": ev.get("pairing") or None,
                    "uv_readings": ev.get("uv_readings"),
                    "fewest_per_patch": ev.get("fewest_per_patch")}
            except Exception:      # noqa: BLE001
                pass

        elif kind in ("strip_light", "dual_trace"):
            # 4.3.148 (issue 230): only for the diagnostics file
            self._on_strip_light(ev, on_line)

        elif kind in ("ruler", "ruler_strip"):
            if kind == "ruler_strip":
                self._ruler_strip_now = str(ev.get("strip") or "").strip()
                # 4.3.149 (`_skipped_patch`). In a dual scan the first pass's own record
                # stands until the next strip: after pass 2 this event can come too.
                if (self._strip_look or {}).get("event") != "dual_pass_one_ruler":
                    self._strip_look = ev
            # The ruler check (Preferences > Beta, 2026-11-14): lines for the
            # log and the diagnostics file; never a window, never a reading.
            self._on_ruler_event(kind, ev, on_line)

        elif kind == "lights_owed":
            # The engine reported an accepted strip and waits for ChromIQ's
            # result for the i1Pro 2's lights (2026-11-13); it follows with
            # strip_read, where the doubts are known.
            try:
                self._lights_owed_n = int(ev.get("n"))
            except (TypeError, ValueError):
                self._lights_owed_n = None

        elif kind == "gesture":
            # Button shortcuts: a double or triple press. At a waiting strip
            # or patch the engine scanned nothing worth keeping and now holds
            # there for a command; elsewhere it is still where it was.
            where = str(ev.get("where") or "")
            if where in ("strip", "patch"):
                self._scan_in_progress = False
                self._gesture_held = {
                    "where": where,
                    "label": str(ev.get(where) or "").strip()}
            log.info("engine: %s presses of the instrument's button (%s, gaps "
                     "%s ms)", ev.get("presses"), where, ev.get("gaps_ms"))
            if (self._engine_held is not None
                    and self._engine_held.get("window")):
                log.info("instrument button: a shortcut while a window is "
                         "open; nothing happens")
                self.press_behind_window.emit()
                return
            self.instrument_gesture.emit(dict(ev))

        elif kind == "held" and ev.get("here"):
            # The hold a window asked for (hold_for_window): no pause, nothing
            # for the tab to decide. Patch by patch it names the patch.
            _s = str(ev.get("strip") or ev.get("patch") or "").strip()
            self._engine_held = {"strip": _s, "button": bool(ev.get("button")),
                                 "window": True}
            log.debug("engine: holding at strip %s while a window is open", _s)

        elif kind == "held":
            # The pause between pages: the engine read the strip it was asked
            # to hold after, and waits before arming the next one.
            _s = str(ev.get("strip", "")).strip()
            self._engine_held = {"strip": _s, "button": bool(ev.get("button"))}
            log.debug("engine: holding after strip %s (pause between pages)", _s)
            self.engine_held.emit(_s, bool(ev.get("button")))

        elif kind == "scan_ready":
            # The driver's ready-to-scan moment, the beep (#202). Emitted by
            # the engine's event callback on Argyll's helper thread, after the
            # lamp has warmed up: this is when sampling starts.
            self.scan_ready.emit()

        elif kind == "strip_read":
            self._scan_in_progress = False
            self._scan_or_question(read=True)
            self._engine_progress = True
            self._read_something = True
            _s = str(ev.get("strip", "")).strip()
            if _s:
                self._strips_read_this_session.add(_s)
            # "patches" IS THE LIST OF PATCHES, not a count.
            #
            # int(list) raises, and the raise happened one line before
            # strip_measured was emitted — so in engine strip mode every single
            # strip died here, silently as far as the screen was concerned:
            # no strip-completion sound, no pace figure under the preview, no
            # "read too fast" window, no split-patch overlay. Knut's beta.133
            # log, once per strip:
            #
            #   [CRITICAL] chromiq: Uncaught exception:
            #     File "workflow/measure_manager.py", line 863
            #   TypeError: int() argument must be … not 'list'
            #
            # He reported the four symptoms; they are one line.
            _patches = ev.get("patches")
            self._readings_count += (len(_patches) if isinstance(_patches, list)
                                     else int(_patches or 1))
            # For the engine's strip_misaligned, which follows this event and
            # carries no readings of its own (`_engine_slip_finding`).
            if isinstance(_patches, list):
                self._last_strip_patches = (_s.upper(), list(_patches))
            # Before the emit: the tab answers it with modal windows whose
            # nested event loop can deliver the following strip_ready first.
            # A strip read under guided refinement is steered by that instead.
            self._just_read_strip = (
                _s if self._guided_state in ("idle_done", "disabled") else None)
            # The read map (#182 5958921500): these patches have readings now.
            _locs = [p.get("loc") for p in _patches
                     if isinstance(p, dict)] if isinstance(_patches, list) else []
            if not any(_locs):
                _locs = [loc for loc, st in self._loc_strip.items() if st == _s]
            # Before this reading changes the read map: had the strip a
            # valid reading of its own, which this swipe just replaced in the
            # engine? (Basti 2026-10-21: "I read strip B" gives it back.)
            if _s:
                self._had_valid_reading[_s] = self._strip_has_valid_reading(_s)
            self._mark_read(_locs)
            # Before the emit, so the judge already knows this reading must
            # not confirm anything (#210), exactly as for a strip the engine's
            # own net flagged.
            _net0 = ev.get("misaligned")
            _part = self._check_part_of_strip_slipped(ev, _patches)
            _twice = self._check_read_twice(_s, _patches)
            # 4.3.149: a patch the instrument passed over. The same question as a slip,
            # under the same switch, and only when nothing else asks about this strip.
            _skip = self._skipped_patch(_s, ev)
            if (_skip is not None and getattr(self, "_safenet_on", False)
                    and _part is None and _twice is None and not ev.get("misaligned")):
                _part = _skip
                ev["misaligned"] = 1        # its readings confirm nothing (#210)
            # The i1Pro 2's result signals: a strip ChromIQ is about to ask
            # about (the engine's net, a slip, read twice) is red at once,
            # before any window opens; the rest waits for the tab's verdict.
            if (ev.get("misaligned") or _part is not None
                    or _twice is not None):
                self._send_lights_result(False)
            # The ruler check (Beta): a summary for the tab's strip verdict,
            # which asks about it only when nothing else does (challenger M6).
            _rs = getattr(self, "_ruler", None)
            if _rs is not None:
                try:
                    _others = []
                    if ev.get("misaligned"):
                        _others.append("engine_slip")
                    if _part is not None:
                        _others.append("back_to_front" if getattr(
                            _part, "get", lambda *_: None)("reversed")
                            else "slip")
                    if _twice is not None:
                        _others.append("read_twice")
                    _summ = _rs.on_strip_read(ev, other_question=bool(
                        ev.get("misaligned") or _part is not None
                        or _twice is not None), other_questions=_others)
                except Exception:      # noqa: BLE001 - never stop a read
                    log.warning("ruler: strip summary failed", exc_info=True)
                    _summ = None
                if _summ is not None:
                    ev["ruler"] = _summ
                    if _summ.get("ask") or _summ.get("ask_direction"):
                        self._send_lights_result(False)
                    # 4.3.40: the direction, or the turned-sheet note, once
                    # the saving is known (before the strip's verdict)
                    for _ln in _summ.get("log_lines") or ():
                        on_line(" " + _ln)
            # A3 (4.3.50): the strip's line BEFORE the tab's windows open
            # (they run inside this emit), so it precedes their answers
            self._log_strip_read(ev, _s, _patches, _net0, _part, _twice,
                                 bool((ev.get("ruler") or {}).get("ask")
                                      or (ev.get("ruler") or {}).get("ask_direction")),
                                 None)
            self.strip_measured.emit(ev)
            if _part is not None:
                # One question, worded for what was found: part of the strip,
                # the whole strip (the net's finding, missed because the net
                # judged with the design colours; the part-of-a-strip words
                # "the rest of the strip was read correctly" would be untrue,
                # agent 14's review), or the strip filed back to front.
                self.strip_partly_misaligned.emit(_part)
            if _twice is not None:
                self.strip_read_twice.emit(_twice.strip, _twice.like)
            # The ruler question (Beta) wins over "Strip read OK": OK only
            # once the person kept the strip (review item 9).
            _asked = bool((ev.get("ruler") or {}).get("ask")
                          or (ev.get("ruler") or {}).get("ask_direction"))
            _answer = (getattr(self, "_ruler_answers", {}) or {}).pop(_s, None)
            if _asked and _answer == "reread":
                on_line(" " + tr("Strip {strip}: you chose to read it again, "
                                 "so this reading will be replaced.").format(
                                     strip=_s or "?"))
            else:
                on_line(" " + tr(
                    "Strip read OK: {strip} (worst patch ΔE {de})").format(
                        strip=ev.get("strip", "?"),
                        de=decimal_text(self._worst_de_as_shown(ev), 1)))
            if self._guided_state == "waiting":
                self._advance_guided_strip(on_line)

        elif kind == "strip_filed_as":
            # "I read strip B" carried out by the engine (Knut, #182
            # 6102031563): the reading it filed under *from* is now *strip*'s,
            # and *from* is unread. *from* stays set aside here until it is
            # read (its locations are unread already, answer_read_twice), so
            # it is never counted, compared with or called complete.
            _to = str(ev.get("strip", "")).strip()
            _fr = str(ev.get("from", "")).strip()
            _patches = ev.get("patches")
            # Basti, 2026-10-21: the strip it came off got its earlier, valid
            # reading back ("restored", with that reading as from_patches).
            _back = ev.get("from_patches") if ev.get("restored") else None
            _back = _back if isinstance(_back, list) else None
            _asked = _fr in self._earlier_back
            self._earlier_back.discard(_fr)
            try:
                from workflow.strip_read_twice import xyz_to_lab

                def _labs_of(patches):
                    out = {}
                    for p in (patches if isinstance(patches, list) else []):
                        loc, xyz = str(p.get("loc") or "").strip(), p.get("xyz")
                        if loc and isinstance(xyz, (list, tuple)) and len(xyz) == 3:
                            out[loc] = xyz_to_lab(xyz)
                    return out
                vals = _labs_of(_patches)
                labs = self._by_strip(vals).get(_to)
                if labs:
                    self._measured_strips[_to] = labs
                self._measured_strips.pop(_fr, None)
                # B has a reading now, whatever it had before (review of
                # fd8415715: an unread B kept counting as unread).
                self._mark_read(vals.keys())
                if _back is not None:
                    # ...and A has its own again: read, trusted, compared
                    # with as A, exactly as before the swipe.
                    back = _labs_of(_back)
                    blabs = self._by_strip(back).get(_fr)
                    if blabs:
                        self._measured_strips[_fr] = blabs
                    self._suspect_strips.pop(_fr, None)
                    self._mark_read(loc for loc, s in self._loc_strip.items()
                                    if s == _fr)
                    self._had_valid_reading[_fr] = True
            except Exception:      # noqa: BLE001 — never block a measurement
                log.warning("could not learn strip %s's moved reading", _to,
                            exc_info=True)
            log.info("strip %s's reading filed as strip %s", _fr, _to)
            if _back is not None:
                log.info("strip %s got back the reading it had before that "
                         "swipe; it is read and stays as it was", _fr)
            elif _asked:
                log.warning("strip %s's earlier reading did not come back; "
                            "it is unread and has to be measured", _fr)
            # The ruler check (Beta, 4.3.40 F3): B's earlier vote belonged
            # to a reading that is gone now.
            self._ruler_forget(_to)
            out = {"event": "strip_read", "strip": _to, "filed_from": _fr,
                   "patches": list(_patches or [])}
            if _back is not None:
                out["restored_from"] = list(_back)
            self.strip_filed_as.emit(out)
            if _asked and _back is None:
                self.earlier_reading_lost.emit(_fr)

        elif kind == "strip_turned":
            # R2: the engine turned the strip's readings round and saved
            # them. Learnt as that strip's reading, then judged again.
            _st = str(ev.get("strip", "")).strip()
            _patches = ev.get("patches")
            try:
                from workflow.strip_read_twice import xyz_to_lab
                vals = {}
                for p in (_patches if isinstance(_patches, list) else []):
                    loc, xyz = str(p.get("loc") or "").strip(), p.get("xyz")
                    if loc and isinstance(xyz, (list, tuple)) and len(xyz) == 3:
                        vals[loc] = xyz_to_lab(xyz)
                labs = self._by_strip(vals).get(_st)
                if labs:
                    self._measured_strips[_st] = labs
            except Exception:      # noqa: BLE001 — never block a measurement
                log.warning("could not learn strip %s's turned reading", _st,
                            exc_info=True)
            log.info("strip %s's readings were turned round and saved so, "
                     "as the person asked", _st)
            self._ruler_forget(_st)
            self.strip_turned.emit({"event": "strip_read", "strip": _st,
                                    "turned": True,
                                    "patches": list(_patches or [])})

        elif kind == "turn_refused":
            log.warning("the engine could not turn strip %s round (nothing "
                        "read there); it stays as it was", ev.get("strip"))

        elif kind == "file_as_refused":
            # The engine could not move the reading (an unknown strip, or
            # nothing read there any more). It stays set aside, as Re-read
            # would leave it: never saved, and the strip read again.
            log.warning("the engine refused to file strip %s's reading as "
                        "strip %s; it stays set aside", ev.get("strip"),
                        ev.get("as"))
            # …AND THE READER GOES BACK TO IT, "as after Re-read" (UMM 11b,
            # k85 leftover of the beta 9 review): the engine stays where its
            # strip menu was, which after the read is the NEXT strip, so
            # without this the reader carried on to D while C was unread.
            _fr = str(ev.get("strip", "")).strip()
            if _fr in self._earlier_back:
                self._earlier_back.discard(_fr)
                self.earlier_reading_lost.emit(_fr)
            if _fr and not self._an_ending_is_under_way():
                log.info("read twice: reader back to strip %s, whose "
                         "reading was set aside", _fr)
                self.goto_strip(_fr)

        elif kind == "spot_ready":
            # Engine patch-by-patch mode: the read loop is now sitting on this
            # patch. Drives the current-patch highlight + page flip.
            # Reaching the patch menu also means any failure prompt is closed.
            _sent_before = self._commands_sent
            self._gesture_arrived(str(ev.get("loc") or ""))
            self._at_retry_prompt = False
            self._sensor_warning_open = False
            self._scan_in_progress = False
            self._saw_reader_prompt = True
            if self._menu_arrived(str(ev.get("loc") or "")):
                self._rearmed_after_calibration = True   # as at strip_ready
            if self._engine_held is not None and self._engine_held.get("window"):
                self._engine_held = None
            rearmed = self._rearmed_after_calibration
            self._rearmed_after_calibration = False
            # WAS THE CHART ALREADY COMPLETE? In patch-by-patch the strip flags
            # in `session_start` are too coarse to say: a strip whose last
            # patch is unread still comes back read=true, so a chart with ONE
            # patch left looked complete and the completion window was silenced
            # as "not news". Knut, beta.137, measured it exactly: with two
            # patches left the window came, with one it did not. The first
            # spot_ready of a session is the honest answer — it arrives before
            # anything has been read in this session.
            if not self._saw_spot_ready:
                self._saw_spot_ready = True
                # Only when nothing has been read yet in this session, and only
                # for a resume: that is the moment the answer describes what was
                # on disk beforehand rather than what this session has done. A
                # fresh measurement announces its completion either way.
                if self._is_resume and not self._read_something:
                    self._chart_was_complete = bool(ev.get("all_done"))
            # After a patch read, where next: the engine has stepped to the
            # next patch, and that may not be the one to read (Knut, #182
            # 5958921500). Before the emit, so the tab's highlight follows a
            # jump straight away rather than flickering through the old patch.
            if (self._guided_by_patch
                    and self._guided_state not in ("idle_done", "disabled")):
                # #211: guided refinement patch by patch steers the reader
                # to the next listed patch, before the highlight is drawn.
                if self._guided_patch_at(str(ev.get("loc") or "").strip(),
                                         on_line):
                    # The guide chose this patch: the same fact as a click on
                    # it, for a reader (the CR30 bridge) that skips a measured
                    # patch it merely passes over. Needed when the reader
                    # OPENS on the first listed patch, where no goto is sent.
                    ev = dict(ev, guided=True)
            self._after_a_read(
                "patch", str(ev.get("loc") or ""),
                bool(ev.get("all_done")) and self._all_done_is_news())
            self.patch_ready.emit(ev)
            # The second half of Skip Patch after a failed read: the retry
            # prompt has just been acknowledged, the menu is listening again,
            # and NOW the navigation key is the one that navigates (#131).
            if self._pending_post_retry_key is not None:
                key = self._pending_post_retry_key
                self._pending_post_retry_key = None
                self.send_key(key)
            # The same rule as strip mode, which this path was missing: a chart
            # that was ALREADY complete when the session opened has not been
            # completed by opening it, so re-reading a patch of a finished
            # measurement must not raise the completion window (Knut, #131
            # 2026-07-28 — the patch-mode half of the fault fixed in beta.69).
            if (ev.get("all_done") and self._all_done_is_news()
                    and not rearmed):
                self._in_strip_ready = True
                try:
                    self.all_stripes_done.emit()
                finally:
                    self._in_strip_ready = False
            # The hold for a window that finishes the measurement, as at
            # strip_ready: last, and only when nothing above has moved the
            # reader (the engine keeps one waiting command); if something
            # has, the patch it moves to is held instead.
            self._hold_at_this_menu(_sent_before)
            self._flush_held_calibration()

        elif kind == "instrument":
            self._disarm_open_wait()
            # The engine opened the device and reports what it actually is.
            self._engine_model = str(ev.get("model") or "")  # R4
            self.instrument_detected.emit(str(ev.get("model") or ""))
            try:   # S1
                from core.app_log import flat, line
                line("measure instrument",
                     **flat({k: v for k, v in ev.items() if k != "event"}))
            except Exception:      # noqa: BLE001
                pass
            try:   # after 4.3.54: which lamp wait this instrument gets
                from core import instrument_waits as _iw
                from core.app_log import line
                _w = getattr(self, "_waits_ms", None)
                if _w:
                    _a = _iw.lamp_wait_for(str(ev.get("model") or ""), _w,
                                           i1pro2_taken=bool(getattr(self, "_lamp_i1pro2_taken", False)))
                    if _a is not None:
                        line("lamp wait", instrument=str(ev.get("model") or ""),
                             applied=_a[0], lamp_off_s=_a[1] / 1000.0)
            except Exception:      # noqa: BLE001
                pass

        elif kind == "filter":
            # R4 (4.3.39): the filter the i1Pro family's driver reads through
            # (a physical UV-cut filter, or its mode's), for the measurement
            # condition this session records when no -F was chosen.
            self.engine_filter = str(ev.get("filter") or "") or None
            try:   # S1
                from core.app_log import line
                line("measure filter", filter=self.engine_filter)
            except Exception:      # noqa: BLE001
                pass
            _rs = getattr(self, "_ruler", None)
            if _rs is not None:
                from workflow.measurement_condition import default_condition
                _rs.set_default_condition(default_condition(
                    getattr(self, "_engine_model", ""), self.engine_filter))

        elif kind == "patch_read":
            self._scan_or_question(read=True)
            self._engine_progress = True
            self._read_something = True
            self._readings_count += 1
            _loc = str(ev.get("loc") or "").strip()
            self._mark_read([_loc])
            # Before the emit, for the same reason as `_just_read_strip`.
            self._just_read_patch = (
                _loc or None) if self._guided_state in ("idle_done",
                                                        "disabled") else None
            _guided_done = self._guided_patch_read(_loc, on_line)
            self.patch_measured.emit(ev)
            if _guided_done:
                self.all_stripes_done.emit()

        elif kind == "mode_fallback":
            # Engine opt-in for XY/chart is off — the run will re-launch on
            # stock chartread when the helper exits (handled in _on_finish).
            self._engine_mode_fallback = True
            self._whole_sheet = True

        elif kind == "abort_confirm":
            # ESC HAD NO WINDOW ON THE ENGINE, AND THAT IS WHY IT LOOKED DEAD.
            #
            # Knut, #130: *"How can I reach the window during measurement
            # session that have an abort button?"* On the engine he could not.
            # Esc goes out as {"cmd":"quit"}, which the helper registers as an
            # abort (chromiq_chartread.c:2642); it then prints "Abort ? - Are
            # you sure ? [y/n]" and emits THIS event — and neither the event
            # nor the prose was handled here, because `_ABORT_CONFIRM_RE` is
            # matched only on the stock path in `_handle_line`. So the helper
            # sat at its own y/n prompt with nothing on screen to answer it:
            # the same "instrument stopped responding" shape as the unmapped
            # keys in KEY_TO_COMMAND.
            #
            # It also means the engine branch added to `_on_abort_confirm` in
            # beta.156 was never reachable. The window is what makes Abort go
            # through the model's single exit, so without this line the one
            # ending has a hole in it exactly where readings are at stake.
            self.abort_confirm.emit()

        elif kind == "chart_reading":
            self._whole_sheet = True
            self.chart_reading.emit()

        elif kind in ("chart_read", "xy_sheet_read"):
            self._engine_progress = True
            self.chart_measured.emit(ev)

        elif kind == "xy_place_sheet":
            self._whole_sheet = True
            self.xy_place_sheet.emit(int(ev.get("sheet", 1)),
                                     int(ev.get("total", 1)))

        elif kind == "xy_locate":
            on_line(tr("[Engine] Locate patch {p} with the table sight, then "
                       "continue.").format(p=ev.get("patch", "?")))
            self.xy_locate.emit(str(ev.get("patch", "?")))

        elif kind == "saved":
            self._engine_progress = True
            self.readings_saved.emit(ev.get("path", ""),
                                     int(ev.get("read_patches", 0)))

        elif kind == "unread_confirm":
            # Normally the user's to answer: Save-Partial is two 'q' commands on
            # the engine path and never reaches here.
            #
            # Under -x it DOES reach here, because that path cannot use the two
            # 'q' protocol (see `save_partial_and_quit`) and asks 'd' instead.
            # The user has already said "keep what I measured", so answering
            # this prompt again would be asking the same question twice — and
            # leaving it unanswered is the wedge this replaced.
            if self._save_partial_state == "wait_are_you_sure":
                self._save_partial_state = None
                log.info("save-and-stop: confirming the unread patches (-x)")
                self.send_key("y")
                return
            info = f"{ev.get('id', '?')}, {ev.get('loc', '?')}"
            # The reader is now blocked on its own y/n and nothing else will be
            # printed until it is answered. Whatever ends this session has to
            # answer THIS prompt — see send_save_partial_and_quit.
            self._at_unread_prompt = True
            self.unread_confirm.emit(info)

        elif kind == "strip_warning":
            # The helper is blocked on "Hit Return to use it anyway, any other
            # key to retry, Esc or 'q' to give up". That is a retry prompt like
            # any other, and Skip has to acknowledge it before it can navigate
            # — without this the navigation key is spent as the prompt's "any
            # other key" and the reader never moves (Knut, #130 A2: Skip Patch
            # does nothing "when the reading is inconsistent").
            self._at_retry_prompt = True
            self._scan_in_progress = False
            if ev.get("kind") == "wrong_strip":
                # chartread's own test already asked about this read: the
                # read-twice question must not ask a second time.
                self._wrong_strip_warned = True
                self.wrong_strip.emit(str(ev.get("read", "?")).upper(),
                                      str(ev.get("expected", "?")).upper())
            else:
                self.unexpected_response.emit(f"{ev.get('worst_de', 0):.2f}")
            if getattr(self, "_strip_log", None) is not None:
                self._strip_decided(
                    str(ev.get("strip") or ev.get("read") or
                        getattr(self, "_dual_strip_now", "") or "?"),
                    "asked", warning=ev.get("kind") or "inconsistent",
                    **self._worst_de_both(ev), read=ev.get("read"),
                    expected=ev.get("expected"))

        elif kind == "strip_interrupted":
            # THE GIVE-UP PROMPT, ARRIVING AS AN EVENT — and three different
            # things can be waiting for it. They are answered in this order,
            # because each of the later guards would otherwise swallow it.
            #
            # In engine mode chartread's prose never reaches `_handle_line`, so
            # everything that used to key off the printed sentence has to be
            # driven from here.
            #
            # 1. A PENDING SAVE. `send_save_partial_and_quit` sends one 'q' and
            #    waits for this prompt to send the second — and the second is
            #    what makes chartread write the .ti3 and exit. "Save and stop"
            #    ALSO marks the ending as answered, so guard 3 below used to eat
            #    the prompt and the chain stalled. Knut, beta.148, from the
            #    Instrument Error window: *"the window closes, but the
            #    measurement session does NOT end, and the instrument is
            #    unresponsive."*
            #
            # 2. A STOP THE USER ALREADY CHOSE. In strip mode a wrong-dial
            #    failure is not a retry prompt: chartread prints it and goes
            #    back to the strip menu — *"Trigger instrument switch or any
            #    other key to start:"* — so the quit is read there as "interrupt
            #    this read", and the reader answers with this prompt. Knut,
            #    beta.147: *"since I did not make any measurements, the
            #    measurement session should have stopped. It did not."*
            #    Patch-by-patch ends on one key because there the same failure
            #    DOES leave a retry prompt; do not copy what that mode sends.
            #
            # 3. NOTHING. Then the ending has already been answered and this is
            #    the reader repeating itself — Knut, beta.138: *"Window 'Strip
            #    Read Interrupted' came again … You did not remove it."*
            #    Answering that window twice crashed the app.
            #
            # Otherwise it is a strip the user interrupted themselves, which has
            # a window of its own.
            if self._save_partial_state == "wait_give_up_prompt":
                self._save_partial_state = None
                self._stop_requested = False
                self._ending_already_answered = True
                log.info("save partial: the give-up prompt arrived; sending the "
                         "second key to write the .ti3 and exit")
                self.send_key("q")
                return
            if self._stop_requested:
                self._stop_requested = False
                self._ending_already_answered = True
                log.info("give up: the reader came back at the give-up prompt; "
                         "finishing the stop the user already chose")
                self.send_key("q")
                return
            if self._ending_already_answered:
                return
            # Nobody was waiting for this one, so it is the reader telling us
            # the user interrupted a strip themselves — that has its own window.
            self.strip_interrupted.emit()
            if getattr(self, "_strip_log", None) is not None:
                self._strip_decided(getattr(self, "_dual_strip_now", "") or "?",
                                        "interrupted")

        elif kind == "strip_misaligned":            # #50 safety net (on by default)
            self.strip_misaligned.emit(
                str(ev.get("strip", "?")).upper(),
                int(ev.get("offset", 0)),
                f"{ev.get('base_de', 0):.1f}",
                f"{ev.get('best_de', 0):.1f}")
            # THE QUESTION IS ChromIQ's OWN, IN ΔE00 AND NAMING THE PATCHES
            # (4.3.11). The engine sends only the shift and two CIE76 means;
            # its old window gave those as "ΔE" and said the LAST patch read
            # the paper whichever way the strip slipped, while a late slip
            # puts the paper in the FIRST patch. The same finding as the
            # part-of-a-strip check's, worked out from this strip's readings.
            self.strip_partly_misaligned.emit(self._engine_slip_finding(ev))

        elif kind == "error":
            self._disarm_open_wait()     # the open failed, or ended: it answered
            self._scan_in_progress = False
            ekind = ev.get("kind", "")
            if ekind == "misread":
                # The helper is now blocked on "…any other key to retry".
                self._at_retry_prompt = True
                detail = without_no_device_error(str(ev.get("detail") or ""))
                # ONE WINDOW PER FAILURE — the printed line and this event are
                # the SAME physical failure, reported twice.
                #
                # The helper prints "Patch read failed … 'Wrong Sensor Position'
                # (Sensor should be in surface position)" and then, a moment
                # after the user answers that window, reports the same thing as
                # {"event":"error","kind":"misread"}. Raising a window for both
                # made an inescapable loop: Instrument Error → Retry → Patch
                # Read Failed → Retry → Instrument Error … Knut, beta.140:
                # *"An infinite loop. This was introduced in last betas."*
                #
                # _sensor_warning_open is still set at this point (spot_ready,
                # which clears it, arrives afterwards), so it is exactly the
                # "already told them" flag this needs.
                if self._sensor_warning_open and _SENSOR_POSITION_RE.search(detail):
                    log.debug("engine: misread event is the sensor-position "
                              "failure already reported — not raising a second "
                              "window")
                    return
                # B1: whether this instrument's button can answer the window
                # (the engine knows the connected model and the strip mode).
                self.misread_button_retry = bool(ev.get("button_retry"))
                # WRITTEN BEFORE THE WINDOW, as for a communication failure
                # below: while it is open the reader can move on, and what is
                # answered there (Skip Strip) is the next decision.
                if getattr(self, "_strip_log", None) is not None:
                    self._strip_decided(
                        self._strip_that_failed(ev),
                        "refused", reason="misread", detail=detail or None,
                        mode="patch" if self._spot_mode else "strip")
                self.misread_refusal = None if self._spot_mode else self._refusal_reason(
                    ev.get("strip"))
                self.strip_error.emit(detail or "misread")
                self.misread_button_retry = False
                self.misread_refusal = None
            elif ekind == "patch_not_found":
                # A goto the engine could not make. During guided refinement
                # patch by patch, leave that patch out instead of asking for
                # it again at the next spot_ready (review of beta 8).
                # The jump was announced before it went out (issue 220); it
                # will never land, so say so, or the CR30 bridge holds every
                # later prompt as "still leaving" and arms nothing.
                refused = getattr(self, "_goto_patch_refused", None)
                if refused is not None:
                    try:
                        refused(str(ev.get("detail") or ""))
                    except Exception:      # noqa: BLE001 — never break a read
                        log.warning("goto-refused hook failed", exc_info=True)
                if self._guided_patch_missing(str(ev.get("detail") or "")):
                    self.all_stripes_done.emit()
            elif ekind == "chart_refused":
                # #159. The helper refuses a chart whose TARGET_INSTRUMENT it
                # reads itself and stock chartread does not know at all. It
                # says so on stderr AND — since the C side gained this event —
                # in machine-readable form, so the reason no longer has to be
                # recovered from prose. Note this is a fatal, not a strip
                # error: nothing has been read and nothing can be.
                detail = str(ev.get("detail") or "")
                instr = str(ev.get("instrument") or "")
                self._engine_fatal = detail or (
                    tr("the chart was made for {instrument}, which this "
                       "reader does not accept").format(instrument=instr)
                    if instr else tr("this reader does not accept the chart"))
            elif ekind == "chart_unreadable":
                # Forum report, 2026-10-03: the chart's SAMPLE_LOCs do not fit
                # its own STRIP/PATCH_INDEX_PATTERN. Deliberately NOT
                # `_engine_fatal`, which is a fallback trigger: stock chartread
                # would read the same chart the same way. The fallbacks test
                # this flag and stand down (`_on_finish`).
                detail = str(ev.get("detail") or "")
                self._chart_unreadable = detail or (
                    "the patch locations do not fit the chart's patterns")
            elif ekind == "coms":
                self._at_retry_prompt = True
                self._engine_fatal = "communication problem"
                # 4.3.36: which USB step failed (the helper's read-only watch,
                # chromiq_usbwatch.c). Into the app log in full, and one
                # technical line the Strip Read Failed window shows.
                self.last_coms_detail = coms_failure_detail(ev)
                self.last_coms_timeout = coms_failure_is_timeout(ev)
                log.warning("engine: communication failure: %s | %s",
                            self.last_coms_detail or "no detail",
                            json.dumps({k: v for k, v in ev.items()
                                        if k not in ("event", "kind")},
                                       sort_keys=True))
                # 4.3.117 (issue 226): a failed attempt is an attempt. Without
                # this line a strip that failed four times and then read was
                # logged once, as attempt=1, and the failures not at all.
                # Written BEFORE the window (review S1): strip_error opens the
                # Strip Read Failed window inside its slot, and what the user
                # answers there (Skip Strip, Save and stop) is logged as the
                # NEXT decision, so it must come after this one.
                if getattr(self, "_strip_log", None) is not None:
                    self._strip_decided(
                        self._strip_that_failed(ev),
                        "refused", reason="coms",
                        timeout=bool(self.last_coms_timeout),
                        usb_step=ev.get("usb_step") or None,
                        mode="patch" if self._spot_mode else "strip")
                self.strip_error.emit("communication problem")
            elif ekind == "read_error":
                # The helper's generic ierror() path — where "Wrong Sensor
                # Position" lands. It prints the same "any other key to retry"
                # prompt as a misread and waits there, but nothing here said so,
                # so Skip Patch sent its navigation key straight into the prompt
                # and the reader stayed on the same patch (Knut, #130 A2, the
                # wrong-sensor-position half: "Skip Patch does not work after a
                # failed read").
                #
                # Stock chartread reaches this through the printed text instead
                # (_GENERIC_IERROR_RE in _handle_line); this is the engine's
                # equivalent, and both must set the flag.
                self._at_retry_prompt = True
                detail = str(ev.get("detail") or "")
                self.generic_instrument_error.emit(detail or "read error", detail)
            elif ekind == "autosave_rename":
                # M3 (jctay, Windows, 2026-10-20): the save after an accepted
                # strip failed. This was ignored; the session goes on, so the
                # person is told in the log, and the engine keeps the
                # temporary file that holds every accepted strip (a resume
                # uses it: measurement_state.recover_engine_autosave).
                self._on_autosave_failed(ev, on_line)
            elif ekind == "needs_cal":
                on_line(tr("[Engine] The instrument needs a calibration…"))
            elif ekind == "no_instrument":
                self._engine_fatal = "no instrument detected"
                self.no_instrument.emit()
            elif ekind == "cal_failed":
                detail = ev.get("detail", "")
                self._engine_fatal = detail or "calibration failed"
                self._handle_cal_failed(detail, on_line)
            elif ekind in ("mixed_scan_kind", "mixed_factor"):
                # The i1Pro 2 dual scan (review of 2026-11-18): the engine
                # refused to continue a dual measurement as a single scan or
                # with another factor, before reading anything. Never a
                # fallback (stock chartread would mix them); the tab says why
                # when the read ends.
                self._dual_refused = str(ekind)
                log.warning("engine: refused to continue this measurement "
                            "(%s)", ekind)
                self.dual_start_refused.emit(str(ekind))

        elif kind == "cal_required":
            if ev.get("requested"):
                # The user's own calibration: its window keeps the session on
                # Cancel. Never the needs-calibration window.
                self.calibration_requested_prompt.emit(
                    str(ev.get("cond", "")), _instrument_text(ev.get("id")),
                    bool(ev.get("optional", False)))
                return
            self.calibration_prompt.emit(str(ev.get("cond", "")),
                                         _instrument_text(ev.get("id")),
                                         bool(ev.get("optional", False)))

        elif kind == "cal_result":
            # ONE per request, whatever happened (challenge 1d). Nothing here
            # touches `_user_quit` or `_engine_fatal`: a cancelled or failed
            # calibration the user asked for is neither a quit nor an engine
            # failure, and must not hand the session to stock chartread.
            result = str(ev.get("result") or "")
            damaged = bool(ev.get("damaged", False))
            self._cal_request_pending = False
            self._cal_request_held = False
            # The reader re-offers the strip or patch it was on next.
            self._rearmed_after_calibration = not damaged
            if result == "done":
                self._cal_locked = False
                self._cal_retries_left = self._cal_auto_retries
            elif damaged:
                self._cal_locked = True
            log.info("requested calibration: %s%s", result,
                     " (reading locked until one succeeds)" if damaged else "")
            self.calibration_request_result.emit(
                result, damaged, str(ev.get("detail") or ""),
                bool(ev.get("prompted", False)))

        elif kind == "aborted":
            # The user stopped the run themselves — never treat that as an
            # engine failure worth retrying on stock chartread.
            self._user_quit = True
            self._quit_is_final = True

        elif kind == "wavelength":
            # 4.3.59: the i1Pro 2's wavelength offset and where it came from (the helper
            # reports it after opening and after each calibration); the app log only
            from workflow.chartread_engine import log_wavelength, wavelength_text
            hr = bool(getattr(self, "_high_res", False))
            log.info("engine: %s", wavelength_text(ev, hr))
            log_wavelength(ev, "hand", hr)

        elif kind in ("cal_done", "cal_message"):
            if kind == "cal_done":
                self._cal_retries_left = self._cal_auto_retries
                self.calibration_done.emit()

        elif kind == "done":
            on_line(tr("[Engine] The measurement session is complete and the "
                       "file is saved."))

        # "aborted" needs no handling: the process exit drives on_finish.

    def _check_startup_failures(self, line: str) -> None:
        """Raise the "Instrument Failed to Initialize" window from either reader.

        These failures happen BEFORE a measurement session exists — the
        instrument never came up — so there is nothing to send a key to and
        nothing to save. The window that explains them (unplug the cable, make
        sure it is switched on, try again) has existed since #130, but its
        trigger lived only in the stock-chartread parser. In engine mode the
        helper's prose goes straight to the log and never through that parser,
        so Knut saw the failure in the log window with no window at all
        (beta.141): *"Initialising instrument failed with message
        'Communications failure' … this message did not pop up with a window
        message, only in log window."*

        Called from both parsers now, so which reader is running cannot decide
        whether the user is told.
        """
        m = _INIT_COMS_FAIL_RE.search(line)
        if m:
            self.coms_init_failed.emit(m.group(1).strip())
        m = _INIT_INST_FAIL_RE.search(line)
        if m:
            self.inst_init_failed.emit(m.group(1).strip())
        # THE THREE NEIGHBOURS THE beta.141 FIX WALKED PAST.
        #
        # That fix moved exactly the two regexes above into this shared
        # checker and left these where they were — in the stock parser only —
        # so the same class of startup failure still went unheard on the
        # engine. They are printed by the helper as prose in every case
        # (chromiq_chartread.c:1004, :1063, :1085, :1409), so the condition is
        # fully reachable there; only the window was missing. Found by
        # auditing every signal after Knut's abort-window report (beta.160),
        # not by a second report.
        m = _CAPABILITY_FAIL_RE.search(line)
        if m:
            self.instrument_wrong_type.emit(m.group(1).lower())
        if _CCMX_FAIL_RE.search(line):
            self.ccmx_load_failed.emit(line.strip())
        m = _MODE_SET_FAIL_RE.search(line)
        if m:
            self.mode_set_failed.emit(m.group(1).strip())
        # NO INSTRUMENT, FROM THE PRINTED TEXT (#225, the Windows VM,
        # 2026-12-17), from both readers. Stock chartread and ChromIQ's engine
        # print "Error - No instrument at port 1" and exit 1 when Argyll's list
        # holds no instrument (nothing plugged in, or on Windows an i1Pro on
        # X-Rite's driver); stock chartread prints "Unknown, inappropriate or
        # no instrument detected" when the port holds no instrument it knows.
        # Neither reached the window: the text check left the stock parser on
        # 2026-07-30 (f09bd354c), and the engine sends no JSON `no_instrument`
        # for the port error. The engine's own event and its printed line may
        # both arrive: harmless, the tab only sets a flag and (re)starts its
        # 5-second timer, and the window opens once (`_no_instrument_shown`).
        if _NO_INSTRUMENT_RE.search(line):
            self.no_instrument.emit()
        # dpreview #349 (4.3.45): the -F choice refused, which ended the read
        # with nothing on screen. Stock chartread refuses it the same way, so
        # it is no reason to fall back to it either.
        if _FILTER_REFUSED_RE.search(line):
            self._filter_refused = True
            self.filter_refused.emit(line.strip())

    def _check_informational(self, line: str) -> None:
        """Surface the notes chartread prints, from either reader.

        Four of these say **a setting you chose was dropped by the instrument**
        — no spectral, high resolution ignored, UV not supported, patch
        consistency tolerance ignored. Not showing them means the user believes
        a setting is active when it is not, which is the same shape as the `-T`
        tolerance problem Knut already hit once.

        They lived in the stock parser only, so on the engine — the default
        reader — none of them appeared. Found by auditing every signal after
        the abort window (beta.160/161), not by a report. Same rule as
        `_check_startup_failures`: anything both readers can produce belongs
        where both parsers can reach it.
        """
        m = _INFO_CHART_INST_MISMATCH_RE.search(line)
        if m:
            self.info_message.emit(
                "chart_instrument_mismatch",
                tr("Note: chart was generated for {chart}; reading with "
                   "{instrument} anyway.").format(
                       chart=m.group(1), instrument=m.group(2)),
            )
        m = _INFO_BATTERY_RE.search(line)
        if m:
            try:
                pct = round(float(m.group(1)))
                self.info_message.emit("battery", tr("Instrument battery: {pct}%").format(pct=pct))
            except ValueError:
                pass
        if _INFO_NO_SPECTRAL_RE.search(line):
            self.info_message.emit(
                "no_spectral",
                tr("This instrument cannot measure spectra, so the readings "
                   "are colorimetric only."),
            )
        if _INFO_HIGHRES_IGNORED_RE.search(line):
            self.info_message.emit(
                "highres_ignored",
                tr("High resolution was asked for, but this instrument does "
                   "not support it. ChromIQ uses the normal resolution."),
            )
        if _INFO_UV_IGNORED_RE.search(line):
            self.info_message.emit(
                "uv_ignored",
                tr("UV mode was asked for, but this instrument does not "
                   "support it."),
            )
        if _INFO_SCAN_TOL_IGNORED_RE.search(line):
            self.info_message.emit(
                "scan_tol_ignored",
                tr("The patch consistency tolerance is not used, because this "
                   "instrument does not support it."),
            )
        m = _PATCH_NOT_FOUND_RE.search(line)
        if m:
            self.info_message.emit("patch_not_found", tr("Patch '{name}' not found.").format(name=m.group(1)))

    def _handle_line(self, line: str, on_line: Callable[[str], None]) -> None:
        on_line(reader_prose(line))
        self._recognise_line(line, on_line)

    def _recognise_line(self, line: str, on_line: Callable[[str], None]) -> None:
        """What one whole line of the reader's means; it is shown already."""
        # An ending the person chose answers the prompts itself: the reads are
        # still counted below, but nothing opens a window or moves on.
        ending = self._note_stock_prompt(line)
        # Stock chartread announces the device in its -v header, before any
        # strip work begins. The engine reports the same thing as a JSON event
        # (see the "instrument" branch above), so both readers now identify the
        # instrument and the windows keyed on it stop falling back to generic
        # wording (#130, Knut 2026-07-31).
        m = _INST_TYPE_RE.search(line)
        if m:
            self.instrument_detected.emit(m.group(1).strip())
            return

        matches = _STRIP_PASS_RE.findall(line) or _STRIP_RE.findall(line)
        if matches:
            current = matches[-1]
            self.stripe_changed.emit(current)
            # As above: the strip menu is no longer part of Save-Partial.
            if ending:
                self._pending_post_retry_key = None
            elif self._pending_post_retry_key is not None:
                key = self._pending_post_retry_key
                self._pending_post_retry_key = None
                self.send_key(key)
            elif self._guided_state not in ("idle_done", "disabled"):
                self._guided_step(current, on_line)
        m = _UNREAD_CONFIRM_RE.search(line)
        if m and not ending:
            # The user pressed 'd' themselves, so this is theirs to answer.
            # "Save and stop" raises the same prompt on STOCK chartread, where
            # 'y' is what writes the file (#130, 2026-08-01); `_stock_step`
            # has answered it by now and `ending` is set.
            self._at_unread_prompt = True
            self.unread_confirm.emit(m.group(1).strip())
        # The "Are you sure [y/n]" auto-answer belonged to the old strip-menu
        # chain and is unreachable now that Save-Partial is two 'q' commands. The
        # user-driven prompt above (_UNREAD_CONFIRM_RE) is untouched.
        if _UNEXPECTED_RESP_RE.search(line):
            # "There is at least one patch with an very unexpected response!"
            # (chartread.c 1885). Return there KEEPS the strip without ever
            # printing " Strip read OK" (1899-1900: it breaks out of the retry
            # loop straight to saving the values), so the read is known only
            # from the menu that follows (see _stock_kept_after_warning).
            try:
                self._stock_warned = (getattr(self, "_stock_strip", ""),
                                      getattr(self, "_stock_menu_line", ""))
            except Exception:      # noqa: BLE001 — a count never breaks a read
                pass
        if _STRIP_MENU_RE.search(line):
            try:
                self._stock_kept_after_warning(line)
                self._stock_menu_line = line.strip()
            except Exception:      # noqa: BLE001 — a count never breaks a read
                log.debug("could not count a strip kept after a warning",
                          exc_info=True)
            # The strip a following "Strip read OK" belongs to: only the
            # menu's own line, never "Seem to have read strip pass B rather
            # than A", after which chartread files the reading as A.
            _m = _STRIP_PASS_RE.search(line)
            if _m:
                try:
                    self._stock_strip = self._strip_name(_m.group(1))
                except Exception:      # noqa: BLE001 — a count never breaks a read
                    self._stock_strip = _m.group(1)
        _m = _SPOT_AT_RE.search(line)
        if _m:
            self._stock_patch = _m.group(1).strip()
        if _STRIP_OK_RE.search(line):
            # Something was read in this session — which is what tells a resume
            # that a later "all stripes read" is real news.
            self._read_something = True
            # Counted in PATCHES, as the engine counts them: the ending window
            # says "You have read {n} patches", and it said 25 for 25 strips.
            self._count_stock_read(line)
            if self._guided_state == "waiting" and not ending:
                self._advance_guided_strip(on_line)
        # On a resume, chartread's first menu already says ALL ROWS READ when
        # the file it loaded holds every strip; that is not a completion
        # (4a737abb0, the reason for the old `_is_resume` skip). The skip
        # covered every menu of a resume, though, so a stock -r session never
        # announced the chart it did complete (review of 4.3.5 beta 7).
        # `_all_done_is_news` makes the distinction itself: on a resume
        # nothing is news before something has been read, and a chart that
        # was already complete is news only once read whole again.
        if _ALL_DONE_RE.search(line) and self._all_done_is_news() and not ending:
            self.all_stripes_done.emit()
        if not self._engine_active:
            self._note_stock_calibration(line)
        if _CALIBRATION_PROMPT_RE.search(line) and self._stock_goal is None:
            self.calibration_prompt.emit("", "", False)
        if _CALIBRATION_RE.search(line) and self._stock_goal is None:
            # (while saving: no "how to measure" window, the reader is ending)
            self.calibration_done.emit()
        # The engine PRINTS the same "Strip read failed …" line it also reports
        # as a JSON event, so parsing both raised the failure twice — two
        # windows, the second carrying its own default answer, which quietly
        # replaced whatever the user had chosen in the first (Knut, #130
        # 2026-07-27: his Save and stop ended up retrying instead). In
        # engine mode the JSON event is the authoritative one.
        # THE DIAL IS IN THE WRONG POSITION — in either engine, either mode.
        #
        # chartread.c:1644 prints this in strip mode and carries no "(reason)"
        # on the line, so no other pattern sees it. It is a retry prompt like
        # any other, and the user needs to be told to turn the dial rather than
        # left looking at a log line. Checked before the engine branch because
        # the helper prints the same sentence, and prose is all that reaches us
        # for it (Knut, beta.135: patch-by-patch got a window, strip mode did
        # not).
        if _SENSOR_POSITION_RE.search(line):
            # ONE WINDOW PER PROMPT. chartread prints the fault and its reason on
            # two lines — "Spot read failed due to the sensor being in the wrong
            # position" then "(Sensor should be in surface position)" — and the
            # pattern matches both, so beta.136 opened two identical windows.
            # Knut: *"TWO 'Instrument Error' windows comes simultaneously."*
            if not self._sensor_warning_open and not ending:
                self._sensor_warning_open = True
                self._at_retry_prompt = True
                self.generic_instrument_error.emit(
                    tr("Wrong Sensor Position"),
                    tr("The instrument's dial is not in the measurement "
                       "position. Turn it there and try again."))

        if not self._engine_active and not ending:
            m = _STRIP_ERROR_RE.search(line)
            if m:
                # STOCK CHARTREAD IS NOW BLOCKED ON A RETRY PROMPT.
                #
                # chartread.c:1652-1654 prints "Strip read failed due to misread
                # (…)" and then "Hit Esc to give up, any other key to retry:",
                # where it waits. The engine's equivalent sets this flag; the
                # stock path never did, so Save and stop took the branch
                # that sends 'd' — which the prompt swallowed as "any other key
                # = retry". Knut, beta.128, with the engine switched off: *"Then
                # I pressed 'Save Partial and Quit' button, which then SHOULD
                # have exited measurement without any readings, but did not
                # exit. Had to press stop button."* With the flag set, the
                # retry-first chain runs and the strip menu's 'd' → 'y' is what
                # writes the file and ends the session.
                self._at_retry_prompt = True
                self.strip_error.emit(
                    without_no_device_error(m.group(1).strip()) or "misread")
            elif _STRIP_COMS_FAIL_RE.search(line):
                self._at_retry_prompt = True      # chartread.c:1671-1673, same prompt
                self.last_coms_detail = ""        # stock chartread says nothing more
                self.last_coms_timeout = False    # ...and nothing about a timeout
                self.strip_error.emit("communication problem")

        # A. Mid-measurement recovery prompts ------------------------------
        # (note: _UNREAD_CONFIRM_RE is handled above, before _ARE_YOU_SURE_RE,
        # so the Save-Partial state machine and the user-driven dialog don't
        # race each other when the prompt arrives.)
        if _STRIP_INTERRUPTED_RE.search(line) and not ending:
            # The give-up prompt that follows the first 'q' of Save-Partial: the
            # second 'q' here is what writes the .ti3 and ends the session.
            if self._save_partial_state == "wait_give_up_prompt":
                self._save_partial_state = None
                self._ending_already_answered = True
                self.send_key("q")
            elif self._stop_requested:
                # "Discard and stop" went out at the menu, where Esc only
                # stops the armed read: finish it, as the engine branch does.
                self._stop_requested = False
                self.send_key("q")
            else:
                self.strip_interrupted.emit()
        if _SPOT_READY_RE.search(line):
            # Skip Patch, second half. The queued key is flushed on the STRIP
            # menu by the _STRIP_RE branch above, which never matches "Ready to
            # read patch '21' at 'A3'" — so on stock chartread, reading patch by
            # patch, Skip acknowledged the prompt and then never moved. Knut,
            # beta.136: every other combination jumped to the next unit; this
            # one *"does NOT jump to next patch ID"*.
            if self._pending_post_retry_key is not None:
                key = self._pending_post_retry_key
                self._pending_post_retry_key = None
                self.send_key(key)

        if _STRIP_MENU_RE.search(line) or _SPOT_READY_RE.search(line):
            self._sensor_warning_open = False      # the prompt is closed
            # Back at the menu — strip mode's "Ready to read strip pass A" or
            # patch-by-patch's "Ready to read patch '66' at 'A2'". Only the
            # first was recognised, so on stock chartread reading patch by
            # patch, Save and stop walked back to the menu and then
            # waited for a line that never came (Knut, beta.133). The
            # remaining prompt is closed either way.
            # engine clears this on its `strip_ready` event; the stock path had
            # no equivalent, so once a failure had been seen the flag stayed set
            # for the rest of the session and every later Save Partial spent a
            # retry key it did not need.
            self._at_retry_prompt = False
        m = _GENERIC_IERROR_RE.search(line)
        if m and not ending:
            # ierror() waits on "any other key to retry" exactly like a misread,
            # so Skip must acknowledge the prompt before it navigates (#130 A2).
            self._at_retry_prompt = True
            self.generic_instrument_error.emit(m.group(1).strip(), m.group(2).strip())

        # B. Startup / config failures -------------------------------------
        # All of them live in the shared checker, so both readers raise the
        # same windows. Repeating them here would fire each one twice.
        self._check_startup_failures(line)

        # B-status. Informational ------------------------------------------
        self._check_informational(line)

        # D. Spot / XY mode ------------------------------------------------
        m = _XY_PLACE_SHEET_RE.search(line)
        if m and not ending:
            self.xy_place_sheet.emit(int(m.group(1)), int(m.group(2)))
        m = _XY_SHEET_OK_RE.search(line)
        if m:
            self._read_something = True
            self._readings_count += self._patches_on_sheet(int(m.group(1)))
            self.info_message.emit(
                "xy_sheet_ok",
                tr("Sheet {n} of {total} read successfully.").format(
                    n=m.group(1), total=m.group(2)),
            )
        m = _SPOT_READY_RE.search(line)
        if m:
            # its place on the sheet ("A2") where the prompt has it: the number
            # beside it is the chart file's own, and is printed nowhere
            at = _SPOT_AT_RE.search(line)
            self.spot_ready.emit((at or m).group(1))
        if _ABORT_CONFIRM_RE.search(line) and not ending:
            self.abort_confirm.emit()

    #: The calibration under way was asked for in the "Calibration Required"
    #: window, so a failure brings the window back.
    _stock_cal_window: bool = False
    _stock_cal_failure: str = ""

    def _note_stock_calibration(self, line: str) -> None:
        """A failed calibration on the original chartread: it says "Calibration
        failed with ..." and waits at "Hit any key to retry", without asking for
        the calibration position again. Until 4.3.127 only the log said so."""
        if _CALIBRATION_PROMPT_RE.search(line):
            self._stock_cal_window = True
            self._stock_cal_failure = ""
        elif _CALIBRATION_RE.search(line) or _STRIP_MENU_RE.search(line) \
                or _SPOT_READY_RE.search(line):
            self._stock_cal_window = False
        m = _CAL_FAILED_RE.search(line)
        if m:
            self._stock_cal_failure = " ".join(x for x in m.groups() if x)
        if (_CAL_RETRY_PROMPT_RE.search(line) and self._stock_cal_window
                and self._stock_goal is None):
            self.calibration_wanted_again.emit(self._stock_cal_failure)

    def _patches_on_sheet(self, sheet: int) -> int:
        """How many patches sheet *sheet* of a whole-sheet read holds."""
        try:
            text = Path(self._chart_ti2).read_text(encoding="utf-8",
                                                   errors="replace")
            m = re.search(r'PASSES_IN_STRIPS2?\s+"([\d,]+)"', text)
            strips = [int(x) for x in m.group(1).split(",")]
            first = sum(strips[:sheet - 1])
            locs = list((self._stock_locs or {}).values())[
                first:first + strips[sheet - 1]]
            pad = getattr(self, "_stock_padding", set()) or set()
            return sum(1 for row in locs for x in row if x not in pad) or 1
        except Exception:      # noqa: BLE001 — a count never breaks a read
            return 1

    # ------------------------------------------------------------------
    # Guided strip navigation
    # ------------------------------------------------------------------

    def _advance_guided_strip(self, on_line: Callable[[str], None]) -> None:
        """Called when 'Strip read OK' is detected while in guided-waiting state."""
        target = self._guided_strips[self._guided_idx]
        self._guided_idx += 1
        if self._guided_idx >= len(self._guided_strips):
            self._guided_state = "idle_done"
            on_line(tr("[Guided Refinement] All the strips to refine have "
                       "been measured."))
            self.all_stripes_done.emit()
        else:
            next_target = self._guided_strips[self._guided_idx]
            self._guided_state = "navigating"
            on_line(tr(
                "[Guided Refinement] Strip {done} is done. Moving on to strip "
                "{next}\u2026").format(done=target, next=next_target))
            # Navigation is normally triggered by the next stripe_changed event —
            # chartread re-announces the current strip after Strip read OK in
            # resume mode, which fires stripe_changed and drives navigation.
            # If that announcement has ALREADY arrived (the pace prompt's modal
            # loop delivers it before this runs), there is no further event to
            # wait for, so make the move here instead.
            if getattr(self, "_guided_menu_pending", False):
                self._guided_menu_pending = False
                self._navigate_toward(target, next_target)

    def _guided_step(self, current: str, on_line: Callable[[str], None]) -> None:
        letter = _strip_name_of(getattr(self, "_labels", None), current)
        if not letter or not self._guided_strips:
            return

        if self._guided_state == "idle":
            target = self._guided_strips[0]
            self._guided_state = "navigating"
            strips_str = ", ".join(self._guided_strips)
            from core.i18n import count_phrase
            _n = count_phrase(len(self._guided_strips),
                              tr("1 strip"), tr("{n} strips"))
            # IN CHART ORDER, NOT "WORST ΔE FIRST". `_guided_strips` comes
            # from the Refine_Strips file, which lists strips in measurement
            # order (Check & Refine says so in its own window), and the reader
            # visits them in that order: Knut's beta 5 log went A, C, D, E, G,
            # I, J, K, L under a line promising the worst one first.
            on_line(tr(
                "[Guided Refinement] Starting auto-navigation to {strips}: "
                "{names}, in chart order."
            ).format(strips=_n, names=strips_str))
            on_line(tr("[Guided Refinement] ChromIQ presses 'f' and 'b' for "
                       "you, so please leave the keyboard alone."))
            on_line(tr("[Guided Refinement] Moving to strip {strip}\u2026"
                       ).format(strip=target))
            self._navigate_toward(letter, target)
            return

        if self._guided_state == "navigating":
            target = self._guided_strips[self._guided_idx]
            if letter == target:
                self._guided_state = "waiting"
                self._guided_jumps_for = ("", 0)
                on_line(tr("[Guided Refinement] Arrived at strip {strip}. "
                           "Please read it now.").format(strip=target))
            # Called through the class, so the state machine stays testable
            # on its own (the suite's stand-ins carry only its fields).
            elif MeasureManager._guided_strip_unreachable(self, letter, target):
                MeasureManager._skip_unreachable_guided_strip(
                    self, letter, on_line)
            else:
                self._navigate_toward(letter, target)

        elif self._guided_state == "waiting":
            target = self._guided_strips[self._guided_idx]
            if letter == target:
                # CHARTREAD IS BACK AT ITS MENU, STILL ON THIS STRIP.
                #
                # In resume mode it re-announces the same strip after a good
                # read, so this arrives for every refinement strip. Normally the
                # advance below has already run and moved the state on, so this
                # is harmless. But `strip_measured` is emitted BEFORE the advance
                # and the tab answers it with the modal "read a little fast"
                # prompt — whose nested event loop delivers this event first.
                # It was then consumed doing nothing, and the advance went on to
                # wait for a `stripe_changed` that had already been and gone, so
                # guided refinement stopped dead on strip A (Basti, 2026-08-08).
                #
                # Remember that the menu is already up; the advance then drives
                # the move itself instead of waiting for an event.
                self._guided_menu_pending = True
                return
            if letter != target:
                # chartread moved to a new strip — previous one was accepted
                self._guided_idx += 1
                if self._guided_idx >= len(self._guided_strips):
                    self._guided_state = "idle_done"
                    on_line(tr(
                        "[Guided Refinement] All the strips to refine have "
                        "been measured. You can press 'n' or 'd' to finish."))
                else:
                    next_target = self._guided_strips[self._guided_idx]
                    self._guided_state = "navigating"
                    on_line(tr(
                        "[Guided Refinement] Strip {done} is done. Moving on "
                        "to strip {next}\u2026").format(done=target,
                                                        next=next_target))
                    self._navigate_toward(letter, next_target)

    def _navigate_toward(self, current: str, target: str) -> None:
        # Engine mode: one direct jump instead of a simulated keystream.
        if self._engine_active:
            self.goto_strip(target)
            return
        ci = _strip_order_of(getattr(self, "_labels", None), current)
        ti = _strip_order_of(getattr(self, "_labels", None), target)
        key = "f" if ti > ci else "b"
        self._stock_listens = False          # as in send_key: no reading
        self._stock_write(key)
