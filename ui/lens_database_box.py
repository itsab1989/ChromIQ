# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""Preferences > Beta, under "Frame for camera photos (beta)": the lens
database (4.3.105, workflow/lens_window.py).

Basti, 2026-12-11: the lens database is user-updatable without a ChromIQ
release. One line says which copy is in use; **Update lens database**
downloads Lensfun's current one (in a thread, the window stays usable; the
old copy stays until the new one has been read completely); **Open lens
folder** shows the folder where the user's own Lensfun XML files go.
Shown only while the Beta's box is ticked.
"""
from __future__ import annotations

import logging
import threading

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtWidgets import (QHBoxLayout, QLabel, QPushButton, QVBoxLayout,
                             QWidget)

log = logging.getLogger(__name__)


class LensDatabaseUpdater(QObject):
    """``update_database`` on a Python thread, its answer as a signal (the
    update checker's pattern, `core/updater.py`). This object lives on the
    GUI thread; only the signal crosses, so no QObject is ever destroyed on
    another thread."""

    finished = pyqtSignal(object)        # lensfun_db.UpdateResult

    #: the network; the suite replaces it (it never downloads)
    fetch = None

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True,
                         name="lens-database-update").start()

    def _run(self) -> None:
        from workflow.lensfun_db import UpdateResult, update_database
        try:
            kw = {"fetch": self.fetch} if self.fetch is not None else {}
            res = update_database(**kw)
        except Exception as exc:  # noqa: BLE001 - said, never raised
            log.warning("lens database update failed", exc_info=True)
            res = UpdateResult(False, "bad-answer", detail=str(exc))
        try:
            self.finished.emit(res)
        except RuntimeError:      # Preferences closed meanwhile
            pass


class LensDatabaseBox(QWidget):
    """The status line, the two buttons and the result line."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        from workflow import lens_window
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 0, 0, 0)       # under the Beta's checkbox
        v.setSpacing(6)
        self.status = QLabel("", self)
        self.status.setWordWrap(True)
        v.addWidget(self.status)
        row = QHBoxLayout()
        self.update_btn = QPushButton(lens_window.update_label(), self)
        self.update_btn.setObjectName("lens_update_btn")
        self.update_btn.clicked.connect(self.start_update)
        self.folder_btn = QPushButton(lens_window.open_folder_label(), self)
        self.folder_btn.setObjectName("lens_folder_btn")
        self.folder_btn.clicked.connect(self.open_folder)
        row.addWidget(self.update_btn)
        row.addWidget(self.folder_btn)
        row.addStretch()
        # what the database is, whose, and what the two buttons do (4.3.105
        # review B6: the box named neither Lensfun nor the folder's purpose)
        from ui.tooltip_button import TooltipButton
        title, body = lens_window.database_help()
        self.help_btn = TooltipButton(title, body, self, min_width=600)
        self.help_btn.setObjectName("lens_db_help")
        row.addWidget(self.help_btn)
        v.addLayout(row)
        self.result = QLabel("", self)
        self.result.setWordWrap(True)
        self.result.setVisible(False)
        v.addWidget(self.result)
        self._updater = None
        self.refresh_status()

    def refresh_status(self) -> None:
        from workflow import lens_window
        try:
            self.status.setText(lens_window.database_status())
        except Exception:  # noqa: BLE001 - a status line never breaks Preferences
            log.warning("lens database status unreadable", exc_info=True)
            self.status.setText("")

    def busy(self) -> bool:
        return self._updater is not None

    def start_update(self) -> None:
        if self._updater is not None:
            return
        from workflow import lens_window
        self.update_btn.setEnabled(False)
        self.result.setText(lens_window.message("UPDATING"))
        self.result.setVisible(True)
        up = LensDatabaseUpdater(self)
        up.finished.connect(self._update_done)
        self._updater = up
        log.info("lens database: update started")
        up.start()

    def _update_done(self, result) -> None:
        from workflow import lens_window
        self._updater = None
        self.update_btn.setEnabled(True)
        log.info("lens database update: %s %s", getattr(result, "code", "?"),
                 getattr(result, "detail", "") or "")
        self.result.setText(lens_window.update_result_text(result))
        self.result.setVisible(True)
        self.refresh_status()

    def open_folder(self) -> None:
        from core.reveal_file import reveal_file
        from workflow import lens_window
        try:
            own = lens_window.own_folder()
        except OSError:
            log.warning("lens folder could not be made", exc_info=True)
            return
        reveal_file(own / "README.txt")
