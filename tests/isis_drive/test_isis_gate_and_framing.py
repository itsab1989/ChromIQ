"""The i1iSis gate (what may be sent), the wire format, the transport's
set-up and its gate at the wire, and the model rule (never a refusal)."""
from __future__ import annotations

import re
import struct
from pathlib import Path

import pytest

from workflow.isis.drive import facts as F
from workflow.isis.drive import framing as FR
from workflow.isis.drive import lines as L
from workflow.isis.drive.profiles import choose_profile
from workflow.isis.drive.transport import FtdiIsis, candidates, shape_matches

BOX = L.box_for(330.0, 297.0)
PKG = Path(__file__).resolve().parents[2] / "workflow" / "isis" / "drive"


# ---- the gate ------------------------------------------------------------------

@pytest.mark.parametrize("text", sorted(L.FIXED) + [
    "M A 0000 0000", "M A fffa 0000", "M A 0bf6 1e6d", "M A 0000 d932",
    "M A 0000 f988", "S g 0001 0010 0000 0000", "S g 0008 0010 0000 0000",
    "S g 00a1 0010 0000 0009", "S g 0154 0010 0017 1994",
    "S g 0154 0010 ffe9 c46e", "S g 0151 0010 0017 0000", "L 1 00",
    "L 1 47", "L 1 5e", "S t 0003", "S t 0006", "b 2 0000 0080",
    "b 2 1f80 0080"])
def test_recorded_forms_pass(text):
    L.check_text(text, BOX)


@pytest.mark.parametrize("text,why", [
    ("b 1 0000 0080", "recorded"),            # another memory command
    ("b 2 0000 0100", "recorded"),            # a longer block
    ("b 2 2000 0080", "offsets"),             # outside the recorded area
    ("b 2 0040 0080", "offsets"),             # not on a block
    ("B 2 0000 0080", "recorded"),
    ("W 2 0000 0080", "recorded"),
    ("L 1 5f", "lamp level"),
    ("L 1 ff", "lamp level"),
    ("L 2 01", "recorded"),
    ("S t 0002", "S t"),
    ("S t 0007", "S t"),
    ("m H 0020 0000", "recorded"),
    ("M A fff0 0000", "outside"),             # X below -6
    ("M A 1200 0000", "outside"),             # X beyond the XL's box
    ("M A 0000 3000", "outside"),             # far past the sheet
    ("S g 0009 0010 0000 0000", "at rest"),
    ("S g 0154 0010 0018 0000", "speed"),
    ("S g 0154 0010 0017 0100", "skew"),
    ("S g 0154 0010 0000 0010", "paper speed"),
    ("S g 0300 0010 0017 0000", "wider"),
    ("S g 0154 0011 0017 0000", "recorded"),
    ("I X", "recorded"), ("", "recorded"), ("I\r\nb 1 0000 0080", "recorded"),
])
def test_other_forms_are_refused(text, why):
    with pytest.raises(L.ForbiddenLine, match=why):
        L.check_text(text, BOX)


def test_bytes_must_be_one_line():
    L.check_bytes(b"\x1bI M\r\n", BOX)
    for bad in (b"I M\r\n", b"\x1bI M", b"\x1bI M\r\n\x1bI\r\n",
                b"\x1bI M\r\n ", b"\x1b\xffI\r\n"):
        with pytest.raises(L.ForbiddenLine):
            L.check_bytes(bad, BOX)


def test_a_memory_write_cannot_be_spelled_in_the_package():
    """The only memory command written anywhere in the drive is the read of
    the recorded form (owner: no memory or configuration writes)."""
    hits = []
    for p in sorted(PKG.rglob("*.py")):
        for line in p.read_text("utf-8").splitlines():
            if re.search(r'f?["\']b \d', line):
                hits.append((p.name, line.strip()))
    assert hits == [("family.py", 'text = f"b 2 {off:04x} 0080"')], hits


def test_the_box_of_the_standard_model_is_narrower():
    std = L.box_for(F.STANDARD_MAX_SHEET_W_MM.value, 297.0)
    assert std.x_max < BOX.x_max
    # safety review B3: the head stays over the slot (no 21 mm extra);
    # the recorded 3,062 is the floor
    assert std.x_max == F.X_MAX_RECORDED.value == 3062
    assert L.box_for(F.XL_MAX_SHEET_W_MM.value, 297.0).x_max == 4327
    with pytest.raises(L.ForbiddenLine):
        L.check_text(f"M A {FR.hex16(std.x_max + 1)} 0000", std)


