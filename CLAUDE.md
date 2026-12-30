# CLAUDE.md — ChromIQ

**Developer tools, drivers and simulators are listed by purpose in `docs/dev_tools_index.md`; read `scripts/README.md` before running one.** Adding an instrument: `docs/adding_an_instrument.md` and `docs/driven_instrument_checklist.md`.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -r requirements-dev.txt   # test-only tools (pytest, pytest-qt)
```

## Run

```bash
source .venv/bin/activate
python main.py
```

**Adding or changing a measuring instrument?** Read
`docs/adding_an_instrument.md` first (details under "Adding a measuring
instrument" below).

## Test

```bash
source .venv/bin/activate
QT_QPA_PLATFORM=offscreen pytest -n auto                        # everyday tier, NOT a gate
QT_QPA_PLATFORM=offscreen pytest --runslow -n auto              # THE RELEASE GATE (normal), 31,659 passed, 10:31
QT_QPA_PLATFORM=offscreen pytest --runslow --runengine -n auto  # THE FULL GATE, 31,803 passed, 27:49
python scripts/gate_tier.py                                     # which of the two this change needs
QT_QPA_PLATFORM=offscreen pytest --runcamera-accuracy -m camera_accuracy -n 4  # camera accuracy check, in NO gate
```

**THE CAMERA ACCURACY CHECK (2026-12-13) is in no gate.** The camera printer
Beta's full-accuracy builds (a camera cLUT at -qh per case, the DESIGN §4c
thresholds, `tests/test_camera_printer_sim_*.py`) carry the `camera_accuracy`
marker and run only with `--runcamera-accuracy`. Every tier keeps ONE fast
end-to-end camera accuracy test (`tests/test_camera_printer_fast_accuracy.py`).
`python scripts/gate_tier.py` prints "Also run the camera accuracy check" with
the files that decided it when `workflow/camera_printer/`,
`ui/dialogs/scanin_camera_printer.py` or those tests changed since the last
release tag.

**THE HEAVY ENGINE TIER (2026-11-11).** Basti: *"the engine is beta and off by
default so i dont want it to put on 25minutes on each gate from now on"*. When
the research profile engine was merged (4.3.31) the gate went from about 10
minutes to **27:55 and 27:11** (the two 4.3.31 release gates, 31,803 passed,
`~/Desktop/ChromIQ-work/2026-11-11_release_4331/gate1.txt`, `gate2.txt`). The
heavy engine builds now carry the `engine_heavy` marker and run only with
`--runengine`. The list is ONE place, `tests/_engine_tier.py`: 23 whole files
and 12 single tests, **190 tests** that were **10,820 of 17,039 worker-seconds**
of a full gate (junit timings, 2026-11-11). It was chosen by measured cost,
not by name: the ~100 engine and research files whose tests are fast stay in
the normal gate, and so does everything that protects a user with the engine
OFF (`test_the_new_profile_engine_is_one_switch.py` minus its one real build,
`test_engine_comparison_and_hue_options.py`, `test_engine_fallback.py`,
settings migration, i18n, the message catalogue, the specifications).

* **The NORMAL gate (`--runslow`)** is what a merge or a release needs when the
  change does not touch the engine.
* **The FULL gate (`--runslow --runengine`)** is required when anything under
  `workflow/profile_engine/`, `workflow/engine_builder.py`,
  `workflow/argyll_colorimetry.py`, `native/gammap_helper/`, `native/argyll/`,
  `benchmarks/research/`, `tests/_engine_tier.py` or a heavy test file changed
  since the last release tag. `python scripts/gate_tier.py` reads that diff
  (committed and uncommitted) and prints which one, with the files that
  decided it. Run it before choosing; do not decide from memory. A release
  that changes what the engine does, or turns it on by default, takes the
  FULL gate.
* **It cannot silently grow back.** `tests/test_the_normal_gate_cannot_
  silently_grow.py` reads a committed snapshot, `tests/data/gate_durations.
  json` (setup + call + teardown of every test of a FULL gate), and fails when
  a test above 30 s or a file above 240 s would run in the normal gate without
  being in the heavy tier or on `ALLOWED_SLOW` / `ALLOWED_SLOW_FILES` with a
  reason, or when a list entry names a test that no longer exists. No live
  timing, so it is deterministic. Re-make the snapshot from a FULL gate run
  with `--junitxml=full.xml`: `python scripts/gate_tier.py --snapshot full.xml
  --measured "<date, machine, count, wall>"`.
* **A release** takes ONE green gate on the final tree (see below). When
  `gate_tier.py` says FULL, that gate is a FULL gate (`--runslow --runengine`).
* `.github/workflows/tests.yml` has an `engine` input, **off by default**.
* The FULL gate collects exactly what `--runslow` collected before the tier
  existed: 32,125 ids on a27a3a0ad and on this branch, identical sets.

Measured 2026-11-11 on this Mac (16-core M-series, `-n auto` = 12 workers),
ONE run each (Basti ruled one green run enough for this measurement):

| gate | command | result | wall |
|---|---|---|---|
| before, 4.3.31 release gate 1 | `--runslow` | 31,803 passed, 316 skipped, 6 xfailed | 27:55 |
| before, 4.3.31 release gate 2 | `--runslow` | 31,803 passed, 316 skipped, 6 xfailed | 27:11 |
| after, FULL | `--runslow --runengine` | 31,803 passed, 316 skipped, 6 xfailed, exit 0 | 27:49 |
| after, NORMAL | `--runslow` | 31,659 passed, 506 skipped, 4 xfailed, exit 0 | 10:31 |

The FULL run was on the tier code with the lists still empty (the lists
decide only what the NORMAL gate skips); the NORMAL run on the final tree,
which adds 44 test ids (the guard, a CI-input check, two per-file checks) and
removes none. In the NORMAL gate the 190 heavy tests show in the skip census
as "the heavy engine tier was not asked for".

**What now sets the NORMAL gate's floor is not the engine.** One test,
`test_beta12_b_review.py::test_the_shipped_certificates_are_what_this_
chromiq_works_out` (`make_preset_certificates.py --check`, every built-in
preset worked out again), took **407 s** of the 631: under `--dist loadfile`
the gate cannot end before it does. Next: the FD-9 preset sweep (117 s), the
k44 button audit fixture (79 s). They are on `ALLOWED_SLOW` with reasons and
were not moved; making the certificate check faster (it is 373 s even alone)
is the next lever if the gate must go well under 10 minutes.

The suite is two-tiered: ~20 heavy end-to-end profile-build tests carry
`@pytest.mark.slow` and are skipped by a plain `pytest` run; `--runslow`
includes them. **Any merge decision requires a green `--runslow` run** — the
everyday tier alone is not a gate. **A RELEASE (beta or stable) requires ONE green
gate on the final, version-bumped tree** (FULL when `gate_tier.py` says so):
`N passed` with no `failed`, exit 0 read from pytest itself (not through a
pipe), and no source edit while it runs. Basti, 2026-12-05 (4.3.94): *"i feel
lately you have only done one gate per release which is enough for me"*. It
was three consecutive gates before, because one green run can hide an
intermittent worker crash; the crash banner and the watchdogs below now turn
such a crash red. A red gate is never waved off: find the cause, fix, re-run.

**THE SUITE PAINTS THROUGH FUSION, BECAUSE THE APP DOES.** `main.py:147` runs
`app.setStyle(WinButtonLayoutStyle("Fusion"))` before it builds a window, on
every platform. The suite never calls `main()`, so until 2026-09-03 it took
whatever the platform plugin gave: **fusion** under `offscreen`, **macos** under
`cocoa`, **QWindows11Style on Windows**. Three platforms, three styles, none of
them the app's — and every size, rect and pixel this suite asserts on comes out
of the style. `tests/conftest.py::_one_qapplication_per_worker` now pins Fusion.

Not the `WinButtonLayoutStyle` proxy itself: it overrides only
`SH_DialogButtonLayout` and draws nothing, but it is a *Python* `styleHint` in
front of a hint Qt asks for constantly. Everyday tier, `-n auto`, same machine,
back to back: platform default **106.6 s**, `setStyle("Fusion")` **114.5 s**,
`setStyle(WinButtonLayoutStyle("Fusion"))` **133.2 s** — and the proxy run also
turned one unrelated test red that passes alone. `tests/test_the_suite_paints_
with_the_shipped_style.py` pins Fusion, and pins that `main.py` still builds on
it.

This **may** be why the Windows gate crashed in `QStyle::drawControl` while the
running app rendered the same widgets correctly all evening. It is a lead, not a
finding: neither the report nor either gate log records whether
`QT_QPA_PLATFORM=offscreen` was set for those runs, and if it was, that gate was
already on Fusion and the style is innocent. The line is right either way — a
gate should measure what ships.

**A DEAD WORKER MUST END THE RUN — `--max-worker-restart=0` IS IN `addopts`.**
The crash banner below only fires from `pytest_terminal_summary`, so it is worth
nothing if the session never ends, and on 2026-09-03 it did not: on the owner's
Windows ARM64 VM a worker died at 99 %, xdist spawned a replacement, execnet's
bootstrap for that replacement raised `OSError: [Errno 22] Invalid argument`, and
the controller waited for a node that never reported. Two `--runslow` attempts,
no summary, no exit code, both killed by hand. Measured here with a deliberate
`ctypes.string_at(0)`: without the flag **nine** restarts, each re-running the
same crashing test; with it, one FAILED and a clean exit.

**A RED GATE MEANS SOMETHING AGAIN, AND SO DOES A GREEN ONE.** Measured
2026-09-02, on ten gate runs: **four of them crashed a worker**, and what
happened next was decided by nothing anybody controls.

* A worker that died **while running a test** made pytest-xdist mark whatever
  item it was holding as `FAILED` — a bystander that passes on its own — with
  the real cause two quiet lines back in a wall of dots. An hour went into
  deciding whose change it was. It was nobody's.
* A worker that died **after reporting its tests** was recorded as nothing at
  all: `LoadScopeScheduling.remove_node` returns None when the node has no
  pending item, so the run printed `N passed` and **exited 0 with a dead
  process in it**. Reproduced on the real suite (`215 passed`, exit 0) and now
  caught (`215 passed`, exit 1).

`tests/conftest.py` implements xdist's `pytest_testnodedown`: any worker that
goes down with an error is named in a red banner in the summary and **forces a
non-zero exit**. Nothing is retried, skipped or hidden — a crash still crashes;
it simply cannot be read as a test failure, and cannot be a pass.

**TWO DUMPS LOOK ALIKE AND MEAN OPPOSITE THINGS. READ THE FIRST LINE.**

| what you see | what it is |
|---|---|
| `Fatal Python error: …` and `[gwN] node down` | a worker DIED. The banner fires, the run exits non-zero, and any test in the FAILED list is a bystander — re-run it alone before believing it |
| `Timeout (0:0X:XX)!` then a thread dump, and the run goes on | before 2026-12-04: `faulthandler_timeout` (300 s) on a test that was merely slow. Since then that timer is at 960 s and ENDS the worker, so this line no longer occurs from it (see next row) |
| `Timeout` then a thread dump, then `[gwN] node down` | a stuck test (or a failed test's stuck teardown) was ENDED by a watchdog. The banner fires and the run is red; the dump names the blocked frame |

A reviewer read the second as the first, in a GREEN run, and reported that "the
segfault trace appears in green runs too". It does not. `faulthandler_timeout`
is now **300**, not 90: measured with `--durations=40`, the slowest single test
in the suite is `test_engine_v2_options.py::test_spectral_physics_flag_runs_challenge`
at **83 s**, so 90 left it seven seconds of headroom and the dump fired on any
loaded run — 7 of the 20 gate logs on disk. 300 is 3.6x the slowest test and
still names a genuine hang inside five minutes.

**SINCE 2026-12-04 IT IS 960 s WITH `faulthandler_exit_on_timeout = true`.** The
4.3.91 gate hung in a GIL/Qt-mutex deadlock: pytest-timeout's thread needs the
GIL and never fired, while faulthandler's C timer (no GIL) printed its 300 s
dump and let the worker sit. Now that timer comes just after pytest-timeout's
900 s and ends the worker: dump, `[gwN] node down`, banner, red
(`tests/test_a_dead_worker_is_never_a_green_gate.py` pins it; pytest >= 9.0).

**AND THE CRASH WAS OURS, IN SHIPPED CODE.** `ui/fade_scroll.py` connected a
scroll bar's `rangeChanged` to a lambda capturing `self`. PyQt6 6.11 faults
invoking that closure when the signal is emitted re-entrantly — SIGSEGV,
`EXC_BAD_ACCESS ... address=0x20`, a `Py_INCREF` on a pointer read from
NULL+0x20 inside `_PyEval_EvalFrameDefault`. The re-entrancy comes from
`ButtonFontFilter.relayout_around`, which runs `layout.activate()` inside an
application event filter and makes `QScrollAreaPrivate::updateScrollBars` call
`setRange` inside itself — and `main.py` installs that filter, so **the app runs
this path too**. Bisected on a standalone reproduction that faults on the eighth
widget build: an empty slot body still crashes (so it is not the work), a lambda
capturing nothing does not (so it is the capture), a bound method does not. The
fix is a bound method: 208 builds clean, twice, where the lambda died on build 8.
`tests/test_a_scrollbar_signal_never_takes_a_lambda.py` keeps it that way.

**Do not reach for a self-capturing lambda as a slot on a signal a widget's own
child emits.** Give the class a named method and connect that: PyQt keeps a weak
reference to a bound receiver and lets Qt sever the connection when it dies,
instead of parking a Python closure inside a C++ object on the far side of the
cycle.

**AND THE GARBAGE COLLECTOR MAY NOT RUN INSIDE QT'S EVENT DELIVERY (B8-1392).**
The other half of the same crash class, found 2026-09-26 from a core dump: a
worker died 3 runs in 9 in `sendThroughObjectEventFilters`. A widget tree left in
a reference cycle was still receiving a queued event; a Python event filter on
it allocated, the allocation triggered an automatic collection, and the
collection deleted the very widget Qt was delivering to. Beta 43 had it too, and
B8-1191's "GC on the layout thread" was the same fault seen from one side.
`core/gc_guard.py` turns automatic collection off and collects from a timer on
the GUI thread, between events; `main()`, `scripts/capture_screens.py::build_app`
and the suite's QApplication fixture install it. **Never switch
automatic collection on in app code**; code that holds it off for a while
restores only what it found (`core/sound.py`, `workflow/preset_layout.py`), and a test that must measure CPython's own collector
asks for the `automatic_gc` fixture. `tests/test_b8_1392_no_collection_inside_
event_delivery.py` keeps it that way.

**A WORKER QOBJECT IS NEVER DESTROYED ON ITS QTHREAD (the 4.3.91 gate hang,
2026-12-04).** `thread.finished.connect(worker.deleteLater)` destroyed the Auto
align worker on the worker thread; Qt then calls the sip QThread's
`disconnectNotify` while holding a pooled signal/slot mutex, and sip asks for
the GIL. The GUI thread held the GIL in a gc_guard collection that was deleting
an older dialog and waited on the same pooled mutex: a deadlock that
pytest-timeout (a Python thread) could not end. End the worker's `run` with
`self.moveToThread(gui_thread)` and drop it on the GUI thread after
`thread.wait()`; dropping it without moving it home leaks it.
`tests/test_a_thread_worker_dies_on_the_gui_thread.py` keeps it that way.
Likely also the unexplained end-of-gate stalls of 4.3.70 and 4.3.79 (not
proven). The CR30 bridge (`workflow/cr30/measure_bridge.py::_reap`) has the same
pattern with a narrow race and is queued, not changed (hardware path).

`pytest.ini` scopes collection to `tests/` (via `testpaths`). Without it a
bare `pytest` recurses into `.venv/` and — with `pytest-qt` active —
collection appears to hang for many minutes. Anything far beyond the times
above means something is wrong (a test opening a modal dialog `.exec()`, or
`.venv` being scanned again), not just "slow tests".

**INSIDE THE SUITE A PROFILE-ENGINE BUILD USES ONE THREAD.** A Maximum
accuracy build uses up to 8 threads by default
(`workflow/profile_engine/parallel.py`). With 12 gate workers that was 96
threads on 16 cores: the first gate with the int-12 engine (2026-11-10) took
28 minutes and timed an unrelated 15-minute subprocess out
(`make_preset_certificates.py --check`). `tests/conftest.py::pytest_configure`
sets `CHROMIQ_ENGINE_THREADS=1` as a default; the profile's bytes do not
depend on the count, and a test that needs another count sets it itself.

**Run the gate in parallel — it is the difference between 2.5 minutes and 19.**
`--dist loadfile` keeps each file on one worker, which the session-scoped
fixtures need. Parallel was avoided because a run once hung for 2.5 h; that was
`targen` without a `timeout=`, now fixed.

**Use `-n auto`.** `pytest.ini` caps it at 12 workers (`--maxprocesses=12`),
which is a CEILING and not a pin — on a smaller VM `auto` still wins, so the
same command is right on every host. Measured on the full gate, 2026-08-24,
6953 tests:

| workers | result | wall |
|---|---|---|
| 4 | 7085 passed | 7:48 |
| **auto** | **7085 passed ×3** | **~2:58** |

Measured 2026-08-25 on 7,085 tests, three consecutive runs, zero failures.

Re-measured 2026-09-02 at `-n auto` on 9,713 collected items:

| when | runs | wall | worker crashes |
|---|---|---|---|
| before the fade-scroll fix | 10 | 3:21 – 9:18 | **4** |
| after it | 4 | 3:17 – 3:59 | 0 |
| after the whole change set | **6** | **3:15 – 3:30** | **0** |

Ten post-fix `--runslow` runs in total, every one green and exit 0, and no
`Timeout (0:0X:XX)!` dump in any of the last six either — that is the
`faulthandler_timeout` change. The everyday tier on the same day:
**9,384 passed, 325 skipped, 1:42**.


**THE INTERMITTENT FAILURES ARE FIXED, AND IT WAS NOT THE WORKER COUNT.**
179 test files created their own `QApplication` in a MODULE-scoped fixture and
dropped it at teardown — and destroying a `QApplication` sip-deletes every
remaining QObject in the process, while `ui/widgets.py` held the app's settings
in a module global across that boundary. A different victim each run, every one
passing alone. `tests/conftest.py` now pins one `QApplication` per worker; no
test file needed changing, because they all ask `QApplication.instance()` first. Twelve is the cheapest point on a plateau: `--dist loadfile` cannot
finish faster than its slowest single file (`tests/test_engine_v2_options.py`,
157 s on one worker), and this host has 12 performance cores plus 4 efficiency
ones, so past 12 the extra workers land on slow cores.

**THIS FILE USED TO SAY THE OPPOSITE, AND IT COST FIVE MINUTES A RUN FOR
SIXTEEN DAYS.** It said "use `-n 4`, and do not raise it — more is faster and
NOT reliable", with a table showing 30 failures at 8, 45 at 12, 17 at auto.
That was true when it was written (2026-08-05) and was fixed three days later
by the two commits it was itself asking for:

- `322c3d20` — `tests/conftest.py::pytest_configure` replaces
  `core.settings.QSettings` with a per-process sandboxed `.ini`. That is the
  shared state the old note blamed by name ("101 test files construct
  `AppSettings()`, which is the real `QSettings` store").
- `b30b0ad8` — the leaked `QMessageBox.exec` patch, the other cross-test leak.

Nobody came back to update the numbers. **If you change how the suite is run,
re-measure and rewrite this section in the same commit.**

A cap CAN be applied from configuration, which this file also used to deny.
`--maxprocesses` works from `addopts` and `PYTEST_ADDOPTS` (xdist applies
`min(numprocesses, maxprocesses)` in `pytest_cmdline_main`, after addopts are
parsed), as does `PYTEST_XDIST_AUTO_NUM_WORKERS`. Only the
`pytest_xdist_auto_num_workers` **conftest hook** is too late to help.

`--dist loadfile` keeps each file on one worker, which the module-scoped
fixtures need. Parallel was once avoided because a run hung for 2.5 h; that was
`targen` without a `timeout=`, now fixed.

**Where the time actually goes** (instrumented, 2026-08-24): the gate is purely
CPU-bound — at `-n 4` all four workers finish within 6 s of each other, so there
is no straggler to chase, just four cores of sixteen doing 1,829 s of work.
Argyll subprocesses are **5.6 %** of it (103 s across 376 processes) and
`inspect.getsource` **0.2 %**. The expensive part is **Qt widget construction in
function-scoped fixtures** — `tab` (a real `TabChart`) alone is 221 s over 101
constructions, ~2.15 s each. Module-scoping those would save ~20 s at `-n 12`
and risks exactly the cross-test leakage the two commits above were needed to
fix; not worth it.

**The demo-project cache is worth ~2:00** (measured at `-n 12`: cold 4:54, warm
2:54). Worker count is worth 4:47. Both matter; the cache is not the bigger one.

**Measured on a 16-core M-series (12 performance cores), 4367 tests — HISTORIC,
from when the suite was 40% smaller:**

| | wall time |
|---|---|
| serial | 18:57 |
| `-n 4 --dist loadfile` | 6:25 |
| `-n 12 --dist loadfile` | 4:20 |
| `-n 12` + the demo-project cache, **cold** | 4:06 |
| `-n 12` + the demo-project cache, **warm** | **2:29** |

**Worker count was never the real limit — the demo-project build was.**
"Session-scoped" means *per worker process* under `pytest-xdist`, so every
worker that touched `demo_projects_root` built its own copy: two files need it,
so the gate paid ~4 minutes twice, in parallel, and could not finish faster than
one of them:

```
234.26s setup  tests/test_report_readable_on_dark.py
229.38s setup  tests/test_legacy_migration.py
 89.99s call   <the next slowest thing in the whole suite>
