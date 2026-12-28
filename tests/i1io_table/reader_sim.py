"""A simulated ChromIQ helper for the table job's reading (test support, not shipped).

``HelperSim`` stands in for the helper PROCESS, not for the reader module: its ``proc_class()``
replaces ``reader._Proc`` while a ``reader.SpotReader`` is built, so the job's readings go
through the app's own ``SpotReader`` code (open, goto, read, finish, close) and every start is
recorded with its exact arguments. It speaks the helper's JSON events as
``native/chartread_helper`` emits them (instrument, cal_required, cal_done, spot_ready,
patch_read, unread_confirm, saved, error), on the table simulator's clock, and reads whatever
stands under the simulated sensor. Like ArgyllCMS (ENABLE_NONVCAL) a calibration made by one
reader is found by the next. It writes the row's .ti3 as chartread does: after every reading
(the autosave, "saved") and when told "done". At its prompts outside the patch menu (a
calibration request, a failed reading, a stop at a patch) it takes keys as the real helper does
(``send``); ``killed`` lists every helper the reader had to end by force.

Faults (``HelperSim(faults=...)``):
  open        no_instrument / busy / wrong_model / no_model / dies / silent / cal_fails /
              cal_other_cond, for every reader or only the reader number ``open_at``
  read        {n: kind}: the n-th reading of the whole sitting (1-based); kinds: error, coms,
              implausible, no_values, other_loc, dies, dies_unsaved (reported, then the
              helper ends before its autosave), slow, cal_required
  read_loc    {loc: kind}: every reading of that patch (a patch that always fails)
  read_once   {loc: kind}: the first reading of that patch only
  read_twice  {loc: kind}: the first TWO readings of that patch (4.3.53: a patch row whose
              reading failed is read once more by itself, so a failure the person is asked
              about needs a patch that fails in the re-read too)
  read        a kind ending in "_twice" ({n: "dies_twice"}): the n-th reading fails with that
              kind AND the next reading of the same patch (the row's re-read by itself)
  read_s      seconds of the simulator's clock per reading (default 0.9)
  vivid       {loc: xyz}: that patch reads this XYZ (a strong colour). As the real helper,
              without -S a reading HOLD_DE or more from the row chart's expected XYZ does not
              move on (the job then sends a goto)
  no_write_at ({reader index, ...}): that reader cannot write its M1 / M2 from its
              ``no_write_after``-th reading on (default 1): it says so once, as the real helper
The tester's own simulator objects (part C 0.6.0's CSimTable) work here unchanged.
"""
from __future__ import annotations

import collections
import json
import math
import random
from pathlib import Path

from core.cgats_row import split_row

WAVELENGTHS = list(range(380, 731, 10))


#: final fix round, S-1: the table's white tile under the opening while the arm is at rest
#: (Y below 300 units), as on the real table: 88 % in every band (the volunteer's table read
#: Y 89.78 there with a white made on the instrument's own tile)
REST_TILE = 0.88


def spectrum_at(x: float, y: float) -> "list[float]":
    """A smooth spectrum per 8.7 mm cell (0..1), the same rule as the strip simulator's; the
    table's white tile at rest."""
    if y < 300:
        return [REST_TILE] * 36
    cx, cy = round(x / 87.0), round(y / 87.0)
    r = random.Random(cx * 10007 + cy)
    base = [r.uniform(0.05, 0.9) for _ in range(4)]
    out = []
    for w in range(36):
        t = w / 35 * 3
        i = min(int(t), 2)
        f = t - i
        out.append(base[i] * (1 - f) + base[i + 1] * f)
    return out


def _dual_head(lines, args) -> "list[str]":
    """The header keywords the helper writes into every file of a dual measurement."""
    head = ['KEYWORD "CHROMIQ_DUAL_SCAN"', 'CHROMIQ_DUAL_SCAN "i1pro2"',
            'KEYWORD "CHROMIQ_DUAL_SCALE"', f'CHROMIQ_DUAL_SCALE "{args.get("--dual-scale", "")}"',
            'KEYWORD "CHROMIQ_DUAL_SCALE_SOURCE"',
            f'CHROMIQ_DUAL_SCALE_SOURCE "{args.get("--dual-scale-source", "")}"',
            'KEYWORD "CHROMIQ_DUAL_WHITE"', f'CHROMIQ_DUAL_WHITE "{args.get("--dual-white", "")}"',
            'KEYWORD "CHROMIQ_DUAL_CHOSEN"',
            f'CHROMIQ_DUAL_CHOSEN "{args.get("--dual-chosen", "")}"']
    return list(lines[:1]) + head + list(lines[1:])


def _read_ti2(path: Path) -> "list[tuple[str, str]]":
    out = []
    mode = None
    for ln in path.read_text(encoding="ascii").splitlines():
        s = ln.strip()
        if s == "BEGIN_DATA":
            mode = "d"
            continue
        if s == "END_DATA":
            mode = None
            continue
        if mode == "d" and s:
            # 4.3.94 (crismi2, #129): as the helper's CGATS reader, a quoted patch name is ONE
            # field ("0 22"); a plain split() here hid that the app lost such charts
            parts = split_row(s)
            out.append((parts[0], parts[1].strip('"')))
    return out


#: the helper's sanity check after a spot reading (chromiq_chartread.c, WERR_TH): without -S a
#: reading at least this far (dE*ab, D50) from the patch's expected XYZ does not move on
HOLD_DE = 95.0


def _lab_d50(xyz) -> "tuple[float, float, float]":
    def f(t):
        return t ** (1 / 3) if t > 216 / 24389 else (24389 / 27 * t + 16) / 116
    fx, fy, fz = (f(v / w) for v, w in zip(xyz, (96.42, 100.0, 82.49)))
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


