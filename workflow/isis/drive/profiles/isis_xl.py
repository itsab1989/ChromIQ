# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""The X-Rite i1iSis XL, as recorded (issue 219, `..facts`)."""
from __future__ import annotations

from .. import facts as F
from . import Profile

PROFILE = Profile(
    key="isis_xl",
    name="i1iSis XL",
    usb_pids=(F.PID_XL.value,),
    id_code="DSCA",
    recorded_firmware=("03.00c",),
    max_sheet_w_mm=F.XL_MAX_SHEET_W_MM.value,
    x_per_mm=F.X_PER_MM.value,
    y_per_mm=F.Y_PER_MM.value,
    home_left_of_paper_mm=F.X_HOME_LEFT_OF_PAPER_MM.value,
    lamp_level=F.LAMP_LEVEL_USUAL.value,
    s_t=F.S_T_USUAL.value,
    recorded=True,
)
