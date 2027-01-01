# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""One session with an i1iSis (any model; the model's numbers come from its
profile, `profiles`).

Rules every step keeps (DESIGN B, issue 219):

* ONE writer: :meth:`Session._send`. It checks the gate (`lines`), sends one
  line, and reads until that line's answer is complete. The transport checks
  the gate once more at the wire.
* One command outstanding, never a command during a move or a sweep: the
  next line is only written after the answer of the last one is complete
  (``ZM`` of a move, ``DSCA-END`` of a scan).
* Timeouts: a simple answer 0.5 s; a move its distance at the recorded speed
  x 2 + 2 s; a sweep (n + 5) x 10.05 ms x 2 + 2 s. A timeout ends the step.
* After every move ``I M`` must read the target within 4 counts.
* An answer that does not have the recorded form ends the step and says so.
* The log has model, firmware, every command and its answer; never the
  serial number, never the chip id, never memory bytes.
* Stop is honoured between lines: a sweep or move in progress is finished
  first (no abort command is known), then the safe ending runs.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field

from . import facts as F
from .framing import (FrameError, Message, Reader, command, hex16,
                      parse_identity, parse_numbers, parse_position,
                      parse_scan)
from .lines import Box, ForbiddenLine, box_for, check_text
from .profiles import Choice, choose_profile
from .transport import Transport, TransportError


class StepFailed(Exception):
    """A step could not be completed. *kind* names it for the UI:
    "timeout", "answer", "position", "white", "bar", "link", "forbidden",
    "stopped"."""

    def __init__(self, kind: str, detail: str):
        super().__init__(f"{kind}: {detail}")
        self.kind = kind
        self.detail = detail


class Stopped(StepFailed):
    def __init__(self, detail: str = "stopped by the person"):
        super().__init__("stopped", detail)


POSITION_TOLERANCE = 4
SCAN_START_PIXEL, SCAN_END_PIXEL = F.SPECTRUM_PIXELS.value


@dataclass
class Scan:
    """One scan's useful records (records 0 and 1 dropped), with what was
    sent for it and where the head and the paper were when it started."""
    text: str
    start_x: int
    start_y: int
    records: list
    raw: bytes = b""


@dataclass
class DeviceInfo:
    code: str = ""
    firmware: str = ""
    usb_pid: "int | None" = None
    choice: "Choice | None" = None


def _answer_heads(text: str) -> "tuple[str, ...]":
    """The lines that complete the answer of *text* (as recorded)."""
    w = text.split()
    if text in ("I", "I C", "I M"):
        return ("DSCA ",)
    if w[0] == "L":
        return (f"ZL{w[1]}",)
    if w[0] == "S" and w[1] in ("t", "d"):
        return (f"ZS{w[1]}",)
    if w[0] == "T":
        return (f"AT{w[1]}", f"ZT{w[1]}")
    if w[0] == "m" and w[1] == "H":
        return ("AMH", "ZMH")
    if w[0] == "m":
        return (f"ZM{w[1]}",)
    if w[0] == "M":
        return ("AM", "ZM")
    raise ValueError(text)