class HelperSim:
    def __init__(self, sim, faults=None, reader_module=None):
        """*reader_module*: whose ``_Proc`` this helper stands in for and whose ReaderFailed it
        raises (the app's ``workflow.i1io.table.reader``; tester 0.6.0's ``i1io_reader`` for
        the wire capture)."""
        if reader_module is None:
            from workflow.i1io.table import reader as reader_module
        self.rd = reader_module
        self.sim = sim
        self.faults = dict(faults or {})
        #: 4.3.122: the instrument in the simulated arm: "i1pro2", or "i1pro" (Rev A to D: its
        #: own name, GMDI, a "first_i1pro" event, no wavelength event)
        self.instrument = "i1pro2"
        #: a changed instrument: {reader number: "i1pro" / "i1pro2"} from that reader on
        self.instrument_from: "dict[int, str]" = {}
        self.started: "list[list[str]]" = []
        self.charts: "list[str]" = []
        self.calibrated = False
        self.calibrations = 0
        self.reads = 0
        self.holds = 0              # readings after which the helper did not move on (HOLD_DE)
        self.readings_at: "list[tuple]" = []
        self.procs: "list[FakeHelperProc]" = []
        #: called with the sitting's reading count at every "read" (tests: a stop or a problem
        #: report while a reading is on its way)
        self.on_read = None
        self.failed_once: "set[str]" = set()
        #: 4.3.53: read_twice / "_twice": the patches still owed one more failure
        self.fail_again: "dict[str, str]" = {}
        self.failed_twice: "dict[str, int]" = {}
        #: round B: every button wait started (FakePressProc)
        self.press_procs: "list[FakePressProc]" = []
        #: round B: every table-scan reader started (folders), and the readers themselves
        self.scans: "list[str]" = []
        self.scan_readers: list = []
        self.strip_calibrated = False
        #: the dual scan on the table (2026-11-18): a dual tile kept for the spot white / the
        #: strip white (as the helper keeps it beside ArgyllCMS's calibration file)
        self.spot_dual_kept = False
        #: 4.3.57 (item 34): the --dual-white the kept spot tile was made for
        self.spot_dual_kept_white: "str | None" = None
        self.strip_dual_kept = False
        #: 4.3.46: the chart names of the spot readers that were still running when the reader
        #: gave up on them and ended them by force (the real _Proc.stop's kill)
        #: what a first i1Pro says of itself (before firmware 301: 8.84 ms)
        self.first_firmware, self.first_shortest_ms = 316, 4.716
        self.killed: "list[str]" = []

    def kind_at(self, index: int) -> str:
        """The instrument the reader number *index* finds."""
        kind = self.instrument
        for at in sorted(self.instrument_from):
            if index >= at:
                kind = self.instrument_from[at]
        return kind

    def proc_class(self):
        helper = self

        class _P(FakeHelperProc):
            pass
        _P.helper = helper
        return _P

    def press_factory(self, path: str = "/sim/bin/chromiq-chartread"):
        """Round B: a button-wait factory for the job: the app's own reader.PressWaiter with a
        simulated helper process (FakePressProc) behind it."""
        return _press_factory_for(self, path)

    def scan_factory(self):
        """Round B: a table-scan reader factory for the job: tester 0.6.0's own simulated
        table-scan helper (part_c_sim.FakeScanReader, the strip scan at the recorded pace on the
        table simulator's clock). Like ArgyllCMS, a strip white made by one reader is found by
        the next. Faults: ``HelperSim(faults={"scan": {...}})`` (FakeScanReader's own: no_lamp,
        not_ready, lights_err, dark_fail, fire_unsent, dies_at_fire, cal_fails, no_instrument,
        dead), ``"scan_at": n`` for the n-th scan reader only (4.3.54: or a tuple of n)."""
        from tests.i1io_table import part_c_sim as csim
        helper = self

        def make(folder, log, extra_args=()):
            helper.scans.append(str(folder))
            faults = dict(helper.faults.get("scan") or {})
            at = helper.faults.get("scan_at")
            if at is not None and (len(helper.scans) not in at if isinstance(at, (tuple, list, set))
                                   else at != len(helper.scans)):
                faults = {}
            if helper.strip_calibrated:
                faults["restored"] = True
            dual = "--i1io-table-dual" in tuple(extra_args)
            if helper.strip_dual_kept:
                faults["dual_kept"] = True
            if helper.kind_at(len(helper.started) + 1) == "i1pro":
                r = _FirstI1ProScanReader(helper.sim, str(folder), log, faults, dual=dual)
            else:
                r = _ChartScanReader(helper.sim, str(folder), log, faults, dual=dual)
            r.extra_args = tuple(extra_args)
            r.colour_at = helper.colour_at
            real_cal = r.calibrate

            def calibrate(place, timeout=120.0):
                helper.strip_dual_kept = False
                real_cal(place, timeout)
                helper.strip_calibrated = True
                helper.strip_dual_kept = bool(getattr(r, "dual_kept", False)) and dual
            r.calibrate = calibrate
            helper.scan_readers.append(r)
            return r
        return make

    def colour_at(self, x: float, y: float) -> "list[float]":
        """What the strip reader sees at table point (x, y): the printed sheet, as the spot
        reader sees it at a patch's centre (spectrum_at of the nearest patch centre of the job's
        aligned sheet, within half a patch), paper white elsewhere. Without a job: the strip
        simulator's own cells."""
        job = getattr(self, "job", None)
        if job is None or job.alignment is None:
            from tests.i1io_table import part_c_sim as csim
            return csim._spectrum_at(x, y)
        cache = getattr(self, "_centres", None)
        if cache is None or cache[0] is not job.alignment:
            from workflow.i1io.table import scan as sc
            pts = []
            for st in job.sheet["pages"][job.page]["strips"]:
                for q in st["patches"]:
                    u = sc.sheet_table_mm(job.sheet, q["centre_mm"])
                    try:
                        pts.append(job.alignment.target(u, "patch", run_out_mm=0.5,
                                                        front_y=10 ** 6))
                    except Exception:      # noqa: BLE001 - off the area: not printed here
                        continue
            half = 10.0 * float(job.sheet["patch_mm"][1]) / 2.0
            self._centres = cache = (job.alignment, pts, half)
        _al, pts, half = cache
        best = None
        for c in pts:
            dd = max(abs(c[0] - x), abs(c[1] - y))
            if dd <= half and (best is None or dd < best[0]):
                best = (dd, c)
        if best is None:
            return [0.88] * 36
        return spectrum_at(*best[1])

    def press(self) -> "dict | None":
        """The person presses the instrument's button (the newest button wait hears it)."""
        live = [p for p in self.press_procs if p.alive()]
        return live[-1].press() if live else None

    def factory(self, path: str = "/sim/bin/chromiq-chartread"):
        """A reader factory for the job: the app's own reader.SpotReader with this simulated
        helper process behind it."""
        rd = self.rd

        def make(folder, name, patches, calibrate, extra_args, log):
            orig = rd._Proc
            rd._Proc = self.proc_class()
            try:
                return rd.SpotReader(Path(path), folder, name, patches, log, calibrate,
                                     extra_args=tuple(extra_args))
            finally:
                rd._Proc = orig
        return make


