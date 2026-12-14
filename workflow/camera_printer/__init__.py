# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""A printer profile measured with a camera (Preferences > Beta, 4.3.107).

The design is ``~/Desktop/ChromIQ-work/2026-12-13_camera_printer_design/
DESIGN.md`` (§8 overrides §1), approved by Basti on 2026-12-13. Two usage
scenarios in the scanner and camera window, both only with the Beta on:

* "A profile for my camera, so it can stand in for a measuring instrument":
  the camera reference, built from a photo of a run's chart that was also
  measured with a spectrophotometer (:mod:`.reference`, :mod:`.accuracy`);
* "A profile for my printer, measured with this camera": a later run's chart
  photographed and measured through that reference (:mod:`.values`), handed
  to the run, and built in Build Profile.

:mod:`.checks` holds the warnings (ids and numbers, never sentences); the
sentences are the M-CAMPRINT-* block of ``workflow/measurement_messages.py``.
"""
