# Vendored ArgyllCMS standalone instrument library

Copied from ArgyllCMS, Copyright Graeme W. Gill (GPLv2-or-later and AGPLv3,
as each file states); see NOTICE.

These files are a subset of ArgyllCMS 3.5.0 by Graeme W. Gill, copied
byte-identical from the official source distribution (except the
patched files listed below), following the file list of Graeme's own
standalone packaging script
`spectro/instlib.ksh` (the "instlib" distribution, GPLv2-or-later —
see License2.txt; `chartread.c.orig` is from the main tree, AGPLv3 —
see License.txt). `sa_config.h` is `h/aconfig.h` renamed, exactly as
instlib.ksh does.

ChromIQ's fork lives in `../chartread_helper/` and diffs against
`chartread.c.orig`. To bump Argyll: re-run `scripts/vendor_instlib.py`
against the new source tree and rebuild.

## ChromIQ patches

Nine library files depart from upstream. `scripts/vendor_instlib.py`
re-applies every patch on every re-vendor (its `PATCHES` table), and
stops if one no longer applies.

- **`rspl1.c`, `set_rspl`**: upstream writes the grid index at
  `iv[-1-1]`. The function's own comment, `rspl.h` and the full `rspl.c`
  put it at `iv[-e-1]`, which for this 1-D spline is `iv[-0-1]`, and
  `xcal.c` reads it there. Unpatched, every calibration curve the engine
  resamples comes from an uninitialised index, so the `.ti3` of any chart
  carrying a printer calibration (`-K`/`-I`) got an all-`nan` CAL table
  that colprof refuses. The fix is needed for ChromIQ's use of rspl1:
  stock Argyll links the full rspl and never reaches this line.
