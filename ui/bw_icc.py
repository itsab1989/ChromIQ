# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
""""Install Profile" for a black and white chart: the button in the window
after the build and on Build Profile, its (i), and what happens on a click.

It installs `Run.greyscale_print_icc` through the same door as every colour
profile (`ui.install_profile`, `workflow.profile_builder`): the same question
about one of the same name, the same folder, the same guard for driven runs.
Only the name is its own, whatever "Name the installed copy after the
description" says: under the project's name it would look like the colour
profile.
"""
from __future__ import annotations

import tempfile
from pathlib import Path

from PyQt6.QtWidgets import QHBoxLayout, QPushButton, QWidget

from core.i18n import tr
from core.logger import get_logger
from ui.tooltip_button import InfoDialog, TooltipButton

log = get_logger(__name__)


def button_row(parent: QWidget, clicked) -> "tuple[QHBoxLayout, QPushButton]":
    """The button of the box on Build Profile and its (i), side by side."""
    from ui.dialogs.bw_mode_help import install_help
    label = tr("Install Profile")
    row = QHBoxLayout()
    row.setSpacing(8)
    b = QPushButton(label, parent)
    b.setAutoDefault(False)
    b.clicked.connect(clicked)
    row.addWidget(b)
    row.addWidget(TooltipButton(label, install_help(), parent, min_width=640))
    row.addStretch(1)
    return row, b


def to_install_again(bw) -> bool:
    """Whether the reminder is due: the run's file is from an older
    calculation, and the copy in the system is not already today's (a project
    that may only be read keeps its old file for ever)."""
    from workflow.bw_mode import export
    from workflow.profile_builder import (install_destination,
                                          sanitise_install_stem)
    if not export.outdated(bw):
        return False
    there = install_destination(Path(export.GREYSCALE_PRINT_ICC),
                                sanitise_install_stem(export.installed_name(bw)))
    off = export.difference(bw, there)
    return off is None or off > export.NOTICED


def install(parent: QWidget, folder: "Path | str", say=lambda line: None
            ) -> "Path | None":
    """Install the black and white profile of the run folder *folder*, as it
    is now. Where it went, or None. *say*: the log of the tab."""
    from ui.install_profile import ask_install_path
    from workflow import measurement_messages as M
    from workflow.bw_mode import export, profile
    from workflow.profile_builder import (install_destination,
                                          install_profile_file,
                                          sanitise_install_stem)

    def no(reason: str) -> None:
        InfoDialog(*M.M_BW_ICC_NOT_INSTALLED.render(reason=reason), parent,
                   min_width=560).exec()

    bw = profile.load(folder)
    if bw is None or bw.stale:
        no(tr("This black and white profile cannot be used any more: its "
              "measurement has changed. Open its project and click Build "
              "Profile again."))
        return None
    spare = tempfile.TemporaryDirectory(prefix="chromiq-bw-")
    try:
        icc = export.write(bw, Path(spare.name))
        name = sanitise_install_stem(export.installed_name(bw))
        planned = install_destination(icc, name)
        chosen = ask_install_path(parent, planned)
        if chosen is None:
            return None
        inside = (export.installed_name(bw) if chosen.name == planned.name
                  else export.name_inside(chosen.stem))
        dest = install_profile_file(icc, name, dest_name=chosen.name,
                                    description=inside)
    except Exception as exc:      # noqa: BLE001 - as the other Install buttons
        log.warning("black and white profile not installed", exc_info=True)
        say(f"[ERROR] Install failed: {exc}")
        no(tr(M._BW_ICC_WHY_NOT_COPIED).format(error=exc))
        return None
    finally:
        spare.cleanup()
    # Only now: an older file in the run is what the reminder on Build Profile
    # goes by, and it must stay after Cancel or a copy that failed.
    try:
        export.write(bw)
    except OSError as exc:          # a project that may only be read
        log.info("the profile is not kept in %s: %s", folder, exc)
    say(f"[OK] Profile installed to {dest}")
    InfoDialog(*M.M_BW_ICC_INSTALLED.render(name=inside), parent,
               min_width=620).exec()
    return dest
