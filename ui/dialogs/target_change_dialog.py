"""Dialog shown when the user generates a chart under a new target name while a
previously-created target folder still exists on disk.

Every project lives in its own folder ``~/ChromIQ/<target-name>/`` (see
``core/file_manager.py``). Changing the Output name and pressing Generate again
would silently leave the first folder orphaned. This dialog makes the situation
explicit and offers three clearly-explained choices plus Cancel.

The dialog is purely a chooser — it performs no file operations. The caller
(``ui/tabs/tab_chart.py``) reads ``result_action()`` and carries out the move /
delete / nothing using ``FileManager`` / ``Project``.
"""
from __future__ import annotations

from enum import Enum
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from core.i18n import tr
from core.trash import trash_name
from ui.widgets import styled_for_mode, text_ink_qss


class TargetChangeAction(Enum):
    """What the user chose to do about the old target folder."""
    CANCEL = "cancel"   # dialog rejected — don't generate at all
    RENAME = "rename"   # move the old folder to the new name, then regenerate
    KEEP   = "keep"     # leave the old folder, create a fresh one under the new name
    DELETE = "delete"   # delete the old folder, create a fresh one under the new name
    #: #182, Knut 5794078008: the folder-renamed window's "Choose another
    #: name": the caller asks for a name and renames the project to it.
    NEW_NAME = "new_name"