# ---- framing -------------------------------------------------------------------

def test_parameters_are_signed_16_bit_lower_case_hex():
    assert FR.hex16(-6) == "fffa" and FR.hex16(0x5EE) == "05ee"
    assert FR.signed16(0xD932) == -9934
    assert FR.command("I M") == b"\x1bI M\r\n"
    with pytest.raises(ValueError):
        FR.command("I\r\nI")


def test_answers_in_the_recorded_forms():
    ident = FR.parse_identity("DSCA sn:12345 v03.00c")
    assert (ident.code, ident.firmware) == ("DSCA", "03.00c")
    assert FR.parse_position("DSCA Position X: 05EE Y: FCC4 ") == (0x5EE,
                                                                   -828)
    assert FR.parse_numbers("ZL0   0    1   2 ", "ZL0") == [0, 1, 2]
    for bad in ("DSCA Position X: 05EE", "DSCA sn 12345"):
        with pytest.raises(FR.FrameError):
            (FR.parse_position if "Position" in bad
             else FR.parse_identity)(bad)


def _record(i, total, x=0, comp_flip=0):
    if i == 0:
        return b"\x00\xff\r\n" + bytes(278) + b"\xaa" * 102 + b"\x7f\x7f\r\n"
    tag = total - i
    body = struct.pack(">134H", *([1000] * 134)) + struct.pack(
        "<hh", x, 0) + bytes(4) + struct.pack("<H", i)
    return (struct.pack("<H", tag) + b"\r\n" + body + bytes(102)
            + struct.pack("<H", (~tag & 0xFFFF) ^ comp_flip) + b"\r\n")


def test_a_scan_is_checked_record_by_record():
    n = 3
    good = b"".join(_record(i, n + 5) for i in range(n + 5))
    recs = FR.parse_scan(good, n)
    assert len(recs) == n + 5 and recs[1].tag == n + 4
    with pytest.raises(FR.FrameError, match="bytes"):
        FR.parse_scan(good[:-1], n)
    bad = b"".join(_record(i, n + 5, comp_flip=(i == 4)) for i in range(n + 5))
    with pytest.raises(FR.FrameError, match="check"):
        FR.parse_scan(bad, n)
    swapped = (_record(0, 8) + _record(2, 8) + _record(1, 8)
               + b"".join(_record(i, 8) for i in range(3, 8)))
    with pytest.raises(FR.FrameError, match="order"):
        FR.parse_scan(swapped, n)


def test_the_reader_splits_lines_blocks_and_scans():
    rd = FR.Reader()
    scan = b"".join(_record(i, 6) for i in range(6))
    rd.feed(b"DSCA\r\nZLb   0 \r\nAb:000F8000:0080\r\n" + bytes(128)
            + b"Zb\r\nASg 0001 0010 0000 0000\r\n")
    rd.feed(FR.SCAN_START + scan[:100])
    got = []
    while (m := rd.take()) is not None:
        got.append((m.kind, m.text))
    assert got == [("line", "DSCA"), ("line", "ZLb   0 "),
                   ("mem", "Ab:000F8000:0080"), ("line", "Zb"),
                   ("line", "ASg 0001 0010 0000 0000")]
    rd.feed(scan[100:] + FR.SCAN_END)
    m = rd.take()
    assert m.kind == "scan" and len(m.data) == 6 * 388


# ---- the transport ---------------------------------------------------------------

class _Ep:
    def __init__(self, a):
        self.bEndpointAddress, self.bmAttributes, self.wMaxPacketSize = a, 2, 64


class _Intf:
    bInterfaceClass = bInterfaceSubClass = bInterfaceProtocol = 0xFF

    def endpoints(self):
        return [_Ep(0x02), _Ep(0x81)]


class _Dev:
    idVendor, bcdDevice = 0x0971, 0x0400

    def __init__(self, pid=0x2006):
        self.idProduct = pid
        self.ctrl = []
        self.written = []

    def __getitem__(self, i):
        return [_Intf()]

    def get_active_configuration(self):
        return None

    def ctrl_transfer(self, *a):
        self.ctrl.append(a)

    def write(self, ep, data, timeout):
        self.written.append(bytes(data))
        return len(data)


class _Core:
    class USBError(Exception):
        pass


