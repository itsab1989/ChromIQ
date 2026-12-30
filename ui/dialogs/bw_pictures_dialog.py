# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""Tools > "Prepare black and white pictures" (the black and white mode Beta).

Pick pictures, look at them, save corrected copies for the printer's own black
and white mode. ChromIQ does not print them. All the work on pictures is in
`workflow.bw_mode.pictures`; it runs on a plain thread that hands its results
over in a queue, and a timer of the window empties the queue, so no Qt object
ever lives on that thread.
"""
from __future__ import annotations

import queue
import threading
from html import escape
from pathlib import Path

import numpy as np
from PyQt6.QtCore import QRectF, QSize, Qt, QTimer
from PyQt6.QtGui import QColor, QImage, QPainter
from PyQt6.QtWidgets import (QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                             QListWidget, QListWidgetItem, QPushButton,
                             QSizePolicy, QVBoxLayout, QWidget)

from core.file_manager import (FileManager, TO_BE_PRINTED_DIRNAME,
                               to_be_printed_subdir)
from core.i18n import tr
from core.logger import get_logger
from core.platform_paths import detect_display_profile
from core.reveal_file import open_folder
from ui.dialogs import bw_mode_help
from ui.dialogs.tools_dialogs import (_initial_dir, _remember_dir,
                                      _ToolDialogBase, neutral_controls_qss)
from ui.file_drop import FileDropTarget, with_drop_hint
from ui.styles import SPEC_AMBER
from ui.theme import accent_for, note_ink, resolve_mode
from ui.tooltip_button import InfoDialog, TooltipButton
from ui.widgets import (NoScrollComboBox, disabled_primary_qss,
                        make_browse_button, set_folder_icon_beside_text,
                        open_dir_dialog, open_files_dialog, primary_hover,
                        primary_label, styled_for_mode)
from workflow.bw_mode import pictures, profile

log = get_logger(__name__)

#: Where the person wants the copies instead of the project's own folder.
FOLDER_SETTING = "bw_pictures_folder"
#: The profile (its ``greyscale.icc``) copies were last saved with.
LAST_SETTING = "bw_pictures_last_profile"
_IMG_FILTER = "Images (*.tif *.tiff *.jpg *.jpeg *.png);;All files (*)"
_PATH = Qt.ItemDataRole.UserRole
_COMPACT = ("QPushButton { min-height: 24px; max-height: 24px; "
            "padding: 2px 12px; }")


# ------------------------------------------------------------ words
def refusal_text(why: "pictures.PictureRefused") -> str:
    from workflow import measurement_messages as M
    text = {"too_large": M._BW_PIC_TOO_LARGE, "pages": M._BW_PIC_PAGES,
            "colour_model": M._BW_PIC_COLOUR_MODEL, "bits": M._BW_PIC_BITS,
            "gone": M._BW_PIC_GONE, "locked": M._BW_PIC_LOCKED,
            "memory": M._BW_PIC_MEMORY, "already": M._BW_PIC_ALREADY,
            }.get(why.reason, M._BW_PIC_DAMAGED)
    return tr(text).format(**why.facts)


def note_text(key: str) -> str:
    return {
        "colours": tr(
            "This is a colour picture. ChromIQ turned it into black and white "
            "by how light each colour looks to the eye. Would you like "
            "another look? Turn the picture into black and white in your own "
            "program first: ChromIQ then leaves the look as it is."),
        "other_space": tr(
            "The greys of this picture are not in sRGB. ChromIQ converted "
            "them, so they keep their lightness."),
        "no_profile": tr(
            "The picture does not say which colour space it is in. ChromIQ "
            "took it as sRGB, which is right for most pictures."),
        "broken_profile": tr(
            "The colour profile inside this picture cannot be used. ChromIQ "
            "took the picture as sRGB."),
        "camera_adobe": tr(
            "The camera noted Adobe RGB for this picture, and ChromIQ used "
            "that."),
        "transparent": tr(
            "The transparent parts of this picture are white in the copy."),
    }.get(key, "")


# ------------------------------------------------------------ the work
class _Job(threading.Thread):
    """Runs ``work(stop, say)`` and puts what it says into a queue."""

    def __init__(self, work, answers: "queue.SimpleQueue") -> None:
        super().__init__(daemon=True, name="bw-pictures")
        self._work, self._answers = work, answers
        self.stopped = threading.Event()

    def run(self) -> None:
        def say(*what) -> None:
            self._answers.put((self, *what))
        try:
            self._work(self.stopped.is_set, say)
        except pictures.Stopped:
            pass
        except OSError as exc:
            # the name in it is that of the file being written, not the copy's
            log.warning("black and white pictures: %s", exc)
            say("broke", exc.strerror or type(exc).__name__)
        except Exception as exc:      # noqa: BLE001 - shown by the window
            log.warning("black and white pictures: %s", exc, exc_info=True)
            say("broke", str(exc))
        say("end")


def _read(path: Path, stop, show: bool = False):
    try:
        return pictures.read(path, stop=stop, show=show)
    except MemoryError:
        raise pictures.PictureRefused("memory") from None


class _Screen:
    """sRGB pictures as the numbers this screen needs to show them right: the
    profile the Soft-proof window uses, read once, as it does (the main
    screen's, when the window opens). None or a broken one: sRGB as it is.
    Only what is SHOWN goes through here, never a saved copy."""

    def __init__(self, icc: "Path | None") -> None:
        self._way = self._greys = None
        if icc is None:
            return
        try:
            from PIL import Image, ImageCms
            way = ImageCms.buildTransform(
                ImageCms.createProfile("sRGB"),
                ImageCms.getOpenProfile(str(icc)), "RGB", "RGB",
                renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC)
            ramp = np.repeat(np.arange(256, dtype=np.uint8), 3)
            greys = np.asarray(ImageCms.applyTransform(
                Image.fromarray(ramp.reshape(1, 256, 3)), way))[0]
        except Exception as exc:      # noqa: BLE001 - any unreadable profile
            log.info("the screen's profile %s cannot be used, the pictures "
                     "are shown as sRGB: %s", Path(icc).name, exc)
            return
        self._way, self._greys = way, greys

    def shown(self, a: np.ndarray) -> np.ndarray:
        """*a*: 8 bit sRGB, greys (two axes) or red green blue."""
        if self._way is None:
            return a
        if a.ndim == 2:
            return self._greys[a]
        from PIL import Image, ImageCms
        return np.asarray(ImageCms.applyTransform(
            Image.fromarray(np.ascontiguousarray(a)), self._way))


class _Shot(QWidget):
    """One picture, as large as its place allows, with its name above."""

    #: What it asks for: more while the window opens, where the screen has it.
    high = 195

    def __init__(self, name: str, parent) -> None:
        super().__init__(parent)
        self._image: "QImage | None" = None
        self._name = name
        self.setAccessibleName(name)
        self.setMinimumSize(200, 150)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,
                           QSizePolicy.Policy.Expanding)

    def sizeHint(self) -> QSize:      # noqa: N802 (Qt override)
        return QSize(290, self.high)

    def show_array(self, a: "np.ndarray | None", screen: _Screen) -> None:
        if a is None:
            self._image = None
        else:
            a = np.ascontiguousarray(screen.shown(a))
            kind = (QImage.Format.Format_Grayscale8 if a.ndim == 2
                    else QImage.Format.Format_RGB888)
            self._image = QImage(a.tobytes(), a.shape[1], a.shape[0],
                                 a.strides[0], kind).copy()
        self.update()

    def paintEvent(self, _event) -> None:      # noqa: N802 (Qt override)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        f = self.font()
        f.setBold(True)
        p.setFont(f)
        p.setPen(self.palette().color(self.foregroundRole()))
        top = p.fontMetrics().height() + 6
        p.drawText(QRectF(0, 0, self.width(), top),
                   int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop),
                   p.fontMetrics().elidedText(
                       self._name, Qt.TextElideMode.ElideRight, self.width()))
        room = QRectF(.5, top + .5, self.width() - 1, self.height() - top - 1)
        p.setPen(QColor(128, 128, 128))
        if self._image is None:
            p.drawRect(room)
        else:
            w, h = self._image.width(), self._image.height()
            s = min(room.width() / w, room.height() / h)
            at = QRectF(room.x(), room.y(), w * s, h * s)
            r = self.devicePixelRatioF()
            p.drawImage(at, self._image.scaled(
                max(1, round(w * s * r)), max(1, round(h * s * r)),
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation))
            p.drawRect(at)
        p.end()


class BwPicturesDialog(_ToolDialogBase):
    TOOL_KEY = "bw_pictures"
    TITLE = tr("Prepare black and white pictures")
    EYEBROW = tr("PRINTING · BLACK AND WHITE MODE")
    ACCENT = SPEC_AMBER
    RUN_LABEL = tr("Save Corrected Copies")
    MIN_WIDTH = 960
    SCROLLABLE_CONTENT = True
    FIT_ROWS_ON_OPEN = True
    BUSY_BAR_IDLE_LABEL = tr("Ready")
    DESCRIPTION = tr(
        "Saves a corrected copy of each picture for your printer's black and "
        "white mode. Your own pictures are never changed. You print the "
        "copies in the program you normally use.")
    HELP = tr(
        "Every printer makes some greys a little too dark or too light in its "
        "black and white mode. Your black and white profile says how much. "
        "ChromIQ puts the opposite into a copy of each picture, so that the "
        "print keeps the tones of your picture.\n\n"
        "**1.** Choose the black and white profile of the paper you print on.\n"
        "**2.** Add your pictures. Colour pictures are turned into black and "
        "white.\n"
        "**3.** Click Save Corrected Copies.\n"
        "**4.** Open the copies in your picture program and print them in the "
        "black and white mode, with the settings this window shows. Let the "
        "printer manage the colours and choose no profile there: the "
        "correction is already in the copies.\n\n"
        "**Good to know:** a copy fits only the paper and the settings it was "
        "made for. You can come back weeks later and use the same profile "
        "again, as long as the ink, the paper and the settings are the same. "
        "After a change of ink set, paper or printer driver, print and measure "
        "a new chart.\n\n"
        "Each copy is a TIFF file with 16 bits and the sRGB colour space, in "
        "the size and resolution of your picture.")

    def __init__(self, settings, parent: "QWidget | None" = None, *,
                 start_with: "Path | None" = None) -> None:
        """*start_with*: the ``greyscale.icc`` to select, if it can be used."""
        super().__init__(settings, parent)
        self._answers: "queue.SimpleQueue" = queue.SimpleQueue()
        self._look: "_Job | None" = None          # reads one for the screen
        self._save: "_Job | None" = None
        self._log_lines = 0
        self._seen: dict = {}                     # path -> (shown, grey, notes)
        self._scan: "_Job | None" = None          # looks for the profiles
        self._screen = _Screen(detect_display_profile())
        self._found: list = []
        self._wanted = Path(start_with) if start_with else None
        last = str(settings.get(LAST_SETTING, "") or "")
        self._last = Path(last) if last else None
        self._poll = QTimer(self)
        self._poll.setInterval(50)
        self._poll.timeout.connect(self._take_answers)
        self._build_inputs()
        self._run_btn.setObjectName("primary")
        self._style_primary_button()
        self._look_for_profiles()
        self._on_profile()
        # the pictures need the height more: two lines, up to four when there
        # is more to say, the rest scrolls
        self._log.blockCountChanged.connect(self._fit_the_log)
        self._fit_the_log()
        self._refresh()

    def _fit_the_log(self, *_count) -> None:
        lines = max(2, min(4, self._log.blockCount()))
        if lines > self._log_lines:       # it never jumps back
            self._log_lines = lines
            one = self._log.fontMetrics().lineSpacing()
            margins = self._log.contentsMargins()
            self._log.setFixedHeight(
                lines * one + margins.top() + margins.bottom()
                + 2 * round(self._log.document().documentMargin()))

    # ------------------------------------------------------------ looks
    def _own_qss(self, mode: str) -> str:
        return super()._own_qss(mode) + neutral_controls_qss(SPEC_AMBER,
                                                             mode=mode)

    def set_appearance(self, mode: str) -> None:
        super().set_appearance(mode)
        self._style_primary_button(mode)

    def _style_primary_button(self, mode: "str | None" = None) -> None:
        mode = mode or resolve_mode(self._settings.get("appearance", "auto"))
        c = accent_for(SPEC_AMBER, mode)
        hover = primary_hover(c, mode, 0.86)
        self._run_btn.setStyleSheet(
            f"QPushButton {{ background: {c}; border: 1px solid {c};"
            f" color: {primary_label(mode)}; font-weight: 700; }}"
            f"QPushButton:hover {{ background: {hover};"
            f" border-color: {hover}; }}" + disabled_primary_qss(c, mode))

    def _tip(self, title: str, body: str) -> TooltipButton:
        return TooltipButton(title, body, self, min_width=520,
                             color=SPEC_AMBER)

    def _note(self) -> QLabel:
        w = QLabel("", self)
        w.setWordWrap(True)
        styled_for_mode(
            w, lambda mode: f"color: {note_ink(mode)}; font-size: 12px;")
        return w

    def _build_inputs(self) -> None:
        g = QGridLayout()
        g.setHorizontalSpacing(12)
        g.setVerticalSpacing(8)
        g.setColumnStretch(1, 1)
        top = Qt.AlignmentFlag.AlignTop

        g.addWidget(QLabel(tr("Profile:"), self), 0, 0)
        self._profile = NoScrollComboBox(self)
        self._profile.setObjectName("bw_profile_choice")
        self._profile.setMinimumContentsLength(20)
        self._profile.currentIndexChanged.connect(self._on_profile)
        g.addWidget(self._profile, 0, 1, 1, 2)
        g.addWidget(self._tip(tr("Black and white profile"), tr(
            "The black and white profiles of all your projects, the newest "
            "first. No project has to be open. Choose the one you made for "
            "the paper and the settings you are going to print with.\n\n"
            "When a profile is greyed out, its chart was measured again after "
            "it was built. Open its project and click Build Profile again to "
            "use it.")), 0, 3)

        self._settings_box = QLabel("", self)
        self._settings_box.setObjectName("warning")
        self._settings_box.setTextFormat(Qt.TextFormat.RichText)
        self._settings_box.setWordWrap(True)
        g.addWidget(self._settings_box, 1, 0, 1, 4)

        g.addWidget(QLabel(tr("Pictures:"), self), 2, 0, top)
        self._list = QListWidget(self)
        self._list.setSelectionMode(
            QListWidget.SelectionMode.ExtendedSelection)
        self._list.setFixedHeight(78)
        self._list.currentItemChanged.connect(self._on_picture)
        self._list.itemSelectionChanged.connect(self._enable)
        g.addWidget(self._list, 2, 1)
        self._drop = FileDropTarget(self._list, pictures.SUFFIXES,
                                    guard=self._not_busy, accent=self.ACCENT)
        self._drop.files_dropped.connect(self._add)
        buttons = QVBoxLayout()
        buttons.setSpacing(6)
        self._add_btn = QPushButton(tr("Add Pictures…"), self)
        set_folder_icon_beside_text(self._add_btn, "folder_print")
        self._add_btn.clicked.connect(self._pick)
        self._remove_btn = QPushButton(tr("Remove"), self)
        self._remove_btn.clicked.connect(self._remove)
        for b in (self._add_btn, self._remove_btn):
            b.setStyleSheet(_COMPACT)
            buttons.addWidget(b)
        buttons.addStretch(1)
        g.addLayout(buttons, 2, 2)
        g.addWidget(self._tip(tr("Pictures"), with_drop_hint(tr(
            "TIFF, JPEG and PNG files with 8 or 16 bits, in black and white "
            "or in colour. Greys keep the tones they have in your picture.\n\n"
            "ChromIQ turns a colour picture into black and white by how light "
            "each colour looks to the eye. For any other look, turn it into "
            "black and white in your own program first.\n\n"
            "Always add your original pictures, never a corrected copy: "
            "ChromIQ recognises its own copies and does not correct them a "
            "second time."), "files")), 2, 3, top)

        self._content.addLayout(g)
        # right under the list, because they are what the window is for; the
        # place stays while there is nothing to show, so no row moves
        self._shot_row = QWidget(self)
        keep = self._shot_row.sizePolicy()
        keep.setRetainSizeWhenHidden(True)
        self._shot_row.setSizePolicy(keep)
        row = QHBoxLayout(self._shot_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(14)
        self._shots = [_Shot(name, self._shot_row) for name in (
            tr("Your picture"), tr("In black and white"),
            tr("Corrected copy"))]
        for one in self._shots:
            row.addWidget(one, 1)
        self._content.addWidget(self._shot_row, 1)
        self._about = self._note()
        self._content.addWidget(self._about)

        under = QGridLayout()
        under.setHorizontalSpacing(12)
        under.setColumnStretch(1, 1)
        f = QHBoxLayout()
        f.setSpacing(8)
        under.addWidget(QLabel(tr("Save in:"), self), 0, 0)
        self._folder = QLineEdit(self)
        self._folder.setReadOnly(True)
        f.addWidget(self._folder, 1)
        browse = make_browse_button(self, tr("Browse…"), icon="folder_print")
        browse.clicked.connect(self._pick_folder)
        self._browse_folder = browse
        f.addWidget(browse)
        self._own_folder = QPushButton(tr("Project Folder"), self)
        self._own_folder.setStyleSheet(_COMPACT)
        self._own_folder.setToolTip(tr(
            "Back to the folder “{folder}” in the project of the "
            "profile.").format(folder=TO_BE_PRINTED_DIRNAME))
        self._own_folder.clicked.connect(self._use_own_folder)
        f.addWidget(self._own_folder)
        self._open_btn = QPushButton(tr("Open Folder"), self)
        self._open_btn.setStyleSheet(_COMPACT)
        self._open_btn.clicked.connect(self._open_folder)
        f.addWidget(self._open_btn)
        under.addLayout(f, 0, 1)
        under.addWidget(self._tip(tr("Save in"), tr(
            "All copies go into one folder, so you find everything that is "
            "ready for printing in one place. Usually that is the folder "
            "“{folder}” in the project of the profile. It is made when the "
            "first copy is saved. You can choose another folder, and ChromIQ "
            "remembers it.\n\n"
            "The name of each copy holds the paper, the tone, the colour tone "
            "and the date, as far as you filled them in. ChromIQ never "
            "overwrites a file: a second copy with the same name gets a "
            "number.").format(folder=TO_BE_PRINTED_DIRNAME)), 0, 2)
        self._content.addLayout(under)

    # ------------------------------------------------------------ profile
    def _look_for_profiles(self) -> None:
        """All projects are asked, on the thread: there may be hundreds, and
        the folder may lie on a slow drive. Those asked for by name come
        first, so that a window opened from a build has its profile at once."""
        base = FileManager(self._settings).root_dir()
        first = [p for p in (self._wanted, self._last) if p]

        def work(stop, say) -> None:
            near = profile.load_all(first)
            if near:
                say("profiles", near)
            say("profiles", profile.find_all(base, first, stop))
        self._scan = self._start(work)

    def _fill_profiles(self, found: list) -> None:
        """Newest first; those that cannot be used come last and say why."""
        now = self._bw()
        keep = [now.path if now else None, self._wanted, self._last]
        self._found = sorted(found, key=lambda bw: (
            not bw.stale, str(bw.record.get("made") or "")), reverse=True)
        box = self._profile
        box.blockSignals(True)
        box.clear()
        for i, bw in enumerate(self._found):
            run, root = bw.path.parent.name, bw.path.parents[2].name
            text = tr("{project}, run {n}").format(
                project=root, n=run.removeprefix("run"))
            if bw.stale:
                text += ": " + tr("measured again since then, build it again")
            else:
                parts = [profile.settings_line(bw.settings),
                         str(bw.record.get("made") or "")[:10], bw.condition]
                text += ": " + " · ".join(p for p in parts if p)
            box.addItem(text)
            box.setItemData(i, str(bw.path), Qt.ItemDataRole.ToolTipRole)
            if bw.stale:
                box.model().item(i).setEnabled(False)
        good = [bw.path for bw in self._found if not bw.stale]
        at = next((p for p in keep if p in good), good[0] if good else None)
        box.setCurrentIndex(next((i for i, bw in enumerate(self._found)
                                  if bw.path == at), -1))
        box.blockSignals(False)
        self._on_profile()

    def _bw(self):
        i = self._profile.currentIndex()
        return self._found[i] if 0 <= i < len(self._found) else None

    def _fit_rows_on_open(self, width: int, floor_h: int, cap_h: int) -> None:
        """It opens with room for a tall picture where the screen has it. In
        a window made lower the pictures give way before a row does."""
        def ask(high: int) -> None:
            for one in self._shots:
                one.high = high
                one.updateGeometry()
        least = _Shot.high
        ask(max(least, min(300, cap_h - 750)))
        super()._fit_rows_on_open(width, floor_h, cap_h)
        ask(least)

    def _make_room(self) -> None:
        """The window opens before the settings to print with have their rows,
        and a picture can need more lines than the one before: it grows, never
        above what the screen has, and never gets smaller by itself."""
        if self._sized_once and (lack := self._rows_lack()) > 0:
            self.resize(self.width(), max(self.height(), min(
                self.height() + lack, self._work_area_cap(self.height()))))
            self._keep_inside_the_work_area()

    def _bring_into_view(self) -> None:
        """On a low screen the rows scroll: the three pictures come into view,
        with the list above them as long as there is room for both."""
        if self._shot_row.isHidden():
            return
        bar = self._scroll.verticalScrollBar()
        low = self._shot_row.geometry().bottom() + 1
        view = self._scroll.viewport().height()
        if low > bar.value() + view:
            bar.setValue(low - view)

    def _on_profile(self, *_index) -> None:
        bw = self._bw()
        if bw is None and self._scan is not None:
            text = escape(tr("Looking for your black and white profiles…"))
        elif bw is None:
            from workflow import measurement_messages as M
            title, body = M.M_BW_NO_PROFILE.render()
            text = f"<b>{escape(title)}</b><br>" + escape(body).replace(
                "\n", "<br>")
        else:
            cells = ""
            for name, key in ((tr("Paper"), "paper"), (tr("Tone"), "tone"),
                              (tr("Colour tone"), "colour_tone"),
                              (tr("Quality"), "quality")):
                value = bw.settings[key]
                look = ("font-size:16px; font-weight:700" if value
                        else "font-size:13px")
                cells += (f"<td style='padding-right:26px'>{escape(name)}<br>"
                          f"<span style='{look}'>"
                          f"{escape(value or tr('not written down'))}"
                          "</span></td>")
            text = (escape(tr(
                "Print the copies in the black and white mode, with exactly "
                "the settings of the chart:"))
                + "<table style='margin-top:6px; margin-bottom:6px'><tr>"
                + cells + "</tr></table>" + escape(
                    bw_mode_help.choose_no_profile()))
        self._settings_box.setText(text)
        self._show_folder()
        self._show_seen()
        self._hold_the_rows()
        self._refresh()

    # ------------------------------------------------------------ folder
    def _target(self) -> "Path | None":
        chosen = str(self._settings.get(FOLDER_SETTING, "") or "")
        if chosen:
            if Path(chosen).is_dir():
                return Path(chosen)
            log.info("the chosen folder for the copies is not there: %s",
                     chosen)
        bw = self._bw()
        return to_be_printed_subdir(bw.path.parents[2]) if bw else None

    def _show_folder(self) -> None:
        folder, bw = self._target(), self._bw()
        self._folder.setText(str(folder or ""))
        self._folder.setCursorPosition(len(self._folder.text()))
        self._folder.setToolTip(str(folder or ""))
        self._own_folder.setVisible(bool(
            bw and folder != to_be_printed_subdir(bw.path.parents[2])))
        there = bool(folder and folder.is_dir())
        self._open_btn.setEnabled(there)
        self._open_btn.setToolTip("" if there else tr(
            "The folder is made when you save the first copy."))

    def _pick_folder(self) -> None:
        now = self._target()
        start = now if now and now.is_dir() else (now.parent if now else None)
        path = open_dir_dialog(self, tr("Choose the folder for the copies"),
                               str(start or ""))
        if path:
            self._settings.set(FOLDER_SETTING, str(path))
            self._show_folder()

    def _use_own_folder(self) -> None:
        self._settings.set(FOLDER_SETTING, "")
        self._show_folder()

    def _open_folder(self) -> None:
        open_folder(self._target())

    # ------------------------------------------------------------ pictures
    def _paths(self) -> "list[Path]":
        return [Path(self._list.item(i).data(_PATH))
                for i in range(self._list.count())]

    def _pick(self) -> None:
        self._add(open_files_dialog(
            self, tr("Choose pictures"), tr(_IMG_FILTER),
            start_dir=str(_initial_dir(self._settings, self.TOOL_KEY)),
            preview=True))

    def _add(self, paths, _left=None) -> None:
        """The pictures chosen with Add Pictures…, or dropped on the list."""
        if not paths:
            return
        have, again, first = set(self._paths()), [], None
        for p in map(Path, paths):
            if p in have:
                continue
            if pictures.already_corrected(p):
                again.append(p)
                continue
            have.add(p)
            item = QListWidgetItem(p.name)
            item.setData(_PATH, str(p))
            item.setToolTip(str(p))
            self._list.addItem(item)
            first = first or item
        if first is not None:
            _remember_dir(self._settings, self.TOOL_KEY,
                          Path(first.data(_PATH)).parent)
            self._list.setCurrentItem(first)
        self._refresh()
        if again:
            from workflow import measurement_messages as M
            log.info("not added, corrected already: %s",
                     ", ".join(p.name for p in again))
            names = [f"•  {p.name}" for p in again[:10]]
            if len(again) > 10:
                names.append(tr(M._BW_PATCHES_MORE).format(n=len(again) - 10))
            InfoDialog(*M.M_BW_ALREADY_CORRECTED.render(
                count=len(again), names="\n".join(names)), self,
                min_width=560).exec()

    def _remove(self) -> None:
        for item in self._list.selectedItems():
            self._seen.pop(item.data(_PATH), None)
            self._list.takeItem(self._list.row(item))
        self._refresh()

    def _enable(self) -> None:
        self._remove_btn.setEnabled(
            not self._busy and bool(self._list.selectedItems()))

    def _on_picture(self, *_items) -> None:
        """Another picture is selected: read it, unless it was before."""
        if self._look is not None:
            self._look.stopped.set()
            self._look = None
        item = self._list.currentItem()
        path = item.data(_PATH) if item is not None else ""
        if path and path not in self._seen and self._save is None:
            def work(stop, say) -> None:
                try:
                    pic = _read(Path(path), stop, show=True)
                except pictures.PictureRefused as why:
                    say("seen", path, why)
                    return
                say("seen", path, (pic.small, pictures.small(pic.grey),
                                   pic.notes))
            self._look = self._start(work)
        self._show_seen()

    def _show_seen(self) -> None:
        item = self._list.currentItem()
        got = self._seen.get(item.data(_PATH)) if item is not None else None
        original, black_white, copy = self._shots
        black_white.setVisible(True)
        if item is None:
            text = tr("Add a picture to see it before and after.")
        elif isinstance(got, pictures.PictureRefused):
            text = refusal_text(got)
        elif got is None:
            text = (tr("Reading the picture…") if self._look is not None
                    else "")
        else:
            shown, grey, notes = got
            bw = self._bw()
            original.show_array(shown, self._screen)
            black_white.show_array(grey, self._screen)
            # a grey sRGB picture is its own black and white version
            black_white.setVisible(
                "colours" in notes or "other_space" in notes)
            copy.show_array(None if bw is None else (
                bw.correction.lut[grey.astype(np.uint16) * 257] >> 8
            ).astype(np.uint8), self._screen)
            self._about.setText("\n".join(
                [tr("The corrected copy can look lighter or darker here than "
                    "your picture. That is right: it is made for the print, "
                    "not for the screen.")]
                + [t for t in map(note_text, notes) if t]))
            self._shot_row.show()
            self._make_room()
            QTimer.singleShot(0, self._bring_into_view)
            return
        self._shot_row.hide()
        self._about.setText(text)

    # ------------------------------------------------------------ the thread
    def _start(self, work) -> _Job:
        job = _Job(work, self._answers)
        job.start()
        self._poll.start()
        return job

    def _take_answers(self) -> None:
        while True:
            try:
                job, what, *rest = self._answers.get_nowait()
            except queue.Empty:
                break
            if job is self._scan:
                if what == "end":
                    self._scan = None
                    self._on_profile()
                    self._make_room()
                elif what == "profiles":
                    self._fill_profiles(rest[0])
            elif job is self._save:
                self._saving(what, *rest)
            elif job is self._look:
                if what == "seen":
                    self._seen[rest[0]] = rest[1]
                    while len(self._seen) > 40:
                        self._seen.pop(next(iter(self._seen)))
                elif what == "broke":
                    self._seen[self._list.currentItem().data(_PATH)] = \
                        pictures.PictureRefused("damaged")
                else:
                    self._look = None
                self._show_seen()
        if self._look is self._save is self._scan is None:
            self._poll.stop()

    # ------------------------------------------------------------ saving
    def _can_run(self) -> bool:
        bw = self._bw()
        return bool(bw is not None and not bw.stale and self._list.count())

    def _set_busy(self, busy: bool) -> None:
        super()._set_busy(busy)
        # the same button stops the work while it runs
        self._close_btn.setEnabled(True)
        self._close_btn.setText(tr("Cancel") if busy else tr("Close"))
        for w in (self._add_btn, self._profile, self._browse_folder,
                  self._own_folder):
            w.setEnabled(not busy)
        self._enable()

    def _execute(self) -> None:
        self._log.clear()
        folder = self._target()
        bw = profile.load(self._bw().path.parent)      # as it is now
        if bw is None or bw.stale:
            self._log.appendPlainText(tr(
                "[ERROR] This black and white profile cannot be used any "
                "more: its measurement has changed. Build it again."))
            self._finish(False)
            return
        if self._look is not None:                     # one at a time
            self._look.stopped.set()
            self._look = None
        self._last = bw.path
        self._settings.set(LAST_SETTING, str(bw.path))
        paths = self._paths()
        for i in range(self._list.count()):
            self._list.item(i).setText(paths[i].name)
        self._saved = self._failed = 0

        def work(stop, say) -> None:
            for i, path in enumerate(paths):
                say("now", i)
                try:
                    try:
                        out, pic = pictures.save_copy(
                            path, folder, bw.correction, bw.settings,
                            stop=stop)
                    except MemoryError:
                        raise pictures.PictureRefused("memory") from None
                except pictures.PictureRefused as why:
                    say("refused", i, why)
                    continue
                say("saved", i, out, pic.notes)
                del pic
        self._save = self._start(work)

    def _saving(self, what: str, *rest) -> None:
        n = self._list.count()
        if what == "now":
            self._set_busy_note(tr("Picture {i} of {n}: {name}").format(
                i=rest[0] + 1, n=n, name=self._paths()[rest[0]].name),
                rest[0] / max(1, n))
        elif what in ("saved", "refused"):
            item = self._list.item(rest[0])
            name = Path(item.data(_PATH)).name
            if what == "saved":
                self._saved += 1
                item.setText(tr("{name}  (saved)").format(name=name))
                self._log.appendPlainText(f"[OK] {rest[1].name}")
                log.info("black and white copy: %s, %s", rest[1],
                         ", ".join(rest[2]) or "sRGB greys")
            else:
                self._failed += 1
                item.setText(tr("{name}  (not saved)").format(name=name))
                self._log.appendPlainText(
                    f"[ERROR] {name}: {refusal_text(rest[1])}")
        elif what == "broke":
            from workflow import measurement_messages as M
            self._failed += 1
            title, body = M.M_BW_COPY_NOT_SAVED.render(
                folder=self._folder.text(), error=rest[0])
            self._log.appendPlainText(f"[ERROR] {title}: {rest[0]}")
            InfoDialog(title, body, self, min_width=560).exec()
        elif what == "end":
            self._end_of_saving()

    def _end_of_saving(self) -> None:
        stopped = self._save.stopped.is_set()
        self._save = None
        if stopped:
            self._log.appendPlainText(tr(
                "Stopped. The copies saved until then are complete."))
        if self._saved == 1:
            self._log.appendPlainText(tr("1 copy saved in {folder}").format(
                folder=self._folder.text()))
        elif self._saved:
            self._log.appendPlainText(tr(
                "{n} copies saved in {folder}").format(
                    n=self._saved, folder=self._folder.text()))
        self._finish(bool(self._saved) and not self._failed and not stopped)
        self._show_folder()
        self._on_picture()

    def reject(self) -> None:      # Close, Cancel, Escape and the red button
        if self._save is not None:
            self._save.stopped.set()
            self._set_busy_note(tr("Stopping…"))
            return
        for job in (self._look, self._scan):
            if job is not None:
                job.stopped.set()
        self._look = self._scan = None
        self._poll.stop()
        super().reject()

    def closeEvent(self, event) -> None:      # noqa: N802 (Qt override)
        if self._save is not None:
            self.reject()
            event.ignore()
            return
        super().closeEvent(event)