class TargetChangeDialog(QDialog):
    """Ask the user what to do with the existing target folder on a rename.

    Order is most-likely-intent / least-destructive first, destructive last:
    Rename → Keep both → Delete old. The default (highlighted) button is Rename,
    which is the usual reason someone changes the name after a first generate.
    """

    def __init__(
        self,
        old_name: str,
        new_name: str,
        old_root: Path,
        new_root: Path,
        parent: QWidget | None = None,
        *,
        folder_renamed: bool = False,
        built_profile: bool = False,
    ) -> None:
        super().__init__(parent)
        self._action = TargetChangeAction.CANCEL
        #: the option buttons and the choice each one is (_option_button)
        self._option_actions: "dict[QPushButton, TargetChangeAction]" = {}
        #: #182 K26: the project was OPENED from a folder whose name is not
        #: the name its files carry (a Finder duplicate, "X copy"), rather
        #: than renamed in the name field. Same window, two choices.
        self._folder_renamed = bool(folder_renamed)
        self._built_profile = bool(built_profile)
        # THE TITLE SAYS WHICH CASE THIS IS (agent 22, 2026-10-23). Both cases
        # are about a PROJECT folder, and "Rename Printer Profile" named
        # neither: a project name typed anew in Create Chart, or a project
        # opened from a folder whose name is not the one its files carry.
        self.setWindowTitle(
            tr("This project's folder and files have different names")
            if self._folder_renamed else
            tr("You have given this project a new name"))
        self.setMinimumWidth(580)
        # Cap generously: the option titles embed the (variable-length) target
        # names, so the dialog must be able to grow wide enough to show them in
        # full — see the per-button setMinimumWidth in _option_button (#52).
        self.setMaximumWidth(1100)
        self.setWindowFlags(
            self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint
        )
        self._build_ui(old_name, new_name, old_root, new_root)

    # ------------------------------------------------------------------

    @staticmethod
    def _copies_too(old_root: Path) -> str:
        """Said only where there are some: they are the person's pictures."""
        from core.file_manager import (TO_BE_PRINTED_DIRNAME,
                                       to_be_printed_subdir)
        from workflow.bw_mode.pictures import saved_copies
        if not saved_copies(to_be_printed_subdir(old_root)):
            return ""
        return " " + tr('The corrected copies of your pictures in its folder '
                        '"{folder}" go there too.').format(
                            folder=TO_BE_PRINTED_DIRNAME)

    def _build_ui(
        self, old_name: str, new_name: str, old_root: Path, new_root: Path
    ) -> None:
        muted = "#9a9a9a"

        outer = QVBoxLayout(self)
        if self._folder_renamed:
            self._build_folder_renamed_ui(outer, old_name, new_name, old_root,
                                          new_root, muted)
            return
        outer.setContentsMargins(22, 20, 22, 18)
        outer.setSpacing(14)

        heading = QLabel(
            tr("You already created the project \"{old_name}\", and have now asked for one called \"{new_name}\".").format(old_name=old_name, new_name=new_name),
            self,
        )
        heading.setWordWrap(True)
        styled_for_mode(heading, text_ink_qss("font-size: 15px; font-weight: bold; "))
        outer.addWidget(heading)

        intro = QLabel(
            tr("Each project is a separate folder on disk. Changing the name points "
            "ChromIQ at a different folder, so the work you already created would "
            "be left behind. What would you like to do?"),
            self,
        )
        intro.setWordWrap(True)
        styled_for_mode(intro, text_ink_qss())
        outer.addWidget(intro)

        # Show the two folders so the user can see exactly what is affected.
        paths = QLabel(
            tr("Existing:  {old}\nNew name:  {new}").format(
                old=old_root, new=new_root),
            self,
        )
        paths.setWordWrap(True)
        paths.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        paths.setStyleSheet(
            f"color: {muted}; font-family: Menlo, Consolas, 'Courier New', monospace; font-size: 12px;"
        )
        outer.addWidget(paths)

        outer.addWidget(self._divider())

        # --- the three choices, most-likely / least-destructive first ---
        outer.addWidget(
            self._option_button(
                tr('Rename the existing project to "{new}"').format(new=new_name),
                tr('Recommended when you deliberately intended to change the project '
                   'name. ChromIQ moves the existing folder to "{new}", keeping '
                   'everything inside it (calibration, any earlier runs), and gives '
                   'its files the new name. The next chart you generate carries it '
                   'on the printed sheet too. You end up with one project, correctly '
                   'named. Saved measurement reports that name the project follow '
                   'the new name.\n\n'
                   'In the rare case that a file you added yourself already has the '
                   'name one of the renamed files needs, that file is kept and moved '
                   'aside with "_conflicted_at_renaming_procedure" added to its name, '
                   'so nothing is lost and the project\'s own files still end up '
                   'correctly named.').format(new=new_name),
                TargetChangeAction.RENAME,
                primary=True,
            )
        )
        outer.addWidget(
            self._option_button(
                tr('Create "{new}" and keep "{old}"').format(new=new_name, old=old_name),
                tr('This is the safest choice: nothing is deleted. ChromIQ creates a '
                   'brand-new project for "{new}" and leaves the existing "{old}" '
                   'folder exactly as it is. You will then have two separate '
                   'projects on disk.').format(new=new_name, old=old_name),
                TargetChangeAction.KEEP,
            )
        )
        outer.addWidget(
            self._option_button(
                tr('Create "{new}" and delete "{old}"').format(new=new_name, old=old_name),
                tr('ChromIQ creates the new "{new}" project and moves the old '
                   '"{old}" folder to your {trash} with everything inside it '
                   '(charts, measurements, profiles). You can put it back from '
                   'there until you empty it, and the space on your disk comes '
                   'back once you do.').format(new=new_name, old=old_name,
                                               trash=trash_name())
                + self._copies_too(old_root),
                TargetChangeAction.DELETE,
                danger=True,
            )
        )

        outer.addWidget(self._divider())

        cancel_row = QHBoxLayout()
        cancel_row.addStretch()
        cancel_btn = QPushButton(tr("Cancel"), self)
        cancel_btn.clicked.connect(self.reject)
        cancel_row.addWidget(cancel_btn)
        outer.addLayout(cancel_row)

    # ------------------------------------------------------------------

    def _build_folder_renamed_ui(self, outer, old_name: str, new_name: str,
                                 old_root: Path, new_root: Path,
                                 muted: str) -> None:
        """The same window for a project OPENED from a folder whose name is
        not the name its files carry (#182 K26, Knut 5792484060, Q5): *"the
        user should be given the option, with a popup window, to rename the
        project. This interface and function should already exist and just
        has to be modified a tiny bit to allow this case."*

        *old_name* is the name the files and project.json carry, *new_name*
        the name the project becomes (what the "Printer profile project
        name" field shows), *old_root* the folder as it is on disk. The
        heading and introduction are §M-PROPOSED (M-PROJECT-FOLDER-RENAMED).
        Keep both and Delete do not apply: there is one folder, and it is
        the project.

        **THREE CHOICES, NO "LEAVE IT AS IT IS" (Knut, 5794078008):** rename
        the project to the folder's name (RENAME), choose another name
        (NEW_NAME, which the caller answers with the project-name window),
        or Cancel, which closes the project (CANCEL). Each is explained by a
        bullet in the window text (M-PROJECT-FOLDER-RENAMED, §M-PROPOSED)."""
        from workflow.measurement_messages import folder_renamed_texts
        t = folder_renamed_texts(folder=old_root.name, name=old_name,
                                 new=new_name, built=self._built_profile)
        outer.setContentsMargins(22, 20, 22, 18)
        outer.setSpacing(14)
        heading = QLabel(t["title"], self)
        heading.setWordWrap(True)
        styled_for_mode(heading, text_ink_qss("font-size: 15px; font-weight: bold; "))
        outer.addWidget(heading)
        # THE THREE CHOICES ARE EXPLAINED IN THE TEXT, one bullet each, as a
        # popup does (Knut, 5794078008); the buttons carry only their names.
        intro = QLabel(t["body"], self)
        intro.setWordWrap(True)
        styled_for_mode(intro, text_ink_qss())
        intro.setMinimumWidth(520)
        outer.addWidget(intro)
        paths = QLabel(
            tr("Existing:  {old}\nNew name:  {new}").format(
                old=old_root, new=new_root),
            self,
        )
        paths.setWordWrap(True)
        paths.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        paths.setStyleSheet(
            f"color: {muted}; font-family: Menlo, Consolas, 'Courier New', "
            "monospace; font-size: 12px;")
        outer.addWidget(paths)
        outer.addWidget(self._divider())
        # EXACTLY THREE, and no "Leave it as it is" (Knut, 5794078008): a
        # project whose files ChromIQ cannot find is renamed, renamed to
        # another name, or closed.
        from ui.widgets import fit_button_width
        row = QHBoxLayout()
        cancel_btn = QPushButton(t["cancel"], self)
        cancel_btn.clicked.connect(self._choose_cancel)
        other_btn = QPushButton(t["other"], self)
        other_btn.clicked.connect(self._choose_new_name)
        rename_btn = QPushButton(t["rename"], self)
        rename_btn.setObjectName("primary")
        rename_btn.setDefault(True)
        rename_btn.clicked.connect(self._choose_rename)
        row.addWidget(cancel_btn)
        row.addStretch()
        row.addWidget(other_btn)
        row.addWidget(rename_btn)
        for btn in (cancel_btn, other_btn, rename_btn):
            fit_button_width(btn)
        outer.addLayout(row)

    def _divider(self) -> QFrame:
        line = QFrame(self)
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFrameShadow(QFrame.Shadow.Sunken)
        return line

    def _option_button(
        self,
        title: str,
        description: str,
        action: TargetChangeAction,
        *,
        primary: bool = False,
        danger: bool = False,
    ) -> QWidget:
        """A full-width titled action button with an explanatory line beneath it."""

        frame = QFrame(self)
        col = QVBoxLayout(frame)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(4)

        btn = QPushButton(title, frame)
        if primary:
            btn.setObjectName("primary")
            btn.setDefault(True)
        elif danger:
            btn.setObjectName("danger")
        # The title carries the target name(s); a long name (or a longer
        # translation) used to overflow the fixed width and clip at both ends
        # (#52). One shared helper decides every button's width, so this can
        # never drift from the rest of the app (Knut, #130 2026-07-26).
        from ui.widgets import fit_button_width
        fit_button_width(btn)
        # A bound method, not a lambda capturing self (CLAUDE.md: a slot on a
        # signal a widget's own child emits is a named method); the button
        # says which choice it is.
        self._option_actions[btn] = action
        btn.clicked.connect(self._on_option_clicked)
        col.addWidget(btn)

        # Description uses the main text colour (not a muted grey) so the
        # explanation stays readable in light mode, where it carries the weight
        # of the choice. The smaller font keeps it visually secondary to the
        # bold button title above it.
        desc = QLabel(description, frame)
        desc.setWordWrap(True)
        styled_for_mode(desc, text_ink_qss(after=" font-size: 12px;"))
        desc.setMinimumWidth(520)
        col.addWidget(desc)
        return frame

    def _on_option_clicked(self) -> None:
        action = self._option_actions.get(self.sender())
        if action is not None:
            self._choose(action)

    def _choose(self, action: TargetChangeAction) -> None:
        self._action = action
        self.accept()

    # Bound methods for the folder-renamed row, not lambdas (CLAUDE.md: a
    # slot on a signal a widget's own child emits is a named method).
    def _choose_cancel(self) -> None:
        self._choose(TargetChangeAction.CANCEL)

    def _choose_new_name(self) -> None:
        self._choose(TargetChangeAction.NEW_NAME)

    def _choose_rename(self) -> None:
        self._choose(TargetChangeAction.RENAME)

    # ------------------------------------------------------------------

    def result_action(self) -> TargetChangeAction:
        """The choice the user made (CANCEL if the dialog was rejected)."""
        return self._action
