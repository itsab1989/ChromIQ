# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""Tools > "Prepare black and white pictures" (the black and white mode Beta).

Pick pictures, look at them, save corrected copies for the printer's own black
and white mode. ChromIQ does not print them. All the work on pictures is in
`workflow.bw_mode.pictures`; it runs on a plain thread that hands its results
over in a queue, and a timer of the window empties the queue, so no Qt object
ever lives on that thread.

Left what to print with and which pictures, right one picture place that keeps
its size. There is no box for messages: progress and result stand beside the
buttons, why a picture cannot be used stands in the picture place, and the app's
log keeps every line.
"""
from __future__ import annotations

import io
import queue
import threading
from html import escape
from pathlib import Path

import numpy as np
from PyQt6.QtCore import QEvent, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QImage, QKeySequence, QPainter, QShortcut
from PyQt6.QtWidgets import (QBoxLayout, QButtonGroup, QHBoxLayout, QLabel, QLineEdit,
                             QListWidget, QListWidgetItem, QPushButton,
                             QSizePolicy, QStackedWidget, QVBoxLayout, QWidget)

from core.file_manager import (FileManager, TO_BE_PRINTED_DIRNAME,
                               to_be_printed_subdir)
from core.i18n import decimal_text, tr
from core.logger import get_logger
from core.platform_paths import detect_display_profile
from core.reveal_file import open_folder
from ui.dialogs import bw_mode_help
from ui.dialogs.softproof_dialog import _PALETTES
from ui.dialogs.tools_dialogs import (_initial_dir, _remember_dir,
                                      _ToolDialogBase, neutral_controls_qss)
from ui.fade_scroll import FadeScrollArea
from ui.file_drop import FileDropTarget, with_drop_hint
from ui.keyboard_help import BINDINGS
from ui.styles import SPEC_AMBER
from ui.theme import accent_for, note_ink, resolve_mode
from ui.tooltip_button import InfoDialog, TooltipButton
from ui.widgets import (ElidingComboBox, NoScrollComboBox, NoScrollSpinBox,
                        WrappedText, disabled_primary_qss, lowest_height,
                        make_browse_button, set_folder_icon_beside_text,
                        open_dir_dialog, open_files_dialog, primary_hover,
                        primary_label, styled_for_mode)
from ui.window_place import open_centred
from workflow.bw_mode import pictures, profile

log = get_logger(__name__)

#: Where the person wants the copies instead of the project's own folder.
FOLDER_SETTING = "bw_pictures_folder"
#: The profile (its ``greyscale.icc``) copies were last saved with.
LAST_SETTING = "bw_pictures_last_profile"
#: How the copies are saved, and the view: remembered at once.
TYPE_SETTING = "bw_pictures_file_type"
QUALITY_SETTING = "bw_pictures_jpeg_quality"
VIEW_SETTING = "bw_pictures_view"
VIEWS = ("side", "one")
#: So many pictures are kept as they were read (up to 20 MB each).
KEPT = 10
#: Below this a JPEG can show it in the print.
JPEG_FINE = 90
_IMG_FILTER = "Images (*.tif *.tiff *.jpg *.jpeg *.png);;All files (*)"
_PATH = Qt.ItemDataRole.UserRole
_WHY = Qt.ItemDataRole.UserRole + 1       # why its copy was not saved
_COMPACT = ("QPushButton { min-height: 24px; max-height: 24px; "
            "padding: 2px 12px; }")


# ------------------------------------------------------------ words
def refusal_text(why: "pictures.PictureRefused") -> str:
    from workflow import measurement_messages as M
    text = {"too_large": M._BW_PIC_TOO_LARGE, "pages": M._BW_PIC_PAGES,
            "colour_model": M._BW_PIC_COLOUR_MODEL, "bits": M._BW_PIC_BITS,
            "gone": M._BW_PIC_GONE, "locked": M._BW_PIC_LOCKED,
            "memory": M._BW_PIC_MEMORY, "already": M._BW_PIC_ALREADY,
            "jpeg_too_long": M._BW_PIC_JPEG_TOO_LONG,
            }.get(why.reason, M._BW_PIC_DAMAGED)
    return tr(text).format(**why.facts)


def note_text(key: str) -> str:
    """What the person should know about one picture; the other notes of
    `pictures.read` need nothing from them and only stand in the app's log."""
    return {
        "broken_profile": tr(
            "The colour profile inside this picture cannot be used. ChromIQ "
            "took the picture as sRGB."),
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
    """Pictures as the numbers this screen needs to show them right: the
    profile the Soft-proof window uses, read once, as it does (the main
    screen's, when the window opens). None or a broken one: sRGB.
    Only what is SHOWN goes through here, never a saved copy."""

    def __init__(self, icc: "Path | None") -> None:
        self._icc = self._greys = None
        if icc is None:
            return
        try:
            from PIL import ImageCms
            screen = ImageCms.getOpenProfile(str(icc))
            ramp = np.repeat(np.arange(256, dtype=np.uint8), 3)
            greys = self._through(ramp.reshape(1, 256, 3), None, screen)[0]
        except Exception as exc:      # noqa: BLE001 - any unreadable profile
            log.info("the screen's profile %s cannot be used, the pictures "
                     "are shown as sRGB: %s", Path(icc).name, exc)
            return
        self._icc, self._greys = screen, greys

    @staticmethod
    def _through(a: np.ndarray, icc: "bytes | None", screen) -> np.ndarray:
        from PIL import Image, ImageCms
        im = Image.fromarray(np.ascontiguousarray(a))
        srgb = ImageCms.createProfile("sRGB")
        way = ImageCms.buildTransform(
            ImageCms.ImageCmsProfile(io.BytesIO(icc)) if icc else srgb,
            screen or srgb, im.mode, "RGB",
            renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC)
        return np.asarray(ImageCms.applyTransform(im, way))

    def shown(self, a: np.ndarray, icc: "bytes | None" = None) -> np.ndarray:
        """*a*: 8 bit, greys (two axes) or red green blue, in the colour space
        *icc* (None: sRGB). From there straight to the screen: a stop in
        between would cost the colours only the wider space can hold."""
        if icc is None:
            if self._icc is None:
                return a
            if a.ndim == 2:
                return self._greys[a]
        return self._through(a, icc, self._icc)


def _image(a: np.ndarray) -> QImage:
    a = np.ascontiguousarray(a)
    kind = (QImage.Format.Format_Grayscale8 if a.ndim == 2
            else QImage.Format.Format_RGB888)
    return QImage(a.tobytes(), a.shape[1], a.shape[0], a.strides[0],
                  kind).copy()


class _Place(QWidget):
    """The picture place: the pictures of *names* beside each other, or one of
    them as large as it can be. It keeps its size whatever it shows; the free
    room is a quiet frame around them. Without a picture it says something."""

    chosen = pyqtSignal(int)          # a picture was clicked, side by side
    PAD, GAP = 12, 14

    def __init__(self, names, mode: str, parent) -> None:
        super().__init__(parent)
        self.names, self.mode = names, mode
        self.images: "list[QImage | None]" = [None] * len(names)
        self.one: "int | None" = None       # which one alone; None = all
        self.words = ("", "")               # a heading and a line below it
        self.cells: "list[tuple[int, QRectF]]" = []
        self._scaled: dict = {}
        self.wish = 840                     # its width when the window opens
        self.setMinimumSize(520, 115)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,
                           QSizePolicy.Policy.Expanding)

    def sizeHint(self) -> QSize:      # noqa: N802 (Qt override)
        return QSize(self.wish, 420)

    def show_pictures(self, images, words=("", "")) -> None:
        self.images, self.words = list(images), words
        self._scaled.clear()
        said = [n for n, im in zip(self.names, self.images) if im is not None]
        self.setAccessibleName(", ".join(said) or " ".join(words).strip())
        self.update()

    def _over(self, at) -> "int | None":
        if self.one is not None:
            return None
        return next((i for i, r in self.cells if r.contains(at)), None)

    def mouseMoveEvent(self, event) -> None:      # noqa: N802 (Qt override)
        over = self._over(event.position()) is not None
        self.setCursor(Qt.CursorShape.PointingHandCursor if over
                       else Qt.CursorShape.ArrowCursor)
        self.setToolTip(tr("Click to see it large") if over else "")

    def mouseReleaseEvent(self, event) -> None:      # noqa: N802
        i = self._over(event.position())
        if i is not None and event.button() == Qt.MouseButton.LeftButton:
            self.unsetCursor()
            self.setToolTip("")
            self.chosen.emit(i)

    def _in_the_size(self, i: int, w: int, h: int) -> QImage:
        got = self._scaled.get(i)
        if got is None or (got.width(), got.height()) != (w, h):
            got = self._scaled[i] = self.images[i].scaled(
                w, h, Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation)
        return got

    def paintEvent(self, _event) -> None:      # noqa: N802 (Qt override)
        ground = _PALETTES[self.mode]
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        room = QRectF(.5, .5, self.width() - 1, self.height() - 1)
        p.fillRect(room, QColor(ground["bg"]))
        p.setPen(QColor(ground["border"]))
        p.drawRect(room)
        self.cells = []
        show = [i for i, im in enumerate(self.images) if im is not None
                and self.one in (None, i)]
        if show:
            self._paint_pictures(p, show)
        else:
            self._paint_words(p)
        p.end()

    def _paint_words(self, p: QPainter) -> None:
        head, line = self.words
        how = int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop
                  | Qt.TextFlag.TextWordWrap)
        wide = self.width() - 80
        big = self.font()
        big.setPixelSize(17)
        big.setBold(True)
        parts = []
        for text, font, ink in (
                (head, big, self.palette().color(self.foregroundRole())),
                (line, self.font(), QColor(note_ink(self.mode)) if head else
                 self.palette().color(self.foregroundRole()))):
            if text:
                p.setFont(font)
                parts.append((text, font, ink, p.boundingRect(
                    QRectF(0, 0, wide, 2000), how, text).height()))
        y = (self.height() - sum(x[3] for x in parts)
             - 6 * (len(parts) - 1)) / 2
        for text, font, ink, high in parts:
            p.setFont(font)
            p.setPen(ink)
            p.drawText(QRectF(40, y, wide, high + 2), how, text)
            y += high + 6

    def _paint_pictures(self, p: QPainter, show: "list[int]") -> None:
        r, pad, n = self.devicePixelRatioF(), self.PAD, len(show)
        f = self.font()
        f.setBold(True)
        p.setFont(f)
        name = 0 if self.one is not None else p.fontMetrics().height() + 6
        w = (self.width() - 2 * pad - self.GAP * (n - 1)) / n
        h = self.height() - 2 * pad - name
        for k, i in enumerate(show):
            im = self.images[i]
            s = min(w / im.width(), h / im.height())
            iw, ih = im.width() * s, im.height() * s
            left = pad + k * (w + self.GAP)
            at = QRectF(left + (w - iw) / 2, pad + name + (h - ih) / 2, iw, ih)
            p.drawImage(at, self._in_the_size(
                i, max(1, round(iw * r)), max(1, round(ih * r))))
            p.setPen(QColor(128, 128, 128))
            p.drawRect(at)
            if name:
                p.setPen(self.palette().color(self.foregroundRole()))
                p.drawText(QRectF(left, at.y() - name, w, name),
                           int(Qt.AlignmentFlag.AlignHCenter
                               | Qt.AlignmentFlag.AlignTop),
                           p.fontMetrics().elidedText(
                               self.names[i], Qt.TextElideMode.ElideRight,
                               int(w)))
            self.cells.append((i, at))


