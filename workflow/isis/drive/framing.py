# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""The i1iSis wire format, as recorded (issue 219, `facts` R1/R2).

Host: ``ESC`` + ASCII + ``CR LF``; parameters 4-digit lower-case hex, signed
16-bit. Device: text lines ending ``CR LF`` (``A<cmd>`` started, ``Z<cmd>``
done, ``DSCA ...`` answers), a memory block ``Ab:<addr8>:<len4>`` + bytes +
``Zb``, and a scan ``ESC DSCA-SCAN CR LF`` + (n + 5) records of 388 bytes +
``ESC DSCA-END CR LF``.

Nothing here sends anything; :class:`Reader` only parses what it is fed.
Every record is checked (length, CR LF, the tag and its complement, the
countdown, the padding); a malformed scan raises :class:`FrameError`.
"""
from __future__ import annotations

import re
import struct
from dataclasses import dataclass

ESC, CRLF = b"\x1b", b"\r\n"
SCAN_START = b"\x1bDSCA-SCAN\r\n"
SCAN_END = b"\x1bDSCA-END\r\n"
RECORD = 388


class FrameError(Exception):
    """An answer that does not have the recorded form."""


def hex16(v: int) -> str:
    """A parameter: 4-digit lower-case hex, signed 16-bit (-6 = fffa)."""
    v = int(v)
    if not -0x8000 <= v <= 0xFFFF:
        raise ValueError(f"{v} does not fit 16 bits")
    return f"{v & 0xFFFF:04x}"


def signed16(v: int) -> int:
    return v - 0x10000 if v >= 0x8000 else v


def command(text: str) -> bytes:
    """The bytes of one command line."""
    if any(c in text for c in "\r\n\x1b") or not text.isascii():
        raise ValueError("a command is one line of plain ASCII")
    return ESC + text.encode("ascii") + CRLF


def text_of(line: bytes) -> str:
    """A command's text, from its bytes."""
    if not (line.startswith(ESC) and line.endswith(CRLF)):
        raise ValueError("not a command line")
    return line[1:-2].decode("ascii")


# ---- answers -------------------------------------------------------------------

@dataclass(frozen=True)
class Identity:
    code: str          # "DSCA"
    firmware: str      # "03.00c"
    has_serial: bool   # the serial is never kept


_ID = re.compile(r"^(\w+) sn:\s*(\S*) v(\S+)\s*$")
_POS = re.compile(r"^DSCA Position X:\s*([0-9A-Fa-f]{1,4}) Y:\s*"
                  r"([0-9A-Fa-f]{1,4})\s*$")


def parse_identity(line: str) -> Identity:
    m = _ID.match(line)
    if not m:
        raise FrameError("the identity answer does not have the recorded "
                         "form")
    return Identity(m.group(1), m.group(3), bool(m.group(2)))


def parse_position(line: str) -> "tuple[int, int]":
    m = _POS.match(line)
    if not m:
        raise FrameError("the position answer does not have the recorded "
                         "form")
    return signed16(int(m.group(1), 16)), signed16(int(m.group(2), 16))


def parse_numbers(line: str, head: str) -> "list[int]":
    """``ZL0   0    1   2 `` -> [0, 1, 2] for head ``ZL0``. The numbers of
    ``L`` answers are hex as sent (``ZL1  47``)."""
    if not line.startswith(head):
        raise FrameError(f"expected an answer starting {head}")
    rest = line[len(head):].split()
    try:
        return [int(t, 16) for t in rest]
    except ValueError:
        raise FrameError(f"the {head} answer does not have the recorded "
                         "form") from None


# ---- records -------------------------------------------------------------------

@dataclass(frozen=True)
class Record:
    tag: int
    pixels: tuple          # 134 values (bytes 4-271)
    x: int                 # head X travelled since the scan started
    y: int                 # paper Y travelled
    clock: int
    extra: bytes           # bytes 282-383: 0xAA in records 0 and 1, data
                           # otherwise (not decoded; kept with the raw scan)


