# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""Driving an X-Rite i1iSis from ChromIQ (Beta, first try).

Learned ONLY from the USB recordings of one i1iSis XL owner's i1Profiler
sessions (issue 219, 2026-12-04; `facts`). Nothing here comes from a
maker's program, driver or SDK.

Layers (each one below talks only to the one under it):

``transport``  FTDI over pyusb, the recorded set-up; the gate again at the wire
``framing``    command bytes, answer lines, memory blocks, scans and their check
``lines``      THE GATE: the only command forms that may be sent, with bounds
``family``     one session with any i1iSis: the single writer, one command
               outstanding, timeouts, the recorded sequences, the safe ending
``profiles``   per model: scales, widths, levels (``isis_xl``), and the
               closest-profile rule (never a refusal for model or firmware)
``tracking``   the bar, the columns and the rows of a ChromIQ i1iSis chart
``spectra``    raw sweeps to reflectance spectra and a ``.ti3``
``job``        a whole page, no UI

Pure standard library except ``spectra`` (numpy) and the USB opening (pyusb).
"""
