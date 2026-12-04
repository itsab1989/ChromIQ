# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""EVERY NUMBER ABOUT DRIVING AN i1iSis, IN ONE PLACE, WITH WHERE IT COMES FROM.

Sources:

* **R1** the probe recording, **R2** the measurement recording: one i1iSis XL
  (USB 0971:2006, firmware answer ``v03.00c``) driven by i1Profiler on
  Windows, 2026-12-04, issue 219. Decoded in the private work folder; the
  recordings are never committed. Times and counts are from those bytes.
* **C1** the tester's ChromIQ chart (A4, 28 x 36 patches of 6 mm) and
  i1Profiler's measurement of it, used to fit scales and the wavelength map.
* **SPEC** the maker's published product data (sheet sizes). Not measured.

Confidence: ``known`` (read from the bytes), ``fit`` (fitted to the
recordings, with its error), ``belief`` (fits every recorded case, not
proven), ``spec`` (published, not measured), ``first-try`` (ChromIQ's own
choice where nothing was recorded).
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Fact:
    value: object
    source: str
    confidence: str


# ---- USB -------------------------------------------------------------------

VID = Fact(0x0971, "R1 device descriptor", "known")
PID_XL = Fact(0x2006, "R1 device descriptor (i1iSis XL)", "known")
BCD_DEVICE = Fact(0x0400, "R1 device descriptor", "known")
EP_OUT = Fact(0x02, "R1 configuration descriptor: bulk OUT", "known")
EP_IN = Fact(0x81, "R1 configuration descriptor: bulk IN", "known")
PACKET = Fact(64, "R1: 64-byte packets, 2 FTDI status bytes each", "known")

#: the FTDI set-up i1Profiler sends at every open (R1 x2, R2 x1, identical):
#: (bRequest, wValue, wIndex), bmRequestType 0x40, no data
SETUP = Fact((
    (0x00, 0x0000, 0x0000),   # reset
    (0x03, 0x0002, 0x0001),   # baud divisor (about 1.26 Mbaud, belief)
    (0x04, 0x1008, 0x0000),   # 8 data bits, no parity, 2 stop bits
    (0x02, 0x0000, 0x0100),   # RTS/CTS flow control
), "R1/R2 control transfers at every open", "known")
#: then DTR low, high, low and RTS high, with the recorded pauses
DTR_PULSE = Fact((
    ((0x01, 0x0100, 0x0000), 0.057),   # DTR low, then wait
    ((0x01, 0x0101, 0x0000), 0.062),   # DTR high, then wait
    ((0x01, 0x0100, 0x0000), 0.0),     # DTR low
    ((0x01, 0x0202, 0x0000), 0.0),     # RTS high
), "R1/R2 control transfers at every open", "known")
#: the unprompted line about 150 ms after the pulse
HELLO_LINE = Fact(b"DSCA", "R1/R2: sent by the device after every open",
                  "known")
HELLO_WAIT_S = Fact(1.0, "R1/R2: the hello came 0.15 s after the pulse; "
                    "waited up to 1 s", "first-try")

# ---- answers and timing ------------------------------------------------------

ANSWER_S = Fact(0.016, "R1/R2: median answer time of every simple command "
                "(16 ms latency of the USB chip)", "known")
SIMPLE_TIMEOUT_S = Fact(0.5, "30 x the recorded answer time", "first-try")
RECORD_BYTES = Fact(388, "R1/R2: every scan is (n + 5) x 388 bytes", "known")
RECORD_PERIOD_S = Fact(0.01005, "R2: 345 records in 3.467 s", "known")
EXTRA_RECORDS = Fact(5, "R1/R2: a scan of n samples has n + 5 records; "
                     "records 0 (zero) and 1 (saturated) are discarded",
                     "known")
PIXELS = Fact(134, "R1/R2: 134 big-endian u16 per record", "known")
DARK_PIXELS = Fact((0, 5), "R1/R2: pixels 0-4 read about 10,940 always "
                   "(masked)", "known")
MOVE_SETTLE_S = Fact(0.2, "R2: i1Profiler pauses about 200 ms after a move",
                     "known")

# ---- coordinates -------------------------------------------------------------

X_PER_MM = Fact(12.81, "R2 bar sweep: 2152 counts = 168 mm; C1 patch fit "
                "76.9 counts per 6 mm", "fit")
Y_PER_MM = Fact(32.96, "R2: 35 row pitches of the 6 mm rows", "fit")
X_RECORD_COUNTS = Fact(9, "R1/R2: head X travelled +9 per record", "known")
Y_SCAN_COUNTS = Fact(21.9, "R2 Y scan (vy 0009): the sheet ran 21.9 counts "
                     "per record", "known")
X_HOME_LEFT_OF_PAPER_MM = Fact(7.8, "R2: the paper's left edge reads near "
                               "X 100", "fit")
X_MIN = Fact(-6, "R1: white checks at X -6 and +6", "known")
X_MAX_RECORDED = Fact(3062, "R2: highest X (0x0BF6), about 231 mm from the "
                      "paper edge on an A4 sheet", "known")
X_PAST_SHEET_MM = Fact(21.0, "R2: the head went 21 mm past the A4 sheet's "
                       "right edge (231 - 210)", "known")
SWEEP_PAST_LAST_PATCH_MM = Fact(43.0, "R2/C1: the row sweeps ended 231 mm "
                                "from the paper edge, 43 mm past the right "
                                "edge of the chart's last column (188 mm)",
                                "known")