def _chart_scan_reader():
    from tests.i1io_table import part_c_sim as csim

    class ChartScanReader(csim.FakeScanReader):
        """part_c_sim's table-scan reader, reading the job's printed sheet (HelperSim.colour_at)
        instead of the strip simulator's own cells; everything else (timing, lamp, faults) is
        the tester's simulator unchanged."""
        colour_at = None

        def _stream(self, name, n, p, which=None):
            orig = csim._spectrum_at
            if self.colour_at is not None:
                csim._spectrum_at = self.colour_at
            try:
                return super()._stream(name, n, p, which)
            finally:
                csim._spectrum_at = orig
    return ChartScanReader


def _first_i1pro_scan_reader():
    from tests.i1io_table import part_c_sim as csim

    class FirstI1ProScanReader(_chart_scan_reader()):
        """4.3.122: the same with a first i1Pro (Rev A to D): its name, its integration time
        (4.716 ms), its longer lamp wait, no wavelength event, no lights. What nobody knows of
        the real one are its faults: "starts_later_s" (the arm sets off that much after where an
        i1Pro 2's lamp starts it), "runs_at" (the arm runs that share of the speed the table
        says), "lamp_starts_nothing" (it lights and reads, the table waits on), "int_ms", "cable_out" (the
        table's cable comes out right after the lamp), "fired_without" (a key its report lacks)."""
        model = "GretagMacbeth i1 Pro"

        def _reading_s(self):
            return float(self.faults.get("int_ms", 4.716)) / 1000.0

        def opened(self, timeout=45.0):
            super().opened(timeout)
            return {"event": "tscan_instrument", "model": self.model}

        def wavelength(self, timeout=0.0):
            return None

        def arm(self, n, wait_ms=3000, pass_=None):
            late = self.last_lamp_off + 1.5 - self.sim.clock
            if late > 0:
                self.sim.clock += late
            ev = super().arm(n, wait_ms, pass_)
            if ev.get("ready"):
                ev.update(int_ms=round(1000.0 * self._reading_s(), 4), lamp_ms=202.8)
            return ev

        def _stream(self, name, n, p, which=None):
            slow = float(self.faults.get("runs_at", 1.0))
            if slow != 1.0:
                p = dict(p, v=p["v"] * slow, T=p["T"] / slow, A=p["A"] / slow)
            if self.faults.get("lamp_starts_nothing"):
                p = dict(p, to=(p["from"][0] + 0.001, p["from"][1]))
            return super()._stream(name, n, p, which)

        def fire(self, n, patches, name):
            keep = csim.READING_S, csim.TABLE_MOTION_START_AFTER_LAMP_S
            later = float(self.faults.get("starts_later_s", 0.0))
            slow = float(self.faults.get("runs_at", 1.0))
            p = self.sim.m2_pending or {}
            longer = (p.get("T", 0) + p.get("A", 0)) / 1000.0 * (1.0 / slow - 1.0)
            csim.READING_S = self._reading_s()
            csim.TABLE_MOTION_START_AFTER_LAMP_S = keep[1] + later
            lamp = self.sim.lamp
            if self.faults.get("lamp_starts_nothing"):
                self.sim.c_faults["lamp_ignored"] = True
            self.sim.lamp = lambda t, **k: lamp(t + later + longer, **k)
            try:
                sent = super().fire(n, patches, name)
            finally:
                csim.READING_S, csim.TABLE_MOTION_START_AFTER_LAMP_S = keep
                del self.sim.lamp
            if self.faults.get("lamp_starts_nothing") and self.fired_event is not None:
                self.fired_event["files"] = self._stream(name, n, self.sim.m2_pending)
            if self.fired_event is not None:
                self.fired_event["ms_lit_data"] = 47 + int(round(1000 * (
                    0.370 + n * self._reading_s())))
                self.fired_event["since_lamp_off_ms"] = 1500
                self.fired_event.pop(self.faults.get("fired_without"), None)
            if self.faults.get("cable_out"):
                self.sim.unplugged = True
            return sent
    return FirstI1ProScanReader


def _FirstI1ProScanReader(*a, **k):
    return _first_i1pro_scan_reader()(*a, **k)


def _ChartScanReader(*a, **k):
    return _chart_scan_reader()(*a, **k)


def _press_factory_for(helper: "HelperSim", path: str):
    rd = helper.rd

    class _P(FakePressProc):
        pass
    _P.helper = helper

    def make(folder, log):
        orig = rd._Proc
        rd._Proc = _P
        try:
            return rd.PressWaiter(Path(path), folder, log)
        finally:
            rd._Proc = orig
    return make


