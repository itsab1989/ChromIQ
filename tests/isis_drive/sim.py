"""A simulated X-Rite i1iSis XL, for the drive's tests. NEVER SHIPPED.

Its own hand-written copy of what the recordings of issue 219 showed (the
answer forms, the scan record layout, the timings, the scales); nothing is
imported from the code under test (`workflow.isis.drive`), so a mistake
there is not copied here.

It answers in the recorded grammar, on a virtual clock (the transport's
``now``/``sleep``/``read`` advance it, so a 3-minute page takes no time),
and synthesises scans of a ChromIQ i1iSis chart from its side file: paper
white, the black bar, the diamonds, and every patch with a known invented
reflectance (``truth``).

It is strict: it raises :class:`SimViolation` (and records it) for a line
outside its own list of recorded forms, a line written before the last
answer was read (a command during a move or a sweep), the head outside its
range, a move with the motors off, a memory form other than the recorded
read. Faults are switched on by name (``faults``):

  "no_answer:<text>"   the line *text* is never answered
  "garbled:<text>"     the answer of *text* is garbled
  "bad_check"          the first row sweep has a broken record check
  "short_move"         the first move after the sheet is laid in ends 20 counts short
  "jam"                from the 6th move with a sheet inside, every paper move
                       stops a third of the way (the sheet is stuck)
  "unplug_mid_sweep"   the first row sweep stops half way and the link dies
  "no_bar"             the sheet has no bar (another chart)
  "dim_lamp"           the lamp gives half the light (the white is out of range)
"""
from __future__ import annotations

import math
import re
import struct

# ---- the sim's own copy of the recorded facts ---------------------------------
X_MM, Y_MM = 12.81, 32.96                # counts per mm
HOME_LEFT_MM = 7.8                       # X 0 is 7.8 mm left of the paper
X_RANGE = (-6, 4600)                     # the XL's head range (sim belief)
REC = 388
PERIOD = 0.01005                         # s per record
ANSWER = 0.016                           # s per simple answer
X_SPEED, Y_SPEED = 88.0, 83.0            # mm/s
HOME_TIME = 2.0
DARK = 2000.0
#: the paper's leading edge is under the head at this Y counter value (R2:
#: the bar's top, 37.5 mm into the sheet, read at Y 364)
LEADING_EDGE_Y = -872
#: the sim's white reference table, 380..730 nm (invented, in the recorded
#: range 0.727..0.889)
W = [0.727 + (0.889 - 0.727) * i / 35 for i in range(36)]
FIRMWARE = "03.00c"

_H4 = "[0-9a-f]{4}"
FORMS = [rf"^I$", r"^I C$", r"^I M$", r"^L 0 00$", r"^L 1 [0-9a-f]{2}$",
         r"^L 2 00$", r"^L b 00$", r"^L K 00$", r"^L g 00$",
         rf"^S t {_H4}$", r"^T [ISlmr] 0000$", r"^S d 0005$",
         r"^m T 00ff 00b2$", r"^m T 0000 0000$", r"^m F 0000 0000$",
         r"^m H 0019 0000$", r"^m Y 0000 0000$", rf"^M A {_H4} {_H4}$",
         rf"^S g {_H4} 0010 {_H4} {_H4}$", rf"^b 2 {_H4} 0080$"]


class SimViolation(AssertionError):
    pass


class SimUnplugged(Exception):
    pass


def s16(v):
    return v - 0x10000 if v >= 0x8000 else v


def lam(px):
    return 803.47 - 3.3833 * px


def w_at(nm):
    i = (min(max(nm, 380.0), 730.0) - 380.0) / 10.0
    k = min(int(i), 34)
    return W[k] + (W[k + 1] - W[k]) * (i - k)


def lamp_shape(px):
    """The lamp times the sensor, peaking near 560 nm (invented)."""
    nm = lam(px)
    return math.exp(-((nm - 560.0) / 170.0) ** 2)


