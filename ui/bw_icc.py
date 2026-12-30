# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
""""Save ICC profile…": the button that stands wherever a black and white
profile is shown (the window after the build, Build Profile, the picture
window), its (i), and what happens on a click.

The file is for picture programs (`workflow.bw_mode.export`). Nothing here
installs it, and it is never the profile of a run.
"""
from __future__ import annotations

import sys
from pathlib import Path

from PyQt6.QtWidgets import QHBoxLayout, QPushButton, QWidget

from core.i18n import tr
from core.logger import get_logger
from ui.tooltip_button import InfoDialog, TooltipButton

log = get_logger(__name__)


def button_row(parent: QWidget, clicked, tip: "TooltipButton | None" = None
               ) -> "tuple[QHBoxLayout, QPushButton]":
    """The button and its (i), side by side."""
    from ui.dialogs.bw_mode_help import icc_help
    row = QHBoxLayout()
    row.setSpacing(8)
    b = QPushButton(tr("Save ICC Profile…"), parent)
    b.setObjectName("bw_save_icc")
    b.setAutoDefault(False)
    b.clicked.connect(clicked)
    row.addWidget(b)
    row.addWidget(tip or TooltipButton(tr("Save ICC Profile"), icc_help(),
                                       parent, min_width=640))
    row.addStretch(1)
    return row, b


def _install_text() -> str:
    from workflow import measurement_messages as M
    return tr({"darwin": M._BW_ICC_INSTALL_MAC,
               "win32": M._BW_ICC_INSTALL_WINDOWS}.get(
                   sys.platform, M._BW_ICC_INSTALL_LINUX))


def save_icc(parent: QWidget, folder: "Path | str") -> "Path | None":
    """Ask where, and save the ICC profile of the black and white profile in
    the run folder *folder*, as it is now. The file, or None."""
    from ui.widgets import save_file_dialog
    from workflow import measurement_messages as M
    from workflow.bw_mode import export, profile

    def no(reason: str) -> None:
        InfoDialog(*M.M_BW_ICC_NOT_SAVED.render(reason=reason), parent,
                   min_width=560).exec()

    bw = profile.load(folder)
    if bw is None or bw.stale:
        no(tr("This black and white profile cannot be used any more: its "
              "measurement has changed. Open its project and click Build "
              "Profile again."))
        return None
    want = export.suggested_path(bw)
    # made so that the window can open there; gone again if it stays empty
    made = not want.parent.exists()
    try:
        want.parent.mkdir(exist_ok=True)
    except OSError as exc:
        made = False
        log.warning("%s cannot be made: %s", want.parent, exc)
    try:
        chosen = save_file_dialog(
            parent, tr("Save ICC Profile"),
            tr("ICC profiles (*.icc *.icm);;All files (*)"), str(want))
        if not chosen:
            return None
        try:
            saved = export.save(bw, chosen)
        except export.InARun as why:
            log.info("ICC profile not saved into the folder of a run: %s", why)
            no(tr(M._BW_ICC_WHY_IN_A_RUN))
            return None
        except OSError as exc:
            log.warning("ICC profile not saved: %s", chosen, exc_info=True)
            no(tr(M._BW_ICC_WHY_NOT_WRITTEN).format(
                folder=Path(chosen).parent,
                error=exc.strerror or type(exc).__name__))
            return None
    finally:
        if made:
            try:
                want.parent.rmdir()          # only ever an empty folder
            except OSError:
                pass
    log.info("ICC profile of the black and white profile %s saved: %s",
             bw.path, saved)
    InfoDialog(*M.M_BW_ICC_SAVED.render(file=saved, install=_install_text()),
               parent, min_width=620).exec()
    return saved