class Session:
    """A session with one i1iSis. *log* takes one line (str) per event."""

    def __init__(self, transport: Transport, log=None,
                 stop: "threading.Event | None" = None,
                 sheet_len_mm: float = F.MAX_SHEET_LEN_MM.value):
        self.t = transport
        self._log = log or (lambda _s: None)
        self.stop = stop or threading.Event()
        self.reader = Reader()
        self.info = DeviceInfo(usb_pid=getattr(transport, "usb_pid", None))
        self.sheet_len_mm = sheet_len_mm
        # until the model is known: the XL's box, the widest recorded
        self.box: Box = box_for(F.XL_MAX_SHEET_W_MM.value, sheet_len_mm)
        self.t.box = self.box
        self.x = 0
        self.y = 0
        self.lines_sent = 0
        self.memory: "bytes | None" = None     # kept in RAM only
        self.lamp_level = F.LAMP_LEVEL_USUAL.value
        self.s_t = F.S_T_USUAL.value
        self.white_peak: "float | None" = None
        self.motors_on = False
        #: the newest scan the i1iSis sent, also one that came broken or only
        #: in part (then without records): for the raw scans a failure keeps.
        #: The job sets it back to None once it has kept that scan.
        self.last_scan: "Scan | None" = None

    # ---- the log ------------------------------------------------------------
    def log(self, s: str) -> None:
        self._log(f"i1iSis: {s}")

    # ---- reading ------------------------------------------------------------
    def _next(self, deadline: float) -> Message:
        while True:
            try:
                m = self.reader.take()
            except FrameError as exc:
                raise StepFailed("answer", str(exc)) from None
            if m is not None:
                return m
            left = deadline - self.t.now()
            if left <= 0:
                raise StepFailed("timeout", "no complete answer in time")
            try:
                data = self.t.read(min(left, 0.25))
            except TransportError as exc:
                raise StepFailed("link", str(exc)) from None
            if data:
                self.reader.feed(data)

    def _line(self, deadline: float) -> str:
        """The next text line; a bare ``DSCA`` (the device's hello, also
        seen after an ``I M`` answer) is logged and skipped."""
        while True:
            m = self._next(deadline)
            if m.kind != "line":
                raise StepFailed("answer", f"a {m.kind} where a line was "
                                 "expected")
            if m.text.strip() == "DSCA":
                self.log("< DSCA (hello)")
                continue
            return m.text

    # ---- the single writer ----------------------------------------------------
    def _write(self, text: str) -> None:
        if self.stop.is_set() and not getattr(self, "_ending", False):
            raise Stopped()
        try:
            check_text(text, self.box, at=(self.x, self.y))
        except ForbiddenLine as exc:
            self.log(f"REFUSED by the gate, not sent: {exc}")
            raise StepFailed("forbidden", str(exc)) from None
        try:
            self.t.write(command(text))
        except ForbiddenLine as exc:
            self.log(f"REFUSED at the wire, not sent: {exc}")
            raise StepFailed("forbidden", str(exc)) from None
        except TransportError as exc:
            raise StepFailed("link", str(exc)) from None
        self.lines_sent += 1

    def send(self, text: str, timeout: float = F.SIMPLE_TIMEOUT_S.value
             ) -> "list[str]":
        """Send a simple or motion command and read its whole answer."""
        heads = _answer_heads(text)
        self._write(text)
        self.log(f"> {text}")
        deadline = self.t.now() + timeout
        got = []
        for h in heads:
            line = self._line(deadline)
            if not line.startswith(h):
                raise StepFailed("answer", f"{text}: expected {h}..., got a "
                                 "line of another form")
            got.append(line)
            self.log(f"< {self._loggable(text, line)}")
        return got

    @staticmethod
    def _loggable(text: str, line: str) -> str:
        if text == "I":
            try:
                ident = parse_identity(line)
                return f"{ident.code} sn:<not logged> v{ident.firmware}"
            except FrameError:
                return "<identity in another form, not logged>"
        if text == "I C":
            return "<chip id, not logged>"
        return line.rstrip()

    # ---- commands -------------------------------------------------------------
    def wait_hello(self) -> None:
        """The unprompted DSCA after the open (logged when it comes; its
        absence is logged, not a failure)."""
        deadline = self.t.now() + F.HELLO_WAIT_S.value
        try:
            m = self._next(deadline)
        except StepFailed:
            self.log("no hello line after the open (going on)")
            return
        if m.kind == "line" and m.text.strip() == "DSCA":
            self.log("< DSCA (hello)")
        else:
            raise StepFailed("answer", "the first line after the open is "
                             "not the recorded hello")

    def identify(self, sheet_w_mm: "float | None" = None) -> DeviceInfo:
        """`I`: code and firmware (logged; the serial never is), then the
        profile. Never refuses a model or a firmware."""
        line = self.send("I")[0]
        try:
            ident = parse_identity(line)
        except FrameError as exc:
            raise StepFailed("answer", str(exc)) from None
        self.info.code, self.info.firmware = ident.code, ident.firmware
        choice = choose_profile(self.info.usb_pid, ident.code,
                                ident.firmware, sheet_w_mm)
        self.info.choice = choice
        self.log(f"model: {choice.profile.name}; firmware {ident.firmware}; "
                 f"{choice.why}")
        if choice.first_try:
            self.log("FIRST TRY on this model or firmware: please send the "
                     "app log with your report")
        self.box = box_for(choice.profile.max_sheet_w_mm, self.sheet_len_mm)
        self.t.box = self.box
        self.log(f"box: X {self.box.x_min}..{self.box.x_max}, "
                 f"Y {self.box.y_min}..{self.box.y_max}")
        return self.info

    def position(self) -> "tuple[int, int]":
        line = self.send("I M")[0]
        try:
            self.x, self.y = parse_position(line)
        except FrameError as exc:
            raise StepFailed("answer", str(exc)) from None
        return self.x, self.y

    def move(self, x: int, y: int) -> None:
        """``M A x y``, then ``I M`` must read it within 4 counts."""
        prof = self.profile
        dx_mm = abs(x - self.x) / prof.x_per_mm
        dy_mm = abs(y - self.y) / prof.y_per_mm
        t = max(dx_mm / F.X_SPEED_MM_S.value, dy_mm / F.Y_SPEED_MM_S.value)
        self.send(f"M A {hex16(x)} {hex16(y)}", timeout=t * 2 + 2.0)
        self.t.sleep(F.MOVE_SETTLE_S.value)
        px, py = self.position()
        if (abs(px - x) > POSITION_TOLERANCE
                or abs(py - y) > POSITION_TOLERANCE):
            raise StepFailed("position", f"asked for X {x} Y {y}, the "
                             f"i1iSis reads X {px} Y {py}")

    def zero_y(self) -> None:
        """``m Y``: the paper counter reads 0 here."""
        self.send("m Y 0000 0000")
        self.y = 0

    def home(self) -> None:
        self.send("m H 0019 0000", timeout=6.0)
        self.position()

    def motors(self, on: bool) -> None:
        if on:
            self.send("m T 00ff 00b2")
        else:
            self.send("m T 0000 0000")
            self.send("m F 0000 0000")
        self.motors_on = on

    def lamp(self, level: "int | None") -> None:
        """None: lamp off (``L 0 00``); otherwise ``L 1 <level>``."""
        if level is None:
            self.send("L 0 00")
        else:
            self.send(f"L 1 {level:02x}")

    def t_block(self, s_t: int) -> None:
        self.send(f"S t {s_t:04x}")
        for k in "ISlmr":
            self.send(f"T {k} 0000")
        self.send("S d 0005")

    def scan(self, n: int, vx: int = 0, vy: int = 0) -> Scan:
        """``S g n 0010 vx vy``: the ``ASg`` echo, then n + 5 records, all
        checked. Returns the useful records (2 onward)."""
        text = f"S g {n:04x} 0010 {hex16(vx)} {hex16(vy)}"
        start_x, start_y = self.x, self.y
        self._write(text)
        self.log(f"> {text}")
        timeout = ((n + F.EXTRA_RECORDS.value) * F.RECORD_PERIOD_S.value * 2
                   + 2.0)
        deadline = self.t.now() + timeout
        echo = self._line(deadline)
        if echo.strip() != "ASg " + " ".join(text.split()[2:]):
            raise StepFailed("answer", f"{text}: the echo is not the "
                             "recorded one")
        self.log(f"< {echo.strip()}")
        try:
            m = self._next(deadline)
        except StepFailed:
            part = bytes(self.reader.buf)      # what came before it broke off
            if part:
                self.last_scan = Scan(text, start_x, start_y, [], part)
            raise
        if m.kind != "scan":
            raise StepFailed("answer", f"{text}: no scan after the echo")
        scan = self.last_scan = Scan(text, start_x, start_y, [], m.data)
        try:
            recs = parse_scan(m.data, n)
        except FrameError as exc:
            raise StepFailed("answer", f"{text}: {exc}") from None
        scan.records = recs[2:]
        self.log(f"< scan: {len(recs)} records, checked")
        if vx or vy:
            self.position()           # where the sweep left the head / paper
        return scan

    def read_memory(self) -> bytes:
        """The 64 recorded READS of 128 bytes (0xF8000..0xF9FFF). Kept in RAM
        only; never logged, never written to a file."""
        if self.memory is not None:
            return self.memory
        out = bytearray()
        for off in F.MEMORY_BLOCKS.value:
            text = f"b 2 {off:04x} 0080"
            self._write(text)
            self.log(f"> {text}")
            deadline = self.t.now() + F.SIMPLE_TIMEOUT_S.value
            m = self._next(deadline)
            want = f"Ab:{F.MEMORY_BASE.value + off:08X}:0080"
            if m.kind != "mem" or m.text.upper() != want.upper() or len(
                    m.data) != 0x80:
                raise StepFailed("answer", f"{text}: not the recorded "
                                 "memory block")
            end = self._line(deadline)
            if end.strip() != "Zb":
                raise StepFailed("answer", f"{text}: no Zb after the block")
            self.log(f"< {m.text} (128 bytes, not logged) Zb")
            out += m.data
        self.log(f"memory read: {len(out)} bytes (kept in memory only, not "
                 "logged)")
        self.memory = bytes(out)
        return self.memory

    def white_table(self) -> "list[float]":
        import struct
        mem = self.read_memory()
        off = F.W_TABLE_OFFSET.value
        vals = list(struct.unpack_from(f">{F.W_TABLE_COUNT.value}f", mem,
                                       off))
        if not all(0.2 < v < 1.2 for v in vals):
            raise StepFailed("white", "the white reference table in the "
                             "i1iSis does not look like the recorded one")
        return vals

    # ---- the profile ----------------------------------------------------------
    @property
    def profile(self):
        if self.info.choice is None:
            from .profiles import profiles
            return profiles()[0]
        return self.info.choice.profile

    # ---- sequences ------------------------------------------------------------
    @staticmethod
    def peak(scan: Scan) -> float:
        """The white peak of a scan: the highest mean pixel of its useful
        records over the spectrum pixels."""
        recs = scan.records
        if not recs:
            return 0.0
        best = 0.0
        for px in range(SCAN_START_PIXEL, SCAN_END_PIXEL):
            v = sum(r.pixels[px] for r in recs) / len(recs)
            best = max(best, v)
        return best

    def start_up(self, first: bool) -> None:
        """Start-up as recorded (R1 first open, R2 later opens): identify,
        memory (first), lamp set-up, home, Y zero, dark, the lamp level
        (first), white at home, the waiting place, the clearing runs."""
        self.send("L b 00")
        if first or self.memory is None:
            self.read_memory()
        self.t_block(self.s_t if not first else 6)
        self.lamp(None)
        self.motors(True)
        self.home()
        self.zero_y()
        self.move(0, 0)
        self.scan(F.DARK_WHITE_N.value)                # dark, lamp off
        if first:
            self.level_loop()
        else:
            self.t_block(self.s_t)
            self.lamp(self.lamp_level)
            self.check_white()
        self.send("L g 00")
        self.move(F.X_WAIT.value, 0)
        self.clearing_runs()
        self.whole_length_feed()
        # dark while the sheet question waits (safety review B1); the page
        # lights it again (``L 0``, ``L 1 <level>``)
        self.lamp(None)

    def check_white(self) -> float:
        s = self.scan(F.LEVEL_N.value)
        p = self.peak(s)
        self.log(f"white peak {p:.0f} (lamp {self.lamp_level:02x}, "
                 f"S t {self.s_t})")
        lo, hi = F.WHITE_RANGE.value
        if not lo <= p <= hi:
            raise StepFailed("white", f"the white reading {p:.0f} is outside "
                             f"the recorded {lo}..{hi}")
        self.white_peak = p
        return p

    def level_loop(self) -> None:
        """Pick S t for lamp level 47 so the white peak is near the recorded
        52,000; recorded values only (S t 3..6, level 47)."""
        best = None
        for s_t in (4, 3, 5, 6):
            self.t_block(s_t)
            self.lamp(F.LAMP_LEVEL_USUAL.value)
            p = self.peak(self.scan(F.LEVEL_N.value))
            self.log(f"level loop: S t {s_t}, lamp 47: white peak {p:.0f}")
            lo, hi = F.WHITE_RANGE.value
            if lo <= p <= hi and (best is None or abs(
                    p - F.WHITE_TARGET.value) < abs(best[1]
                                                    - F.WHITE_TARGET.value)):
                best = (s_t, p)
        if best is None:
            raise StepFailed("white", "no lamp setting gave a white reading "
                             "in the recorded range")
        self.s_t, self.lamp_level = best[0], F.LAMP_LEVEL_USUAL.value
        self.t_block(self.s_t)
        self.lamp(self.lamp_level)
        self.check_white()

    def clearing_runs(self) -> None:
        """R1: two backward paper feeds with the motors switched off between
        them; they bring out a sheet that was left inside."""
        a, b = F.Y_CLEARING.value
        self.move(0, a)
        self.motors(False)
        self.motors(True)
        self.move(0, b)
        self.motors(False)

    def whole_length_feed(self) -> None:
        """R2, the later opens: i1Profiler's start-up feeds the whole length
        of a sheet backward (``M A 0000 d932``, 301 mm, from a fresh Y
        zero), so a sheet left inside by a jam, a lost link or a program
        that ended comes out. Recorded order: ``m Y``, ``M A 05ee 0000``,
        ``M A 0000 d932``, ``m Y``, ``M A 05ee 0000``, motors off. With no
        sheet inside the rollers turn and nothing else happens."""
        self.motors(True)
        self.zero_y()
        self.move(F.X_PAGE_CENTRE.value, 0)
        self.move(0, F.Y_EJECT_WHOLE_PAGE.value)
        self.zero_y()
        self.move(F.X_PAGE_CENTRE.value, 0)
        self.motors(False)

    def idle_check(self) -> float:
        """R1/R2's idle check (every 3 s while i1Profiler waits for a sheet):
        position twice, the lamp, one sample at rest. Returns the white
        peak (sheet detection is a belief: the reading rose 4 %)."""
        self.position()
        self.send("L K 00")
        self.lamp(None)
        self.lamp(self.lamp_level)
        p = self.peak(self.scan(F.LEVEL_N.value))
        self.lamp(None)
        self.send("L g 00")
        return p

    def ending(self, sheet_inside: bool) -> None:
        """The safe ending (R2's end of a page): lamp off, eject the sheet
        backward, Y zero, home position, motors off. Runs even after Stop;
        each line is still gated and checked."""
        self._ending = True
        first: "StepFailed | None" = None

        def step(fn, *a):
            nonlocal first
            if first is not None:
                return
            try:
                fn(*a)
            except StepFailed as exc:
                first = exc
        try:
            step(self.lamp, None)
            if not self.motors_on:
                step(self.motors, True)
            if sheet_inside:
                step(self.move, 0, F.Y_EJECT_AFTER_PAGE.value)
            step(self.zero_y)
            step(self.send, "L g 00")
            step(self.move, 0, 0)
            # ALWAYS try the recorded motors-off, also after a failed step
            # (a jam: the i1iSis answered but did not arrive), unless the
            # USB link is gone (safety review B2). The lamp off is tried
            # again first if the failure came before it.
            if first is None or first.kind != "link":
                if first is not None:
                    self.log(f"the ending step failed ({first}); motors off "
                             "is tried anyway")
                    try:
                        self.lamp(None)
                    except StepFailed:
                        pass
                try:
                    self.motors(False)
                except StepFailed as exc:
                    if first is None:
                        first = exc
            if first is not None:
                raise first
        finally:
            self._ending = False