```

`tests/conftest.py` now caches that tree on disk, keyed by the generator
(`scripts/make_demo_projects.py`) **and** the ArgyllCMS binaries that built it,
so an Argyll upgrade or a generator edit rebuilds it and nothing else does.
Delete `$TMPDIR/chromiq-demo-projects-cache`, or point `CHROMIQ_DEMO_CACHE`
elsewhere, to force a rebuild. Every consumer still copies what it uses, because
`Project.load` migrates in place.

**`pytest | tail` REPORTS TAIL'S EXIT CODE, NOT PYTEST'S.** A gate run piped
into `tail -4` and followed by `echo "exit=$?"` prints `exit=0` however red the
run was, because `$?` is the last command in the pipeline. That was quoted as
evidence of three green gates on four releases in one night; the runs really
were green, but the number cited proved nothing, and on the fifth the same
script printed `exit=0` beside `1 failed`. Redirect instead:

```bash
QT_QPA_PLATFORM=offscreen pytest --runslow -n auto -q > /tmp/gate.txt 2>&1
echo "exit=$?"            # this one is pytest's
```

or read `${PIPESTATUS[0]}` in bash / `$pipestatus[1]` in zsh. **The count line
is the other check**: `N passed` with no `failed,` in it.

**Do not edit source files while a gate is running.** Many tests asserts on
`inspect.getsource(...)`, which reads from disk — an edit mid-run shifts line
offsets and produces dozens of failures that look like real regressions and are
not. It cost one full run to learn.

**Anything that shells out to Argyll in a test needs a `timeout=`.** A
`subprocess.run` without one waits for ever, and `targen -G` can wedge: the
suite once sat on that single call for two and a half hours with no output.
When a run does appear stuck, `pytest --timeout=300 --timeout-method=thread`
(pytest-timeout) makes the stack name the test instead of guessing.

**A TEST THAT NEVER ENDS NOW ENDS THE RUN, RED, WITH ITS NAME (2026-11-22).**
`faulthandler_timeout` dumps ONCE and then lets the test run on: the first
4.3.56 gate printed one 5-minute dump of
`test_units_choice.py::test_400_random_pixel_pages[400]` and then sat silent
until a watchdog killed it at 50 minutes (it takes 269 s alone; the same tree's
next gate finished in 15:42; the stall did not come back in two loaded runs of
the table files, one instrumented gate and five loaded runs of that file, so
its cause is NOT found). `pytest.ini` now sets `timeout = 900` and
`timeout_method = thread` (pytest-timeout, declared in `requirements-dev.txt`;
the dev venv already had it, and six table test files already set
`@pytest.mark.timeout`, which did nothing without it). A stuck test is ended
after 15 minutes: every thread is dumped, the worker ends, the crash banner
names it and the run exits non-zero. Proved with a planted `sleep(3600)` at
`-o timeout=5` under `-n 2`: red after 5 s, the test named. Measured: the
550-file targeted list takes 530 s with it against 536 and 540 s without, so
it costs nothing. 900 s is 3.3x the slowest test alone; under heavy load the
slowest seen was 385 s (`test_mm_in_mm_and_in_mm_in_never_change_the_page[1000]`).
A test that legitimately needs longer sets its own `@pytest.mark.timeout`.

**A FAILED TEST USED TO LOSE BOTH WATCHDOGS (the two silent stalls of 2026-11-22,
`~/Desktop/ChromIQ-work/2026-11-22_gate_stall/findings.txt`).** pytest's faulthandler
plugin and pytest-timeout both cancel their timer in `pytest_exception_interact`, which
runs on every failed test before its teardown, so a teardown or module / session finalizer
that blocked after an `F` hung the gate for ever with no name. `tests/failed_test_watchdog.py`
(imported by `tests/conftest.py`) re-arms one C-level timer at the `timeout` value, capped
at **300 s** (`FAILED_TEARDOWN_LIMIT_S`), that dumps every thread and ends the worker; the end
of the item disarms it. A stuck teardown now reads `F`, `Timeout (0:05:00)!`, a dump with the
blocked frame, `[gwN] node down`, the banner, exit non-zero
(`tests/test_a_failed_test_keeps_its_watchdog.py`). The cap is from 2026-12-01: twice (4.3.70
gate 1, 4.3.79 gate 1) a worker's Qt event delivery stalled near the end of a gate, a
`waitUntil` timed out in 15 s, and the failed test's teardown then sat in pytest-qt's
`processEvents` for the full 900 s on a gate that was already red. Cause not found; the
first-sitting code and test order were ruled out
(`~/Desktop/ChromIQ-work/2026-12-01_release_4379/hang/findings.txt`).

**…and a timeout that is too TIGHT is a phantom red.** The other half of the
same rule, learned 2026-09-02. `test_webengine_shutdown` spawned a subprocess
that builds a real `QWebEngineView` and waited `timeout=60`. Measured idle, that
subprocess costs **1.2 s** — a fifty-fold margin — and the gate still blew
through 60 s, because the gate saturates every core. The run came out red with
`subprocess.TimeoutExpired` and the thing the test actually guards (that the
process exits cleanly) was never evaluated at all. Budget a subprocess for the
loaded machine, not the idle one, and make a timeout say *"did not finish"*
rather than letting a bare `TimeoutExpired` read like a crash.

**Real Argyll builds are expensive individually** (though only 5.6% of a
whole gate — see above). The demo projects in
`scripts/make_demo_projects.py` cost 30-70 s each. There is ONE session-scoped
build for the whole suite — the `demo_projects_root` / `demo_project` fixtures
in `tests/conftest.py`. Use those; a second fixture of your own means the same
projects get built twice per run. Tests copy what they use, because
`Project.load` migrates in place.

**Never call `qapp.setStyleSheet()` in a test.** It re-polishes every widget the
suite has alive — two tests that took 0.2 s alone cost 29 s inside a full run.
Style the widget under test instead; it measures the same thing.

**ON macOS THE SUITE RUNS A HEADLESS ARGYLL (2026-12-12).** Every launch of a
stock macOS Argyll tool that includes `ui.h` (targen, printtarg, colprof,
xicclu, scanin, ...) creates an NSApplication, and WindowServer keeps one Mach
port per launch for ever; near ~306k ports macOS kills WindowServer and the
whole session ends (1, 5 and 12 Dec, `~/Desktop/ChromIQ-work/2026-12-12_session_crash/`).
A gate launches Argyll tens of thousands of times. So the suite (never the app,
which always runs the user's installed Argyll) uses a build of the SAME version
without the NSApplication (`native/argyll_headless/ui_headless.patch`, AGPLv3
notes in it), in `~/Library/Application Support/ChromIQ-dev/argyll-headless/<version>/`.
* `tests/argyll_env.py::configure_suite_argyll` (from `pytest_configure`) uses it
  only when its `stamp.json` says every check passed AND its version equals the
  installed Argyll's; then `CHROMIQ_ARGYLL_BIN`, `PATH`, the settings default
  and both sandboxed ini files point at it, and a `Popen`/`QProcess` net sends
  any launch of an official tool there too. Otherwise (no build, another
  version, failed checks, `CHROMIQ_REAL_ARGYLL=1`, `CHROMIQ_ARGYLL_BIN` set by
  the caller) the installed Argyll runs and the header says why, in one line.
  Linux, Windows and CI are unchanged.
* dispcal, dispread, dispwin, specplot, spotread, chartread, ccxxmake,
  illumread and oeminst (windows, real instruments) are links to the official
  tools inside the headless bin.
* Tests name Argyll through `tests.argyll_env.suite_bin()` / `argyll_tool()`,
  never `/Applications/Argyll/bin` (`tests/test_no_hardcoded_argyll_bin_in_tests.py`).
  `tests/test_headless_argyll_matches_official.py` (marker `argyll_official`)
  runs the official tools on every run and compares their outputs with the
  headless ones: drift is red.
* **After an Argyll update** the header says the suite fell back. Rebuild:
  `scripts/build_headless_argyll.sh <Argyll_VX.Y.Z_src.zip>` (add the zip's
  sha256, the one Homebrew's `argyll-cms` formula pins, to `KNOWN` in the
  script). It patches, builds with Homebrew's `jam`, checks byte identity
  (`scripts/check_headless_argyll.py`) and the port delta, and writes the stamp.

## DISK HYGIENE: CHROMIQ WORK MUST NOT FILL THE DISK

Basti, 2026-10-01: *"my hard drive used to be filling up significantly from
working on this project and i was not able to completely free it up again. So
i did a fresh install of macos."* The suite already cleans up after itself
(see the sweep in `tests/conftest.py`); everything around it is on us:

* **EVERY SESSION LEAVES THE DISK AS IT FOUND IT, EXCEPT FOR WHAT BASTI KEEPS.**
  Basti, 2026-10-02: *"make sure to leave no unneccessary files on my hard
  drive ... when i asked you to clean up after a session you never managed to
  free up all the space you filled"*, and: *"never delete any personal data -
  only what you added in a session that is considered not needed"*. So:
  * the SessionStart hook (`.claude/settings.local.json`) saves a disk
    baseline; the SessionEnd hook runs `scripts/session_cleanup.py --yes`,
    which deletes ONLY our own tooling's leftovers (chromiq-* and pytest temp,
    driver sandboxes, merged clean agent worktrees, the ending session's own
    scratch) and reports the change since the baseline. It keeps anything
    changed in the last 30 minutes or held open by a live process (another
    session's RUNNING test run lives in a `chromiq-run-*` folder) and lists
    it as "in use, kept";
  * its guard `is_ours` refuses any path outside those roots and names, even
    if a bug listed it (`tests/test_session_cleanup_never_touches_personal_
    data.py`). Never widen it to build/, dist/, /cores, the Desktop, ~/ChromIQ,
    the Trash or snapshots: those can be Basti's, and are only REPORTED;
  * before telling Basti a session is finished, run
    `python3 scripts/session_cleanup.py` (dry run) and then `--yes`, and give
    him the `--since-baseline` line in the final report. Do not wait for the
    hook to discover what a session left;
  * put scratch inside the session's scratchpad or report folder, never as new
    folders elsewhere, so it is either cleaned or visibly kept.
* **A TEST RUN KEEPS ITS TEMP FOLDERS IN ONE PLACE.** `tests/conftest.py::
  _enter_the_run_temp` points `tempfile` at a `chromiq-run-*` folder per run,
  removed when the run is green and kept (and named) when it is red. Before
  it (2026-10-02) each gate left ~1.3 GB of loose `chromiq-*` folders for an
  hour. A cache that must outlive a run goes through `_REAL_TEMP`
  (`CHROMIQ_SUITE_REAL_TMP`), never `tempfile.gettempdir()`. The folder is
  named `chromiq-run-<controller pid>-*`, and the start-up sweep of stale
  temp folders skips one whose pytest is alive, anything changed at any depth
  in the last 30 minutes, and anything a live process holds open: by the top
  folder's date alone it once deleted another session's running 3.27 GB run
  folder (review D, beta 12; `tests/test_temp_cleanup.py`).
  A modification date in the FUTURE (tests date fixtures ahead) counts by
  the inode's change time instead, which `os.utime` cannot move: before
  4.3.11 a file dated a few hours ahead made a dead red-run folder "changed
  0 min ago" on every sweep, and 7.4 GB were removed by hand on 2026-10-21
  (`session_cleanup.change_time`, `conftest._change_time`).
* `python3 scripts/disk_report.py` lists every place ChromIQ work writes to,
  with sizes and what is safe to remove; `--check` fails below 100 GB free or
  above 25 GB held. The monitor runs it every cycle (MONITOR.md step 2c).
* Drivers and agents put sandboxes, copied projects and screenshots INSIDE the
  session's report folder on the Desktop (or the session scratchpad), never as
  loose folders in `/tmp` or `$TMPDIR`, and delete their copied projects when
  the round is over. Screenshots are evidence and stay.
* A worktree is removed (`git worktree remove`) as soon as its branch is
  merged; old PyInstaller `build/` and `dist/` output is not kept beyond the
  last release.
* Deleted files can stay on disk in APFS local snapshots until macOS purges
  them, which is the likely reason freed space did not come back.
  `disk_report.py` shows them; `tmutil thinlocalsnapshots / 999999999999 4`
  asks macOS to purge.

## ON SCREEN IS THE DEFAULT. OFFSCREEN IS A FAILURE TO BE REPORTED.

**Every check for a regression, and every piece of proof, is produced by driving
the REAL app in a REAL window.** Basti, 2026-09-11: *"why is it seemingly so
hard to understand that i want you to run the app on screen when check for
regressions or should leave proof? we established that this is always the better
way to do it and yet if i don't explicitly tell you every time you and the
agents are doing offscreen tests"*.

He is right, and this is here so it stops depending on anyone remembering to say
it again. It applies to this file's reader and to every agent briefed from it.

* **Do not ask permission and do not offer offscreen as an equal option.** Open
  a window.
* `QT_QPA_PLATFORM=offscreen` belongs to the TEST SUITE, which is a different
  thing from driving the app. Setting it in a driver is not a neutral choice: a
  `widget.grab()` render is not a screenshot, it cannot show compositing,
  stacking, a popup, a native dialog, or anything the window server does, and
  several findings on this project turned out to be artefacts of exactly that.
* If a window genuinely cannot be opened, that is a **finding to report at the
  top of your result**, with what you measured, not a detail in a methods
  section and never a silent fallback. Say which mode you used, every time.
* Ten rounds in a row reported the window server "refusing windows"; two later
  agents measured it again and got real windows on the first try. **Measure it
  yourself before believing any such claim, including one in this file.**
* **Screen Recording IS granted** (Basti, 2026-09-11), so `screencapture` gives
  a real picture of a real window. Check it rather than assume, with
  `CGPreflightScreenCaptureAccess()`, and capture the window rather than
  `widget.grab()` it. Before the grant, `screencapture -l` answered *"could not
  create image from window"* and `-R` returned wallpaper, and one round kept
  three wallpaper files named `BLOCKED-CAPTURE-*` rather than pass them off as
  evidence. That was the right call and it is no longer necessary.
* **A LOCKED SCREEN IS NOT A BLOCKER ON THIS MACHINE. WAKE IT.** Basti,
  2026-09-13: *"my screen never needs a password to be unlocked"*, asked after
  a round spent a morning writing "the screen is locked, so there are no
  photographs". `CGSSessionScreenIsLocked` really was 1, and the round was
  still wrong: on a session with no password on the lock, asserting user
  activity clears it. `scripts/onscreen_capture.py::wake_the_screen` does that
  (`caffeinate -u`, then re-ask), and `capture_window` now calls it before
  refusing anything. Proved by putting the machine back into that exact state
  with `pmset displaysleepnow`, watching the flag go to 1, and watching the
  helper clear it unaided. **Only report a lock as a blocker after the wake has
  failed**, which means a password really is wanted.
  * This is also the honest answer to "why can you unlock it sometimes and not
    others": nobody ever unlocked anything. Earlier rounds woke a display that
    happened to be asleep and it looked like an unlock. The variable was the
    agent's behaviour, not the machine's.
* **A WINDOW DOES NOT HAVE TO BE IN FRONT TO BE PHOTOGRAPHED.** `screencapture
  -R` copies a RECTANGLE of the screen, so whatever is stacked above the window
  is what comes out, and `win.raise_()` cannot fix it: a process macOS never
  activated cannot bring itself to the front. Measured the same day, with the
  screen unlocked: every capture came back 0 % different from the same
  rectangle with the window hidden, because the app sat behind the terminal
  that launched it. `NSRunningApplication.activateWithOptions_` does not help
  either: it returns True and `isActive` stays False, because macOS 15 does not
  let a process take focus.
  * **AND `screencapture -l` DOES NOT WORK EITHER, WHILE THE API BEHIND IT
    DOES.** The CLI exits 1 with *"could not create image from window"*, which
    is the same string the bullet above blames on the missing permission grant
    and which survives the grant, so that attribution was wrong.
    `CGWindowListCreateImage(..., kCGWindowListOptionIncludingWindow, wid, ...)`
    returns the window's own buffer: measured 2026-09-13, a 700x528 picture
    with the title bar in it, taken while the window was on another Space and
    while the CLI refused. `capture_window` uses that first
    (`window_id_for` finds the id via pyobjc). The rectangle, with its
    hide/show proof, is an explicit opt-in (`allow_hide=True`) since 4.3.11
    and never raises or activates anything: by default a failed window-id
    capture is reported as a failed capture.
  * `tests/test_a_driver_photographs_the_window_not_the_screen.py` is what
    makes this stick: a driver that aims `screencapture -R` or `-l` at a window
    itself fails the suite, and so does a helper that reaches for the screen
    before the window or reports a lock before waking it.

* **A DRIVER BUILDS ITS QAPPLICATION LIKE THE APP DOES, OR MACOS 27 KILLS IT
  AT THE FIRST QUESTION.** Measured 2026-10-02 on macOS 27.0.1: under a German
  number locale a native `QMessageBox` aborts the process (SIGTRAP, CoreUI
  `targetSizeInPoints` assertion), 5 of 5. The app is protected twice: its
  stylesheet keeps Qt off the native box, and `core/numeric_locale.py` pins
  `LC_NUMERIC` to "C" right after `QApplication()`. A bare driver has neither.
  Use `scripts/capture_screens.build_app`, or call `pin_c_numeric_locale()`
  right after constructing the QApplication. And start a `PopupWatchdog`
  (`scripts/onscreen_capture.py`) so an unscripted question never hangs the
  run.
* **A DRIVE ALWAYS ENDS, WITH NOTHING LEFT ON BASTI'S SCREEN (4.3.11).**
  On 2026-10-23 four drivers left a ChromIQ window hanging on his screen, each
  fixed only in its own script. The shared harness now does it for every
  driver, so build on `scripts/userdrive.Drive` (or at least
  `capture_screens.build_app` + `PopupWatchdog`) and do not re-invent it:
  * a script that RAISES ends the run: traceback in the notes, every open
    window photographed and closed, `Drive.run` returns **2**;
  * every drive has a HARD TIME LIMIT, `Drive(..., time_limit_s=)` or
    `CHROMIQ_DRIVE_TIME_LIMIT`, default **600 s**: open windows photographed
    (`zz-at-end-*.png`), run ended, **3**. A thread ends the process 90 s
    later if the GUI thread is wedged;
  * the run ends with `app.exit()`, never `app.quit()`: Qt 6's quit asks every
    window to close and gives up if one refuses, which is how windows stayed;
  * `Drive` starts a `PopupWatchdog` (`d.dog`) before the main window. A
    question is dismissed after 15 s (1.5 s for a bare `PopupWatchdog`); a WORKING window (Preferences, the
    report window) the driver has not claimed after **20 s**.
    `d.top_dialog()` claims what it returns; `dog.claim(w)` and
    `dog.expect_window(regex)` do it by hand. Closing is Escape / the box's
    Escape answer / `reject()`, never an Accept, Yes or Destructive button,
    and a window that refuses (it asks first and gets Cancel) is ended with
    `done(Rejected)`, which skips its own reject(): in the sandboxed driven
    app that may discard unsaved readings and leave the replay instrument held.
    `policy="report"` is the explicit opt-in that leaves
    windows open. Only the newest running watchdog acts, so a driver's own
    one takes over from `d.dog`;
  * an exception in an APP slot is logged as in `main()` (no abort) and turns
    the verdict into **4** (`capture_screens.UNCAUGHT`);
  * `build_app` blocks every opener of ANOTHER app (`QDesktopServices.openUrl`,
    `webbrowser`, `os.system("open …")`, `os.startfile`): the URL is recorded
    in the log, in `onscreen_capture.EXTERNAL_OPENS` and in the drive's
    `opened-elsewhere.txt`. `CHROMIQ_DRIVER_ALLOW_EXTERNAL_APPS=1` only when
    a scenario truly needs Preview or the browser;
  * `build_app` points every Install button at a sandbox folder
    (`CHROMIQ_ICC_INSTALL_DIR`, `CHROMIQ_DCP_INSTALL_DIR`) and a driven app
    refuses any write into the real ColorSync / Camera Raw folders
    (`core/platform_paths.refuse_real_install`; opt-out
    `CHROMIQ_DRIVER_ALLOW_REAL_INSTALL=1`);
  * buttons are named in ENGLISH in every language: `d.answer("Cancel")`,
    `d.click(w, "Save")`, `onscreen_capture.find_button` match `tr()` of the
    label and Qt's own translation of a standard button.
  `tests/test_a_driver_always_ends.py` pins all of it.
* **BASTI'S DISPLAY GOES TO SLEEP AFTER A WHILE (2026-10-02).** A sleeping
  display is not a locked session, but a window on it can photograph as an
  empty buffer. `capture_window` wakes it first (`wake_the_display`,
  `caffeinate -u`) and every driver holds `keep_display_awake()` (built into
  `capture_screens.build_app`): `caffeinate -d -w <driver pid>`, which ends by
  itself with the driver, so his sleep setting works the rest of the time.
  Never leave a display or system assertion running after a run.
* **A DRIVER NEVER TAKES THE KEYBOARD FROM BASTI.** Basti, 2026-10-02:
  *"when i am typing here and you bring the chromiq windows to the front i am
  sometimes still typing while you make another window get focus"*. His
  keystrokes landed in a window under test. `capture_window` no longer raises
  or activates anything for the window-id capture (it works behind other
  windows), so do not call `raise_()`/`activateWindow()` before photographing.
  And use `onscreen_capture.FocusGiveBack` (built into
  `capture_screens.build_app`): `remember()` before the QApplication,
  `install(app)` after it, `give_back()` after showing the main window.
  Measured 3/3 on screen (J_focus): the terminal keeps the keyboard except
  for a 100 ms blink when the app raises itself. What did NOT work, so nobody
  retries it: `WA_ShowWithoutActivating`, `AA_PluginApplication`, the
  Accessory policy (all still took focus), the Prohibited policy (the window
  is then never on screen), and handing focus back from a background thread
  (refused; macOS gave it to Finder).
* **A SCRATCH FILE NAMED LIKE A STDLIB MODULE BREAKS EVERY SCRIPT BESIDE IT.**
  A probe called `bisect.py` in a report folder shadowed Python's `bisect`, so
  the app failed to import next to it and a batch of runs measured nothing.
  Name scratch files after what they test, and log every run you count.

The sandbox rules in the next section are how you do this SAFELY. They are not
an alternative to doing it.

## Driving the app on screen — sandbox the settings FIRST

```bash
export CHROMIQ_SETTINGS_FILE=/tmp/chromiq-driver.ini   # then run the app/driver
```

**A script that drives ChromIQ on screen builds a real `AppSettings`, which is
the real preferences store.** Setting an output path — or merely resizing the
window — writes into the settings the user works with every day. Set
`CHROMIQ_SETTINGS_FILE` and the app physically cannot reach the real store;
unset, nothing changes (`core/settings.py`, `tests/test_settings_can_be_sandboxed.py`).

**Backing the plist up first is NOT enough, and this is the part that cost a
day.** One driver left `custom_output_path` pointing at a temp folder that was
later swept. ChromIQ then looked for every project in a directory that no
longer existed and quietly found none — which reached the owner as "the
already-exists line has stopped appearing", nowhere near the cause. Three
separate runs afterwards reported "no drift" by comparing the plist against a
backup **that already contained the bad value**.

So when a run is over, do not check that the file matches your backup. Check the
VALUE:

```bash
defaults read com.chromiq.ChromIQ custom_output_path   # must be the user's, or unset
```

## Build distributable

```bash
source .venv/bin/activate
pip install pyinstaller
pyinstaller ChromIQ.spec
# Result: dist/ChromIQ.app
```

## Architecture

ChromIQ is a PyQt6 GUI for RGB printer ICC profiling with ArgyllCMS 3.5.0.

**Workflow**: `targen → printtarg → [print] → chartread → colprof`

### Module map

| Directory | Purpose |
|-----------|---------|
| `core/` | Settings, ArgyllRunner (QProcess), FileManager, logging, resource_path |
| `data/` | Patch capacity database, parameters.yaml (all CLI flags + tooltips) |
| `ui/` | All Qt widgets — main window, 4 tabs, shared TIFF preview, settings dialog |
| `workflow/` | Business logic — chart creation, PS generation, CUPS printing, measure, profile |

### Data flow

`parameters.yaml` → `ParameterWidget` rows in panels → `workflow/*.py` builds CLI args
→ `ArgyllRunner.run()` → `QProcess` → line_received signal → LogWidget + stripe detection

### Working-folder layout (Project / Run)

Every project is a folder under `~/ChromIQ/<target-name>/` owned by the
`Project` / `Run` / `Calibration` classes in `core/file_manager.py`:

```
<target-name>/             # = sanitised project name (spaces → hyphens)
  project.json             # manifest: schema_version (2), current_run, runs[]
  cal/                     # optional, shared across runs
    <target-name>-cal.*    # cal.ti1/.ti2/.ti3/.cal/.icc/_NN.tif
    exports/               # the cal chart's hand-off sidecars
  exports/                 # Tools-menu i1Profiler exports (project-wide)
  runs/run1/, run2/, …     # one folder per profile build
    <target-name>.*        # chart.ti1/.ti2/.cht/.ps/.channels.json + _NN.tif
    <target-name>.ti3      # the measurement (chartread output; averaged result reuses this stem)
    <target-name>.confirmed.json  # #182 K4: patches a re-read confirmed (yellow), valid only for the .ti3 whose sha256 it holds; -verify.confirmed.json beside a dated verification
    <target-name>.icc      # the profile (colprof output)
    reads/readN.ti3        # role-named, only when averaging is used
    reports/               # #127: Quality_Check_N/Refine_Strips + report_*.json
    exports/               # #127: -colours.txt + -i1profiler.txt/.pxf sidecars
    cache/                 # #127: tool intermediates (scanin working copies, diags) — always safe to delete
    preconditioning.ti3/.icc   # role-named, seeded by Project.new_run when refining
    merged.ti3/.icc        # role-named, build-time refinement-merge outputs
    calibrated.icc         # role-named, applycal output
    meta.json
```

Projects written before #127 (schema_version 1, everything flat in the run
folder) are migrated in place by `Project.load` — see the Migration section
of `docs/dev_folder_layout.md`.

**The chart's own files carry the sanitised project name as their stem**
(so printtarg stamps it on the printed sheet, the ICC is self-identifying,
Finder shows it). Derived/intermediate files (`reads/readN.ti3`,
`preconditioning.*`, `merged.*`, `calibrated.icc`) stay role-named — they
never go on paper. **The per-run folder still removes the need for any
prefix/suffix state encoding**, so the `pre_`/`cal_` prefixes and the
`_readN`/`_average`/`_merged` suffixes are gone. File stems follow
ArgyllCMS's natural coupling (`<name>.ti2` → `<name>.ti3` → `<name>.icc`),
so no post-tool renames are needed.

**All path construction goes through `Project` / `Run` / `Calibration`.**
Adding a new artefact = add a property/method to `Run`, never a stem pattern
elsewhere. `FileManager.project()` returns the current target's project;
`Run.for_dir(dir)` gives a project-less Run for path ops on a known folder.
Cross-run isolation makes the old "averaging reads double-counted into a
refinement merge" bug impossible by construction. See
`docs/dev_folder_layout.md`.

### Key patterns

**ArgyllRunner** is a singleton `QObject` injected into all workflow classes.
Only one process runs at a time — `is_running` guard checked before each operation.

**resource_path()** in `core/resource_path.py` resolves asset paths for both
development and PyInstaller frozen bundles.

**parameters.yaml** drives `ParameterWidget` creation automatically — add a new
parameter there and it appears in the UI without code changes.

**Patch capacity DB** in `data/patch_db.py` — empirical values from Argyll 3.1/3.5
measured with `printtarg -i<instr> -p<paper> -t300 -L`.  Unknown combos fall back
to binary search in `workflow/chart_creator.py`.

### Printing pipeline

TIFF → `PostScriptGenerator` (hex RGB, PS Level 2, exact PageSize, no scaling)
→ tempfile → `lp -d <printer> -o raw` — bypasses ColorSync and CUPS filters.

### ArgyllCMS binaries

Default path: `/Applications/Argyll/bin`  
Configurable in Settings dialog. The app shows a statusbar warning if binaries are missing.

### Translations (i18n)

UI language is a Settings option (restart-to-apply). `core/i18n.py` provides
`tr("English text")` — a plain string-catalog lookup against
`data/i18n/<code>.json` (key = exact English source string, miss = English).
`data/parameters.yaml` is translated separately by a
`data/i18n/parameters.<code>.yaml` overlay merged in `translate_parameters()`.

Rules when touching UI code:
- Wrap every new user-facing literal in `tr()`; runtime values use
  `tr("… {name} …").format(name=…)` (placeholders are part of the key).
- Count-bearing messages get explicit singular/plural variants, never `(s)`.
- **No em dash (—) in new or modified user-facing text.** It is one of the
  clearest tells of machine-written prose, and a comma, a colon, a full stop or
  brackets almost always read better anyway. The 1,225 strings that carried one
  before this rule (2026-09-06) are frozen in `tests/data/em_dash_baseline.json`
  and are NOT to be swept; but a string you touch for any reason stops matching
  the baseline, so clean its dash while you are in there.
  `tests/test_no_new_em_dash_in_user_facing_text.py` enforces it over `tr()`
  literals, `data/parameters.yaml` and the §M catalogue, and separately refuses
  a translation that adds an em dash its English source does not have. The en
  dash (–) is deliberately untouched: it is the correct dash in German and
  Norwegian. If one is genuinely unavoidable, put the string in
  `tests/data/em_dash_allowed.json` with a real reason. Never add it to the
  baseline, which only shrinks: `python scripts/em_dash_check.py --report`
  says where it stands, `--prune` tidies it.
- After string changes run `python scripts/i18n_extract.py --missing de`
  and add the German translations — `tests/test_i18n.py` fails CI on missing
  keys, stale keys, placeholder mismatches, and over-long short labels.
- Adding a language = new `data/i18n/<code>.json` (with `@language_name`)
  + `parameters.<code>.yaml`; the Settings combobox discovers it automatically.
  `python scripts/i18n_agent/new_language.py <code> "<English>" "<Native>"`
  prints a complete, self-validating translation-agent prompt (style contract,
  hard rules, validation commands). Partial work staged in
  `data/i18n/staging/<code>.partial.json` is picked up automatically.

### Adding a parameter

1. Add entry to `data/parameters.yaml` with `tool`, `flag`, `type`, `default`, `tooltip_title`, `tooltip_body`.
2. Set `no_space: true` if value must be appended directly to flag (e.g. `-il` not `-i l`).
3. Set `expert_only: true` to hide in collapsed "Expert" section.
4. No code changes needed — `ParameterWidget` picks it up automatically.

### Adding a built-in (non-deletable) Create Chart preset

The Create Chart → Manual **Presets** dropdown can host hard-coded presets that
the user can't delete (e.g. "TC9.18 by Pharmacist", which loads a bundled `.ti1`
and runs printtarg only). The full mechanism, file/function map, gotchas, and a
step-by-step recipe are in **`docs/dev_builtin_presets.md`** — read it before
adding another.

### Adding a measuring instrument

Adding or changing an instrument (or an instrument feature): read
**`docs/adding_an_instrument.md`** first, then work through its strict
companion **`docs/adding_an_instrument_checklist.md`** stage by stage. The
guide says why: find the facts and note their source, design the chart from
what the instrument physically needs with ChromIQ's own layout engine, keep
the options open (safe defaults; unavailable only when meaningless or
unbuildable; everything saved as defaults, in presets and per target), every
run type, a Preferences > Beta switch whose "off" changes nothing (four test
nets and a file comparison), old saves building as they were built, and the
hardware rules. The checklist says where and how each step is checked.
Contributors' agents start from `AGENTS.md` and
`docs/adding_an_instrument_agent_prompt.md`.

### The design specifications are binding

`docs/design/` holds the agreed specifications for #130. Knut's rule
(2026-08-06):

> *"These must always be consulted on changing code so that behaviour defined is
> not violated. And if faults are found that do not match with the specification
> [it] must be reviewed and approved."*

Two obligations, and the second is the one that is easy to get wrong:

1. **Before changing code in an area a specification covers, read that
   specification.** Not the memory of it — Knut edits his posts and the
   documents are updated from them, so a remembered version is a stale one.
2. **A fault that contradicts the specification is not simply fixed.** Report
   it, say which rule it breaks, and get the change reviewed and approved
   before implementing it. "The code disagrees with the spec, so I corrected
   the code" is only right when the spec is right; when the *spec* is what
   needs to change, that is Knut's call, not ours.

| Document | Covers |
|---|---|
| `unified_measurement_management.md` | the life of a measurement: endings, `.ti3` states, the §M message catalogue |
| `per_run_description.md` | the description / notes fields, `-D`, and the run lifecycle |
| `measurement_exit_strategy.md` | every window that can end a measurement, and the key each button sends |
| `per_target_settings.md` | which settings belong to a target, and when they are loaded and written |
| `per_target_settings_test_plan.md` | how that is proved — on-screen, every parameter, both states |
| `measurement_window_sounds.md` | which sound each measurement window plays, and when |
| `calibration_run_type.md` | calibration as a run type |
| `tool_availability.md` | which Tools apply to which run-type/profile-run selection, and where each may write (**DRAFT — awaiting confirmation**) |
| `verification_printing_and_target.md` | printing a verification chart through its profile, and #133's profile-tailored target — condition→action tables mapped to code (**DRAFT — awaiting confirmation**) |
| `measurement_report_limits.md` | the Measurement Report's limit sets (#182): rows, the five verdict words, where a run's set lives and when it may change, report types per run type, report folders and the report list, evenness, the trend graphs; every ruling since beta 34 indexed at the top (**the sections on Knut's confirmation list were CONFIRMED by him on 2026-09-23, #182 5794311113; older blocks and the §20 gaps still await confirmation**) |
| `i1io_table_support.md` | the X-Rite i1iO table Beta's preparation step: the option and its consent window, the i1iO chart for row scanning, its file tags, the Measure tab's notice (**awaiting confirmation**) |
| `isis_chart_support.md` | the X-Rite i1iSis chart Beta: the option, the removed old entry and its guard, the chart laid out as i1Profiler does, the cut rule, the .txf and order file, the Measure tab's window (**awaiting confirmation**) |
| `barbieri_chart_support.md` | the Barbieri Spectro 100xy chart Beta: the option, the entry, the grid with its marks and check patches, the Spectro32 and Gateway numbers, the ready-made sizes, Start's steps (**awaiting confirmation**) |
| `chart_load_and_generate_paths.md` | every path that shows a stored chart and every path that builds a new one (#182), measured by driving the app; the chart-file import rule, and the two ways of laying a chart out again (**DRAFT, awaiting confirmation**) |
| `i1pro2_dual_scan.md` | the X-Rite i1Pro 2 dual scan (M0, M1 and M2 from a lamp pass and a UV pass): the calculation and its factor, the stored form, the instrument's commands, the hand measurement and the i1iO 2 table's dual rows and patches, built from recordings and never run on a real instrument (**DRAFT, awaiting confirmation**) |
| `black_and_white_mode.md` | the printer's own black and white mode Beta: the option, the charts and their mark, the held Route, the black and white profile and its calculation, the corrected copies of pictures and their window (**awaiting confirmation**) |

New user-facing message text is governed by §M of
`unified_measurement_management.md`: it goes to §M-PROPOSED, listed there until
it is approved, AND IT IS SHOWN IN THE APP, translated, from the beta that
proposes it. Knut, 2026-10-14 (#182 6166519230):

> *"You keep hiding changed messages in new releases. This is not the right
> way ... You must always release the suggested text. We can approve the text
> after as usual, and if it is accepted no new beta is required for the sake
> of the text."*

So never hold a text back behind `approved`, a flag, or the log: `approved` is
the review state of the wording, not a switch, and nothing outside
`workflow/measurement_messages.py` reads it.
`tests/test_message_catalogue.py` keeps §M and the catalogue in step;
`tests/test_a_proposed_text_is_shown.py` fails on any approval gate in code.

**Only CONFIRMED behaviour may be written into a specification.** Knut,
2026-08-08:

> *"only the behavior that you confirm as correct, after bugs are confirmed
> fixed, should be written into the design specification. Otherwise the
> specification looses its value with lots of trash Claude thinks is correct
> behavior."*

The gate is **a human's confirmation, not your own on-screen run**. A driver
proves what the app *does*; only Knut or Sebastian can say that what it does is
what it *should* do. So behaviour you have verified but nobody has confirmed
goes into an **`⏳ Awaiting confirmation`** section carrying
`**Confirmed by:** *nobody yet.*`, and is promoted to `Confirmed behaviour`
with a `**Confirmed by:** <name>, <date>` line only after they say so.
`tests/test_design_specs_are_binding.py` fails on a "Confirmed" section that
names nobody — because this rule was broken within an hour of being agreed.

MONITOR MODE: before every monitor cycle and after any context
 compaction, re-read MONITOR.md in full and follow it.