class FakePressProc:
    """The helper's button wait (``--i1io-press-wait``, round B), simulated with the native
    mode's rules (chromiq_presswait.c): a press is reported only while armed and not sooner
    than min_ms after the arm (the simulator's clock), once per arm; disarm, quit. The
    person's thumb is :meth:`press`. Faults (``HelperSim(faults={"press": ...})``):
    ``no_instrument`` / ``wrong_model`` / ``dies`` at the start, ``dies_on_arm``."""
    helper: "HelperSim" = None

    def __init__(self, argv, log, cwd):
        h = self.helper
        self.argv = list(argv)
        self.log = log
        self.events: "list[dict]" = []
        self.q: "collections.deque[dict]" = collections.deque()
        self._alive = True
        self.armed: "str | None" = None
        self.t_arm = 0.0
        self.min_s = 0.4
        self.wait_s = 600.0
        self.sent: "list[dict]" = []
        h.started.append(list(argv))
        h.press_procs.append(self)
        log("INST", "start (simulated helper): " + " ".join(Path(a).name if i == 0 else a
                                                             for i, a in enumerate(argv)))
        fault = h.faults.get("press")
        self._emit({"event": "press_wait_start", "t": 0, "build": "sim +i1io-press-wait"})
        if fault == "dies":
            self._die()
            return
        if fault == "no_instrument":
            self._emit({"event": "error", "kind": "no_instrument", "detail": ""})
            self._die()
            return
        if fault == "wrong_model":
            self._emit({"event": "error", "kind": "press_instrument", "detail": "neither an i1Pro 2 nor a first i1Pro"})
            self._die()
            return
        self._emit({"event": "press_wait_ready", "t": 0, "model": "GretagMacbeth i1 Pro"
                    if h.kind_at(len(h.started)) == "i1pro" else "X-Rite i1 Pro 2"})

    def _now(self) -> float:
        return float(self.helper.sim.clock)

    def _emit(self, ev: dict) -> None:
        self.events.append(ev)
        self.q.append(ev)
        self.log("INST", json.dumps(ev))

    def _die(self) -> None:
        self._alive = False
        self.q.append({"event": "helper_gone"})

    def press(self) -> "dict | None":
        """The person presses the instrument's button once."""
        if not self._alive:
            return None
        if self.armed is not None and self._now() - self.t_arm >= self.wait_s:
            self._emit({"event": "press_timeout", "id": self.armed})
            self.armed = None
        if self.armed is None:
            ev = {"event": "press_ignored", "why": "not_armed"}
        elif self._now() - self.t_arm < self.min_s:
            ev = {"event": "press_ignored", "why": "too_soon", "id": self.armed}
        else:
            ev = {"event": "press", "id": self.armed,
                  "after_ms": int(1000 * (self._now() - self.t_arm))}
            self.armed = None
        self._emit(ev)
        return ev

    def send(self, obj) -> None:
        ReaderFailed = self.helper.rd.ReaderFailed
        self.sent.append(dict(obj))
        self.log("INST", "cmd " + json.dumps(obj))
        if not self._alive:
            raise ReaderFailed("the reader stopped listening (BrokenPipeError)")
        cmd = obj.get("cmd")
        if cmd == "press_arm":
            if self.helper.faults.get("press") == "dies_on_arm":
                self._die()
                return
            if self.helper.faults.get("press") == "deaf":
                # 4.3.57 (item 32): alive, takes the line, never answers (a helper that hung
                # or never opened the instrument): no press_armed, no press
                return
            self.armed = str(obj.get("id"))
            self.t_arm = self._now()
            self.min_s = int(obj.get("min_ms", 400)) / 1000.0
            self.wait_s = int(obj.get("wait_ms", 600000)) / 1000.0
            self._emit({"event": "press_armed", "id": self.armed})
        elif cmd == "press_disarm":
            self._emit({"event": "press_disarmed", "id": self.armed or "",
                        "was_armed": self.armed is not None})
            self.armed = None
        elif cmd in ("press_quit", "quit"):
            self._emit({"event": "press_wait_end"})
            self._alive = False
            self.q.append({"event": "helper_gone"})
        else:
            self._emit({"event": "press_unknown"})

    def alive(self) -> bool:
        return self._alive

    def wait(self, names, timeout: float):
        while self.q:
            ev = self.q.popleft()
            if ev.get("event") in names or ev.get("event") in ("helper_gone", "error"):
                return ev
        return None

    def poll(self, name):
        while self.q:
            ev = self.q.popleft()
            if ev.get("event") in (name, "helper_gone"):
                return ev
        return None

    def last_event(self, name, timeout=0.0):
        """2026-11-29: as the real _Proc's: the newest event *name* in the list (the queue is
        left as it is); the simulated helper has said everything it will say at once"""
        for ev in reversed(self.events):
            if ev.get("event") == name:
                return ev
        return None

    def stop(self, quit_cmd) -> None:
        if self._alive:
            try:
                self.send(quit_cmd)
            except Exception:      # noqa: BLE001
                pass
        self._alive = False


