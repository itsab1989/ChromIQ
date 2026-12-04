#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""Replay a USB recording of an i1iSis session (USBPcap .pcap) through the drive's own code.

The independent check of the i1iSis drive (Beta, first try): the simulator in
``tests/isis_drive/sim.py`` shares the drive's beliefs, so only a REAL
recording can catch a wrong one. Run this before every release that changes
``workflow/isis/drive/`` (review S11, 2026-12-04):

    python3 -I scripts/isis_drive_replay.py RECORDING.pcap [CHART.isis.json]

Prints numbers only (never a serial number, memory, or a reading):

* every host line through THE GATE (``lines.check_bytes``, the XL box for the
  chart's sheet), with the head position the device last reported, so a
  sweep's end is checked too; the refused forms are listed;
* every device message through ``framing.Reader`` and every scan through
  ``framing.parse_scan`` (bad frames counted);
* with the chart's side file: where ``tracking`` finds the bar in the
  recorded Y scan and bar sweep, and the recorded row positions minus
  ChromIQ's rule (counts and mm), the check that decided ``ROW_Y_OFFSET``.

A recording is a tester's file: it is read as data, never executed, never
committed. Run with ``python3 -I`` so nothing beside it is imported.
"""
from __future__ import annotations

import collections
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from workflow.isis.drive import facts as F  # noqa: E402
from workflow.isis.drive import framing as FR  # noqa: E402
from workflow.isis.drive import lines as L  # noqa: E402
from workflow.isis.drive import tracking as T  # noqa: E402
from workflow.isis.drive.family import Scan  # noqa: E402

_USBPCAP = 249


def read_packets(path: Path) -> list:
    """USBPcap records: (time, device, endpoint, transfer, info, payload)."""
    data = path.read_bytes()
    magic = struct.unpack("<I", data[:4])[0]
    if magic == 0xA1B2C3D4:
        scale = 1e6
    elif magic == 0xA1B23C4D:
        scale = 1e9
    else:
        raise SystemExit("not a little-endian pcap file")
    link = struct.unpack("<I", data[20:24])[0]
    if link != _USBPCAP:
        raise SystemExit(f"not a USBPcap recording (link type {link})")
    off, out = 24, []
    while off + 16 <= len(data):
        ts_s, ts_u, incl, _orig = struct.unpack("<IIII", data[off:off + 16])
        off += 16
        rec = data[off:off + incl]
        off += incl
        if len(rec) < 27:
            continue
        hlen, _irp, _st, _fn, info, _bus, dev, ep, xfer, _dl = struct.unpack(
            "<HQIHBHHBBI", rec[:27])
        out.append((ts_s + ts_u / scale, dev, ep, xfer, info, rec[hlen:]))
    return out


def bulk_events(path: Path) -> list:
    """('H', line bytes) host commands and ('D', payload) device data of the
    one device that talks on bulk 0x02 / 0x81 (FTDI status bytes stripped)."""
    pk = read_packets(path)
    devs = collections.Counter(p[1] for p in pk if p[3] == 3 and p[2] == 0x02)
    if not devs:
        raise SystemExit("no bulk OUT 0x02 traffic in this recording")
    dev = devs.most_common(1)[0][0]
    ev = []
    for _t, d, ep, xfer, info, data in pk:
        if d != dev or xfer != 3 or not data:
            continue
        if ep == 0x02 and (info & 1) == 0:
            ev.append(("H", bytes(data)))
        elif ep == 0x81 and (info & 1) == 1:
            payload = b"".join(data[i + 2:i + 64]
                               for i in range(0, len(data), 64))
            if payload:
                ev.append(("D", payload))
    return ev


def main(argv: "list[str]") -> int:
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0 if argv else 2
    ev = bulk_events(Path(argv[0]))
    side = json.loads(Path(argv[1]).read_text("utf-8")) if len(argv) > 1 \
        else None
    sheet_len = float(side["paper_mm"][1]) if side else 297.0
    box = L.box_for(F.XL_MAX_SHEET_W_MM.value, sheet_len)
    print(f"box (XL, sheet {sheet_len:.0f} mm long): {box}")
    allowed, refused = 0, collections.Counter()
    rd = FR.Reader()
    kinds, bad = collections.Counter(), 0
    last, pos = "", (0, 0)
    scans = {}
    rows_y, prev_move = [], None
    for who, b in ev:
        if who == "H":
            last = b[1:-2].decode("ascii", "replace")
            try:
                L.check_bytes(b, box)
                if last.startswith("S g"):
                    L.check_text(last, box, at=pos)
                allowed += 1
            except L.ForbiddenLine as exc:
                refused[str(exc)] += 1
            if last.startswith("S g 0154") and prev_move:
                rows_y.append(FR.signed16(int(prev_move.split()[3], 16)))
            if last.startswith("M A"):
                prev_move = last
            continue
        rd.feed(b)
        while True:
            try:
                m = rd.take()
            except FR.FrameError:
                bad += 1
                rd.buf.clear()
                break
            if m is None:
                break
            kinds[m.kind] += 1
            if m.kind == "line" and m.text.startswith("DSCA Position"):
                pos = FR.parse_position(m.text)
            if m.kind == "scan" and last.startswith("S g"):
                try:
                    recs = FR.parse_scan(m.data, int(last.split()[2], 16))
                except FR.FrameError:
                    bad += 1
                    continue
                if last.startswith("S g 00a1") and "y" not in scans:
                    scans["y"] = Scan(last, pos[0], pos[1], recs[2:])
                if last.startswith("S g 0151 0010 0017") and "x" not in scans:
                    scans["x"] = Scan(last, pos[0], pos[1], recs[2:])
    print(f"host lines: {allowed} allowed, {sum(refused.values())} refused")
    for text, n in refused.items():
        print(f"    {n} x {text}")
    print(f"device messages: {dict(kinds)}, bad frames {bad}")
    if side is None or "y" not in scans:
        return 1 if refused or bad else 0
    geo = T.ChartGeometry.from_side(side)
    y_per, x_per = F.Y_PER_MM.value, F.X_PER_MM.value
    top, bottom = T.find_bar_y(scans["y"], geo.bar_h * y_per)
    print(f"bar Y {top}..{bottom}")
    if "x" in scans:
        print("bar X", T.find_bar_x(scans["x"], geo.bar_w * x_per))
    place = T.Placement(top, bottom)
    diffs = [rows_y[r] - T.row_y(geo, place, r, y_per)
             for r in range(min(len(rows_y), geo.rows))]
    if diffs:
        worst = max(map(abs, diffs))
        print(f"rows {len(diffs)}: recorded minus ChromIQ (counts): {diffs}")
        print(f"max |diff| {worst} counts = {worst / y_per:.2f} mm")
    n = T.sweep_samples(geo, x_per, F.X_HOME_LEFT_OF_PAPER_MM.value, box.x_max)
    print(f"ChromIQ's row sweep for this chart: {n} samples "
          f"(recorded: {F.ROW_SWEEP_N_RECORDED.value})")
    return 1 if refused or bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