class _Util:
    @staticmethod
    def claim_interface(dev, i):
        pass

    @staticmethod
    def release_interface(dev, i):
        pass

    @staticmethod
    def dispose_resources(dev):
        pass


def test_the_set_up_is_the_recorded_one(monkeypatch):
    import workflow.isis.drive.transport as TR
    monkeypatch.setattr(TR.time, "sleep", lambda s: None)
    dev = _Dev()
    t = FtdiIsis(dev, _Core, _Util)
    t.setup()
    want = [(0x40, r, v, i, None, 1000) for r, v, i in F.SETUP.value] + [
        (0x40, r, v, i, None, 1000) for (r, v, i), _w in F.DTR_PULSE.value]
    assert dev.ctrl == want
    assert dev.written == []          # no i1iSis command in the set-up


def test_the_gate_again_at_the_wire():
    dev = _Dev()
    t = FtdiIsis(dev, _Core, _Util)
    with pytest.raises(L.ForbiddenLine):
        t.write(b"\x1bI\r\n")         # no box yet: nothing is sent
    t.box = BOX
    t.write(b"\x1bI\r\n")
    for bad in (b"\x1bb 1 0000 0080\r\n", b"\x1bL 1 ff\r\n",
                b"\x1bM A 2000 0000\r\n"):
        with pytest.raises(L.ForbiddenLine):
            t.write(bad)
    assert dev.written == [b"\x1bI\r\n"]


def test_which_devices_are_opened():
    xl, pro, table, other = (_Dev(0x2006), _Dev(0x2000), _Dev(0x2004),
                             _Dev(0x2008))
    munki, huey = _Dev(0x2007), _Dev(0x2005)
    known, maybe, rest = candidates([pro, table, xl, other, munki, huey])
    assert known == [xl] and maybe == [other] and rest == []
    assert shape_matches(other) == []


class _OtherIntf(_Intf):
    """Another interface class, the same two bulk endpoints plus one."""
    bInterfaceClass = 0x02

    def endpoints(self):
        return [_Ep(0x02), _Ep(0x81), _Ep(0x83)]


class _NoBulk(_Intf):
    def endpoints(self):
        return [_Ep(0x83)]


def test_a_device_of_another_shape_is_offered_a_first_try_never_none():
    """Review S7: an X-Rite device shaped differently from the recorded
    XL is offered (as a possible i1iSis, the person decides) as long as it
    has the two bulk endpoints the drive talks through; one without them is
    listed for the log, never silently dropped."""
    from workflow.isis.drive.transport import seen_line
    odd_cls = type("OddDev", (_Dev,), {"__getitem__":
                                       lambda self, i: [_OtherIntf()]})
    nob_cls = type("NoBulkDev", (_Dev,), {"__getitem__":
                                          lambda self, i: [_NoBulk()]})
    odd, nob = odd_cls(0x2008), nob_cls(0x2009)
    known, maybe, rest = candidates([odd, nob, _Dev(0x2000)])
    assert known == [] and maybe == [odd] and rest == [nob]
    assert shape_matches(odd)                      # it does differ ...
    line = seen_line(odd)
    assert line.startswith("0971:2008") and "shape differs" in line
    assert "0971:2000 (i1Pro / i1Pro 2)" in seen_line(_Dev(0x2000))


# ---- models ----------------------------------------------------------------------

@pytest.mark.parametrize("pid,fw", [(0x2006, "03.00c"), (0x2006, "09.99z"),
                                    (0x2007, "01.00a"), (None, ""),
                                    (0x1234, "x")])
def test_a_model_or_firmware_is_never_refused(pid, fw):
    c = choose_profile(pid, "DSCA", fw)
    assert c.profile.max_sheet_w_mm > 0
    assert c.first_try == (not (pid == 0x2006 and fw == "03.00c"))


def test_the_closest_profile_takes_the_width_the_person_gives():
    c = choose_profile(0x2007, "DSCA", "01.00a", sheet_w_mm=230)
    assert c.profile.max_sheet_w_mm == 230 and not c.profile.recorded
    c = choose_profile(0x2007, "DSCA", "01.00a", sheet_w_mm=500)
    assert c.profile.max_sheet_w_mm == F.XL_MAX_SHEET_W_MM.value


def test_every_fact_names_its_source():
    for name in dir(F):
        v = getattr(F, name)
        if isinstance(v, F.Fact):
            assert v.source and v.confidence in (
                "known", "fit", "belief", "spec", "first-try"), name