class FakeHelperProc:
    helper: HelperSim = None

    def __init__(self, argv, log, cwd):
        h = self.helper
        self.argv = list(argv)
        self.log = log
        self.cwd = Path(cwd)
        self.events: "list[dict]" = []
        self.q: "collections.deque[dict]" = collections.deque()
        self._alive = True
        self.index = len(h.started) + 1
        h.started.append(list(argv))
        h.procs.append(self)
        self.name = argv[argv.index("-p") + 1]
        ti2 = self.cwd / f"{self.name}.ti2"
        h.charts.append(ti2.read_text(encoding="ascii"))
        self.patches = _read_ti2(ti2)
        self.no_cal = "-N" in argv
        #: the dual scan patch by patch on the table (--dual-table with the hand dual
        #: scan's --dual-scale ... and --condition-dir)
        #: (a first i1Pro has no UV light: the helper says "conditions", active false, goes on)
        self.dual = "--dual-table" in argv and "--dual-scale" in argv \
            and h.kind_at(len(h.started)) != "i1pro"
        self.conditions_lost = False
        self.dual_args = {k: argv[argv.index(k) + 1] for k in
                          ("--dual-scale", "--dual-scale-source", "--dual-white",
                           "--dual-chosen", "--condition-dir") if k in argv}
        self.no_spectral = "-n" in argv
        self.lab_only = "-l" in argv
        self.lab_too = "-L" in argv
        # chartread -A: N (none set) and A keep the i1Pro 2's native XRGA
        a_val = argv[argv.index("-A") + 1] if "-A" in argv else "A"
        self.kind = h.kind_at(self.index)
        self.first = self.kind == "i1pro"
        a_val = "N" if self.first and "-A" not in argv else a_val
        self.calstd = {"X": "XRDI", "G": "GMDI", "N": "GMDI" if self.first else "XRGA"}.get(
            a_val[:1], "XRGA")
        if h.faults.get("no_calstd"):
            self.calstd = None
        self.read: "dict[str, list]" = {}
        self.at = 0
        self.state = "open"
        log("INST", "start (simulated helper): " + " ".join(Path(a).name if i == 0 else a
                                                             for i, a in enumerate(argv)))
        fault = h.faults.get("open")
        if fault and h.faults.get("open_at") not in (None, self.index):
            fault = None
        self._start(fault)

    # ---- the helper's side -----------------------------------------------------------------
    def _emit(self, ev: dict) -> None:
        self.events.append(ev)
        self.q.append(ev)
        self.log("INST", json.dumps(ev))

    def _die(self) -> None:
        self._alive = False
        self.q.append({"event": "helper_gone"})

    def _start(self, fault) -> None:
        h = self.helper
        if fault == "dies":
            self._die()
            return
        if fault == "silent":
            return
        if fault in ("no_instrument", "busy"):
            self._emit({"event": "error", "kind": "no_instrument",
                        "detail": "Instrument is busy (in use by another program)"
                        if fault == "busy" else ""})
            self._die()
            return
        if fault != "no_model":
            # (4.3.122: the other model is an i1Pro 3; "X-Rite i1 Pro" is one of the names
            # of the first i1Pro, which the table takes since then)
            self._emit({"event": "instrument", "model": "X-Rite i1 Pro 3" if fault ==
                        "wrong_model" else "GretagMacbeth i1 Pro" if self.first
                        else "X-Rite i1 Pro 2", "chart_model": "X-Rite i1 Pro 2"})
            if self.first and fault != "wrong_model" and not h.faults.get("old_helper"):
                self._emit({"event": "first_i1pro", "firmware": self.helper.first_firmware,
                            "cpld": 301, "filter": "none",
                            "shortest_ms": self.helper.first_shortest_ms, "native": "GMDI",
                            "standard": self.calstd or "GMDI"})
            # 2026-11-29: the helper's "wavelength" event right after it (an i1Pro 2): the scale
            # the calibration saved, restored from the file, as on the owner's real rows.
            # Faults: "wl_spot_source" ("factory", or None: not said), for the readers of
            # "wl_spot_at" (indexes; default every row's reader, -N)
            if fault != "wrong_model" and not self.first:
                at = h.faults.get("wl_spot_at")
                src = "file"
                if self.no_cal and (at is None or self.index in at):
                    src = h.faults.get("wl_spot_source", "file")
                if src is not None:
                    factory = src == "factory"
                    self._emit({"event": "wavelength", "when": "open", "source": src,
                                "offset_nm": 0.0 if factory else 1.125,
                                "offset_raw": 0.0 if factory else -0.362,
                                "restore": "identification" if factory else "read",
                                "modes_restored": 0 if factory else 9, "modes_skipped": 0,
                                "age_s": 7})
        self._cal_fault = fault
        if self.dual and self.no_cal:
            # a row's reader takes up the dual tile kept for this white (or has none)
            # 4.3.57 (item 34): kept PER WHITE, as the real helper keeps it (the owner's 22:17
            # session: a tile kept under "table" was not found for "instrument")
            ok = (bool(h.spot_dual_kept) and h.spot_dual_kept_white ==
                  self.dual_args.get("--dual-white") and not h.faults.get("dual_not_kept"))
            # 2026-11-29 (item 49): the kept tile refused for its wavelength offset (the
            # helper's restore word), for the readers of "dual_restore_at" (default every one)
            restore = h.faults.get("dual_restore")
            rat = h.faults.get("dual_restore_at")
            if restore and (rat is None or self.index in rat):
                ok = False
            else:
                restore = None
            ev = {"event": "dual_calibration", "ok": ok,
                  "why": "" if ok else "no_dual_calibration", "mode": "spot",
                  "lamp_clocks": 515, "uv_clocks": 515, "volts": [-1, -1], "driver": 0}
            if restore:
                ev.update(restore=restore, restore_detail=h.faults.get("dual_restore_detail", ""))
            self._emit(ev)
        if not self.no_cal or not h.calibrated:
            self.state = "cal"
            self._emit({"event": "cal_required", "cond": "man_trans_white" if fault ==
                        "cal_other_cond" else "man_ref_white", "id": "", "optional": False})
            return
        self._ready()

    def _ready(self) -> None:
        self.state = "ready"
        if self.at < len(self.patches):
            sid, loc = self.patches[self.at]
            self._emit({"event": "spot_ready", "id": sid, "loc": loc, "read": False,
                        "all_done": False, "exyz": [50.0, 50.0, 50.0]})

    def _fault_for(self, loc: str) -> "str | None":
        h = self.helper
        by_loc = h.faults.get("read_loc", {})
        if loc in by_loc:
            return by_loc[loc]
        once = h.faults.get("read_once", {})
        if loc in once and loc not in h.failed_once:
            h.failed_once.add(loc)
            return once[loc]
        twice = h.faults.get("read_twice", {})
        if loc in twice and h.failed_twice.get(loc, 0) < 2:
            h.failed_twice[loc] = h.failed_twice.get(loc, 0) + 1
            return twice[loc]
        if loc in h.fail_again:
            return h.fail_again.pop(loc)
        kind = h.faults.get("read", {}).get(h.reads)
        if isinstance(kind, str) and kind.endswith("_twice"):
            kind = kind[:-len("_twice")]
            h.fail_again[loc] = kind
        return kind

    def _xyz_here(self):
        x, y = self.helper.sim.pos
        spec = spectrum_at(x, y)
        Y = 100 * sum(spec) / len(spec)
        return [round(Y * 0.96, 4), round(Y, 4), round(Y * 0.82, 4)], [100 * v for v in spec]

    def send(self, obj) -> None:
        ReaderFailed = self.helper.rd.ReaderFailed
        h, sim = self.helper, self.helper.sim
        self.log("INST", "cmd " + json.dumps(obj))
        if not self._alive:
            raise ReaderFailed("the reader stopped listening (BrokenPipeError)")
        cmd = obj.get("cmd")
        # 4.3.46 fix round 2: the real helper's prompts outside its patch menu
        # (chromiq_chartread.c's spot loop, chromiq_cal.c). There it waits for ONE key: Esc
        # ("quit") ends it (it->del, the process ends); a goto is dropped (cq_wait_char takes
        # it and waits on); ANY other key carries on: at a calibration request that is the
        # calibration itself, on whatever lies under the instrument; at a failed reading or
        # after a stop at a patch it is "retry", the same patch again.
        if self.state in ("cal", "prompt", "interrupted", "confirm"):
            if cmd == "quit":
                self._die()
                return
            if cmd == "goto":
                return
            if self.state == "cal" and cmd != "ok":
                sim.violations.append(f"a calibration started by '{cmd}' at a calibration "
                                      "request (the instrument calibrates where it stands)")
                cmd = "ok"
            elif self.state in ("prompt", "interrupted"):
                self._ready()
                return
            elif self.state == "confirm" and cmd != "yes":
                self._ready()
                return
        if cmd == "ok" and self.state == "cal":
            sim.clock += 3.0
            # the events of the REAL helper for the calibration a session starts with
            # (chromiq_cal.c: "cal_done"; a failure is an "error" of kind "cal_failed").
            # Until 4.3.46 this simulator sent "cal_result", the event of a calibration the
            # person asks for, and so hid that the reader never saw a white on a real i1Pro 2.
            if self._cal_fault == "cal_fails":
                self._emit({"event": "error", "kind": "cal_failed",
                            "detail": "simulated calibration failure"})
                return
            h.calibrated = True
            h.calibrations += 1
            if self.dual:
                # the dual calibration right after the white: the tile with the UV LED
                sim.clock += 0.6
                ok = not h.faults.get("dual_cal_fails")
                h.spot_dual_kept = ok
                h.spot_dual_kept_white = self.dual_args.get("--dual-white") if ok else None
                self._emit({"event": "dual_calibration", "ok": ok,
                            "why": "" if ok else "uv_tile_dark", "mode": "spot",
                            "lamp_clocks": 515, "uv_clocks": 515, "volts": [662, 658],
                            "driver": 0})
            # the real helper: the dual hook (chromiq_dualdev.c cq_dd_after_cal)
            # emits dual_calibration BEFORE chromiq_cal.c's "cal_done"
            self._emit({"event": "cal_done"})
            self._ready()
        elif cmd == "goto":
            # 4.3.94: the helper's JSON goto takes the WHOLE name as it arrived
            # (chromiq_chartread.c, the incflag == 4 branch); before, only its first word.
            # As the helper (review N2): the label is kept in 16 bytes (15 and the end) and
            # compared without regard to case (stricmp), the first match from the current
            # patch on (the current one included), wrapping
            loc = str(obj.get("patch") or "").encode("utf-8")[:15].decode("utf-8", "ignore")
            locs = [loc_ for _s, loc_ in self.patches]
            n = len(locs)
            hit = next((k % n for k in range(self.at, self.at + n)
                        if locs[k % n].lower() == loc.lower()), None) if n else None
            if hit is None:
                self._emit({"event": "error", "kind": "patch_not_found", "detail": loc})
                return
            self.at = hit
            self._ready()
        elif cmd == "read":
            h.reads += 1
            if h.on_read is not None:
                h.on_read(h.reads)
            sid, loc = self.patches[self.at]
            if sim.moving or sim.m2_pending is not None:
                sim.violations.append(f"a spot reading of {loc} while the arm moves")
            fault = self._fault_for(loc)
            if fault in ("error", "coms"):
                # the real helper's words for a failed spot reading ("misread", also for an
                # unexpected error, and "coms"), and its prompt: "Hit Esc or 'q' to give up,
                # any other key to retry" (it no longer sits at the patch menu)
                self._emit({"event": "error", "kind": "misread" if fault == "error"
                            else "coms", "detail": ""})
                self.state = "prompt"
                return
            if fault == "dies":
                self._die()
                return
            if fault == "slow":
                return
            if fault == "cal_required":
                self._emit({"event": "cal_required", "cond": "man_ref_white", "id": "",
                            "optional": False})
                self.state = "cal"
                return
            sim.clock += float(h.faults.get("read_s", 0.9))
            if self.dual:
                # the UV half on the same spot (dark + UV-LED readings, the volts): one unit
                sim.clock += 0.45
                uvf = h.faults.get("uv_spot_once", ())
                if loc in uvf and ("uv", loc) not in h.failed_once:
                    h.failed_once.add(("uv", loc))
                    self._emit({"event": "dual_pass_result", "what": "spot", "strip": "",
                                "ok": False, "why": "uv_spot_failed", "uv_readings": 0,
                                "fewest_per_patch": -1, "uv_triggers": 1, "volts": [-1, -1],
                                "pairing": ""})
                    self._emit({"event": "error", "kind": "misread",
                                "detail": "Misread (the UV half of this patch)"})
                    # as the real helper: cq_dd_spot makes the reading inst_misread, and the
                    # spot loop then waits at "Hit Esc or 'q' to give up, any other key to
                    # retry" (4.3.46), not at its patch menu
                    self.state = "prompt"
                    return
                self._emit({"event": "dual_pass_result", "what": "spot", "strip": "",
                            "ok": True, "why": "", "uv_readings": 1, "fewest_per_patch": -1,
                            "uv_triggers": 1, "volts": [661, 657], "pairing": ""})
            xyz, spec = self._xyz_here()
            vivid = h.faults.get("vivid", {})
            if loc in vivid:
                # a strong colour under the sensor (crismi2's yellow: XYZ 36.6 50.4 4.45)
                xyz = list(vivid[loc])
            h.readings_at.append((tuple(sim.pos), loc))
            if fault == "implausible":
                xyz, spec = [0.01, 0.01, 0.01], [0.01] * 36
            if fault == "no_values":
                self.read[loc] = [sid, xyz, spec]
                self._emit({"event": "patch_read", "id": sid, "loc": loc, "xyz": [],
                            "exyz": [], "de": 0})
                self._write()
                self.at = min(self.at + 1, len(self.patches) - 1)
                self._ready()
                return
            if fault == "other_loc":
                other = self.patches[(self.at + 1) % len(self.patches)]
                self._emit({"event": "patch_read", "id": other[0], "loc": other[1],
                            "xyz": xyz, "exyz": xyz, "de": 0.0})
                return
            # helper 2026-12-28c: with M1 and M2 kept, their XYZ too (here the files' own)
            both = ({"cond": {"M1": list(xyz), "M2": list(xyz)}}
                    if self.dual and not self.conditions_lost else {})
            self._emit({"event": "patch_read", "id": sid, "loc": loc, "xyz": xyz,
                        "exyz": [50.0, 50.0, 50.0], "de": 1.0, **both})
            if fault == "dies_unsaved":
                # the helper reports a reading BEFORE it saves it (chromiq_chartread.c:
                # cq_emit_patch_read, then cq_write_ti3_atomic): one that ends in between has
                # taken a reading the app accepts and its .ti3 does not hold
                self._die()
                return
            self.read[loc] = [sid, xyz, spec]
            # 4.3.46 fix round 2: the real helper saves the .ti3 after EVERY spot reading
            # ({"event":"saved"}, chromiq_chartread.c cq_write_ti3_atomic;
            # test_engine_spot.py::test_each_patch_read_autosaves), so a reader that dies or
            # is ended keeps the row's earlier readings. Until then this simulator wrote the
            # file only at "done" and the tests assumed those readings lost.
            self._write()
            held = ("-S" not in self.argv
                    and math.dist(_lab_d50(xyz), _lab_d50((50.0, 50.0, 50.0))) >= HOLD_DE)
            if self.at + 1 < len(self.patches) and not held:
                self.at += 1
            h.holds += int(held)
            self._ready()
        elif cmd == "done":
            if len(self.read) < len(self.patches):
                self._emit({"event": "unread_confirm", "unread": len(self.patches)
                            - len(self.read)})
                self.state = "confirm"
                return
            self._save()
        elif cmd == "yes" and self.state == "confirm":
            self._save()
        elif cmd == "quit":
            # at a patch the real helper's first Esc only stops the reading and asks again
            # ("strip_interrupted"; chromiq_chartread.c); anywhere else it ends
            if self.state == "ready":
                self._emit({"event": "strip_interrupted"})
                self.state = "interrupted"
                return
            self._die()

    def _save(self) -> None:
        """The real helper's end ("done"): chartread writes the .ti3, says {"event":"done"} and
        ends (chromiq_chartread.c, after read_strips; it sends no "saved" there: that is the
        autosave's word). Until 4.3.46 this simulator answered "saved" and stayed alive."""
        self._write(event=False)
        self._emit({"event": "done"})
        self._die()

    def _write(self, event: bool = True) -> None:
        path = self.cwd / f"{self.name}.ti3"
        if self.read:
            fields = ["SAMPLE_ID", "SAMPLE_LOC", "RGB_R", "RGB_G", "RGB_B"]
            if not self.lab_only:
                fields += ["XYZ_X", "XYZ_Y", "XYZ_Z"]
            if self.lab_only or self.lab_too:
                fields += ["LAB_L", "LAB_A", "LAB_B"]
            if not self.no_spectral:
                fields += [f"SPEC_{w}" for w in WAVELENGTHS]
            lines = ["CTI3   ", "", 'DESCRIPTOR "Argyll Calibration Target chart information 3"',
                     'ORIGINATOR "Argyll chartread"', 'CREATED "simulated"',
                     'DEVICE_CLASS "OUTPUT"', 'COLOR_REP "RGB_XYZ"',
                     'TARGET_INSTRUMENT "%s"' % ("GretagMacbeth i1 Pro" if self.first
                                                 else "X-Rite i1 Pro 2"),
                     # 4.3.88: as the real helper's chartread writer (save_ti3) does for an
                     # i1Pro 2 reading reflectively: its native XRGA, or the standard -A asks
                     *([f'DEVCALSTD "{self.calstd}"'] if self.calstd else [])]
            if not self.no_spectral:
                lines += ['SPECTRAL_BANDS "36"', 'SPECTRAL_START_NM "380.000000"',
                          'SPECTRAL_END_NM "730.000000"']
            lines += ["", f"NUMBER_OF_FIELDS {len(fields)}", "BEGIN_DATA_FORMAT",
                      " ".join(fields) + " ", "END_DATA_FORMAT", "",
                      f"NUMBER_OF_SETS {len(self.read)}", "BEGIN_DATA"]
            for sid, loc in self.patches:
                if loc not in self.read:
                    continue
                _sid, xyz, spec = self.read[loc]
                row = [sid, f'"{loc}"', "50.00000", "50.00000", "50.00000"]
                if not self.lab_only:
                    row += [f"{v:.6f}" for v in xyz]
                if self.lab_only or self.lab_too:
                    row += [f"{xyz[1]:.6f}", "0.000000", "0.000000"]
                if not self.no_spectral:
                    row += [f"{v:.6f}" for v in spec]
                lines.append(" ".join(row))
            lines += ["END_DATA", ""]
            if self.dual:
                lines = _dual_head(lines, self.dual_args)
            path.write_text("\n".join(lines), encoding="ascii")
            if self.dual and self.index not in self.helper.faults.get("no_conditions_at", ()):
                # 4.3.50 test fault "no_conditions_at": {reader index, ...}: that reader writes
                # its row file but no M1 / M2 (as a helper whose conditions ended)
                self._save_conditions(path, lines)
        if event:
            self._emit({"event": "saved", "path": str(path), "read_patches": len(self.read)})

    def _save_conditions(self, main: Path, lines) -> None:
        """M1 / M2 beside the row file, as the helper's conditions record writes them: named by
        the main file's readings, the same rows with the simulator's invented glow."""
        from workflow import i1pro3_conditions as ic
        key = ic.data_block_hash(main)
        cdir = Path(self.dual_args["--condition-dir"])
        if self.conditions_lost:
            return
        if not cdir.is_dir() or self.index in self.helper.faults.get("no_write_at", ()) \
                and len(self.read) >= self.helper.faults.get("no_write_after", 1):
            # the real helper (chromiq_chartread.c, cq_cond_write -> cq_cond_lose("write")): it
            # never makes the folder, says so once and writes nothing for the rest of its run
            self.conditions_lost = True
            self._emit({"event": "conditions", "active": False, "why": "write"})
            return
        begin = lines.index("BEGIN_DATA")
        fields = lines[begin - 4].split()
        spec_i = [i for i, f in enumerate(fields) if f.startswith("SPEC_")]
        for cond, k in (("M1", 0.6), ("M2", -1.0)):
            out = list(lines[:1]) + ['KEYWORD "MEASUREMENT_CONDITION"',
                                     f'MEASUREMENT_CONDITION "{cond}"',
                                     'KEYWORD "CHROMIQ_CONDITION_OF"',
                                     f'CHROMIQ_CONDITION_OF "{key}"'] + list(lines[1:begin + 1])
            for ln in lines[begin + 1:]:
                if ln in ("END_DATA", ""):
                    out.append(ln)
                    continue
                parts = ln.split(" ")
                for i in spec_i:
                    w = int(fields[i][5:])
                    parts[i] = f"{float(parts[i]) + k * 2.0 * math.exp(-((w - 450) / 30.0) ** 2):.6f}"
                out.append(" ".join(parts))
            (cdir / f"{key}-{cond}.ti3").write_text("\n".join(out), encoding="ascii")

    # ---- reader._Proc's interface --------------------------------------------------------------
    def alive(self) -> bool:
        return self._alive

    def wait(self, names, timeout: float):
        while self.q:
            ev = self.q.popleft()
            if ev.get("event") in names or ev.get("event") in ("helper_gone", "error"):
                return ev
        self.helper.sim.clock += float(timeout)        # the wait ran out on the sim's clock
        return None

    def poll(self, name):
        while self.q:
            ev = self.q.popleft()
            if ev.get("event") in (name, "helper_gone"):
                return ev
        return None

    def last_event(self, name, timeout=0.0):
        """2026-11-29: as the real _Proc's: the newest event *name* in the list (the queue is
        left as it is); the simulated helper has said everything it will say at once"""
        for ev in reversed(self.events):
            if ev.get("event") == name:
                return ev
        return None

    def stop(self, quit_cmd) -> None:
        if self._alive:
            try:
                self.send(quit_cmd)
            except Exception:      # noqa: BLE001
                pass
            if self._alive:            # the real _Proc.stop waits 5 s, then kills
                self.helper.killed.append(self.name)
        self._alive = False


