# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""4.3.122: ONE WHOLE ROW IN THE LOG, for an instrument whose rows nobody has recorded (a first
i1Pro). A tester sends one log; when a row could not be used, everything needed to find out why,
and to cut the row again, stands in it: what the instrument was asked and said, every time of the
pass, where the arm stood, where the row should lie and where it seems to lie, and the colour of
every reading (L*a*b*, rounded to 0.1).

The report is one JSON text, written in numbered parts (a log line has a length limit) into the
table's log and the app log alike::

    row report p1 row5 try1 part 2/6: |...|

No serial number, no path, no name of a person or a project. A record only: nothing is sent and
nothing is decided here."""
from __future__ import annotations

import base64
import json
import re
import struct
import zlib

#: characters of the report in one line (core.app_log.MAX_LINE is 1200)
PART = 1000
TAG = "row report"
_LINE = re.compile(TAG + r" p(\d+) row(\d+) try(\d+) part (\d+)/(\d+): \|(.*?)\|")


def pack_lab(lab) -> str:
    """Every reading's L*, a*, b* in tenths, as differences to the reading before, squeezed."""
    flat, last = [], (0, 0, 0)
    for row in lab:
        now = tuple(max(-3000, min(3000, int(round(10.0 * float(v))))) for v in row)
        flat += [a - b for a, b in zip(now, last)]
        last = now
    raw = struct.pack(f"<{len(flat)}h", *flat)
    return base64.urlsafe_b64encode(zlib.compress(raw, 9)).decode("ascii")


def unpack_lab(text: str) -> "list[list[float]]":
    raw = zlib.decompress(base64.urlsafe_b64decode(text.encode("ascii")))
    flat = struct.unpack(f"<{len(raw) // 2}h", raw)
    out, last = [], [0, 0, 0]
    for k in range(0, len(flat), 3):
        last = [a + b for a, b in zip(last, flat[k:k + 3])]
        out.append([v / 10.0 for v in last])
    return out


def lines(page: int, row: int, attempt: int, report: dict) -> "list[str]":
    text = json.dumps(report, separators=(",", ":"), default=str).replace("|", "/")
    parts = [text[i:i + PART] for i in range(0, len(text), PART)]
    return [f"{TAG} p{page} row{row} try{attempt} part {k}/{len(parts)}: |{p}|"
            for k, p in enumerate(parts, 1)]


def read(log_text: str) -> "list[dict]":
    """The whole reports in a log, in order; one with a part missing is left out."""
    out, begun = [], {}
    for m in _LINE.finditer(log_text):
        key, k, n = m.group(1, 2, 3), int(m.group(4)), int(m.group(5))
        parts = [] if k == 1 else begun.get(key, [])
        if len(parts) != k - 1:
            begun.pop(key, None)
            continue
        parts.append(m.group(6))
        begun[key] = parts
        if k == n:
            try:
                out.append(json.loads("".join(begun.pop(key))))
            except ValueError:
                pass
    return out