MIN_RUN_OUT_MM = Fact(10.0, "first try: where the head's range (the box) is "
                      "shorter than the recorded run-out, a sweep still ends "
                      "at least this far past the last column (the readings "
                      "lag the head by about 5 mm, R2)", "first-try")
SWEEP_PAST_RIGHT_MARKER_MM = Fact(33.0, "R2/C1: the row sweeps (340 samples, "
                                  "3060 counts = 231 mm from the paper "
                                  "edge) ended 33 mm right of the right "
                                  "marker's edge (198 mm)", "fit")
ROW_Y_OFFSET = Fact(11, "R2: i1Profiler's 36 row positions sat 5 to 16 "
                    "counts (mean 11) below the rows worked out from the bar "
                    "edge as ChromIQ finds it; with this, within 6 counts "
                    "(0.2 mm)", "fit")
REVERSE_X_OFFSET = Fact(-12, "C1: a backward sweep's patches sit best at "
                        "X = start - travelled - 12", "fit")
X_WAIT = Fact(0x0200, "R1: the waiting place after start-up", "known")
X_PAGE_CENTRE = Fact(0x05EE, "R2: take-in and Y scan at X 0x05EE", "known")
X_SPEED_MM_S = Fact(88.0, "R2: free X moves", "fit")
Y_SPEED_MM_S = Fact(83.0, "R2: long paper moves", "fit")
#: Y moves of a page as recorded
Y_TAKE_IN = Fact((0x014B, 0x0063), "R2: M A 05ee 014b, then M A 05ee 0063",
                 "known")
Y_CLEARING = Fact((-1656, -828), "R1: M A 0000 f988, M A 0000 fcc4 at "
                  "start-up (belief: pushes out a forgotten sheet)", "known")
Y_EJECT_AFTER_PAGE = Fact(-828, "R2: M A 0000 fcc4 brought the sheet out",
                          "known")
Y_EJECT_WHOLE_PAGE = Fact(-9934, "R2: M A 0000 d932 after the re-open "
                          "(301 mm back)", "known")
Y_MARGIN_MM = Fact(30.0, "a forward move stays within the sheet as printed "
                   "plus 30 mm; R2's farthest was 236 mm on 297", "first-try")
Y_SCAN_N = Fact(0x00A1, "R2: S g 00a1 0010 0000 0009 (110 mm)", "known")
BAR_SWEEP_N = Fact(0x0151, "R2: S g 0151 0010 0017 0000", "known")
ROW_SWEEP_N_RECORDED = Fact(0x0154, "R2: every row sweep of the A4 chart",
                            "known")
DARK_WHITE_N = Fact(8, "R1/R2: S g 0008 0010 0000 0000 for dark and white",
                    "known")
LEVEL_N = Fact(1, "R1: S g 0001 in the level loop and the idle check",
               "known")

# ---- the lamp ----------------------------------------------------------------

LAMP_LEVELS = Fact((0x00, 0x5E), "R1: L 1 levels 00, 5e, 45, 47; the "
                   "highest recorded is the bound (lamp current)", "known")
LAMP_LEVEL_USUAL = Fact(0x47, "R1/R2: L 1 47 on every later open", "known")
S_T_RANGE = Fact((3, 6), "R1: S t 0003 to 0006", "known")
S_T_USUAL = Fact(4, "R1/R2: S t 0004 on every later open", "known")
WHITE_TARGET = Fact(52000, "R1: the level loop ended near 52,100 peak",
                    "known")
WHITE_RANGE = Fact((40000, 60000), "R1: peaks 51,604 to 58,435 during the "
                   "loop; outside this the step stops", "first-try")

# ---- spectra -----------------------------------------------------------------

#: lambda(pixel) = A - B * pixel (nm)
WAVELENGTH_A = Fact(803.47, "C1: per-pixel correlation with i1Profiler",
                    "fit")
WAVELENGTH_B = Fact(3.3833, "C1: per-pixel correlation with i1Profiler",
                    "fit")
SPECTRUM_PIXELS = Fact((6, 123), "R2: pixels 6 to about 122 hold light",
                       "known")
#: memory: 36 big-endian float32 at 0xF8180, 380..730 nm (belief: the white
#: reference's own reflectance)
W_TABLE_OFFSET = Fact(0x0180, "R1 memory read at 0xF8000 + 0x180", "known")
W_TABLE_COUNT = Fact(36, "R1: 36 floats 0.727..0.889", "known")
BANDS_NM = Fact(tuple(range(380, 731, 10)), "36 bands as the W table",
                "belief")
MEMORY_BASE = Fact(0xF8000, "R1: b 2 <offset> reads 0xF8000 + offset",
                   "known")
MEMORY_BLOCKS = Fact(tuple(range(0x0000, 0x2000, 0x80)),
                     "R1: 64 reads of 128 bytes, 0000..1F80", "known")
PATCH_WINDOW = Fact(0.6, "the middle 60 % of a patch is averaged",
                    "first-try")

# ---- sheets (per model; the XL profile uses these) ----------------------------

XL_MAX_SHEET_W_MM = Fact(330.0, "SPEC: i1iSis XL sheets up to 330 mm wide",
                         "spec")
STANDARD_MAX_SHEET_W_MM = Fact(230.0, "SPEC: i1iSis sheets up to 230 mm "
                               "wide", "spec")
MAX_SHEET_LEN_MM = Fact(330.0, "SPEC: sheets up to 330 mm long", "spec")