# ---- the run, its chart, the job -------------------------------------------------------------

def chart_ti2_text(sheet: dict) -> str:
    """A chart file for the sheet (every patch of every page by its sample id and location,
    device values made up from the id), as the run's ``.ti2`` is for an i1iO chart."""
    rows = sorted(((int(q["sample_id"]), q["loc"]) for pg in sheet["pages"]
                   for st in pg["strips"] for q in st["patches"]))
    out = ["CTI2   ", "", 'DESCRIPTOR "Argyll Calibration Target chart information 2"',
           'ORIGINATOR "simulated"', 'TARGET_INSTRUMENT "X-Rite i1 Pro 2"', 'COLOR_REP "RGB"',
           "", "NUMBER_OF_FIELDS 8", "BEGIN_DATA_FORMAT",
           "SAMPLE_ID SAMPLE_LOC RGB_R RGB_G RGB_B XYZ_X XYZ_Y XYZ_Z ", "END_DATA_FORMAT", "",
           f"NUMBER_OF_SETS {len(rows)}", "BEGIN_DATA"]
    for sid, loc in rows:
        r, g, b = (sid * 37) % 101, (sid * 53) % 101, (sid * 71) % 101
        out.append(f'{sid} "{loc}" {r:.5f} {g:.5f} {b:.5f} 50.00000 50.00000 50.00000 ')
    out += ["END_DATA", ""]
    return "\n".join(out)