- **`conv.c`, `msec_beep`/`normal_beep`** (#148): under
  `CHROMIQ_APPLE_BEEP` the beep plays through AudioToolbox instead of
  writing a BEL to stdout, which is the engine's JSON channel. The macOS
  build is deliberately not `UNIX_APPLE` (see `CMakeLists.txt`).
- **`i1pro_imp.c`, `i1pro_imp.h`, `i1pro.c`: the i1Pro 2 indicator
  lights** (Preferences > Beta, 2026-11-13). A separate path that can send
  exactly three light sequences to an i1Pro 2 (request 0xD6, then the
  bytes on bulk endpoint 0x03): WHITE (32 bytes, off about 1 s, then all
  six LEDs on) when the instrument waits for the user, OFF_SLOW (18 bytes)
  before every measurement trigger, and OFF_NOW (15 bytes, off at once)
  before any EEPROM read and when the instrument is closed. Inert until
  ChromIQ's helper calls `i1pro2_cq_lights_begin` (only with the option
  on, `--i1pro2-lights`), which refuses anything but an inited i1Pro 2
  whose EEPROM reports the user indicator LEDs (`I1PRO_CAP2_IND_LED`); a
  failed request gives the lights up for the session and fails nothing.
  Nothing is written to the EEPROM. Where the knowledge comes from:
  Argyll's own request and sequence format (`i1pro2_indLEDseq` and its
  comment; every caller is under `#ifdef NEVER`, and Argyll's notes say a
  running sequence interferes with an EEPROM read), and two USB
  recordings a user made of X-Rite's i1Profiler 3.8.6 with his own
  i1Pro 2 Rev E (ChromIQ issue #129), in which i1Profiler sent exactly
  these three sequences byte for byte, each where ChromIQ sends it
  (WHITE at open, OFF_SLOW before calibrations and scans, OFF_NOW at
  release). WHITE after every reading is ChromIQ's own use of the
  recorded WHITE (the recording was made on a measuring table, where
  i1Profiler kept the lights dark). Argyll's own `i1pro2_indLEDoff` bytes
  were never seen on the wire and are not used.
  Two choices inside the option (2026-11-13, both off = the above, byte
  for byte): result signals (`--lights-signals`) and lights left on during
  a hand-held reading (`--lights-during-reading`). They add three more
  sequences, all sent by i1Profiler 3.8.6 to a user's own i1Pro 2 in a
  hand-held Windows recording: PULSE (2306 bytes, a soft white pulse,
  byte for byte Argyll's own `b3`) as the ready light, GREEN2 (2990
  bytes) after a reading ChromIQ accepted and RED2 (2990 bytes) after one
  it refused. They live in ChromIQ's own `cq_i1pro2_programs.h` (not an
  Argyll file; this script never writes it), pinned by sha256 in
  `tests/test_i1pro2_light_programs.py`. They were recorded on firmware
  634 and go, like the three above, to any i1Pro 2 the block accepts
  (no firmware condition, as in Argyll's own light code).
  **Since ChromIQ 4.3.37 the i1Pro 2 follows i1Profiler's hand-held order**
  (a tester's i1Pro 2 lost the strip's first reading about 2 times in 3
  when any light write ended 10-25 ms before a measurement trigger, and
  never without one): no light write before a reading's triggers (the
  reading is measured over whatever plays); OFF_SLOW only before a
  calibration's first trigger; PULSE after every calibration (both
  choices); nothing after a reading except GREEN2 / RED2 with result
  signals; and every trigger waits until `CQ_LIGHTS_QUIET_MS` (2100 ms)
  after the END of the last light write, a plain wait. No new byte; the
  same six recorded sequences; WHITE now only at open. Not yet confirmed
  on a real i1Pro 2.
  **Since ChromIQ 4.3.52 (both Beta):** the user may set the quiet time
  (`--lights-quiet-ms`, 0 to 10000 ms, into `i1pro2_cq_lights_quiet_ms`;
  without it 2100 ms as before); it changes only how long a trigger
  waits. And in an i1Pro 2 dual scan with result signals the driver can
  send a seventh recorded sequence, BLUE (702 bytes, the left blue light
  pulsing, sha256 `f848b4e7f588...`, the same in all 23 writes of 6
  i1Profiler 3.8.6 sessions), once per strip, in the return pass's wait
  before its button press, as i1Profiler does (`i1pro2_cq_lights_second_pass`);
  skipped, never sent later, once that button was pressed. No new request.
  After the BLUE alone (it went out and nothing was written after it) the
  next trigger waits `CQ_LIGHTS_BLUE_QUIET_MS` (370 ms, i1Profiler's
  shortest recorded gap after that program, 15 of 15 readings came)
  instead of the quiet time (4.3.52 fix round), and only while the return
  pass of that strip is the one waiting (the dual phase is the UV pass):
  after an Esc in the second pass, the next strip's first pass waits the
  quiet time (4.3.52 release, helper 2026-11-20c).
  These changes are listed one by one in `I1PRO_IMP_C_LIGHTS_452`.
  **Since ChromIQ 4.3.53:** the helper may pass the BLUE's own wait
  (`--lights-blue-quiet-ms`, into `i1pro2_cq_lights_blue_quiet_set_ms`) and
  ArgyllCMS's lamp wait before a dark reading (`--lamp-off-ms`, 0 to 5000 ms,
  into `i1pro_cq_lamp_off_ms`, used by `CQ_LAMP_OFF_TIME` in place of
  `LAMP_OFF_TIME`, any i1Pro or i1Pro 2). Without them, or out of range,
  370 ms and ArgyllCMS's own 1500 ms as before. Only how long a trigger
  waits changes, never a byte; listed in `I1PRO_IMP_C_WAITS_453`.