class Sheet:
    """A ChromIQ i1iSis chart on paper, from its side file; *truth(slot)*
    is each patch's invented reflectance (a function of wavelength)."""

    def __init__(self, side, page=0, offset_mm=(0.0, 0.0), bar=True):
        self.side = side
        self.page = page
        self.dx, self.dy = offset_mm
        self.bar = bar
        self.C, self.R = int(side["columns"]), int(side["rows"])
        self.gx, self.gy, _gw, _gh = side["grid_mm"]
        self.pw, self.ph = side["patch_mm"]
        self.bx, self.by, self.bw, self.bh = side["bar_mm"]
        self.dmx = side.get("diamond_x_mm") or []
        self.dsz = side.get("diamond_size_mm") or [5.0, 2.5]
        self.paper_w, self.paper_h = side["paper_mm"]

    @staticmethod
    def truth(slot, nm):
        """Patch *slot*'s reflectance at *nm* (invented, smooth, distinct)."""
        base = 0.05 + 0.85 * ((slot * 37) % 101) / 100.0
        tilt = (((slot * 13) % 7) - 3) / 3.0 * 0.15
        r = base + tilt * (nm - 555.0) / 175.0
        return min(max(r, 0.02), 0.95)

    def refl(self, x_mm, y_mm, nm):
        x, y = x_mm - self.dx, y_mm - self.dy
        if not (0 <= x <= self.paper_w and 0 <= y <= self.paper_h):
            return None
        if self.bar and self.bx <= x <= self.bx + self.bw and \
                self.by <= y <= self.by + self.bh:
            return 0.03
        c = (x - self.gx) / self.pw
        r = (y - self.gy) / self.ph
        if 0 <= c < self.C and 0 <= r < self.R:
            slot = self.page * self.C * self.R + int(c) * self.R + int(r)
            return self.truth(slot, nm)
        return 0.88