STAMP = "20261117-140000"


def make_run(tmp_path: Path, sheet: dict, name: str = "Table-Target"):
    from core.file_manager import Run
    run = Run.for_dir(Path(tmp_path) / name / "runs" / "run1")
    run.dir.mkdir(parents=True, exist_ok=True)
    run.chart_ti2.write_text(chart_ti2_text(sheet), encoding="ascii")
    return run


def make_reading_job(tmp_path, sheet=None, aims=None, faults=None, run=True, stamp=STAMP,
                     instrument=None, helper_check=None, ask_after_each_step=True, sim=None,
                     app_marker_place=None, press=False, latency_guard=None, reach_store=None,
                     job_class=None, helper_class=None, **simkw):
    """A table job with the simulated table AND the simulated helper behind the app's reader.
    *press*: round B's button wait is offered (the simulated helper's FakePressProc).
    Returns (job, sim, helper, run)."""
    from tests.i1io_table import job_harness as H
    from tests.i1io_table import part_c_sim as csim
    from tests.i1io_table import session_sim as ss
    from workflow.i1io.table import job as J
    from workflow.i1io.table import usb_system as us
    sheet = sheet or H.demo_sheet()
    if sim is None:
        sim = csim.CSimTable(part_c=True, aims=list(aims or H.demo_aims(sheet)), **simkw)
    helper = (helper_class or HelperSim)(sim, faults)
    if run is True:
        r = make_run(tmp_path, sheet)
    elif run:
        r = run                              # a real project's Run (step 8 tests)
        if not r.chart_ti2.exists():
            r.dir.mkdir(parents=True, exist_ok=True)
            r.chart_ti2.write_text(chart_ti2_text(sheet), encoding="ascii")
    else:
        r = None
    transport = ss.SimTransport(sim)
    job = (job_class or J.TableJob)(sheet, run=r, stamp=stamp if r is not None else None,
                     folder=None if r is not None else Path(tmp_path) / "session",
                     open_transport=lambda: transport,
                     preflight=lambda: H.OK_PREFLIGHT, other_program=lambda: False,
                     ask_after_each_step=ask_after_each_step,
                     reader_factory=helper.factory(),
                     helper_check=helper_check or (lambda: None),
                     instrument_check=instrument or (lambda: us.Check("ok",
                                                                      {"i1pro_devices": 1})),
                     app_marker_place=app_marker_place,
                     press_factory=helper.press_factory() if press else None,
                     scan_factory=helper.scan_factory(), latency_guard=latency_guard,
                     reach_store=(reach_store if reach_store is not None
                                  else H.store_like_4348()))
    helper.job = job
    return job, sim, helper, r