class _Rows(FadeScrollArea):
    """Everything between the masthead and the buttons. It stands as if it
    did not scroll while the window has room for its rows; in a window that is
    smaller than they need, it scrolls. (A scroll area by itself would give the
    rows the height they would LIKE, and scroll a window that has enough.)"""

    LEAST = QSize(760, 200)

    def __init__(self, inside: QWidget, parent) -> None:
        super().__init__(parent, surface="dialog")
        self.setFrameShape(self.Shape.NoFrame)
        self.setWidget(inside)
        inside.installEventFilter(self)

    def least(self, wide: int) -> QSize:
        """What the rows need in a view *wide* px across."""
        rows = self.widget().layout()
        wide = max(wide, rows.minimumSize().width())
        return QSize(wide, lowest_height(rows, wide))

    def fit(self) -> None:
        room = self.viewport().size()
        self.widget().resize(self.least(room.width()).expandedTo(room))

    def resizeEvent(self, event) -> None:      # noqa: N802 (Qt override)
        super().resizeEvent(event)
        self.fit()

    def eventFilter(self, obj, event) -> bool:      # noqa: N802
        if event.type() == QEvent.Type.LayoutRequest:
            self.fit()
        return super().eventFilter(obj, event)

    def sizeHint(self) -> QSize:      # noqa: N802 (Qt override)
        return self.widget().layout().sizeHint()

    def minimumSizeHint(self) -> QSize:      # noqa: N802 (Qt override)
        return self.LEAST.boundedTo(self.least(0))