#: record 0 of every recorded scan: tag bytes 00 FF, check 7F 7F, all zero
RECORD0_TAG, RECORD0_CHECK = b"\x00\xff", b"\x7f\x7f"


def parse_record(raw: bytes, expected_tag: "int | None" = None) -> Record:
    """One record, checked: its length, both line ends, and its check (the
    one's complement of its tag; record 0's fixed bytes). *expected_tag*:
    the countdown value this record must carry."""
    if len(raw) != RECORD:
        raise FrameError(f"a record of {len(raw)} bytes, not {RECORD}")
    if raw[2:4] != CRLF or raw[386:388] != CRLF:
        raise FrameError("a record without its line ends")
    tag = struct.unpack_from("<H", raw, 0)[0]
    comp = struct.unpack_from("<H", raw, 384)[0]
    if expected_tag is None:
        if raw[0:2] != RECORD0_TAG or raw[384:386] != RECORD0_CHECK:
            raise FrameError("a scan whose first record is not the "
                             "recorded one")
    else:
        if comp != (~tag & 0xFFFF):
            raise FrameError("a record whose check does not match")
        if tag != expected_tag:
            raise FrameError("records out of order")
    pixels = struct.unpack_from(">134H", raw, 4)
    x, y = struct.unpack_from("<hh", raw, 272)
    clock = struct.unpack_from("<H", raw, 280)[0]
    return Record(tag, pixels, x, y, clock, bytes(raw[282:384]))


def parse_scan(data: bytes, n: int) -> "list[Record]":
    """The (n + 5) records of one scan, checked: record 0 as recorded, then
    a countdown from n + 4 to 1. Returns them all (records 0 and 1
    included; the caller drops them)."""
    total = n + 5
    want = total * RECORD
    if len(data) != want:
        raise FrameError(f"a scan of {len(data)} bytes, expected {want}")
    return [parse_record(data[i * RECORD:(i + 1) * RECORD],
                         None if i == 0 else total - i)
            for i in range(total)]


def scan_bytes(records: "list[bytes]") -> bytes:
    return b"".join(records)


# ---- the reader ----------------------------------------------------------------

@dataclass(frozen=True)
class Message:
    kind: str            # "line", "mem", "scan"
    text: str = ""
    data: bytes = b""


class Reader:
    """Splits the device's byte stream into messages. Feed bytes, take
    messages; a scan is one message (its bytes, checked by the caller)."""

    def __init__(self):
        self.buf = bytearray()

    def feed(self, data: bytes) -> None:
        self.buf += data

    def take(self) -> "Message | None":
        b = self.buf
        while b.startswith(CRLF):          # an empty line (after a block)
            del b[:2]
        if not b:
            return None
        if b.startswith(SCAN_START[:1]):
            if len(b) < len(SCAN_START):
                return None
            if not b.startswith(SCAN_START):
                raise FrameError("an escape that does not start a scan")
            j = b.find(SCAN_END, len(SCAN_START))
            if j < 0:
                return None
            data = bytes(b[len(SCAN_START):j])
            del b[:j + len(SCAN_END)]
            return Message("scan", data=data)
        j = b.find(CRLF)
        if j < 0:
            if len(b) > 4096:
                raise FrameError("a line without an end")
            return None
        line = bytes(b[:j]).lstrip(b"\x00")
        m = re.match(rb"^Ab:([0-9A-Fa-f]{8}):([0-9A-Fa-f]{4})$", line)
        if m:
            n = int(m.group(2), 16)
            if len(b) < j + 2 + n:
                return None
            data = bytes(b[j + 2:j + 2 + n])
            del b[:j + 2 + n]
            return Message("mem", text=line.decode("ascii"), data=data)
        del b[:j + 2]
        try:
            return Message("line", text=line.decode("ascii"))
        except UnicodeDecodeError:
            raise FrameError("a line that is not plain text") from None
