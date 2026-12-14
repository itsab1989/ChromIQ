# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""THE ONE SWITCH FOR A PRINTER PROFILE MEASURED WITH A CAMERA (Preferences >
Beta, 4.3.107).

Since 4.3.108 this is a part of the one camera switch, Preferences >
Beta > "Camera profiles" (`workflow.camera_beta`); the functions below are
that switch's.

Basti, 2026-12-13: *"will be part of the next update if you agree that it is
worth trying. same care as always"*. The pattern is
:mod:`workflow.camera_frame.support`.

With the switch ON, and only then, the scanner and camera window's "Usage
scenario" list gets two more entries, below the three it always had:

* "A profile for my camera, so it can stand in for a measuring instrument";
* "A profile for my printer, measured with this camera".

Inside those two entries, and only there, the window reads raw photos and
offers the light fall-off and lens rows, even while the DCP and the frame for
camera photos Betas are off (DESIGN §1a, §8). Outside them those rows appear
under their own switches, exactly as before.

**Restart to apply**, like the other Betas: the value is read ONCE per process
(``main()`` latches it before the window is built). With the switch off,
nothing of this feature is built or read.
"""

from __future__ import annotations

# 4.3.108: ONE switch for every camera Beta (`workflow.camera_beta`,
# Basti 2026-12-14). These names stay so that every caller keeps
# asking the same question; they all answer from that one switch.
from workflow.camera_beta import (  # noqa: E402,F401
    SETTING, stored_value, latch_from, set_enabled_for_this_process,
    latched_value, fixed_value)
from workflow.camera_beta import enabled as camera_printer_enabled  # noqa: E402,F401