- **`i1pro3_imp.c`, `i1pro3_imp.h`, `i1pro3.c`: the same Beta for the
  i1Pro 3** (2026-11-13). Its own request and format (0x29, LE32 length,
  bytes on bulk endpoint 0x02, Argyll's `i1pro3_indLEDseq`). Exactly four
  sequences: Argyll's own off `00` (sent by unpatched Argyll at every open)
  before every measurement (top of `i1pro3_do_measure`) and at the close;
  and, only after a measurement has returned, three patterns X-Rite's
  i1Profiler 3.8.5 sent to a user's own i1Pro 3 in one USB recording, each
  where i1Profiler sent it: READY `01 fa 04 12 05 00` after a successful
  calibration, GOOD `0a 14 02 12 05 00` after a reading, BAD
  `06 14 02 12 05 00` after a reading the instrument could not take. Inert
  until the helper calls `i1pro3_cq_lights_begin` (option on), which
  refuses anything but an inited i1Pro 3 (3 and 3 Plus, one dtype) whose
  EEPROM reports the indicator LEDs. No 0x3B, no memory write. Not tested
  on a real i1Pro 3 by the project.
  Since 2026-11-14 the i1Pro 2's two choices apply here too
  (`i1pro3_cq_lights_options`; both 0 = the 4.3.34 behaviour above, byte
  for byte): result signals (GOOD / BAD / READY sent by the helper for
  ChromIQ's own verdict on a strip or patch, only while one is owed and
  never once the button was pressed for the next reading) and lights left
  on during a reading (no off before the measurements of a hand-held
  reading, as i1Profiler; a calibration still gets the off). The same
  four sequences, nothing else.
  Not tested on a real i1Pro 2 by the project.
- **`i1pro_imp.c`, `i1pro_imp.h`, `i1pro3_imp.c`, `i1pro3_imp.h`: the ruler
  check** (Preferences > Beta, 2026-11-14; stage 1, check only). Inert
  until ChromIQ's helper switches it on (`--ruler`) and arms one strip.
  i1Pro 2 (EEPROM reports `I1PRO_CAP2_ZEB_RUL`): the armed strip's lit
  scan gets RULER_START | RULER_END (0x0004 | 0x0008) in the 0xD4 flags,
  and the ruler stream is read on bulk IN 0x85 in 4096-byte reads until a
  short read ends it: exactly what X-Rite's i1Profiler 3.8.6 does on every
  strip scan in two USB recordings of a user's own i1Pro 2 (firmware 634).
  Never 0xD7 (stop ruler), never anything else. Anything unusual gives the
  ruler up for the session; a stream that does not end by itself is
  drained until it does or the instrument is closed (on macOS that close
  is a host-side abort, which IOKit follows with a clear-halt request).
  i1Pro 3: nothing new on the wire; copies of the ruler samples ArgyllCMS
  already reads. Both: read-only copies of where the recogniser cut and a
  coarse trace, into ChromIQ's own `cq_ruler.h` record (not an Argyll file;
  this script never writes it). Values and patch assignment never change.
  Not tested on a real instrument by the project.
- **`i1pro3_imp.c`, `i1pro3_imp.h`: M0, M1 and M2 from one scan**
  (Preferences > Beta, 2026-11-15). Inert until ChromIQ's helper switches
  it on (`--condition-dir`) and arms one reading. The i1Pro 3 reads a
  strip or patch in one pass; `i1pro3_comp_refl_value` already works out
  M2 and, from it, M1 and M0, and `-F` only chooses which one is
  returned. Armed, the same call also fills the two others, which go
  through the same `i1pro3_conv2XYZ` into ChromIQ's own record
  (`i1pro3_cq_cond_*`). The chosen result is computed exactly as before.
  Nothing new is sent to or read from the instrument.
  Not tested on a real instrument by the project.