class BwPicturesDialog(_ToolDialogBase):
    TOOL_KEY = "bw_pictures"
    TITLE = tr("Prepare black and white pictures")
    EYEBROW = tr("PRINTING · BLACK AND WHITE MODE")
    ACCENT = SPEC_AMBER
    RUN_LABEL = tr("Save Corrected Copies")
    #: What the rows need in this language is asked in `_measure_the_rows`.
    MIN_WIDTH = 900
    BUSY_BAR_IDLE_LABEL = ""
    DESCRIPTION = tr(
        "Saves a corrected copy of each picture for your printer's black and "
        "white mode. Your own pictures are never changed. You print the "
        "copies in the program you normally use.")
    #: Quit works while this window is open (`core.macos_quit`): copies that
    #: are being saved end tidily.
    QUIT_FROM_MENU = True

    HELP = tr(
        "Every printer makes some greys a little too dark or too light in its "
        "black and white mode. Your black and white profile says how much. "
        "ChromIQ puts the opposite into a copy of each picture, so that the "
        "print keeps the tones of your picture.\n\n"
        "**1.** Choose the black and white profile of the paper you print on.\n"
        "**2.** Add your pictures. Colour pictures are turned into black and "
        "white. Click a picture in the list to see it before and after: all "
        "versions side by side, or one of them large.\n"
        "**3.** Click Save Corrected Copies.\n"
        "**4.** Open the copies in your picture program and print them the way "
        "you printed the chart: in the black and white mode, with the settings "
        "this window shows. Let the printer manage the colours and choose no "
        "profile there: the correction is already in the copies.\n\n"
        "**Good to know:** a copy fits only the paper and the settings it was "
        "made for. You can come back weeks later and use the same profile "
        "again, as long as the ink, the paper and the settings are the same. "
        "After a change of ink set, paper or printer driver, print and measure "
        "a new chart.\n\n"
        "On screen a corrected copy can look too light, too dark or flat. "
        "That is the correction. Do not lighten or darken the copy by hand: "
        "that would undo the correction, and the print would no longer be "
        "right.\n\n"
        "**Another way, without copies:** “Install Profile” on the Build "
        "Profile tab lets your picture program make the correction itself "
        "while it prints. This works only where the printer driver still "
        "offers its black and white mode then; the corrected copies do not "
        "depend on that. Use one way or the other, never both: the picture would be corrected "
        "twice.\n\n"
        "Each copy has the size and the resolution of your picture, and the "
        "sRGB colour space inside. You choose its file type at the bottom of "
        "the window.")

    def __init__(self, settings, parent: "QWidget | None" = None, *,
                 start_with: "Path | None" = None) -> None:
        """*start_with*: the ``greyscale.icc`` this window is opened for. When
        it cannot be used, no other one is taken in its place."""
        super().__init__(settings, parent)
        self._answers: "queue.SimpleQueue" = queue.SimpleQueue()
        self._look: "_Job | None" = None          # reads one for the screen
        self._save: "_Job | None" = None
        self.quit_then = False                    # `closeEvent`
        self._weigh: "_Job | None" = None         # how large the copy will be
        self._seen: dict = {}      # path -> (images, notes, sample) or refused
        self._scan: "_Job | None" = None          # looks for the profiles
        self._screen = _Screen(detect_display_profile())
        self._found: list = []
        self._one_row_from = self._one_bar_from = 0      # `_put_the_ends`
        self._why_none = ""             # why no profile is selected by itself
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
        self._refresh()
        # The app's own quit shortcut stands down behind a modal window.
        key = QShortcut(QKeySequence(BINDINGS["quit"]), self)
        key.activated.connect(self._quit)

    # ------------------------------------------------------------ looks
    def _own_qss(self, mode: str) -> str:
        pal, c = _PALETTES[mode], accent_for(SPEC_AMBER, mode)
        # the switch looks like the one of the Soft-proof window
        return (super()._own_qss(mode)
                + neutral_controls_qss(SPEC_AMBER, mode=mode)
                + f"QPushButton#view_toggle {{ background: {pal['toggle_bg']};"
                f" color: {pal['toggle_fg']};"
                f" border: 1px solid {pal['toggle_bd']}; border-radius: 4px;"
                " padding: 2px 10px; min-height: 24px; max-height: 24px; }"
                f"QPushButton#view_toggle:disabled {{ color: {pal['dim']}; }}"
                f"QPushButton#view_toggle:focus {{ border: 2px solid {c};"
                " padding: 1px 9px; }"
                f"QPushButton#view_toggle:checked {{ background: {c};"
                f" color: {primary_label(mode)}; border: 1px solid {c};"
                " font-weight: bold; }"
                "QPushButton#view_toggle:checked:focus {"
                f" border: 2px solid {pal['toggle_fg']}; padding: 1px 9px; }}"
                f"QPushButton#view_toggle:checked:disabled {{"
                f" background: {pal['toggle_bg']}; color: {pal['dim']};"
                f" border: 1px solid {pal['toggle_bd']}; }}")

    def set_appearance(self, mode: str) -> None:
        super().set_appearance(mode)
        self._style_primary_button(mode)
        self._place.mode = mode
        self._place.update()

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

    def _heading(self, text: str, *more) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(QLabel(text, self))
        row.addStretch(1)
        for w in more:
            row.addWidget(w)
        return row

    def _switch(self, names, row: QHBoxLayout) -> QButtonGroup:
        """Buttons of which one is pressed: a click, or the arrow keys."""
        group = QButtonGroup(self)
        for i, name in enumerate(names):
            b = QPushButton(name, self)
            b.setObjectName("view_toggle")
            b.setCheckable(True)
            b.setAutoDefault(False)
            group.addButton(b, i)
            row.addWidget(b)
        return group

    def _build_inputs(self) -> None:
        both = QHBoxLayout()
        both.setSpacing(18)
        self._side = QWidget(self)
        both.addWidget(self._side)
        right = QVBoxLayout()
        right.setSpacing(8)
        both.addLayout(right, 1)
        self._build_left(self._side)
        self._build_right(right)
        self._content.addLayout(both, 1)
        self._inner.setStretchFactor(self._content, 1)
        self._drops = [FileDropTarget(w, pictures.SUFFIXES,
                                      guard=self._not_busy, accent=self.ACCENT)
                       for w in (self._list, self._place)]
        for one in self._drops:
            one.files_dropped.connect(self._add)
        self._build_save_row()
        self._build_end()
        self._show_view()

    def _build_left(self, side: QWidget) -> None:
        left = QVBoxLayout(side)
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(6)
        self._profile = ElidingComboBox(self)
        self._profile.setObjectName("bw_profile_choice")
        self._profile.currentIndexChanged.connect(self._on_profile)
        left.addLayout(self._heading(tr("Profile:"), self._tip(
            tr("Black and white profile"), tr(
                "The black and white profiles of all your projects, the newest "
                "first. No project has to be open. Choose the one you made for "
                "the paper and the settings you are going to print with.\n\n"
                "When a profile is greyed out, its chart was measured again "
                "after it was built. Open its project and click Build Profile "
                "again to use it."))))
        left.addWidget(self._profile)
        self._settings_box = WrappedText("", self, notice=True)
        self._settings_box.setTextFormat(Qt.TextFormat.RichText)
        left.addWidget(self._settings_box)
        left.addSpacing(6)

        self._add_btn = QPushButton(tr("Add Pictures…"), self)
        set_folder_icon_beside_text(self._add_btn, "folder_print")
        self._add_btn.clicked.connect(self._pick)
        self._remove_btn = QPushButton(tr("Remove"), self)
        self._remove_btn.clicked.connect(self._remove)
        for b in (self._add_btn, self._remove_btn):
            b.setStyleSheet(_COMPACT.replace("12px", "8px"))
        left.addLayout(self._heading(
            tr("Pictures:"), self._add_btn, self._remove_btn,
            self._tip(tr("Pictures"), with_drop_hint(tr(
                "TIFF, JPEG and PNG files with 8 or 16 bits, in black and "
                "white or in colour. Greys keep the tones they have in your "
                "picture.\n\n"
                "ChromIQ turns a colour picture into black and white by how "
                "light each colour looks to the eye. For any other look, turn "
                "it into black and white in your own program first. A picture "
                "that does not say which colour space it is in is taken as "
                "sRGB, which is right for most pictures.\n\n"
                "Always add your original pictures, never a corrected copy: "
                "ChromIQ recognises its own copies and does not correct them a "
                "second time."), "files"))))
        self._list = QListWidget(self)
        self._list.setSelectionMode(
            QListWidget.SelectionMode.ExtendedSelection)
        self._list.setMinimumHeight(44)
        self._list.currentItemChanged.connect(self._on_picture)
        self._list.itemSelectionChanged.connect(self._enable)
        left.addWidget(self._list, 1)

    def _build_right(self, right: QVBoxLayout) -> None:
        names = (tr("Your picture"), tr("In black and white"),
                 tr("Corrected copy"))
        views, which = QHBoxLayout(), QHBoxLayout()
        for one in (views, which):
            one.setSpacing(6)
        self._views = self._switch((tr("Side by side"), tr("One picture")),
                                   views)
        views.addStretch(1)
        self._which = self._switch(names, which)
        # beside each other, or one below the other in a very narrow window
        self._bars = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._bars.setSpacing(6)
        self._bars.addLayout(views, 1)
        # its own widget: that row keeps its place while its buttons are
        # hidden, so the picture does not jump when they come
        which.addStretch(1)
        which.setContentsMargins(0, 0, 0, 0)
        self._which_row = QWidget(self)
        self._which_row.setLayout(which)
        self._bars.addWidget(self._which_row)
        right.addLayout(self._bars)
        self._place = _Place(names, resolve_mode(
            self._settings.get("appearance", "auto")), self)
        self._place.chosen.connect(self._see_large)
        right.addWidget(self._place, 1)
        self._about = self._note()
        self._about.setAlignment(Qt.AlignmentFlag.AlignTop
                                 | Qt.AlignmentFlag.AlignHCenter)
        right.addWidget(self._about)
        view = str(self._settings.get(VIEW_SETTING, "") or "")
        self._views.button(VIEWS.index(view) if view in VIEWS else 0
                           ).setChecked(True)
        self._wanted_one = 2                # the corrected copy
        self._views.idClicked.connect(self._on_view)
        self._which.idClicked.connect(self._on_which)

    def _build_save_row(self) -> None:
        f = QHBoxLayout()
        f.setSpacing(6)
        f.addWidget(QLabel(tr("Save in:"), self))
        self._folder = QLineEdit(self)
        self._folder.setReadOnly(True)
        self._folder.setMinimumWidth(60)
        f.addWidget(self._folder, 1)
        self._browse_folder = make_browse_button(self, tr("Browse…"),
                                                 icon="folder_print")
        self._browse_folder.clicked.connect(self._pick_folder)
        f.addWidget(self._browse_folder)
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
        f.addWidget(self._tip(tr("Save in"), tr(
            "All copies go into one folder, so you find everything that is "
            "ready for printing in one place. Usually that is the folder "
            "“{folder}” in the project of the profile. It is made when the "
            "first copy is saved. You can choose another folder, and ChromIQ "
            "remembers it.\n\n"
            "The name of each copy holds the name of your picture, "
            "“ChromIQ-BW”, the paper, the tone, the colour tone and the date. "
            "Paper and tones are left out if you did not fill them in. ChromIQ never "
            "overwrites a file: a second copy with the same name gets a "
            "number.").format(folder=TO_BE_PRINTED_DIRNAME)))
        where, f = f, QHBoxLayout()
        f.setSpacing(6)
        f.addWidget(QLabel(tr("File type:"), self))
        self._type = NoScrollComboBox(self)
        self._type.setAccessibleName(tr("File type"))
        for key, text in zip(pictures.TYPES, (
                tr("TIFF, 8 bits (recommended)"), tr("TIFF, 16 bits (largest)"),
                tr("JPEG (smallest)"))):
            self._type.addItem(text, key)
        f.addWidget(self._type)
        self._quality = NoScrollSpinBox(self)
        self._quality.setRange(pictures.JPEG_LEAST, 100)
        self._quality.setPrefix(tr("Quality") + " ")
        self._quality.setAccessibleName(tr("Quality"))
        f.addWidget(self._quality)
        self._size = QLabel("", self)
        f.addWidget(self._size)
        f.addWidget(self._tip(tr("File type"), tr(
            "**TIFF with 8 bits** is right for nearly every print.\n\n"
            "**TIFF with 16 bits** keeps the finest steps between the greys, "
            "but the files are many times larger. It can help with very "
            "smooth skies or a strong correction.\n\n"
            "**JPEG** makes the smallest files. Keep the quality at 90 or "
            "more: below that, smooth areas and fine edges can change in the "
            "print.\n\n"
            "The size beside it is that of the copy of the selected picture. "
            "ChromIQ works it out from a part of the picture, so it is only "
            "about right.\n\n"
            "ChromIQ remembers your choice, also after you quit.")))
        f.addStretch(0)
        # beside each other, or in two rows where the window is too narrow
        self._ends = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._ends.setSpacing(16)
        self._ends.addLayout(where, 1)
        self._ends.addLayout(f)
        self._content.addLayout(self._ends)

        kind = str(self._settings.get(TYPE_SETTING, "") or "")
        self._type.setCurrentIndex(
            pictures.TYPES.index(kind) if kind in pictures.TYPES else 0)
        quality = self._settings.get(QUALITY_SETTING, 0)
        if not (isinstance(quality, int)
                and pictures.JPEG_LEAST <= quality <= 100):
            quality = pictures.JPEG_QUALITY
        self._quality.setValue(quality)
        self._type.currentIndexChanged.connect(self._on_type)
        self._quality.valueChanged.connect(self._on_quality)
        # a number that is still being typed is not worth a try each
        self._soon = QTimer(self)
        self._soon.setSingleShot(True)
        self._soon.setInterval(250)
        self._soon.timeout.connect(self._weigh_the_copy)

    def _build_end(self) -> None:
        """Progress and result in the row of the buttons; the box for messages
        of the other tools is not shown (its lines go to the app's log)."""
        for w in (self._busy_bar, self._log, self._button_box):
            self._inner.removeWidget(w)
        self._log.hide()
        self._said = self._note()
        self._said.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        self._beside = QStackedWidget(self)
        self._beside.addWidget(self._said)
        self._beside.addWidget(self._busy_bar)
        self._beside.setSizePolicy(QSizePolicy.Policy.Expanding,
                                   QSizePolicy.Policy.Fixed)
        end = QHBoxLayout()
        end.setSpacing(24)
        end.addWidget(self._beside, 1)
        end.addWidget(self._button_box)
        self._scroll_the_rows()
        self._inner.addLayout(end)
        self._inner.setSpacing(10)
        self._quality.setVisible(self._type.currentData() == "jpeg")

    # ------------------------------------------------------------ sizes
    def _scroll_the_rows(self) -> None:
        """All rows but the buttons into one place that scrolls when the
        window is smaller than they need (a small or strongly enlarged
        screen)."""
        inside = QWidget()
        rows = QVBoxLayout(inside)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(10)
        while self._inner.count():
            item = self._inner.takeAt(0)
            if item.widget() is not None:
                rows.addWidget(item.widget())
            else:
                rows.addLayout(item.layout())
        rows.setStretchFactor(self._content, 1)
        self._rows = _Rows(inside, self)
        self._inner.addWidget(self._rows, 1)

    def showEvent(self, event) -> None:      # noqa: N802 (Qt override)
        if not self._sized_once:
            self._measure_the_rows()
        first = not self._sized_once
        super().showEvent(event)
        if first:
            # it need not stay as wide as it opens; what does not fit into a
            # small window is scrolled to
            self.setMinimumWidth(self._least_wide)
            room = self._work_area_width_cap(self.width())
            if self.width() > room:
                self.resize(room, self.height())
                open_centred(self)
            self._hold_the_lines()

    def _measure_the_rows(self) -> None:
        """The widths at which the rows need no scrolling in this language,
        with everything visible that can come, so nothing has to grow later."""
        for w in self.findChildren(QWidget):
            w.ensurePolished()
        # the app's own measure of a button leaves its icon out
        self._add_btn.setMinimumWidth(self._add_btn.minimumSizeHint().width())
        line = self._said.fontMetrics().lineSpacing()
        self._beside.setFixedHeight(max(3 * line + 4,
                                        self._busy_bar.sizeHint().height()))
        self._size.setMinimumWidth(self._size.fontMetrics().horizontalAdvance(
            self._size_text(88.8e6)) + 4)
        may = [self._quality, self._own_folder, *self._which.buttons()]
        gone = [w for w in may if w.isHidden()]
        for w in gone:
            w.show()
        self._side.layout().activate()
        self._side.setFixedWidth(max(
            372, self._side.layout().minimumSize().width()))
        # a wider left column (long words) must not make the window wider
        self._place.wish = max(520, 840 + 372 - self._side.width())
        self._place.updateGeometry()
        self._which_row.setMinimumHeight(
            self._which.button(0).sizeHint().height())
        edges = self._inner.contentsMargins()
        rows = self._rows.widget().layout()

        def need(ends: bool, bars: bool) -> int:
            self._put_in_a_row(self._ends, ends, 16)
            self._put_in_a_row(self._bars, bars, 6)
            rows.activate()
            return rows.minimumSize().width() + edges.left() + edges.right()
        self._one_row_from = need(True, True)
        self._one_bar_from = need(False, True)
        # the bar that then scrolls down needs room of its own
        self._least_wide = need(False, False) + (
            self._rows.verticalScrollBar().sizeHint().width())
        self.MIN_WIDTH = max(type(self).MIN_WIDTH, self._one_bar_from)
        self._put_the_ends(10_000)
        for w in gone:
            w.hide()
        rows.activate()
        self._rows.updateGeometry()     # or the window opens for the old hint
        self.layout().activate()
        self.setMinimumWidth(self.MIN_WIDTH)

    @staticmethod
    def _put_in_a_row(box: QBoxLayout, one_row: bool, gap: int) -> None:
        way = (QBoxLayout.Direction.LeftToRight if one_row
               else QBoxLayout.Direction.TopToBottom)
        if way != box.direction():
            box.setDirection(way)
            box.setSpacing(gap if one_row else 6)

    def _put_the_ends(self, wide: int) -> None:
        """"Save in" and "File type", and the buttons above the picture, each
        in one row, or in two where a window *wide* px across has no room."""
        self._put_in_a_row(self._ends, wide >= self._one_row_from, 16)
        self._put_in_a_row(self._bars, wide >= self._one_bar_from, 6)

    def resizeEvent(self, event) -> None:      # noqa: N802 (Qt override)
        super().resizeEvent(event)
        if self._one_row_from:
            self._put_the_ends(event.size().width())
            if event.size().width() != event.oldSize().width():
                self._hold_the_lines()

    def _hold_the_lines(self) -> None:
        """There is always room for two lines under the pictures, so that
        no picture moves when another one is selected."""
        wide = self._place.width()
        if wide < 100:
            return
        now = self._about.text()
        self._about.setMinimumHeight(0)
        self._about.setText("\n".join([self._always(),
                                       note_text("broken_profile")]))
        high = self._about.heightForWidth(wide)
        self._about.setText(now)
        self._about.setMinimumHeight(max(high, self._about.heightForWidth(wide)
                                         if now else 0))

    @staticmethod
    def _always() -> str:
        return tr("Does the corrected copy look lighter or darker here? That "
                  "is intended: it comes out right in the print.")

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
            say("profiles", profile.find_all(base, first, stop), True)
        self._scan = self._start(work)

    def _fill_profiles(self, found: list, whole: bool = False) -> None:
        """Newest first; those that cannot be used come last and say why.

        Selected is only what somebody asked for: the profile this window was
        opened for, else the last one used. When that one is out of date or
        gone, nothing is, and the window says why: the profile of another
        project (another paper) must never be taken in silence. *whole*:
        these are all there are."""
        now = self._bw()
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
        asked = self._wanted or self._last
        at = now.path if now else asked
        if at not in good:
            at = None
            if asked is None and whole and len(good) == 1:
                at = good[0]                       # there is no other one
            old = any(bw.path == asked for bw in self._found)
            self._why_none = self._why_nothing(old) if good or old else ""
        box.setCurrentIndex(next((i for i, bw in enumerate(self._found)
                                  if bw.path == at), -1))
        box.blockSignals(False)
        self._on_profile()

    def _why_nothing(self, old: bool) -> str:
        """*old*: the profile asked for is there, but out of date."""
        if self._wanted:
            return tr(
                "The profile of this run was made from an earlier "
                "measurement. Click Build Profile again, or choose another "
                "profile above.") if old else tr(
                "The profile of this run has not been built yet. Click Build "
                "Profile first, or choose another profile above.")
        if self._last:
            return tr(
                "The profile you used last was made from an earlier "
                "measurement. Open its project and click Build Profile again, "
                "or choose another profile above.") if old else tr(
                "The profile you used last is no longer there. Choose the "
                "profile for your paper above.")
        return tr("Choose the profile for your paper above.")

    def _bw(self):
        i = self._profile.currentIndex()
        return self._found[i] if 0 <= i < len(self._found) else None

    def _on_profile(self, *_index) -> None:
        bw = self._bw()
        if bw is None and self._scan is not None:
            text = escape(tr("Looking for your black and white profiles…"))
        elif bw is None and self._why_none:
            text = (f"<b>{escape(tr('No profile is selected.'))}</b><br>"
                    + escape(self._why_none))
        elif bw is None:
            from workflow import measurement_messages as M
            title, body = M.M_BW_NO_PROFILE.render()
            text = f"<b>{escape(title)}</b><br>" + escape(body).replace(
                "\n", "<br>")
        else:
            cells = []
            for name, key in ((tr("Paper"), "paper"), (tr("Tone"), "tone"),
                              (tr("Colour tone"), "colour_tone"),
                              (tr("Quality"), "quality")):
                value = bw.settings[key]
                look = ("font-size:15px; font-weight:700" if value
                        else "font-size:13px")
                cells.append(
                    "<td style='padding-right:16px; padding-bottom:4px'>"
                    f"{escape(name)}<br><span style='{look}'>"
                    f"{escape(value or tr('not written down'))}</span></td>")
            text = (escape(tr("Print with exactly these settings:"))
                    + "<table width='100%' style='margin-top:5px'><tr>"
                    + "".join(cells[:2]) + "</tr><tr>" + "".join(cells[2:])
                    + "</tr></table>"
                    + escape(bw_mode_help.choose_no_profile()))
        self._settings_box.setText(text)
        self._show_folder()
        self._profile.setToolTip(self._profile.currentText())
        if self._save is None:
            self._said.setText(self._warning())
        self._show_seen()
        self._refresh()

    # ------------------------------------------------------------ views
    def _on_view(self, i: int) -> None:
        self._settings.set(VIEW_SETTING, VIEWS[i])
        self._show_view()

    def _on_which(self, i: int) -> None:
        self._wanted_one = i
        self._show_view()

    def _see_large(self, i: int) -> None:
        self._wanted_one = i
        self._views.button(1).setChecked(True)
        self._on_view(1)
        self._which.button(i).setFocus()

    def _show_view(self) -> None:
        one = self._views.checkedId() == 1
        have = [i for i, im in enumerate(self._place.images)
                if im is not None]
        # a grey picture has no version of its own in black and white
        at = self._wanted_one if self._wanted_one in have or not have \
            else have[-1]
        self._which.button(at).setChecked(True)
        for i, b in enumerate(self._which.buttons()):
            b.setVisible(one and i in have)
        for b in self._views.buttons():
            b.setEnabled(bool(have))
        self._place.one = at if one else None
        self._place.update()

    # ------------------------------------------------------------ file type
    def _on_type(self, *_index) -> None:
        kind = self._type.currentData()
        self._settings.set(TYPE_SETTING, kind)
        self._quality.setVisible(kind == "jpeg")
        self._after_the_type()

    def _on_quality(self, value: int) -> None:
        self._settings.set(QUALITY_SETTING, value)
        self._after_the_type()

    def _after_the_type(self) -> None:
        self._said.setText(self._warning())
        self._size.setText("")
        self._soon.start()

    def _warning(self) -> str:
        """What stands beside the buttons before anything is saved."""
        gone = self._chosen_but_gone()
        if gone and self._bw() is not None:
            return tr("The folder you chose is not there: {folder}. The "
                      "copies go into the folder of the project.").format(
                          folder=self._said.fontMetrics().elidedText(
                              gone, Qt.TextElideMode.ElideMiddle, 300))
        if (self._type.currentData() != "jpeg"
                or self._quality.value() >= JPEG_FINE):
            return ""
        return tr("Below 90, smooth areas and fine edges can change in the "
                  "print.")

    @staticmethod
    def _size_text(size: float) -> str:
        mb = size / 1e6
        return tr("about {n} MB").format(n=decimal_text(
            max(mb, .1), 1 if mb < 10 else 0))

    def _weigh_the_copy(self) -> None:
        """How large the copy of the selected picture will be, on the thread."""
        self._soon.stop()
        if self._weigh is not None:
            self._weigh.stopped.set()
            self._weigh = None
        self._size.setText("")
        item, bw = self._list.currentItem(), self._bw()
        got = self._seen.get(item.data(_PATH)) if item is not None else None
        if not isinstance(got, tuple) or bw is None or self._save is not None:
            return
        kind, quality = self._type.currentData(), self._quality.value()

        def work(stop, say) -> None:
            say("size", pictures.estimate(*got[2], bw.correction, kind,
                                          quality))
        self._weigh = self._start(work)

    # ------------------------------------------------------------ folder
    def _chosen_but_gone(self) -> str:
        """The folder that was chosen, when it is not there (a drive that is
        not connected). The choice is kept for when it is back."""
        chosen = str(self._settings.get(FOLDER_SETTING, "") or "")
        return chosen if chosen and not Path(chosen).is_dir() else ""

    def _target(self) -> "Path | None":
        chosen = str(self._settings.get(FOLDER_SETTING, "") or "")
        if chosen and not self._chosen_but_gone():
            return Path(chosen)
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
            self._said.setText(self._warning())

    def _use_own_folder(self) -> None:
        self._settings.set(FOLDER_SETTING, "")
        self._show_folder()
        self._said.setText(self._warning())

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
            self._said.setText(self._warning())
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
        # one that was refused is tried again: it may be back in its place
        if (path and not isinstance(self._seen.get(path), tuple)
                and self._save is None):
            screen = self._screen

            def work(stop, say) -> None:
                try:
                    pic = _read(Path(path), stop, show=True)
                except pictures.PictureRefused as why:
                    say("seen", path, why)
                    return
                say("seen", path, (
                    (screen.shown(pic.small, pic.small_icc),
                     pictures.small(pic.grey)),
                    pic.notes, pictures.sample(pic.grey)))
            self._look = self._start(work)
        self._show_seen()

    def _show_seen(self) -> None:
        item = self._list.currentItem()
        got = self._seen.get(item.data(_PATH)) if item is not None else None
        images, words, about = [None] * 3, ("", ""), ""
        if item is None:
            words = (tr("Drop pictures here"),
                     tr("TIFF, JPEG or PNG, or click Add Pictures…"))
        elif isinstance(got, pictures.PictureRefused):
            words = ("", refusal_text(got))
        elif got is None:
            if self._look is not None:
                words = ("", tr("Reading the picture…"))
        else:
            (mine, grey), notes, _sample = got
            bw = self._bw()
            images[0] = _image(mine)
            # a grey sRGB picture is its own black and white version
            if "colours" in notes or "other_space" in notes:
                images[1] = _image(self._screen.shown(grey))
            if bw is not None:
                images[2] = _image(self._screen.shown((
                    bw.correction.lut[grey.astype(np.uint16) * 257] >> 8
                ).astype(np.uint8)))
            # one line; a second one only when something is special
            more = " ".join(t for t in (item.data(_WHY) or "",
                                        *map(note_text, notes)) if t)
            about = "\n".join(t for t in (
                self._always() if bw is not None else "", more) if t)
        self._about.setText(about)
        self._place.show_pictures(images, words)
        self._show_view()
        self._hold_the_lines()
        self._weigh_the_copy()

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
                elif what == "profiles":
                    self._fill_profiles(*rest)
            elif job is self._save:
                self._saving(what, *rest)
            elif job is self._look:
                if what == "seen":
                    self._seen.pop(rest[0], None)       # now the newest one
                    self._seen[rest[0]] = rest[1]
                    while len(self._seen) > KEPT:
                        self._seen.pop(next(iter(self._seen)))
                elif what == "broke":
                    self._seen[self._list.currentItem().data(_PATH)] = \
                        pictures.PictureRefused("damaged")
                else:
                    self._look = None
                    continue
                self._show_seen()
            elif job is self._weigh:
                if what == "size":
                    self._size.setText(self._size_text(rest[0]))
                elif what == "end":
                    self._weigh = None
        if (self._look is self._save is self._scan is None
                and self._weigh is None):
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
                  self._own_folder, self._type, self._quality):
            w.setEnabled(not busy)
        self._beside.setCurrentWidget(self._busy_bar if busy else self._said)
        self._enable()

    def _tell(self, text: str, line: str = "") -> None:
        """Beside the buttons, and in the app's log."""
        self._said.setText(text)
        log.info("black and white pictures: %s", line or text)

    def _execute(self) -> None:
        folder = self._target()
        bw = profile.load(self._bw().path.parent)      # as it is now
        if bw is None or bw.stale:
            self._finish(False)
            self._tell(tr(
                "This black and white profile cannot be used any more: its "
                "measurement has changed. Open its project and click Build "
                "Profile again."))
            return
        if str(folder) != self._folder.text():     # a drive came or went
            self._finish(False)
            self._show_folder()
            self._tell(self._warning())
            return
        for job in (self._look, self._weigh):          # one at a time
            if job is not None:
                job.stopped.set()
        self._look = self._weigh = None
        self._last = bw.path
        self._settings.set(LAST_SETTING, str(bw.path))
        paths = self._paths()
        for i in range(self._list.count()):
            self._list.item(i).setText(paths[i].name)
            self._list.item(i).setData(_WHY, None)
        self._saved = self._failed = self._at = 0
        kind, quality = self._type.currentData(), self._quality.value()
        log.info("black and white pictures: %d to save in %s as %s%s, %s",
                 len(paths), folder, kind,
                 f" {quality}" if kind == "jpeg" else "", bw.path)

        def work(stop, say) -> None:
            for i, path in enumerate(paths):
                say("now", i)
                try:
                    try:
                        out, pic = pictures.save_copy(
                            path, folder, bw.correction, bw.settings,
                            kind=kind, quality=quality, stop=stop)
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
            self._at = rest[0]
            self._set_busy_note(tr("Picture {i} of {n}: {name}").format(
                i=rest[0] + 1, n=n, name=self._paths()[rest[0]].name),
                rest[0] / max(1, n))
        elif what == "saved":
            self._saved += 1
            item = self._list.item(rest[0])
            item.setText(tr("{name}  (saved)").format(
                name=Path(item.data(_PATH)).name))
            log.info("black and white copy: %s, %s", rest[1],
                     ", ".join(rest[2]) or "sRGB greys")
        elif what == "refused":
            self._not_saved(rest[0], refusal_text(rest[1]))
        elif what == "broke":
            from workflow import measurement_messages as M
            title, body = M.M_BW_COPY_NOT_SAVED.render(
                folder=self._folder.text(), error=rest[0])
            self._not_saved(self._at, f"{title}: {rest[0]}")
            InfoDialog(title, body, self, min_width=560).exec()
        elif what == "end":
            self._end_of_saving()

    def _not_saved(self, i: int, why: str) -> None:
        """Marked in the list; a click on it says why."""
        self._failed += 1
        item = self._list.item(i)
        name = Path(item.data(_PATH)).name
        item.setText(tr("{name}  (not saved)").format(name=name))
        item.setData(_WHY, why)
        log.warning("black and white copy not saved: %s: %s", name, why)

    def _end_of_saving(self) -> None:
        stopped = self._save.stopped.is_set()
        self._save = None
        said = [] if not stopped else [
            tr("Stopped. The copies saved until then are complete.")
            if self._saved else tr("Stopped. No copy was saved.")]
        if self._failed:
            said.append(tr("{n} of {all} copies saved. Click a picture marked "
                           "“not saved” to see why.").format(
                               n=self._saved, all=self._list.count()))
        elif self._saved == 1:
            said.append(tr("1 copy saved."))
        elif self._saved:
            said.append(tr("{n} copies saved.").format(n=self._saved))
        self._finish(bool(self._saved) and not self._failed and not stopped)
        self._tell(" ".join(said))
        self._show_folder()
        if self.quit_then:
            self.reject()
            return
        self._on_picture()

    def reject(self) -> None:      # Close, Cancel, Escape and the red button
        if self._save is not None:
            self._save.stopped.set()
            self._set_busy_note(tr("Stopping…"))
            return
        for job in (self._look, self._scan, self._weigh):
            if job is not None:
                job.stopped.set()
        self._look = self._scan = self._weigh = None
        self._soon.stop()
        self._poll.stop()
        self._seen.clear()                     # up to 20 MB a picture
        self._place.show_pictures([None] * 3)
        super().reject()

    def _quit(self) -> None:
        """Quit ChromIQ (`MainWindow._open_bw_pictures` goes on with it)."""
        log.info("quitting; copies are being saved: %s", self._save is not None)
        self.quit_then = True
        self.reject()

    def closeEvent(self, event) -> None:      # noqa: N802 (Qt override)
        if self._save is not None:
            # The window's own close button (spontaneous) only stops, as
            # Cancel does. Every way to quit ChromIQ closes the windows
            # itself: then the copy that is being written is ended, this
            # window closes and the main window goes on quitting.
            if event.spontaneous():
                self.reject()
            else:
                self._quit()
            event.ignore()
            return
        super().closeEvent(event)