class SimIsis:
    """The transport the session talks to (write / read / now / sleep)."""

    def __init__(self, faults=(), firmware=FIRMWARE, usb_pid=0x2006,
                 hello=True, gain_scale=1.0):
        self.clock = 0.0
        self.out = []              # (ready_time, bytes)
        self.busy_until = 0.0
        self.x, self.y = 0, 0
        self.motors = False
        self.lamp = None           # None or level
        self.s_t = 4
        self.sheet = None
        self.faults = set(faults)
        self.firmware = firmware
        self.usb_pid = usb_pid
        self.box = None
        self.sent = []             # every line, in order
        self.violations = []
        self.unplugged = False
        self.gain_scale = gain_scale * (0.5 if "dim_lamp" in self.faults
                                        else 1.0)
        self.row_sweeps = 0
        self.moves_with_sheet = 0
        #: how far the sheet is in the feed (counts; the sim's model: it
        #: comes out when the paper has run back past where it was laid)
        self.sheet_depth = 0
        self.fed_out = 0
        if hello:
            self._emit(b"DSCA\r\n", 0.15)

    # ---- transport API ------------------------------------------------------
    def now(self):
        return self.clock

    def sleep(self, s):
        self.clock += max(0.0, s)

    def close(self):
        pass

    def read(self, timeout):
        if self.unplugged and not self.out:
            from workflow.isis.drive.transport import TransportError
            raise TransportError("USB read failed (the device is gone)")
        if not self.out:
            self.clock += timeout
            return b""
        t, data = self.out[0]
        if t > self.clock + timeout:
            self.clock += timeout
            return b""
        self.out.pop(0)
        self.clock = max(self.clock, t)
        return data

    def write(self, data):
        if self.unplugged:
            from workflow.isis.drive.transport import TransportError
            raise TransportError("USB write failed (the device is gone)")
        if not (data.startswith(b"\x1b") and data.endswith(b"\r\n")):
            self._violate(f"not a command line: {data!r}")
        text = data[1:-2].decode("ascii")
        self.sent.append(text)
        if self.out or self.clock + 1e-9 < self.busy_until:
            self._violate(f"{text!r} written before the last answer was "
                          "read (a command during a move or a sweep)")
        if not any(re.match(f, text) for f in FORMS):
            self._violate(f"{text!r} is not a recorded form")
        self._do(text)

    # ---- helpers ------------------------------------------------------------
    def _violate(self, why):
        self.violations.append(why)
        raise SimViolation(why)

    def _emit(self, data, after):
        t = max(self.clock, self.out[-1][0] if self.out else 0.0) + after
        self.out.append((t, data))
        self.busy_until = max(self.busy_until, t)

    def _line(self, text, after=ANSWER):
        self._emit(text.encode("ascii") + b"\r\n", after)

    def lay_sheet(self, side, page=0, offset_mm=(0.0, 0.0)):
        self.sheet = Sheet(side, page, offset_mm,
                           bar="no_bar" not in self.faults)
        self.sheet_depth = 0

    def leave_inside(self, side, depth_counts):
        """A sheet left inside (a jam, a lost link): *depth_counts* in."""
        self.lay_sheet(side)
        self.sheet_depth = depth_counts

    # ---- commands -----------------------------------------------------------
    def _do(self, text):
        w = text.split()
        if f"no_answer:{text}" in self.faults:
            return
        if f"garbled:{text}" in self.faults:
            self._line("Z?#%")
            return
        if text == "I":
            self._line(f"DSCA sn:00000 v{self.firmware}")
        elif text == "I C":
            self._line("DSCA Chip 0000000000000000")
        elif text == "I M":
            self._line(f"DSCA Position X: {self.x & 0xFFFF:04X} "
                       f"Y: {self.y & 0xFFFF:04X} ")
        elif w[0] == "L":
            if w[1] == "0":
                self.lamp = None
                self._line("ZL0   0    1   2 ")
            elif w[1] == "1":
                lvl = int(w[2], 16)
                if lvl > 0x5E:
                    self._violate("lamp level above the recorded 5e")
                self.lamp = lvl
                self._line(f"ZL1{lvl:4x} ")
            else:
                self._line(f"ZL{w[1]}   0 ")
        elif w[0] == "S" and w[1] == "t":
            self.s_t = int(w[2], 16)
            self._line("ZSt")
        elif w[0] == "S" and w[1] == "d":
            self._line("ZSd")
        elif w[0] == "T":
            self._line(f"AT{w[1]}")
            self._line(f"ZT{w[1]}")
        elif w[0] == "m":
            if w[1] == "T":
                self.motors = w[2] == "00ff"
                self._line("ZMT")
            elif w[1] == "F":
                self._line("ZMF")
            elif w[1] == "Y":
                self.y = 0
                self._line("ZMY")
            elif w[1] == "H":
                if not self.motors:
                    self._violate("home with the motors off")
                self._line("AMH")
                self._line("ZMH", HOME_TIME * min(1.0, abs(self.x) / 3000 + 0.1))
                self.x = 0
        elif w[0] == "M":
            self._move(s16(int(w[2], 16)), s16(int(w[3], 16)))
        elif w[0] == "S" and w[1] == "g":
            self._scan(int(w[2], 16), int(w[4], 16), int(w[5], 16), text)
        elif w[0] == "b":
            off = int(w[2], 16)
            if off % 0x80 or off > 0x1F80:
                self._violate("a memory read outside the recorded offsets")
            self._emit(f"Ab:{0xF8000 + off:08X}:0080\r\n".encode()
                       + self._memory(off) + b"Zb\r\n", ANSWER)

    def _memory(self, off):
        mem = bytearray(0x2000)
        struct.pack_into(">36f", mem, 0x180, *W)
        return bytes(mem[off:off + 0x80])

    def _move(self, x, y):
        if not self.motors:
            self._violate("a move with the motors off")
        if not X_RANGE[0] <= x <= X_RANGE[1]:
            self._violate(f"X {x} outside the head's range")
        dt = max(abs(x - self.x) / X_MM / X_SPEED,
                 abs(y - self.y) / Y_MM / Y_SPEED) + 0.01
        if self.sheet is not None and "jam" in self.faults \
                and self.moves_with_sheet >= 5:
            y = self.y + (y - self.y) // 3
        if self.sheet is not None and "short_move" in self.faults \
                and self.moves_with_sheet == 0:
            y -= 20
        if self.sheet is not None:
            self.moves_with_sheet += 1
            self.sheet_depth += y - self.y
            if y < self.y and self.sheet_depth <= 0:
                self.sheet = None          # out at the entry
                self.fed_out += 1
        self.x, self.y = x, y
        self._line("AM")
        self._line("ZM", dt)

    # ---- scans --------------------------------------------------------------
    def gain(self):
        if self.lamp is None:
            return 0.0
        # S t 4 and level 47 put the white tile's peak near 52,000
        return (52000.0 - DARK) / max(w_at(lam(p)) * lamp_shape(p)
                                      for p in range(6, 123)) \
            * (self.lamp / 0x47) * (4.0 / self.s_t) ** 0.25 * self.gain_scale

    def _reading(self, x_counts, y_counts):
        """134 pixel values with the head at X, the paper counter at Y."""
        g = self.gain()
        if x_counts <= 6:
            refl = w_at                       # the white reference at home
        else:
            x_mm = x_counts / X_MM - HOME_LEFT_MM
            y_mm = (y_counts - LEADING_EDGE_Y) / Y_MM
            sheet = self.sheet

            def refl(nm):
                r = sheet.refl(x_mm, y_mm, nm) if sheet else None
                return 0.85 if r is None else r
        px = []
        for p in range(134):
            if p < 5:
                px.append(10940)
            elif 6 <= p < 123:
                px.append(int(round(min(65535, DARK + g * lamp_shape(p)
                                        * refl(lam(p))))))
            else:
                px.append(int(DARK))
        return px

    def _scan(self, n, vx, vy, text):
        vx_s, vy_s = s16(vx), s16(vy)
        total = n + 5
        direction = 1 if vx_s > 0 else (-1 if vx_s < 0 else 0)
        if direction and not self.motors:
            self._violate("a sweep with the motors off")
        x0, y0 = self.x, self.y
        moving_row = direction != 0 and n > 300
        if moving_row:
            self.row_sweeps += 1
        recs = [b"\x00\xff\r\n" + bytes(278) + b"\xaa" * 102 + b"\x7f\x7f\r\n"]
        for i in range(1, total):
            tag = total - i
            lag = max(0, i - 7)
            xt = lag * 9 if direction else 0
            yt = int(round(lag * 21.9)) if (vy_s == 9 and not direction) \
                else 0
            if direction > 0:
                hx = x0 + xt
            elif direction < 0:
                hx = x0 - xt - 12
            else:
                hx = x0
            if not X_RANGE[0] - 60 <= hx <= X_RANGE[1]:
                self._violate(f"a sweep takes the head to X {hx}")
            pix = [65535] * 134 if i == 1 else self._reading(hx, y0 + yt)
            body = struct.pack(">134H", *pix) + struct.pack("<hh", xt, yt) \
                + bytes(4) + struct.pack("<H", (0x11 * i) & 0xFFFF)
            extra = b"\xaa" * 102 if i == 1 else bytes((i + k) & 0xFF
                                                     for k in range(102))
            comp = (~tag) & 0xFFFF
            if "bad_check" in self.faults and moving_row \
                    and self.row_sweeps == 1 and i == 50:
                comp ^= 1
            recs.append(struct.pack("<H", tag) + b"\r\n" + body + extra
                        + struct.pack("<H", comp) + b"\r\n")
        data = b"\x1bDSCA-SCAN\r\n" + b"".join(recs) + b"\x1bDSCA-END\r\n"
        self._line("ASg " + " ".join(text.split()[2:]))
        if "unplug_mid_sweep" in self.faults and moving_row:
            self._emit(data[:len(data) // 2], total * PERIOD / 2)
            self.unplugged = True
            return
        self._emit(data, total * PERIOD)
        if direction:
            self.x = x0 + direction * (n - 2) * 9
        if vy_s == 9 and not direction:
            self.y = y0 + int(round((total - 7) * 21.9))
            if self.sheet is not None:
                self.sheet_depth += self.y - y0