- **`i1pro_imp.c`, `i1pro_imp.h`: the margin tolerance** (Preferences >
  Beta, 2026-11-16; i1Pro 2 only, needs the ruler check). Inert until
  ChromIQ's helper switches it on (`--margin-tolerance`, with `--ruler`).
  Then, only for an armed strip the recogniser REFUSED ("Not enough
  patches", "Too many patches", "Swipe didn't start and end on the
  media"), every segment it cut is turned into a value exactly as a
  patch is (the same trim, average, consistency and saturation tests as
  flags, `i1pro_absraw_to_abswav`, `i1pro_scale_specrd`,
  `i1pro_conv2XYZ`) and copied into ChromIQ's `cq_ruler.h` record; the
  helper decides. The recogniser hook only copies segment positions; the
  refusal the driver returns and every accepted value are unchanged, and
  nothing is sent to or read from the instrument. Also additive: how long
  the lights' code held each trigger back, timed around the unchanged
  call (the lights' timing is not changed).
  Not tested on a real instrument by the project.
- **`usbio.c`, the transfer counter `in_usb_rw`** (2026-11-14): made
  atomic (C11 `_Atomic`, kept plain where a compiler has no atomics).
  Every USB back end (macOS, Linux, Windows) counts transfers in it and
  calls exit(0) when it goes below zero; two threads updating the plain
  int at once could lose an update and end the helper silently. This is
  shared USB code, so it concerns every USB instrument the ChromIQ helper
  drives. Nothing on the wire changes.
- **`i1pro_imp.c`: the i1iO 2 table scan** (study, 2026-11-16; not in
  ChromIQ's UI). One `#include "cq_i1pro2_tscan.h"` at the end of the
  file: ChromIQ's own code (with `cq_tscan.h`; this script never writes
  either) for the i1Pro 2's part of a row scan on an X-Rite i1iO 2 table,
  exactly the requests i1Profiler 3.8.6 sent in four USB recordings of a
  user's table (44 passes): the recorded OFF_SLOW lights-off, a dark 0xD4
  (139 clocks, 5 readings, no lamp), a lit 0xD4 (139 clocks, lamp 41, N
  readings fixed by the caller, lamp flag, no scan bit), the 0xC9 status.
  No EEPROM write (i1Profiler's usage log is not copied), no ruler bits,
  no 0xD7. Nothing calls it unless the helper runs with
  `--i1io-table-scan`. Not tested on a real instrument by the project.
- **`i1pro_imp.c`, `i1pro_imp.h`: the i1Pro 2 dual scan** (2026-11-18,
  step 2; not yet in ChromIQ's UI). One `#include "cq_i1pro2_dual.h"` at
  the end of the file (ChromIQ's own code, API in `cq_dual.h`; this script
  never writes either) and eight short hooks, each a no-op unless the
  helper switched the dual scan on (`i1pro2_cq_dual_options`, only for an
  inited i1Pro 2 whose EEPROM reports the UV LED and holds the factory
  tables 0x2f77 / 0x2f76, read-only, not in high resolution): the lamp
  pre-delay of a UV-LED trigger, a fixed 41 lamp clocks (what i1Profiler
  sent on every recorded UV-LED trigger, tile, spot and pass; ArgyllCMS's
  lamp time would give 102 in scan mode and 51 in spot mode); a gate that
  refuses, before anything is sent, every UV-LED trigger that is not one of
  the two recorded forms (0x0200, 0x0209) with 41 lamp clocks, so a UV scan
  without "ruler end" (0x0201) cannot go out; one new measurement
  modifier, `i1p2_cq_UV_cal`
  (0x21: the UV LED on the white tile, no scan bit, flags 0x0200, as
  recorded); the ruler flags split over the two passes of a hand strip
  (lamp pass "ruler start" 0x0105, UV pass "ruler end" 0x0209, as
  recorded; the ruler check's own 0x85 reader runs on from the first into
  the second); the UV pass's readings kept per reading instead of going
  through the patch recogniser; the lamp reading's spectra kept before the
  output conversion, so that M1 and M2 go through the same
  `i1pro_conv2XYZ` as M0. Requests: only 0xD4 triggers (dark and UV-LED,
  ArgyllCMS's own `i1p2_UV` path) and 0xD8 (`i1pro2_getUVvolts`, read
  only). No EEPROM write, no indicator-light program of i1Profiler's, no
  0xD7. Not tested on a real instrument by the project.

- **`i1pro_imp.c`, `i1pro_imp.h`, `cq_i1pro2_programs.h`: the blue's side**
  (ChromIQ 4.3.53, the tester's report of 20 Nov 2026 on a real i1Pro 2).
  The dual scan's blue "second pass due" now blinks on the side the second
  pass moves towards: the recorded left blue (mask 0x20) after a first pass
  from left to right, as recorded, and after a first pass from right to left
  the same 702-byte program with its 116 mask bytes 0x20 changed to 0x04
  (ArgyllCMS's documented "Blue Right"; 0x04 alone has not been seen in a
  recording of i1Profiler: all 23 recorded first passes ran left to right).
  The direction is the net count of the ruler stream that runs from pass 1
  (the reader thread publishes its byte count with a release add, the blue
  reads it with an acquire load); not known (fewer than 100 steps, no
  stream): the left blue. Same request, same moment, same waits. No EEPROM
  write. Not tested on a real instrument by the project.

- **`i1pro_imp.c`, `i1pro_imp.h`: the wavelength offset, reported**
  (ChromIQ 4.3.59). Ten small additions (the variables, then nine places
  that set them) that only WRITE ChromIQ's own
  `i1pro_cq_wl_*` variables where ArgyllCMS restores its calibration file
  (which check failed, which modes it restored), fits the wavelength-LED
  offset, and computes the reflective filters (the offset used). Nothing in
  the driver reads them. One `#include "cq_i1pro2_wlreport.h"` at the end of
  the file (ChromIQ's own, never written by this script):
  `i1pro2_cq_wl_report`, which reads them and the driver's state for the
  helper's "wavelength" log event. No request is added or changed, nothing
  is written to the instrument, and the calibration file's layout is
  unchanged (no struct grew). Proved on the fake USB layer
  (`chartread_helper/tests/i1pro2_startcal_test.c`, run "wl"): no USB call,
  and the start-up calibration's wire trace is byte for byte 4.3.58's.

- **`i1pro_imp.c`, `i1pro_imp.h`: red at once after a refused first pass,
  opt-in** (ChromIQ 4.3.130, off by default; rebuilt for 4.3.131). One
  `#include "cq_i1pro2_red.h"` at the end of the file (ChromIQ's own, never
  written by this script), its prototypes, one more branch in the light
  sender, the time of its two steps for the log (request, bytes; no byte
  count, `usbio.c` returns 0 after a time-out), and no "off" over the still open ruler
  stream after this red. With `--lights-red-at-once` the helper may send one
  red in the wait after a refused first pass of a hand dual scan, while the
  ruler stream is open. 4.3.130 sent RED2 as recorded there; on a real
  i1Pro 2 that write timed out 3 of 3 times. Since 4.3.131 it is the first
  702 bytes of RED2 with the block count 1 (two red pulses, then dark) and a
  time limit of 0.5 s. This program was never sent to a real instrument.
  Without the argument nothing here is called. No new request, no EEPROM
  write.

- **`i1pro_imp.c`: the ruler reader's counts, for the app log** (ChromIQ
  4.3.134). The reader thread counts the USB errors it met, and the record
  says how many samples it kept (`usb_errs`, `kept` in ChromIQ's own
  `cq_ruler.h`). Nothing in the driver reads them. No request, no wait and
  no value changes.

- **`i1pro_imp.c`, `i1pro_imp.h`: what the recogniser saw, for the
  diagnostics file** (ChromIQ 4.3.148). The stretches of even colour it cut,
  how many it needs and its limit, copied into ChromIQ's own `cq_ruler.h`
  record while one is open. Nothing in the driver reads them. No request,
  no wait and no value changes.

- **`i1pro_imp.c`, `i1pro3_imp.c`, `munki_imp.c`: a strip's light, for the
  diagnostics file** (ChromIQ 4.3.148). The recognisers hand ChromIQ's own
  `chromiq_striplight.c` (in `native/chartread_helper/`, compiled into this
  library) a coarse copy of the readings, the stretches they cut and their
  limit. Each call returns at once unless ChromIQ's helper armed it for one
  strip. The ColorMunki driver has no other change. No request, no wait and
  no value changes.

| patched file | upstream sha256 (first 16) | shipped sha256 (first 16) |
|---|---|---|
| `rspl1.c` | `5c7b0509abf97f44…` | `d53a8d37b30b6e14…` |
| `conv.c` | `c6b04014888cb6f4…` | `1b88327ee6e6d9df…` |
| `i1pro.c` | `ac75b6e3f47537b8…` | `833d46b27134f93e…` |
| `i1pro_imp.h` | `c37813e4b43a9bff…` | `b23f6a34e52a38cc…` |
| `i1pro_imp.c` | `8b8516cdd89e21de…` | `a379df358247ebda…` |
| `i1pro3.c` | `9c4b1ac9f8af507a…` | `347235c6d10f9677…` |
| `i1pro3_imp.h` | `190cceb46fe8bc33…` | `ef7245eb1a92eb5e…` |
| `i1pro3_imp.c` | `42c684afa3bbb15d…` | `bfb8563576806c03…` |
| `munki_imp.c` | `1086372fd9cfbd42…` | `2bca66b655da476e…` |
| `usbio.c` | `fd86ede3492ae1a0…` | `f68f42c726d77dd8…` |

## Files

- Upstream: https://www.argyllcms.com/ (Argyll_V3.5.0)

| vendored file | upstream path | upstream sha256 (first 16) |
|---|---|---|
| `sort.h` | `h/sort.h` | `fa7c1dc3df402cd0…` |
| `numsup.h` | `numlib/numsup.h` | `c74dcb83472eb941…` |
| `numsup.c` | `numlib/numsup.c` | `cf361c4acf302de8…` |
| `pars.h` | `cgats/pars.h` | `fa2a16d349020edd…` |
| `pars.c` | `cgats/pars.c` | `58aaac3ee979e522…` |
| `parsstd.c` | `cgats/parsstd.c` | `ae32ffd37c61c35c…` |
| `cgats.h` | `cgats/cgats.h` | `c26446f743f16868…` |
| `cgats.c` | `cgats/cgats.c` | `71ab80027ca71486…` |
| `cgatsstd.c` | `cgats/cgatsstd.c` | `160d473be5d4879e…` |
| `xspect.h` | `xicc/xspect.h` | `10d1adf61cd5e247…` |
| `xspect.c` | `xicc/xspect.c` | `ec494fe4a87f3498…` |
| `ccss.h` | `xicc/ccss.h` | `222a0627fea1e46b…` |
| `ccss.c` | `xicc/ccss.c` | `9d14e965c1ca61d8…` |
| `ccmx.h` | `xicc/ccmx.h` | `b533ab7d79d62f43…` |
| `ccmx.c` | `xicc/ccmx.c` | `efacd1f04ba9e524…` |
| `xcolorants.h` | `xicc/xcolorants.h` | `785d5d2420c0255b…` |
| `xcolorants.c` | `xicc/xcolorants.c` | `944ad3fb8945ad5e…` |
| `xcal.h` | `xicc/xcal.h` | `a68e26e3f490010a…` |
| `xcal.c` | `xicc/xcal.c` | `01259ba8882861cc…` |
| `rspl1.h` | `rspl/rspl1.h` | `3192a783f005659c…` |
| `rspl1.c` | `rspl/rspl1.c` | `5c7b0509abf97f44…` |
| `License2.txt` | `spectro/License2.txt` | `b1a57182be3d861a…` |
| `pollem.h` | `spectro/pollem.h` | `56753dbe66e5a2fe…` |
| `pollem.c` | `spectro/pollem.c` | `7bacf20cba9a8728…` |
| `conv.h` | `spectro/conv.h` | `be569df7feee81da…` |
| `conv.c` | `spectro/conv.c` | `c6b04014888cb6f4…` |
| `sa_conv.h` | `spectro/sa_conv.h` | `b8a46e5797f3a2cf…` |
| `sa_conv.c` | `spectro/sa_conv.c` | `a1042fec995dd14b…` |
| `aglob.c` | `spectro/aglob.c` | `28025ece58dd39f6…` |
| `aglob.h` | `spectro/aglob.h` | `a4dbf05ddd971ef5…` |
| `hidio.h` | `spectro/hidio.h` | `1df1e34b65cc6a5c…` |
| `hidio.c` | `spectro/hidio.c` | `3bf1019968a388e3…` |
| `icoms.h` | `spectro/icoms.h` | `adcccbdec3b3d463…` |
| `dev.h` | `spectro/dev.h` | `846cc76a63dd0581…` |
| `inst.h` | `spectro/inst.h` | `8f0c69beee979a00…` |
| `inst.c` | `spectro/inst.c` | `5c57222a05ce6dc5…` |
| `insttypes.c` | `spectro/insttypes.c` | `c6a7645a3e0f3b22…` |
| `insttypes.h` | `spectro/insttypes.h` | `89a7c677e894a065…` |
| `insttypeinst.h` | `spectro/insttypeinst.h` | `3f11fa767758213a…` |
| `instappsup.c` | `spectro/instappsup.c` | `249e0bfdb8904f8e…` |
| `instappsup.h` | `spectro/instappsup.h` | `476f1d33cf9fa70e…` |
| `disptechs.h` | `spectro/disptechs.h` | `b3fc33302397f671…` |
| `disptechs.c` | `spectro/disptechs.c` | `8f37cdaa7ee2262e…` |
| `dtp20.c` | `spectro/dtp20.c` | `e2f15f0814b37aec…` |
| `dtp20.h` | `spectro/dtp20.h` | `1bd3ff0c55b7d644…` |
| `dtp22.c` | `spectro/dtp22.c` | `6abedc3c8dad7f44…` |
| `dtp22.h` | `spectro/dtp22.h` | `45b296525b675efa…` |
| `dtp41.c` | `spectro/dtp41.c` | `7de062ca76cc153d…` |
| `dtp41.h` | `spectro/dtp41.h` | `14ec46f93acc1dd2…` |
| `dtp51.c` | `spectro/dtp51.c` | `a938a8c294849ea6…` |
| `dtp51.h` | `spectro/dtp51.h` | `e996756118a4b813…` |
| `dtp92.c` | `spectro/dtp92.c` | `d717cbd8af5fbd2d…` |
| `dtp92.h` | `spectro/dtp92.h` | `ae0ac45fc7321691…` |
| `ss.h` | `spectro/ss.h` | `98a3f9d4a9df327e…` |
| `ss.c` | `spectro/ss.c` | `594dfa78d9611dc2…` |
| `ss_imp.h` | `spectro/ss_imp.h` | `9860268d0a59c798…` |
| `ss_imp.c` | `spectro/ss_imp.c` | `22533a5cadbc2bce…` |
| `i1disp.c` | `spectro/i1disp.c` | `5363429e9e0b5638…` |
| `i1disp.h` | `spectro/i1disp.h` | `9c99b8eb48cdbfa2…` |
| `i1d3.h` | `spectro/i1d3.h` | `fa31795186e5f8ac…` |
| `i1d3.c` | `spectro/i1d3.c` | `65839017319d335a…` |
| `i1pro.h` | `spectro/i1pro.h` | `ae0039277095a8c6…` |
| `i1pro.c` | `spectro/i1pro.c` | `ac75b6e3f47537b8…` |
| `i1pro_imp.h` | `spectro/i1pro_imp.h` | `c37813e4b43a9bff…` |
| `i1pro_imp.c` | `spectro/i1pro_imp.c` | `8b8516cdd89e21de…` |
| `i1pro3.h` | `spectro/i1pro3.h` | `69a2d55f6497898d…` |
| `i1pro3.c` | `spectro/i1pro3.c` | `9c4b1ac9f8af507a…` |
| `i1pro3_imp.h` | `spectro/i1pro3_imp.h` | `190cceb46fe8bc33…` |
| `i1pro3_imp.c` | `spectro/i1pro3_imp.c` | `42c684afa3bbb15d…` |
| `munki.h` | `spectro/munki.h` | `d1f0beacb316e9a8…` |
| `munki.c` | `spectro/munki.c` | `775ba17c71e42d9c…` |
| `munki_imp.h` | `spectro/munki_imp.h` | `8901bd6bb0649eda…` |
| `munki_imp.c` | `spectro/munki_imp.c` | `1086372fd9cfbd42…` |
| `hcfr.c` | `spectro/hcfr.c` | `4a683b27c1c066d1…` |
| `hcfr.h` | `spectro/hcfr.h` | `277258fde188dea3…` |
| `huey.c` | `spectro/huey.c` | `853ef8bcf7b432fd…` |
| `huey.h` | `spectro/huey.h` | `b12f6b74191760a9…` |
| `colorhug.c` | `spectro/colorhug.c` | `e0e9f66251fbdf00…` |
| `colorhug.h` | `spectro/colorhug.h` | `ca317921021e107e…` |
| `spyd2.c` | `spectro/spyd2.c` | `2e2db17447747404…` |
| `spyd2.h` | `spectro/spyd2.h` | `f056d27b3f925086…` |
| `spydX.c` | `spectro/spydX.c` | `21c52591efbd0b92…` |
| `spydX.h` | `spectro/spydX.h` | `c8076680be02d930…` |
| `specbos.h` | `spectro/specbos.h` | `695f5e781227c55f…` |
| `specbos.c` | `spectro/specbos.c` | `c7e17ec2634d2573…` |
| `kleink10.h` | `spectro/kleink10.h` | `e381c8eda6e36dc8…` |
| `kleink10.c` | `spectro/kleink10.c` | `aa0c3d46052800c6…` |
| `ex1.c` | `spectro/ex1.c` | `b440a4723cf72c9e…` |
| `ex1.h` | `spectro/ex1.h` | `3a46f70b86f6a05a…` |
| `smcube.h` | `spectro/smcube.h` | `efffd3206945ee64…` |
| `smcube.c` | `spectro/smcube.c` | `b52bb0c8bfcb98bc…` |
| `cubecal.h` | `spectro/cubecal.h` | `eb8ff9c89816725f…` |
| `spydX2.c` | `spectro/spydX2.c` | `0605716f89cdd298…` |
| `spydX2.h` | `spectro/spydX2.h` | `8a6732a325c6a16c…` |
| `oemarch.c` | `spectro/oemarch.c` | `912582d709f2c126…` |
| `oemarch.h` | `spectro/oemarch.h` | `c8ad93e28512439a…` |
| `vinflate.c` | `spectro/vinflate.c` | `eb1e8b8e23df69e2…` |
| `inflate.c` | `spectro/inflate.c` | `6b4f772732165cdd…` |
| `LzmaDec.c` | `spectro/LzmaDec.c` | `728c28d31de4cdd2…` |
| `LzmaDec.h` | `spectro/LzmaDec.h` | `e58196c173619b39…` |
| `LzmaTypes.h` | `spectro/LzmaTypes.h` | `044fc75c27434710…` |
| `icoms.c` | `spectro/icoms.c` | `902638b0934ed263…` |
| `icoms_nt.c` | `spectro/icoms_nt.c` | `bef7cc35de665d96…` |
| `icoms_ux.c` | `spectro/icoms_ux.c` | `b9577a4473115022…` |
| `iusb.h` | `spectro/iusb.h` | `94679f69454a96ce…` |
| `usbio.h` | `spectro/usbio.h` | `dd93eeb1458070d2…` |
| `usbio.c` | `spectro/usbio.c` | `fd86ede3492ae1a0…` |
| `usbio_nt.c` | `spectro/usbio_nt.c` | `5002e541aa3d084a…` |
| `usbio_w0.c` | `spectro/usbio_w0.c` | `f385d1f26a7db3ed…` |
| `usbio_dk.c` | `spectro/usbio_dk.c` | `3de50d36d7c8a7cf…` |
| `usbio_ox.c` | `spectro/usbio_ox.c` | `24c3902f59c41d50…` |
| `usbio_lx.c` | `spectro/usbio_lx.c` | `1a686a7f35dc3fe0…` |
| `usbio_bsd.c` | `spectro/usbio_bsd.c` | `9780a8d810b5c42c…` |
| `rspec.h` | `spectro/rspec.h` | `f7f055437c880f65…` |
| `rspec.c` | `spectro/rspec.c` | `05adc19bb0df58a7…` |
| `xdg_bds.c` | `spectro/xdg_bds.c` | `48f089842d30a5d0…` |
| `xdg_bds.h` | `spectro/xdg_bds.h` | `5cd1d9c4183f607b…` |
| `base64.h` | `spectro/base64.h` | `b809980e7adb2851…` |
| `base64.c` | `spectro/base64.c` | `77bb80d24acd4c96…` |
| `xrga.h` | `spectro/xrga.h` | `b315a13a2066a301…` |
| `xrga.c` | `spectro/xrga.c` | `088ec6bdfb88d651…` |
| `driver_api.h` | `spectro/driver_api.h` | `0cb2a3579623ced6…` |
| `sa_config.h` | `h/aconfig.h` | `412a760437832929…` |
| `alphix.c` | `target/alphix.c` | `6042b3873f0ea83d…` |
| `alphix.h` | `target/alphix.h` | `26603e4931350bb4…` |
| `License.txt` | `License.txt` | `432d251a78dbc966…` |
| `chartread.c.orig` | `spectro/chartread.c` | `564d7efc32ee7f89…` |
