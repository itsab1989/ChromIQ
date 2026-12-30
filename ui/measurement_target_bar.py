"""The shared "Profile run" + "Run type" selector, used across the Create Chart,
Print Chart and Measure tabs (#130).

A single :class:`MeasurementTargetController` owns the app-wide selection and a
``changed`` signal; each tab embeds a :class:`MeasurementTargetBar` bound to that
controller, so changing the selection on any tab updates all of them. No tab
holds the state itself — the controller is the single source of truth.
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from PyQt6.QtCore import QObject, QRect, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPalette
from PyQt6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QSizePolicy,
                             QStyledItemDelegate, QVBoxLayout, QWidget)

from core.file_manager import CHART_SNAPSHOT_DIRNAME
from core.i18n import tr
from core.trash import trash_name
from core.platform_paths import file_manager_name
from core.logger import get_logger
from core.measurement_target import (
    RUN_TYPE_CALIBRATION, RUN_TYPE_PROFILING, RUN_TYPE_VERIFICATION,
    MeasurementTarget, coerce_run_type)
from ui.location_line import LocationLine, Section, is_folder
from ui.tooltip_button import TooltipButton
from ui.widgets import NoScrollComboBox, SameSizeComboBox, own_tooltip
from ui.warning_sign import inform, warn

log = get_logger(__name__)

_NEW = "\x00new"          # sentinel userData for the "New …" combo entries
#: "Profile run" while Run type = Calibration — a project has exactly one
#: calibration, so the box shows this single, unselectable entry (#137).
_CAL = "__calibration__"

#: The hint sentence against the row's trailing stretch. Ratios, not pixels: the
#: sentence gets the room, the stretch gets what is left of it.
_HINT_STRETCH = 1000



def _restore_archive_sentence() -> str:
    """What happens to the chart that is replaced (Knut, #182 5959825756):
    archived into "old", except its page images, which are made again from
    the other chart files."""
    return tr("The chart that is there now is moved to an “old” folder, so "
              "you can go back to it. Its page images are not kept: they are "
              "made again from the chart's other files when needed.")

def path_after_rename(path, old_root, new_root) -> "Path | None":
    """Where *path* is after the project folder *old_root* became *new_root*
    and its files took the new name: itself when it was not in that project,
    None when it is nowhere."""
    if path is None:
        return None
    path, old, new = Path(path), Path(old_root), Path(new_root)
    try:
        there = new / path.relative_to(old)
    except ValueError:
        return path
    if path.name.startswith(old.name):
        named = there.with_name(new.name + path.name[len(old.name):])
        if named.exists():
            return named
    return there if there.exists() else None


class MeasurementTargetController(QObject):
    """Holds the shared :class:`MeasurementTarget` and answers the questions the
    bar needs about the loaded project (its runs and each run's verification
    dates). ``changed`` fires whenever the selection changes."""

    changed = pyqtSignal()
    #: emitted after a verification's used chart has been restored, so the tabs
    #: can rebuild the pages and refresh what they show (#130).
    chart_restored = pyqtSignal()
    #: Raised the instant a target-changing pulldown opens, while the OUTGOING
    #: target is still selected — the write trigger in Knut's queue design
    #: (#130). Anything holding unsaved per-target state flushes it here.
    about_to_change_target = pyqtSignal()
    #: The person TYPED in "Printer profile project name" while a project is
    #: open (4.3.28; with none open a typed name emits ``changed`` as before,
    #: see :meth:`note_typed_project_name`). NOT a change of target: only the
    #: location line reads the typed name, so only it listens. Emitting ``changed`` for a
    #: keystroke ran every tab's target-change handler per character, and
    #: Create Chart's saved and re-loaded the target's settings, which
    #: silently threw away a change not yet applied with Generate Chart
    #: (per_target_settings §2.2: lost only on a run change or Close
    #: Project; Basti approved this) and cost about 100 ms a keystroke.
    #: A name the APP writes into the field still emits ``changed``, see
    #: :meth:`set_pending_project_name`.
    pending_name_changed = pyqtSignal()
    #: Change Order stored a new list order (Knut, 2026-11-30). NOT a change
    #: of target, so not ``changed``: only the run lists are rebuilt, and no
    #: tab saves or loads a target's settings for it.
    run_order_changed = pyqtSignal()

    def __init__(self, file_mgr, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._fm = file_mgr
        self._target = MeasurementTarget()
        # Chart-changing controls are unavailable while a measurement runs.
        self._measuring = False
        #: Asked by Delete: why ChromIQ is busy right now, as one of
        #: ``core.run_delete.BUSY_BLOCKS``, or "" when it is not. MainWindow
        #: installs it, because only it knows every kind of work: a build, a
        #: session of a measuring table, a tool (2026-11-30). None = never busy.
        self.busy_probe = None
        #: the outcome of the most recent Restore Used Chart, so the listener of
        #: ``chart_restored`` knows whether the pages still need redrawing.
        self._last_restore = None
        # The name typed into "Printer profile project name" before any project
        # exists on disk, so the location line can answer "where will this go?"
        # while the user is still setting up (#130, Knut).
        self._pending_name = ""
        #: Preferences → Calibration options (#137). WITH THIS OFF THE APP MUST
        #: BEHAVE EXACTLY AS IT DID BEFORE: the third run type is not offered,
        #: cannot be reached, and a stored one is coerced away on the next
        #: read. Every calibration branch in this file is guarded by it.
        self._calibration_allowed = False

    def set_calibration_allowed(self, allowed: bool) -> None:
        """Follow Preferences → Calibration options.

        Switching it OFF while Calibration is selected drops back to Profiling —
        the selection would otherwise be unreachable but still active, which is
        the one way this feature could change behaviour for somebody who has it
        switched off.
        """
        allowed = bool(allowed)
        if allowed == self._calibration_allowed:
            return
        self._calibration_allowed = allowed
        if not allowed and self._target.is_calibration():
            self._target.run_type = RUN_TYPE_PROFILING
        self.changed.emit()

    @property
    def calibration_allowed(self) -> bool:
        return self._calibration_allowed

    def calibration_or_none(self):
        """The project's one calibration, or None when no project is open."""
        p = self.project_or_none()
        return None if p is None else p.calibration

    def set_pending_project_name(self, raw: str) -> None:
        """Track the profile-project name in the field, so the bar's location
        line follows it before the project folder exists.

        Connected to the field's ``textChanged``, so it hears EVERY change of
        the text, and a change that is new here emits ``changed`` exactly as
        it always did. Since 4.3.28 that is only a name the app wrote into
        the field: opening another project, a measurement import, a load into
        a new project, a refused rename putting the old name back. Those
        writes are how the tabs learn about the switch: an open of a project
        whose current run has the same id as the one left changes nothing
        else the bar compares (review of 2da6c9a9c, probed). A name the person
        TYPED has already been taken by :meth:`note_typed_project_name`, which
        Qt calls first (``textEdited`` comes before ``textChanged``, measured
        for keys, backspace, paste, undo and ``insert``), so it is not new
        here and emits nothing more."""
        raw = (raw or "").strip()
        if raw != self._pending_name:
            self._pending_name = raw
            self.changed.emit()

    def note_typed_project_name(self, raw: str) -> None:
        """The person typed in the name field (its ``textEdited``).

        WITH A PROJECT OPEN: the location line only
        (:attr:`pending_name_changed`). A keystroke is no change of target,
        and `changed` here reloaded the open target's settings and threw away
        a change not yet applied with Generate Chart (4.3.28, approved by
        Basti).

        WITH NO PROJECT OPEN: `changed`, exactly as before 4.3.28. There is
        no target store to reload from, so nothing can be thrown away
        (measured: an unapplied -a and -B survive it), it costs a few ms, and
        it is what puts up everything a no-project name has always shown:
        the 4.3.28 regression check found Create Chart's empty-preview
        guidance ("No chart for this profile run yet ...") missing in Guided
        after typing a first name, because that keystroke was its first
        `changed` (`_no_chart_guidance`)."""
        raw = (raw or "").strip()
        if raw == self._pending_name:
            return
        self._pending_name = raw
        if self.project_or_none() is None:
            self.changed.emit()
        else:
            self.pending_name_changed.emit()

    def project_replaced_on_disk(self) -> None:
        """The project folder was emptied and started again underneath us.

        A REPLACE MOVES EVERYTHING INTO `old/` AND MAKES A FRESH PROJECT, so
        every run the bar is showing has just stopped existing. Nothing told it:
        the bar went on listing Run 1–4 and showing Run 4 while the only run on
        disk was run1 — and one manifest write then put the three phantom runs
        back into the file. Measured, 2026-08-31.

        Dropping the cached `Project` makes the next read come from disk, and
        `changed` makes the bar ask again. Safe to call when nothing was
        replaced: it costs one re-read.
        """
        fm = getattr(self, "_fm", None)
        if fm is not None and hasattr(fm, "forget_cached_project"):
            fm.forget_cached_project()
        try:
            self.changed.emit()
        except RuntimeError:          # the bar has gone; nothing to tell
            pass

    #: ``(old folder, new folder)`` only while :meth:`project_renamed`
    #: delivers its ``changed``, else None.
    renamed = None

    def project_renamed(self, old_root, new_root) -> None:
        """The open project's folder got another name: same target, same
        settings, but every path a tab holds is the old one.

        ``changed``, so every tab follows the way it follows a change of the
        bar. While it is delivered :attr:`renamed` is set: a listener that
        loads a target's settings leaves the screen alone, because a change
        not yet applied with Generate Chart is lost on a change of run or
        Close Project only (per_target_settings §2.2)."""
        self.renamed = (Path(old_root), Path(new_root))
        try:
            self.changed.emit()
        finally:
            self.renamed = None

    def renamed_path(self, path) -> "Path | None":
        """Where *path*, held since before the rename, is now: itself when it
        was not in the renamed project, None when it is nowhere."""
        if path is None or self.renamed is None:
            return None if path is None else Path(path)
        return path_after_rename(path, *self.renamed)

    @property
    def target(self) -> MeasurementTarget:
        return self._target

    def project_or_none(self):
        try:
            # Don't go through working_dir() before a name exists: it calls
            # get_target_name(), which INVENTS and stores a
            # "Printer_Paper_Type_Instr_<timestamp>" name. The bar asks this
            # question constantly, so that invented name would then be written
            # into the user's "Printer profile project name" field on the next
            # refresh. With no name and no opened project there is nothing to
            # find anyway.
            # Only skip when we POSITIVELY know there is no name: a file
            # manager that doesn't expose these (a test double, or any other
            # duck-typed one) falls through to the normal lookup below.
            name = getattr(self._fm, "_target_name", None)
            if name == "":
                override = getattr(self._fm, "project_root_override", None)
                if override is None or override() is None:
                    return None
            # Asked through getattr for the reason the comment above gives:
            # a duck-typed file manager may not have it, and four test doubles
            # do not. Calling it directly raised AttributeError, which this
            # `except` swallowed — and the bar then reported "no project" for a
            # project that was open, which sent the .ti2 loader down its
            # "outside any project" branch and into a modal dialog that never
            # closes without a user (#164).
            has_project = getattr(self._fm, "has_project", None)
            if has_project is None or has_project():
                return self._fm.project()
        except Exception as exc:   # noqa: BLE001 — the bar must never crash a tab
            # SAY SO ONCE, INSTEAD OF NOTHING AT ALL.
            #
            # Swallowing this is right — the bar asks constantly and must never
            # take a tab down with it — but swallowing it *silently* makes a
            # project that fails to load indistinguishable from no project at
            # all: every control on the bar goes inert, Restore Used Chart
            # reports "open a project first", and the log says nothing. A
            # malformed project.json cost real time to diagnose for exactly
            # that reason.
            #
            # Logged once per distinct failure, because this runs on every
            # refresh and an unconditional line would drown the log — which is
            # how the useful lines get missed in the first place.
            key = f"{type(exc).__name__}: {exc}"
            if key != getattr(self, "_last_project_error", None):
                self._last_project_error = key
                log.warning("the bar could not load the project — every "
                            "control on it will read as 'no project': %s", key)
            return None
        # A load that works clears the note, so a later failure is reported
        # again rather than being suppressed as a repeat.
        self._last_project_error = None
        return None

    def run_ids(self) -> list[str]:
        """The runs as the Profile run list shows them: in the order the
        person chose with Change Order, else in number order."""
        p = self.project_or_none()
        return p.ordered_run_ids() if p is not None else []

    def run_positions(self) -> "dict[str, int]":
        """``{run id: "#" place}`` while the project has a custom order,
        else ``{}`` (Change Order: the "#" is shown only then)."""
        p = self.project_or_none()
        if p is None:
            return {}
        try:
            return p.run_positions()
        except Exception:      # noqa: BLE001 — display only
            log.warning("could not read the run order", exc_info=True)
            return {}

    def can_change_order(self) -> bool:
        """Whether Change Order can be used: not in Calibration, and only
        with two runs or more, since one run has nothing to put in order."""
        if self._target.is_calibration():
            return False
        p = self.project_or_none()
        return p is not None and len(p.all_runs()) >= 2

    def run_description(self, run_id: str) -> str:
        """The run's own Run Description, read from its meta.json; "" when
        there is none or it cannot be read. Read only, never written."""
        p = self.project_or_none()
        if p is None or not run_id or not p.has_run(run_id):
            return ""
        try:
            return str(getattr(p.run(run_id).load_meta(), "description", "")
                       or "")
        except Exception:      # noqa: BLE001 — a description is optional
            return ""

    def verification_ids(self, run_id: str) -> list[str]:
        p = self.project_or_none()
        if p is None or not run_id or not p.has_run(run_id):
            return []
        return [v.id for v in p.run(run_id).verifications()]

    def verification_has_measurement(self, run_id: str, vid: str) -> bool:
        """Whether a dated verification actually holds a measurement.

        A folder is created the moment a verification measurement starts, so one
        that was cancelled or failed leaves a dated entry with a stored chart but
        no result (#130, Knut's decision 1: keep it, and mark it). The chart is
        still restorable from it, which is why the entry stays selectable."""
        p = self.project_or_none()
        if p is None or not run_id or not vid or not p.has_run(run_id):
            return False
        try:
            return p.run(run_id).verification(vid).exists()
        except Exception:      # noqa: BLE001
            return False

    # ---- mutators (each emits changed only on a real change) --------------
    # Each emits about_to_change_target FIRST: §2.1 makes every target change
    # one guarded write-then-load step. The pulldowns fire the write when they
    # OPEN (Q-1), but a change can also arrive programmatically — duplicate
    # run, a driver, a restore flow — and without the write here, the central
    # reload (§2 L3/L4) would discard the visible tab's unsaved edits instead
    # of filing them against the target they belong to. A second write after
    # Q-1 costs nothing: the last snapshot is remembered per target (Q-4).
    def set_run_type(self, value: str) -> None:
        # Coerced, never trusted: the value can arrive from a settings file
        # written while the preference was on, and Profiling is the only safe
        # landing place (#137 E21).
        value = coerce_run_type(value,
                                calibration_allowed=self._calibration_allowed)
        if value != self._target.run_type:
            self.about_to_change_target.emit()
            self._target.run_type = value
            # b15 item 9 (Knut #182 6065640028, approved by Basti): entering
            # Verification opens on the run's latest dated verification
            if value == RUN_TYPE_VERIFICATION:
                self._target.verification_id = self.default_verification_id(
                    self._target.profile_run)
            self.changed.emit()

    def set_profile_run(self, run_id: str, *, save_outgoing: bool = True) -> None:
        """Select *run_id*.

        *save_outgoing* is False on ONE path: the selection moving off a run
        that has just been deleted. `about_to_change_target` is the Q-1 trigger
        that files the visible tab's settings for the run being left, and after
        a delete that run is gone -- so the write resolved to the SURVIVOR's
        store and filed the deleted run's screen into it. Measured: run 1 held
        `targen -f = 111`, run 2 held 648, and deleting run 2 left run 1 holding
        648. The specification is explicit that settings follow their run and
        that a target is never written by the act of looking at another.
        """
        if run_id != self._target.profile_run:
            if save_outgoing:
                self.about_to_change_target.emit()
            self._target.profile_run = run_id
            # A different run has its own verification dates: drop a stale
            # pick. On Verification, open on the run's latest dated one (b15
            # item 9, Knut #182 6065640028, approved by Basti), "New
            # verification" only when it has none.
            self._target.verification_id = (
                self.default_verification_id(run_id)
                if self._target.run_type == RUN_TYPE_VERIFICATION else "")
            self.changed.emit()

    def default_verification_id(self, run_id: str) -> str:
        """The Verification box's default for *run_id*: its LATEST dated
        verification, or "" ("New verification") when it has none (b15 item
        9: Knut, #182 6065640028, "Should the dropdown always default to the
        last dated verification, and only default to 'New Verification...' if
        there are no verifications?", approved by Basti). A user's own pick of
        "New verification" is never overridden: this is asked only when the
        run or the run type changes."""
        try:
            ids = self.verification_ids(run_id)
        except Exception:      # noqa: BLE001
            return ""
        return ids[-1] if ids else ""

    def set_verification_id(self, vid: str) -> None:
        if vid != self._target.verification_id:
            self.about_to_change_target.emit()
            self._target.verification_id = vid
            self.changed.emit()

    def location_being_edited(self) -> str:
        """The folder the current Profile-run / Run-type selection writes into,
        written from the ChromIQ folder down (#130, Knut 2026-07-25) — e.g.
        ``ChromIQ/My-Printer/runs/run1/`` for Profiling, or
        ``ChromIQ/My-Printer/runs/run1/verifications/`` for Verification.

        A project kept in a sub-folder shows its real place
        (``ChromIQ/customers/2026/My-Printer/runs/run1/``), because that is where
        the files actually are.

        **It does not wait for the project to exist.** As soon as a profile
        project name is known — typed into "Printer profile project name", or
        carried by an opened project — the destination is answerable, and that is
        precisely when the answer is most useful: before the first chart is
        generated. Returns an empty string only when nothing is named at all, so
        a freshly-started app shows no half-formed path.
        """
        names = [s.name for s in self.location_sections(self.project_or_none())[0]]
        return "/".join(names) + "/" if names else ""

    def location_sections(self, proj):
        """The same folder, one :class:`Section` per folder name, each
        with the REAL folder behind it. *proj* is `project_or_none()`, which
        the caller has already asked for.

        Returns ``(sections, project_index, main, outside)``: which of them is
        the project, the ChromIQ folder, and the open project's own folder
        when it is kept outside the ChromIQ folder (None otherwise). Such a
        project is written as if it stood in the ChromIQ folder; its sections
        still lead to where it really is.

        This runs at every refresh, so it asks the disk no more often than the
        plain text before 4.3.135 did: following the links of a path already
        says whether the folder is there, and only a drive that has just
        answered is asked about one more folder.
        """
        from pathlib import Path
        nothing = ([], -1, None, None)
        try:
            root = Path(self._fm.root_dir())
            # The top of a drive ("D:\\", a network share) has no name.
            main = Section(root.name or str(root), root, expected=True)
            nothing = ([], -1, main, None)
            if proj is None:
                # No project folder yet. Use the name shown in "Printer profile
                # project name" — deliberately NOT the FileManager's target name,
                # which get_target_name() invents as
                # Printer_Paper_Type_Instr_<timestamp> the first time anything
                # asks for it. Showing that invented name as a location would be
                # worse than showing nothing: it names a folder the user never
                # chose and that may never exist.
                if not self._pending_name:
                    return nothing
                from core.file_manager import FileManager
                clean = FileManager._sanitise(
                    FileManager.strip_workfile_ext(self._pending_name))
                if not clean:
                    return nothing
                proj_root = root / clean
            else:
                proj_root = Path(proj.root)
            opened = proj is not None
            real_root, main_there = self._follow(root)
            real, there = self._follow(proj_root)
            main = replace(main, there=main_there)
            sections, outside = [main], None
            try:
                inside = (real.relative_to(real_root) if there
                          else proj_root.relative_to(root))
                at = root
                for part in inside.parts:
                    at = at / part
                    sections.append(Section(part, at, opened, there))
            except ValueError:                      # project outside the folder
                sections.append(Section(proj_root.name, proj_root, opened, there))
                outside = real
            project, at = len(sections) - 1, sections[-1].path
            if self._target.is_calibration():
                # A CALIBRATION IS NOT IN A RUN. It is the project's one
                # calibration, in `cal/` — so naming a run folder here pointed
                # at a folder nothing was being written to. Knut, beta.147:
                # *"With Run type = Calibration, the 'Location being edited'
                # must show the path to the calibration folder
                # project_name/cal/ in relation to the ChromIQ default folder."*
                at = at / "cal"
                sections.append(Section("cal", at, False,
                                        there and is_folder(at)))
                return sections, project, main, outside
            run_id = self._target.profile_run
            if not run_id:
                # "New run" — name the folder that would be created, so the user
                # can see where a Generate is about to put things.
                try:
                    run_id = f"run{proj._next_run_index()}" if proj is not None \
                        else "run1"
                except Exception:      # noqa: BLE001
                    run_id = "run…"
            for part in ("runs", run_id):
                at = at / part
                if opened:                  # an open project knows its runs
                    known = (bool(proj.all_runs()) if part == "runs"
                             else proj.has_run(run_id))
                    there = there and known
                else:                       # the name of a project he has?
                    known = False
                    there = there and is_folder(at)
                sections.append(Section(part, at, known, there))
            if self._target.is_verification():
                at = at / "verifications"
                sections.append(Section("verifications", at, False,
                                        there and is_folder(at)))
            return sections, project, main, outside
        except Exception:      # noqa: BLE001 — a label must never break the bar
            return nothing

    @staticmethod
    def _follow(folder):
        """*folder* with every link followed, and whether it is there."""
        try:
            return folder.resolve(strict=True), True
        except OSError:
            return folder, False

    # ---- Restore Used Chart (#130, Knut 2026-07-25) -----------------------
    def selected_verification(self):
        """The :class:`Verification` the bar points at, or None when the type is
        not Verification, no run is selected, or the dropdown says "New"."""
        try:
            if not self._target.is_verification():
                return None
            proj = self.project_or_none()
            run_id = self._target.profile_run
            vid = self._target.verification_id
            if proj is None or not run_id or not vid or not proj.has_run(run_id):
                return None
            return proj.run(run_id).verification(vid)
        except Exception:      # noqa: BLE001
            return None

    def selected_run(self):
        """The :class:`Run` the bar points at, or None for "New run" / no
        project — the profiling counterpart of :meth:`selected_verification`."""
        try:
            proj = self.project_or_none()
            run_id = self._target.profile_run
            if proj is None or not run_id or not proj.has_run(run_id):
                return None
            return proj.run(run_id)
        except Exception:      # noqa: BLE001
            return None

    def restore_target(self):
        """Whichever of the THREE the button acts on, given the Run type.

        Calibration was missing here while `restore_state` already handled it,
        so the button could be offered for the calibration chart and then put
        the selected RUN's chart back instead — a restore that quietly replaces
        the wrong sheet (Knut, beta.150, asking why Restore did not work for a
        calibration).
        """
        if self._target.is_calibration():
            return self.calibration_or_none()
        if self._target.is_verification():
            return self.selected_verification()
        return self.selected_run()

    def restore_state(self) -> "tuple[bool, str]":
        """``(enabled, tooltip)`` for the Restore Used Chart button, with the
        exact wording from the specification for each reason it is unavailable."""
        from workflow.chart_slot import slot_for
        from workflow.verify_chart_snapshot import (slot_has_snapshot,
                                                    snapshot_matches_live)
        if self._measuring:
            return False, tr(
                "Not while a measurement is running. It will be available "
                "again as soon as the current measurement finishes or is "
                "stopped.")
        if self._target.is_calibration():
            cal = self.calibration_or_none()
            if cal is None:
                return False, tr(
                    "Open or create a printer profile project first — there is "
                    "no calibration chart to put back yet.")
            slot = slot_for(cal)
            if not slot_has_snapshot(slot):
                return False, tr(
                    "This project has no stored copy of a calibration chart "
                    "yet. A copy is kept as soon as you start measuring the "
                    "calibration chart, and this button can put it back "
                    "afterwards.")
            if snapshot_matches_live(slot):
                return False, tr(
                    "The calibration chart on disk is already identical to the "
                    "stored copy, so there is nothing to put back.")
            return True, tr(
                "Puts back the calibration chart this project's calibration "
                "was measured with, exactly as it was printed, with its "
                "pages and its patch layout. Use this when you want to print "
                "the sheet or read it again.")
        if self._target.is_verification():
            verification = self.selected_verification()
            if verification is None:
                return False, tr("Select an existing Verification run date to "
                                 "restore its used chart")
            if not slot_has_snapshot(slot_for(verification)):
                return False, tr("Selected Verification run date has no "
                                 "available chart to restore")
            if snapshot_matches_live(slot_for(verification)):
                return False, tr(
                    "Currently loaded chart files are already identical to "
                    "stored files in chart-folder. There is no need to restore "
                    "the chart files.")
            return True, tr("Restore chart used for selected verification "
                            "run date")
        # Profiling: the run itself holds one copy, so there is nothing to pick
        # — the button simply puts back the chart this run was measured with
        # (#130, Knut 2026-07-27).
        run = self.selected_run()
        if run is None:
            return False, tr("Create the chart for this run first: there is "
                             "nothing measured yet to restore a chart from")
        if not slot_has_snapshot(slot_for(run)):
            return False, tr("This profile run has no stored chart yet. A copy "
                             "is kept when you start a measurement, and this "
                             "button then brings that copy back")
        try:
            if run.load_meta().chart_snapshot_stale:
                # The user measured with "Measure without changing the stored
                # chart", so the copy describes an EARLIER measurement (#130).
                return True, tr(
                    "Restore the stored chart. Note: it is from an earlier "
                    "measurement — the measurement now in this run was taken "
                    "with a different chart")
        except Exception:      # noqa: BLE001
            pass
        if snapshot_matches_live(slot_for(run)):
            # Nothing to put back — pressing it would copy the chart over
            # itself, which is why it looked like nothing happened (Knut,
            # #130 2026-07-30).
            return False, tr(
                "Currently loaded chart files are already identical to stored "
                "files in chart-folder. There is no need to restore the chart "
                "files.")
        return True, tr("Restore the chart this profile run was measured with")

    def restore_needs_confirmation(self) -> bool:
        """Whether the live chart differs from the snapshot, so the user should
        be warned before it is replaced, or the restore would remove the run's
        ``.cht`` (Knut, #182 5958921500: the window says what happens to it)."""
        from workflow.chart_slot import slot_for
        from workflow.verify_chart_snapshot import slot_live_differs
        target = self.restore_target()
        if target is None:
            return False
        return slot_live_differs(slot_for(target)) or \
            bool(self.restore_cht_plan().remove)

    def restore_cht_plan(self):
        """What Restore Used Chart would do with the run's scanner ``.cht``
        file(s): a :class:`~workflow.verify_chart_snapshot.ChtPlan`, empty for
        a verification date or a run without one."""
        from workflow.verify_chart_snapshot import ChtPlan, restore_cht_plan
        slot = self.restore_slot_or_none()
        if slot is None:
            return ChtPlan()
        try:
            return restore_cht_plan(slot)
        except Exception:      # noqa: BLE001 — wording, never a crash
            log.warning("could not work out the .cht's fate", exc_info=True)
            return ChtPlan()

    def restore_used_chart(self):
        """Put the selected verification's snapshotted chart back. Returns the
        :class:`RestoreResult`, or None when there is nothing to restore."""
        from workflow.chart_slot import slot_for
        from workflow.verify_chart_snapshot import restore_slot
        target = self.restore_target()
        if target is None:
            return None
        result = restore_slot(slot_for(target))
        if result.ok:
            # The listener rebuilds the pages when the snapshot held none but
            # the recipe to redraw them is there (result.should_rebuild).
            self._last_restore = result
            self.chart_restored.emit()
        return result

    def set_measuring(self, running: bool) -> None:
        """Chart-changing controls are unavailable while a measurement runs.

        4.3.57 (item 35): the ``changed`` this emits says only that the bar's controls go
        quiet or come back; the target is the same. While it is delivered,
        :attr:`only_measuring_changed` is True, so a listener that loads a target's settings
        (MainWindow's §2 L3/L4 read trigger) leaves the screen alone: a START is not a load
        event (per_target_settings.md §2). Without this, every START reloaded the Measure
        tab's stored settings, and a table START, which stored nothing until 4.3.57, put
        stale values over the person's ticks while the table ran (the table owner's photos
        of 22 Nov 2026: "Patch-by-patch mode (-p)" and "Spectral filter type (-F)" cleared)."""
        if running != self._measuring:
            self._measuring = running
            self.only_measuring_changed = True
            try:
                self.changed.emit()
            finally:
                self.only_measuring_changed = False

    #: 4.3.57 (item 35): True only while set_measuring delivers its ``changed``
    only_measuring_changed = False

    def is_measuring(self) -> bool:
        """Whether a measurement is running right now.

        The bar asks, because everything on it changes which chart is being
        worked on — and doing that under a running measurement is what let
        Knut duplicate a run mid-read (#130, beta.120): the copy was made, the
        selection jumped to the new run, and the preview emptied while the
        instrument was still going.
        """
        return bool(self._measuring)

    def delete_plan(self, pressed: bool = False):
        """What Delete would do for the current selection, or a ``BLOCK_*``
        code saying why the button is greyed (#130, Knut 2026-07-28).
        *pressed*: Delete was pressed, so the live checks count too."""
        from core.run_delete import BLOCK_NO_PROJECT, plan_for
        try:
            return plan_for(self.project_or_none(), self._target,
                            measuring=self._measuring,
                            busy=self.busy_reason(pressed))
        except Exception:      # noqa: BLE001 — a greyed button, never a crash
            log.warning("Could not work out what Delete would do",
                        exc_info=True)
            return BLOCK_NO_PROJECT

    def busy_reason(self, pressed: bool = False) -> str:
        """Why nothing may move a run folder right now, as one of
        ``core.run_delete.BUSY_BLOCKS``, or "" (see :attr:`busy_probe`).
        *pressed* adds the live process checks, asked only when Delete is
        pressed (`MainWindow._busy_reason_for_delete` says why).

        A probe that fails counts as BUSY, not as idle: refusing a Delete
        once too often costs a click, deleting under a running build can
        cost a project."""
        from core.run_delete import BLOCK_BUSY, BLOCK_MEASURING
        if self._measuring:
            return BLOCK_MEASURING
        probe = self.busy_probe
        if probe is None:
            return ""
        try:
            return str(probe(pressed) or "")
        except Exception:      # noqa: BLE001
            log.warning("Could not ask whether ChromIQ is busy", exc_info=True)
            return BLOCK_BUSY

    def delete_state(self) -> "tuple[bool, str]":
        """``(enabled, tooltip)`` for the Delete button — the same shape as
        :meth:`restore_state`, so the two buttons behave alike."""
        if self._target.is_calibration():
            return False, tr(
                "A project has exactly one calibration, and it is replaced "
                "rather than deleted: making a new calibration chart moves the "
                "calibration you have measured into the project's "
                "“cal/old” folder, named with the date, so you can always go "
                "back to it. Switch “Run type” to Profiling to delete a run.")
        from core.run_delete import block_tooltip, tooltip_for
        plan = self.delete_plan()
        if isinstance(plan, str):
            return False, block_tooltip(plan)
        return True, tooltip_for(plan)

    # ---- Duplicate run (#130, Knut + Sebastian, "course B" 2026-08-01) ----
    #: The chart files a run must have before it is worth duplicating. Knut's
    #: point 3: *"the basic chart files exist as minimum (ti1, ti2, .tif,
    #: .channels.json. All other specified files are copied only if they
    #: exist)"*.
    _DUPLICATE_REQUIRES = ("chart_ti1", "chart_ti2", "chart_channels_json")

    def selection_has_measurement(self) -> bool:
        """Whether the selected run (or dated verification) holds readings.

        A run can have a stored chart and no measurement — a Save Partial that
        read nothing removes the `.ti3` — and messages that speak about "your
        measurements" are then untrue (Knut, #130 2026-08-01).
        """
        try:
            proj = self.project_or_none()
            run_id = self._target.profile_run
            if proj is None or not run_id or not proj.has_run(run_id):
                return False
            run = proj.run(run_id)
            if self._target.is_verification():
                vid = self._target.verification_id
                if not vid:
                    return False
                return run.verification(vid).measurement_ti3.exists()
            return run.measurement_ti3.exists()
        except Exception:      # noqa: BLE001 — wording, never a crash
            return False

    def duplicate_source(self) -> "object | None":
        """The run Duplicate would copy, or None when it cannot run.

        Kept separate from :meth:`duplicate_state` so the button's reason and
        the button's action can never disagree about which run they mean.
        """
        try:
            proj = self.project_or_none()
            if proj is None:
                return None
            if self.target.is_verification():
                return None
            run_id = self.target.profile_run
            if not run_id or not proj.has_run(run_id):
                return None
            run = proj.run(run_id)
            if not all(getattr(run, name).exists()
                       for name in self._DUPLICATE_REQUIRES):
                return None
            if not run.chart_tiffs():
                return None
            return run
        except Exception:      # noqa: BLE001 — a greyed button, never a crash
            return None

    def _duplicate_missing_phrase(self) -> str:
        """"What is missing here" — named, so the rule is not a guessing game."""
        labels = {
            "chart_ti1":           tr("the patch list (.ti1)"),
            "chart_ti2":           tr("the laid-out chart (.ti2)"),
            "chart_channels_json": tr("the chart's layout recipe (.channels.json)"),
        }
        try:
            proj = self.project_or_none()
            run = proj.run(self.target.profile_run)
        except Exception:      # noqa: BLE001 — a tooltip, never a crash
            return tr("This run is missing some of them.")
        missing = [labels[n] for n in self._DUPLICATE_REQUIRES
                   if not getattr(run, n).exists()]
        try:
            if not run.chart_tiffs():
                missing.append(tr("at least one printed page (.tif)"))
        except Exception:      # noqa: BLE001
            pass
        if not missing:
            return tr("This run is missing some of them.")
        if len(missing) == 1:
            return tr("This run is missing {item}.").format(item=missing[0])
        return tr("This run is missing: {items}.").format(
            items=", ".join(missing))

    def duplicate_state(self) -> "tuple[bool, str]":
        """``(enabled, tooltip)`` for Duplicate — the same shape as
        :meth:`restore_state` and :meth:`delete_state`, so all three behave
        alike. Every disabled case names what to do about it, per Knut's
        point 5."""
        proj = self.project_or_none()
        if proj is None:
            return False, tr(
                "Open or create a printer profile first: there is no run yet to "
                "duplicate.")
        if self.target.is_calibration():
            return False, tr(
                "Duplicating works on a profiling run. A project has exactly "
                "one calibration, so there is nothing to duplicate here. Switch "
                "“Run type” to Profiling to duplicate a run.")
        if self.target.is_verification():
            return False, tr(
                "Duplicating works on a profiling run. Switch “Run type” to "
                "Profiling to duplicate the run this verification belongs to.")
        run_id = self.target.profile_run
        if not run_id or not proj.has_run(run_id):
            return False, tr(
                "Select an existing profile run first: there is nothing yet to "
                "duplicate.")
        if self.duplicate_source() is None:
            # Knut, #130 beta.120: *"the tool-tip should also mention the
            # minimum requirement for a duplicate to be possible (Which chart
            # files must minimum be present for the button to activate)."* He
            # had worked out the rule himself from the greyed button; it should
            # not have taken working out.
            return False, tr(
                "This run does not have a complete chart yet, so there is "
                "nothing to copy.\n\n"
                "Duplicate needs all four of these in the run:\n"
                "  •  the patch list (.ti1)\n"
                "  •  the laid-out chart (.ti2)\n"
                "  •  the chart's layout recipe (.channels.json)\n"
                "  •  at least one printed page (.tif)\n\n"
                "{missing}\n\n"
                "The layout recipe is the one people are most often missing. "
                "It is what lets ChromIQ redraw the pages, so a run without it "
                "cannot be copied into a working chart — a .ti1 and .ti2 on "
                "their own would give you a run whose pages could never be "
                "printed. Charts made in older versions of ChromIQ, or brought "
                "in from elsewhere, may not have one.\n\n"
                "Create the chart in this run — or load it with “Open Chart "
                "File (.ti2)” at the top left — and Duplicate becomes "
                "available.").format(missing=self._duplicate_missing_phrase())
        return True, tr(
            "Duplicate this run. Makes a new run holding a copy of this run's "
            "chart, its measurement and the profile built from it, so you can "
            "carry on from here without changing anything you already have.\n\n"
            "Nothing is moved and nothing is overwritten: this run stays "
            "exactly as it is. Verification runs and their chart are not "
            "copied, so the new run is free to use a different one.")

    def duplicate_run(self) -> "str | None":
        """Duplicate the selected run and select the copy. Returns its id."""
        proj = self.project_or_none()
        source = self.duplicate_source()
        if proj is None or source is None:
            return None
        #: extra profiles the last Duplicate could not read (4.3.134)
        self.duplicate_left_out = []
        new_run = proj.duplicate_run(source, left_out=self.duplicate_left_out)
        # Knut's point 6: "After duplicating the Profile run should switch to
        # the new run."
        self.set_run_type("Profiling")
        self.set_profile_run(new_run.id)
        self.notify_changed()
        return new_run.id

    def restore_slot_or_none(self):
        """The ChartSlot the Restore button would act on, or None.

        Same choice `restore_state` makes — the calibration, the dated
        verification, or the run itself — kept in one place so a warning about a
        restore can never describe a different slot from the one that gets
        restored.
        """
        try:
            from workflow.chart_slot import slot_for
            if self._target.is_calibration():
                cal = self.calibration_or_none()
                return slot_for(cal) if cal is not None else None
            if self._target.is_verification():
                verification = self.selected_verification()
                return slot_for(verification) if verification else None
            run = self.selected_run()
            return slot_for(run) if run else None
        except Exception:      # noqa: BLE001
            return None

    def reset_to_empty(self) -> None:
        """Forget which run and run type were selected, as at launch.

        Used after the whole project has been deleted (#130, Knut 2026-07-29):
        the selection named runs inside a folder that no longer exists, so
        keeping it would leave the bar describing a project the user just
        removed."""
        self._target = MeasurementTarget()
        self._pending_name = ""
        self._last_restore = None
        self.changed.emit()

    def start_new_project(self, name: str) -> None:
        """A NEW project (no folder yet) was started while another was open
        (per_target_settings.md §4e NP-1): Profiling and New run, as a
        project's first Generate makes run 1, and *name* for the location
        line, which then names the folder that Generate will create. The
        selection of the project left (its run, its run type) is forgotten,
        as `reset_to_empty` forgets it on Close Project."""
        self._target = MeasurementTarget()
        self._pending_name = (name or "").strip()
        self._last_restore = None
        self.changed.emit()

    def notify_changed(self) -> None:
        """Force a ``changed`` emission even when no field value differs — used
        after the working PROJECT is switched out from under the bar (e.g. a
        Print/Measure load copied a new project in), so listeners refresh even
        if the new project's run id happens to match the old one (#130, Knut)."""
        self.changed.emit()

    def notify_run_order_changed(self) -> None:
        """The project's list order changed (Change Order): every bar
        rebuilds its run list; the selection itself is unchanged."""
        self.run_order_changed.emit()


#: Qt's own "no maximum height" value. Setting a maximum and then clearing it
#: has to put back exactly this, or the widget keeps whatever ceiling it was
#: last given.
_QWIDGETSIZE_MAX = (1 << 24) - 1


class _AnnouncingComboBox(NoScrollComboBox):
    """A combo that says so *before* its list opens.

    Knut's trigger design for the settings queue (#130, 2026-08-06):

        "Writing queue request trigger could be when pulldown list of 'Profile
        run' or 'Run type' is clicked to see the pulldown menu, and reading
        queue request trigger could be when an option in the pulldown list is
        clicked/selected. Then there is some milliseconds between them too."

    That ordering is the point. When the list opens, the OUTGOING target is
    still the selected one, so a write triggered here lands on the target the
    values on screen actually belong to. By the time ``currentIndexChanged``
    fires the selection has already moved, and the same write would record the
    old target's values onto the new one.

    Nothing is connected to this yet — the tab-side half of the queue is still
    being built. It is here on its own because the mechanism is his and it is
    worth having in place, tested, before the behaviour that depends on it.
    """

    about_to_open = pyqtSignal()

    def showPopup(self) -> None:      # noqa: N802 — Qt's own name
        self.about_to_open.emit()
        super().showPopup()


#: The item role that carries a run's Run Description for the open list. Only
#: the delegate below reads it; the item's text and UserRole data are unchanged.
RUN_DESCRIPTION_ROLE = Qt.ItemDataRole.UserRole + 41


def wrap_two_lines(text: str, font, width: int) -> list[str]:
    """*text* word-wrapped to *width* pixels in at most two lines, the second
    ending in an ellipsis when the text does not fit (Knut, Basti 2026-11-30).
    """
    from PyQt6.QtGui import QFontMetrics, QTextLayout
    text = " ".join((text or "").split())
    if not text or width <= 0:
        return []
    fm = QFontMetrics(font)
    layout = QTextLayout(text, font)
    layout.beginLayout()
    starts: list[tuple[int, int]] = []
    while len(starts) < 2:
        line = layout.createLine()
        if not line.isValid():
            break
        line.setLineWidth(width)
        starts.append((line.textStart(), line.textLength()))
    layout.endLayout()
    if not starts:
        return []
    lines = [text[s:s + n].rstrip() for s, n in starts]
    if len(starts) == 2:
        rest = text[starts[1][0]:]
        lines[1] = fm.elidedText(rest, Qt.TextElideMode.ElideRight, width)
    elif fm.horizontalAdvance(lines[0]) > width:
        # One word longer than the line: cut it rather than overflow.
        lines[0] = fm.elidedText(lines[0], Qt.TextElideMode.ElideRight, width)
    return lines


class RunDescriptionDelegate(QStyledItemDelegate):
    """Draws a run's description under its name in the OPEN Profile run list.

    Knut asked for it, Basti decided (2026-11-30): finding the run made for a
    paper meant opening each run in turn.

    **THE BOX'S OWN DELEGATE DRAWS EVERY ROW, AND THIS ONLY ADDS.** Under
    Fusion with the app's stylesheet Qt gives a combo its private menu
    delegate (24 px rows, the QSS ``::item:selected`` look). Replacing it with
    a plain item delegate shrank every row to 16 px and lost that look
    (review of ae2eab4cf). So the stock delegate is kept as ``base`` and does
    all of its own drawing: a row without a description is ``base`` and
    nothing else, and a row with one is ``base`` for the name, at its own
    height, with one or two smaller, greyed lines added under it, wrapped and
    then elided. The closed box paints only the item text, so it is unchanged.
    """

    #: The widest the description lines may run, in pixels at the list's font
    #: size. Wider texts wrap, then end in an ellipsis on their second line.
    MAX_TEXT_PX = 380
    #: Space under the description lines, in pixels.
    BOTTOM_PX = 4

    def __init__(self, base, parent=None) -> None:
        super().__init__(parent)
        #: The combo's own (stock) delegate; it draws the name part.
        self.base = base
        self._text_left_cache: dict = {}

    def small_font(self, base_font):
        from PyQt6.QtGui import QFont
        f = QFont(base_font)
        size = base_font.pointSizeF()
        if size > 0:
            f.setPointSizeF(max(8.0, size * 0.85))
        else:
            f.setPixelSize(max(9, int(round(base_font.pixelSize() * 0.85))))
        return f

    def _small_metrics(self, base_font):
        from PyQt6.QtGui import QFontMetrics
        return QFontMetrics(self.small_font(base_font))

    @staticmethod
    def description(index) -> str:
        d = index.data(RUN_DESCRIPTION_ROLE)
        return " ".join(str(d).split()) if d else ""

    def wrap_width(self, base_font, desc: str) -> int:
        fm = self._small_metrics(base_font)
        # A few pixels of slack: fractional advances must not wrap a text
        # that fits on one line.
        return max(1, min(fm.horizontalAdvance(desc) + 4, self.MAX_TEXT_PX))

    def description_lines(self, base_font, desc: str) -> list[str]:
        return wrap_two_lines(desc, self.small_font(base_font),
                              self.wrap_width(base_font, desc))

    # -- the stock delegate's own answers -----------------------------------
    def _base_hint(self, option, index) -> QSize:
        if self.base is not None:
            return self.base.sizeHint(option, index)
        return super().sizeHint(option, index)

    def _base_paint(self, painter, option, index) -> None:
        if self.base is not None:
            self.base.paint(painter, option, index)
        else:
            super().paint(painter, option, index)

    def _text_left(self, option, index, name_h: int) -> int:
        """Where the stock delegate starts the name's text, from the row's
        left edge: measured by letting it paint the row once, off screen, so
        the description lines up with the name in any style or sheet."""
        from PyQt6.QtGui import QImage, QPainter
        from PyQt6.QtWidgets import QStyle, QStyleOptionViewItem
        w = max(1, option.rect.width())
        key = (option.font.key(), w, name_h)
        if key in self._text_left_cache:
            return self._text_left_cache[key]
        opt = QStyleOptionViewItem(option)
        opt.state &= ~(QStyle.StateFlag.State_Selected
                       | QStyle.StateFlag.State_MouseOver
                       | QStyle.StateFlag.State_HasFocus)
        img = QImage(w, name_h, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(0)
        opt.rect = QRect(0, 0, w, name_h)
        p = QPainter(img)
        self._base_paint(p, opt, index)
        p.end()
        bg = img.pixel(1, name_h // 2)
        left = 6
        for x in range(1, w):
            if any(img.pixel(x, y) != bg for y in range(2, name_h - 2)):
                left = x
                break
        self._text_left_cache[key] = left
        return left

    # -- Qt -----------------------------------------------------------------
    @staticmethod
    def list_has_descriptions(index) -> bool:
        """Whether any row of *index*'s list has a description. Then EVERY
        row gets the same space under it (Knut, 2026-12-03: a run without a
        description sat tight against its neighbours); a list without any
        description keeps the stock rows."""
        model = index.model()
        if model is None:
            return False
        for r in range(model.rowCount(index.parent())):
            d = model.index(r, index.column(), index.parent()).data(
                RUN_DESCRIPTION_ROLE)
            if d and str(d).strip():
                return True
        return False

    def sizeHint(self, option, index):      # noqa: N802 (Qt override)
        hint = self._base_hint(option, index)
        desc = self.description(index)
        if not desc:
            if self.list_has_descriptions(index):
                return QSize(hint.width(), hint.height() + self.BOTTOM_PX)
            return hint
        lines = self.description_lines(option.font, desc)
        fm = self._small_metrics(option.font)
        extra = len(lines) * fm.lineSpacing() + self.BOTTOM_PX
        name_w = option.fontMetrics.horizontalAdvance(
            str(index.data(Qt.ItemDataRole.DisplayRole) or ""))
        pad = max(0, hint.width() - name_w)
        width = max(hint.width(),
                    max((fm.horizontalAdvance(t) for t in lines), default=0)
                    + pad)
        return QSize(width, hint.height() + extra)

    def paint(self, painter, option, index) -> None:
        desc = self.description(index)
        if not desc and not self.list_has_descriptions(index):
            self._base_paint(painter, option, index)
            return
        from PyQt6.QtWidgets import QStyle, QStyleOptionViewItem
        lines = self.description_lines(option.font, desc) if desc else []
        name_h = self._base_hint(option, index).height()
        full = QRect(option.rect)
        # 1. The background of the WHOLE row, by the stock delegate: it paints
        #    a rect so tall that its text lands below the clip, so only its
        #    background (and the QSS highlight) reaches the row.
        bg = QStyleOptionViewItem(option)
        bg.rect = QRect(full.left(), full.top(), full.width(),
                        4 * full.height() + 4 * name_h)
        painter.save()
        painter.setClipRect(full, Qt.ClipOperation.IntersectClip)
        self._base_paint(painter, bg, index)
        painter.restore()
        # 2. The name, by the stock delegate, at its own height.
        name = QStyleOptionViewItem(option)
        name.rect = QRect(full.left(), full.top(), full.width(), name_h)
        painter.save()
        painter.setClipRect(name.rect, Qt.ClipOperation.IntersectClip)
        self._base_paint(painter, name, index)
        painter.restore()
        if not lines:
            return
        # 3. The description, under the name's text.
        fm = self._small_metrics(option.font)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        # The ink the stock delegate gives the name, a little lighter.
        role = (QPalette.ColorRole.HighlightedText if selected
                else QPalette.ColorRole.Text)
        ink = QColor(option.palette.color(role))
        ink.setAlpha(200 if selected else 140)
        left = full.left() + self._text_left(option, index, name_h)
        width = max(1, full.right() - left - 4)
        y = full.top() + name_h - 3
        painter.save()
        painter.setFont(self.small_font(option.font))
        painter.setPen(ink)
        for line in lines:
            painter.drawText(
                QRect(left, y, width, fm.lineSpacing()),
                int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                fm.elidedText(line, Qt.TextElideMode.ElideRight, width))
            y += fm.lineSpacing()
        painter.restore()


class _RunComboBox(_AnnouncingComboBox, SameSizeComboBox):
    """The Profile run box: as before, plus each run's description in its open
    list (:class:`RunDescriptionDelegate`, which wraps the box's own
    delegate). The descriptions are read only when the list opens, AFTER the
    box has announced itself, so text typed a moment ago is what it shows.

    An entry the closed box cannot hold ends in "…", with all of it in the
    open list and in the hint."""

    #: A class default: Qt sends style changes while __init__ still runs.
    _desc_delegate = None

    #: The "click here" of the Change Order line under the open list was
    #: clicked; the list is already closed (Knut and Basti, 2026-12-01).
    order_requested = pyqtSignal()

    #: The anchor of the Change Order line's link (compared, never opened).
    ORDER_HREF = "chromiq:change-order"

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        #: Set by the bar: run id -> its Run Description ("" when none).
        self.description_for = None
        self._wrap_stock_delegate()
        # CHANGE ORDER, A LINE UNDER THE LIST (Knut and Basti, 2026-12-01):
        # the note Create Chart's "Select preset" list ends with, in the
        # active tab's colours, with "click here" opening Change Order. It
        # is a widget of the popup's frame, not an entry of the box, so the
        # arrow keys, End, the wheel and type-ahead never reach it (the
        # challenge's F2 and F3 were about a list ENTRY).
        self._order_note_wanted = False
        self._order_note_accent = ""
        self._make_order_note()

    def _make_order_note(self) -> None:
        from ui.popup_list_note import attach_note
        self._order_note = attach_note(self, href=self.ORDER_HREF,
                                       gear=False)
        if self._order_note is not None:
            self._order_note.setObjectName("run_order_note")
            link = tr("click here")
            self._order_note.set_text(
                tr("To change the order of listed profile runs, "
                   "{click_here}.").format(click_here=link), link)
            self._order_note.link_activated.connect(self._on_order_link)

    def _live_order_note(self):
        """The Change Order line, or None. The open list is a window of its
        own: when something deletes it, the line goes with it, and it is made
        again under the list Qt makes next (4.3.139)."""
        from PyQt6 import sip
        if self._order_note is not None and sip.isdeleted(self._order_note):
            self._make_order_note()
            self.set_order_link(self._order_note_wanted)
            if self._order_note_accent:
                self.set_note_accent(self._order_note_accent)
        return self._order_note

    def _on_order_link(self) -> None:
        # The list is closed first, and the window opens from the event
        # loop, never inside the click's own delivery to the popup (the
        # preset note's link does the same, `_open_builtin_presets_shown_soon`):
        # Change Order runs a modal exec(), and a nested event loop inside a
        # popup child's mouseReleaseEvent is the crash class CLAUDE.md names.
        self.hidePopup()
        from PyQt6.QtCore import QTimer
        QTimer.singleShot(0, self._emit_order_requested)

    def _emit_order_requested(self) -> None:
        self.order_requested.emit()

    def set_order_link(self, wanted: bool) -> None:
        """Show the Change Order line under the list, or not: it is there
        exactly when Change Order can be used (the button's old rule)."""
        self._order_note_wanted = bool(wanted)
        note = self._live_order_note()
        if note is not None:
            note.setVisible(self._order_note_wanted)

    def order_link_shown(self) -> bool:
        return self._live_order_note() is not None and self._order_note_wanted

    def set_note_accent(self, colour: str) -> None:
        """The line's frame, wash and words in the active tab's accent."""
        self._order_note_accent = colour
        note = self._live_order_note()
        if note is not None:
            from ui.theme import accent_note_colours
            note.set_colours(accent_note_colours(colour))

    def _wrap_stock_delegate(self) -> None:
        """Put the description delegate in front of the box's stock one.

        On the VIEW, not with ``QComboBox.setItemDelegate``: that one deletes
        the delegate it replaces, and the stock delegate must stay alive to do
        the drawing. Qt only swaps its own delegate types on a style change,
        so this one stays until :meth:`changeEvent` re-wraps it."""
        view = self.view()
        current = view.itemDelegate()
        if isinstance(current, RunDescriptionDelegate):
            return
        self._desc_delegate = RunDescriptionDelegate(current, self)
        view.setItemDelegate(self._desc_delegate)

    def changeEvent(self, event) -> None:      # noqa: N802 (Qt override)
        from PyQt6 import sip
        from PyQt6.QtCore import QEvent
        restyle = event.type() == QEvent.Type.StyleChange
        desc = self._desc_delegate
        if restyle and desc is not None and desc.base is not None \
                and not sip.isdeleted(desc.base) \
                and self.view().itemDelegate() is desc:
            # Hand Qt its own delegate back, so it can pick the right stock
            # one for the new style, then wrap whatever it chose. Only while
            # ours is in the list: the popup is a window of its own, and when
            # something deletes it, its stock delegate goes with it and Qt
            # makes a new list with a new one (4.3.138).
            self.view().setItemDelegate(desc.base)
        super().changeEvent(event)
        if restyle and self._desc_delegate is not None:
            self._wrap_stock_delegate()

    def refresh_descriptions(self) -> None:
        get = self.description_for
        for i in range(self.count()):
            data = self.itemData(i)
            desc = ""
            if get is not None and isinstance(data, str) and data \
                    and data not in (_NEW, _CAL):
                try:
                    desc = get(data) or ""
                except Exception:      # noqa: BLE001 — a list must still open
                    desc = ""
            if (self.itemData(i, RUN_DESCRIPTION_ROLE) or "") != desc:
                self.setItemData(i, desc or None, RUN_DESCRIPTION_ROLE)

    def showPopup(self) -> None:      # noqa: N802 — Qt's own name
        self.about_to_open.emit()
        self.refresh_descriptions()
        # Wide enough for the description lines, never wider than they need.
        view = self.view()
        want = view.sizeHintForColumn(0) + 2 * view.frameWidth() + 4
        # …and wide enough for the Change Order line to read in two lines
        # rather than a narrow column (2026-12-01).
        from ui.popup_list_note import note_reading_width
        if self._order_note_wanted:
            want = max(want, note_reading_width(self._live_order_note()))
        view.setMinimumWidth(max(self.width(), want))
        QComboBox.showPopup(self)
        # The frame Qt sized for the rows grows by the Change Order line.
        from ui.popup_list_note import grow_popup_for
        grow_popup_for(self, self._live_order_note())


class MeasurementTargetBar(QWidget):
    """A compact row: **Profile run** (a friendly single dropdown), **Run type**
    (Profiling / Verification), and — when ``show_verification`` and the type is
    Verification — a **Verification** date dropdown. Reflects and drives the
    shared controller."""

    #: The whole project folder was deleted (the second way out of the last-run
    #: case, #130 Knut D1) — the window closes the project and returns to the
    #: state a freshly started ChromIQ has.
    project_deleted = pyqtSignal()

    #: A run was duplicated (#130, "course B"): carries the NEW run's id. The
    #: host switches to Create Chart and refreshes the preview on all three
    #: tabs — Knut's point 6, "the Profile run should switch to the new run …
    #: Create Chart tab shows its chart".
    run_duplicated = pyqtSignal(str)

    def __init__(self, controller: MeasurementTargetController,
                 *, show_verification: bool = True,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ctl = controller
        self._show_verification = show_verification
        self._syncing = False

        self._accent = TooltipButton.ACCENT

        # A column: the selection row, then the "Location being edited" line
        # underneath it (#130, Knut 2026-07-25).
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        # The line under the row brings its own space along (LocationLine.ABOVE
        # and BELOW), so that it stands a little nearer to the boxes.
        column.setSpacing(0)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        column.addLayout(row)

        self._run_label = self._mk_label(tr("Profile run:"))
        row.addWidget(self._run_label)
        self._run_combo = _RunComboBox(self)
        self._run_combo.description_for = self._ctl.run_description
        self._run_combo.setToolTip(tr(
            "Which profile build this applies to. Every profile you make is a "
            "“run”, kept in its own folder. Pick an existing run to work on it "
            "again. Picking it deletes nothing: “overwrite” behind its name "
            "only means that what you make next takes the place of what is "
            "in that run. If you generate a new profiling chart there, the "
            "run's measurement and profile move to its “old” folder. Choose "
            "“New run” to "
            "start a fresh profile alongside the ones you already have, for "
            "example to try the same paper again with other settings. For "
            "another paper, make a new project. Your other runs are not "
            "touched.\n\n"
            "While “Run type” is set to Calibration this shows “Project "
            "calibration” and cannot be changed: a calibration describes your "
            "printer, your paper and your inks, not one particular profile, so "
            "a project keeps exactly one, in its “cal” folder, and every "
            "profile run can use it. There is no run to pick.")
            + "\n\n" + tr(
            "After you have used “Change Order”, each run is listed as, for "
            "example, “#2 (run 3, overwrite)”. The number after # is its "
            "place in this list. The run number in brackets is the run's "
            "own: it names the run's folder (for example “runs/run3”) and is "
            "the number you see everywhere else in ChromIQ, such as “Run 3 "
            "Description”. Changing the order never changes it."))
        #: The Calibration tooltip, swapped in while that run type is selected
        #: so the disabled box explains itself where the user tries to click.
        self._run_combo_cal_tip = tr(
            "A calibration describes your printer, your paper and your inks, "
            "not one particular profile. So a project keeps exactly one, in "
            "its “cal” folder, and every profile run can use it. There is no "
            "run to pick here.\n\n"
            "Switch “Run type” to Profiling or Verification to choose a run "
            "again.")
        self._run_combo.currentIndexChanged.connect(self._on_run_changed)
        # Change Order opens from the line under the open list (Knut and
        # Basti, 2026-12-01), no longer from a button on the bar.
        self._run_combo.order_requested.connect(self._on_change_order_clicked)
        # …and the WRITE trigger, before the list even appears.
        self._run_combo.about_to_open.connect(
            self._ctl.about_to_change_target)
        # Wide enough that its content ("Run N (overwrite)", "New run") stays
        # fully readable instead of being truncated (Basti); grows to fit longer
        # labels (e.g. two-digit run numbers) but never shrinks below this floor.
        from PyQt6.QtWidgets import QComboBox
        self._run_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToContents)
        # A representative widest label for the floor; AdjustToContents grows it
        # if a translation runs longer, so this need not be translated itself.
        self._run_combo.setMinimumWidth(
            self._run_combo.fontMetrics().horizontalAdvance(
                "Run 8 (overwrite)") + 44)
        row.addWidget(self._run_combo)

        row.addSpacing(4)
        self._type_label = self._mk_label(tr("Run type:"))
        row.addWidget(self._type_label)
        # Whether "Verification" may be picked from where the user is
        # standing; see set_verification_selectable.
        self._verification_selectable = True
        self._type_combo = _AnnouncingComboBox(self)
        self._type_combo.addItem(tr("Profiling"), RUN_TYPE_PROFILING)
        self._type_combo.addItem(tr("Verification"), RUN_TYPE_VERIFICATION)
        self._type_combo.setToolTip(tr(
            "Are you preparing the printer first, building the profile itself, or checking "
            "a finished one?\n\n"
            "The list follows the order of the work: you calibrate, then you profile, then "
            "you verify. Most of the time you want Profiling, which is why it stays the one "
            "already selected.\n\n"
            "• Calibration: measure a special chart that brings the printer itself to a "
            "known, repeatable state before any profile is built. It produces a calibration "
            "file (.cal) which every profile run of this project can then use. One "
            "calibration is shared by the whole project, so there is nothing to choose "
            "under “Profile run” while this is selected. This step is "
            "optional. If you print photos through the normal printer "
            "driver, you do not need it. It is meant for printers that you "
            "drive through a RIP (special print software), or whose output "
            "changes over time and has to be brought back to the same state. "
            "It is "
            "offered only while calibration options are switched on in Preferences.\n\n"
            "• Profiling: measure a chart printed without a profile, so ChromIQ can learn "
            "your printer and build a profile from it. This is the normal choice.\n\n"
            "• Verification: measure a (usually smaller) chart printed THROUGH a finished "
            "profile (ChromIQ does this for you), to check how accurate that profile still "
            "is. A verification never builds a profile; it is kept as a dated record so you "
            "can watch a profile hold up, or change, over time."))
        self._type_combo.currentIndexChanged.connect(self._on_type_changed)
        # …and the WRITE trigger, before the list even appears.
        self._type_combo.about_to_open.connect(
            self._ctl.about_to_change_target)
        row.addWidget(self._type_combo)

        self._verify_label = self._mk_label(tr("Verification:"))
        row.addWidget(self._verify_label)
        self._verify_combo = SameSizeComboBox(self)
        # Beta 15 text pass: item 9 (Knut #182 6065640028, approved by Basti)
        # made the box open on the latest date; the tooltip says so. The em
        # dash went with the edit (CLAUDE.md).
        self._verify_combo.setToolTip(tr(
            "Which verification to work on. “New verification” starts a fresh, "
            "dated check that is kept next to your earlier ones, so you build "
            "up a history of how this profile performs month after month. Pick "
            "an existing date to see that check again or to re-measure it. "
            "When you switch to Verification or choose another profile run, "
            "the box shows the latest date, or “New verification” when there "
            "is none yet. A new check gets its date when you press START "
            "MEASUREMENT on the Measure tab or import a measurement there; "
            "“Generate Chart” only makes the chart."))
        self._verify_combo.currentIndexChanged.connect(self._on_verify_changed)
        row.addWidget(self._verify_combo)

        # The ⓘ for the three selectors belongs with the selectors, not at the
        # end of the row behind the buttons (Knut, #130 2026-07-28: "Move the
        # help info icon … to right after these, i.e. after the Verification
        # when that is visible, but then after Run type when Verification is
        # not visible"). One placement covers both: Verification is HIDDEN in
        # Profiling rather than removed, so a hidden box takes no width and the
        # icon closes up behind Run type by itself.
        self._tip_btn = TooltipButton(
            tr("Profile run and Run type"),
            tr("These two choices decide what your next action works on. They "
               "stay the same on the Create Chart, Print Chart, Measure and "
               "Build Profile tabs, so the right chart is always the one shown, "
               "printed and measured. While calibration options are switched "
               "on in Preferences, the Build Profile tab is called "
               "“Calibration & Profiling”.\n\n"
               "**If unsure:** leave “Run type” on Profiling. That is the "
               "choice for building a profile.\n\n"
               "**Profile run** picks which profile build you are working on, "
               "or a new one.\n\n"
               "**Run type** says what the work is for: Profiling builds the "
               "profile, Verification checks a finished one. When you choose "
               "Verification, an extra box lets you start a new dated check or "
               "measure an existing one again. If calibration options are "
               "switched on in Preferences, there is also Calibration, which "
               "prepares the printer before any profile is built.\n\n"
               "**On two tabs you can choose less:** Build Profile offers no "
               "Verification, because a verification never builds a profile. On "
               "Check & Refine both choices are greyed, because that tab works "
               "on the measurement file you load into it.\n\n"
               "**“New run” creates nothing yet.** It copies the chart settings "
               "of the run you were just on as your starting point. Change "
               "whatever you like; when you press “Generate Chart”, a new run "
               "is made with exactly those settings. The run you came from is "
               "never touched.\n\n"
               "**A verification needs a finished profile.** If the selected "
               "run has none yet, ChromIQ asks you to build one first.\n\n"
               "**When a new verification is created:** when you press START "
               "MEASUREMENT on the Measure tab, or import a measurement there. "
               "That gives it its date. “Generate Chart” only makes the chart "
               "to print, and you can use the same chart for many "
               "verifications."),
            self)
        row.addWidget(self._tip_btn)

        # Restore Used Chart — puts back the chart a past verification was
        # measured against (#130, Knut 2026-07-25). Sits directly right of the
        # Verification dropdown, with its own ⓘ.
        # The mark IS the button — no label beside it (#130, Knut 2026-07-29:
        # "The icons REPLACE the previous buttons totally… so that clicking the
        # icon functions as a button"), the same kind of widget as Create
        # Chart's "load profile" icon, at the height the text button had.
        # The three action pairs move right as a GROUP by this much (#130,
        # Basti 2026-08-03). Done as real spacing rather than another pixel of
        # glyph offset: the duplicate mark had reached the edge of its canvas,
        # so one more drawn pixel would have clipped it — and a whole-group
        # shift is a layout move by nature. Nothing before this point is
        # touched; only the cluster and the hint after it travel.
        row.addSpacing(self.CLUSTER_SHIFT)

        from ui.bar_icons import restore_chart_button
        self._restore_btn = restore_chart_button(
            self._accent, tr("Restore Used Chart"), self)
        self._restore_btn.clicked.connect(self._on_restore_clicked)
        row.addWidget(self._restore_btn)
        self._restore_tip = TooltipButton(
            tr("Restore Used Chart"),
            tr("Brings back the chart you really measured, if you have "
               "changed or replaced it since.\n\n"
               "**When you need it:** when you want to print the same sheet "
               "again, or read it again. ChromIQ keeps a copy of the chart "
               "each time a measurement starts, and this button puts that "
               "copy back.\n\n"
               "**It is safe:** your measurements are never touched. Only "
               "the chart files are replaced, and you are asked first "
               "whenever the chart currently in place is a different one.\n\n"
               "**Which chart comes back** depends on “Run type” above the "
               "tabs:\n"
               "• **Profiling:** the chart of the chosen profile run.\n"
               "• **Verification:** the chart of the date chosen in the "
               "“Verification” box.\n"
               "• **Calibration:** the calibration chart of the project. It "
               "cannot simply be made again, because the calibration rests "
               "on exactly the sheet you measured, so this copy is the way "
               "back to it.\n\n"
               "**If the button is grey,** hold the pointer over it to see "
               "the reason. Usually nothing has been measured there yet, so "
               "there is no copy.\n\n"
               "**If you once measured and chose to leave the copy as it "
               "was,** the button says so. The copy then belongs to an "
               "earlier measurement."),
            self)
        row.addWidget(self._restore_tip)

        # Duplicate — a new run holding a copy of this one's work (#130, Knut
        # + Sebastian 2026-08-01, "course B"). His placement: "to the right of
        # 'Restore Used Chart' and its help icon, and to the left of 'delete'
        # icon", with its own ⓘ, taking the active tab's colour like the rest.
        from ui.bar_icons import duplicate_run_button
        self._duplicate_btn = duplicate_run_button(
            self._accent, tr("Duplicate"), self)
        self._duplicate_btn.clicked.connect(self._on_duplicate_clicked)
        row.addWidget(self._duplicate_btn)
        self._duplicate_tip = TooltipButton(
            tr("Duplicate"),
            tr("Makes a NEW profile run containing a copy of everything in the "
               "selected run that describes your work so far: the chart, the "
               "measurement, and the profile built from it.\n\n"
               "Nothing is moved and nothing is overwritten. The run you "
               "duplicate stays exactly as it is; the copy is somewhere fresh "
               "to carry on from.\n\n"
               "**What it is for:**\n"
               "•  Measuring the same chart again, without losing the "
               "measurement you already have.\n"
               "•  Building a different profile from a measurement you have "
               "already taken.\n"
               "•  Changing the chart your verification runs use: the copy "
               "starts with no verification chart, so you can give it a new one "
               "while the original run keeps its history.\n\n"
               "**What is not copied:** verification runs and their chart, and "
               "anything ChromIQ can rebuild by itself. You are shown exactly "
               "what will be copied, and asked, before anything happens.\n\n"
               "It becomes available once a profile run is selected (not “New "
               "run”), with “Run type” set to Profiling and a chart already in "
               "that run."),
            self)
        row.addWidget(self._duplicate_tip)

        # Delete — removes the selected profile run, or the selected run's
        # verification files (#130, Knut 2026-07-28). Sits right of Restore
        # Used Chart, with its own ⓘ; the hint text follows both.
        from ui.bar_icons import delete_button
        self._delete_btn = delete_button(self._accent, tr("Delete"), self)
        self._delete_btn.clicked.connect(self._on_delete_clicked)
        row.addWidget(self._delete_btn)
        self._delete_tip = TooltipButton(
            tr("Delete"),
            tr("Removes work you no longer want. It goes to your {trash}, so "
               "you can put it back until you empty that. What it removes "
               "depends on “Run type”, and you are always shown exactly what "
               "will go, and asked, before anything is deleted.\n\n"
               "**Run type Profiling:** deletes the whole selected profile run: "
               "its chart, its measurement, its profile, its reports and its "
               "verifications. The remaining runs are then renumbered so the "
               "numbering stays unbroken: delete run 6 of 10 and run 7 becomes "
               "run 6, and so on, and ChromIQ moves to the last run in the "
               "list. The files inside the remaining runs are not renamed, but "
               "the saved measurement reports that name runs follow the new "
               "numbers: a report of run 7 now names run 6. If one of those "
               "reports cannot be rewritten, nothing is deleted and nothing "
               "changes.\n\n"
               "If the run you pick is the only one in the project, it cannot "
               "be deleted on its own, because a project always has at least "
               "one run. You are offered two ways forward instead: empty that "
               "run, or delete the whole project.\n\n"
               "**Run type Verification:** with several verification dates and "
               "one of them selected, only that date is deleted. Otherwise the "
               "run's whole verification folder goes (the verification chart, "
               "any result in it, and the exports, archives and reports that "
               "belong to it), because with the last verification gone there is "
               "nothing left for those to belong to. The profiling side of the "
               "run is never touched.\n\n"
               "**Run type Calibration:** nothing can be deleted here. A "
               "project has exactly one calibration, and it is replaced rather "
               "than deleted: making a new calibration chart moves the "
               "calibration you have measured into the project's “cal/old” "
               "folder, named with the date.\n\n"
               "**Good to know:** what you delete is not kept in an “old” folder "
               "inside the project, only in your {trash}. The button is "
               "greyed whenever there is nothing "
               "specific to delete: during a measurement, or when the selection "
               "says “{new_run}” or “{new_verification}”, because there is "
               "nothing to delete yet."
               ).format(trash=trash_name(), new_run=tr("New run"),
                        new_verification=tr("New verification")),
            self)
        row.addWidget(self._delete_tip)

        # Said here, beside the marks, while no project is open and the line
        # under the boxes is switched off (4.3.135; `_no_project_sentences`).
        # Never in a line of its own, never more than two small lines, and
        # neither its width nor its height is ever asked for by the layout:
        # opening, closing or naming a project cannot change the bar's height.
        self._hint = self._mk_label("")
        self._hint.setObjectName("target_bar_hint")
        self._hint.setStyleSheet("QLabel#target_bar_hint { font-size: 11px; }")
        self._hint.setWordWrap(True)
        self._hint.setSizePolicy(QSizePolicy.Policy.Ignored,
                                 QSizePolicy.Policy.Fixed)
        self._hint.setFixedHeight(self._ROW_BAND)
        self._hint.setAlignment(Qt.AlignmentFlag.AlignLeft
                                | Qt.AlignmentFlag.AlignVCenter)
        self._hint.setVisible(False)
        #: Is a project open? As of the last refresh (`_update_location`).
        self._has_project = False
        #: Which of the forms `_step_of` is shown (`_place_sentence`).
        self._step = 0
        self._step_of: "tuple[str, ...]" = ()
        row.addWidget(self._hint, _HINT_STRETCH)
        # Everything in the row stays left-aligned and in sequence, so switching
        # Run type to Verification simply adds its boxes on the right (Knut,
        # #130 2026-07-26). Without this the row is as wide as the location line
        # below it, and the slack is shared out *between* the boxes — spreading
        # them across the screen and pulling every label away from its box.
        row.addStretch(1)

        # Compact the three dropdowns to exactly the Manual-module look
        # (#compact_input → max-height 22 px) so the bar seats on the version rail.
        for c in (self._run_combo, self._type_combo, self._verify_combo):
            c.setObjectName("compact_input")
            # A QComboBox expands by default; here it must keep its own width so
            # the trailing stretch is the only thing that grows.
            c.setSizePolicy(QSizePolicy.Policy.Preferred,
                            c.sizePolicy().verticalPolicy())
        # Know the calibration preference BEFORE the first widths are worked
        # out; MainWindow's fan-out arrives a paint too late. See
        # _settings_calibration_allowed.
        self._ctl.set_calibration_allowed(self._settings_calibration_allowed())
        self.set_accent(self._accent)

        # The bar sits ON the masthead's version rail, which the masthead paints
        # itself. Named so the dark stylesheet can keep the app-wide QWidget
        # background off it — see the rule in ui/styles.py (#130, Basti
        # 2026-08-03: the bar came out lighter than the rail in dark mode).
        self.setObjectName("target_bar")

        # The folder this selection writes into, spelled out from the ChromIQ
        # folder down so "where are my files?" is answered on the spot.
        self._location = LocationLine(self)
        column.addWidget(self._location)

        # Each ⓘ travels with the mark it explains, so the gaps within each pair
        # stay as they are and the whole cluster shifts (#130, Basti 2026-08-03,
        # over several passes). The marks carry their own half in the NUDGE of
        # each button class in ui/bar_icons.py.
        self._restore_tip.set_nudge(1.0, 0.0)
        self._duplicate_tip.set_nudge(1.0, 0.0)
        self._delete_tip.set_nudge(-2.0, 0.0)

        self._ctl.changed.connect(self._sync_from_controller)
        self._ctl.run_order_changed.connect(self._sync_from_controller)
        # A typed name moves only the location line (see
        # `MeasurementTargetController.pending_name_changed`).
        self._ctl.pending_name_changed.connect(self._update_location)
        self.refresh()

    # ---- locked on tabs that do not use the selection ---------------------
    def set_verification_selectable(self, selectable: bool) -> None:
        """Grey the "Verification" entry itself, rather than the whole box.

        Knut's answer to "what should happen if the user picks Verification
        while standing on tab 4", which is the tab a verification closes
        (beta.157): *"Can you grey out and disable the option 'Verification' in
        the dropdown list of Run type? and show a tool tip if hovering over
        that option … This method would tell user more than being thrown out of
        a tab."* He is right — being moved to another tab tells you nothing
        about why.
        """
        if selectable == getattr(self, "_verification_selectable", True):
            return
        self._verification_selectable = selectable
        self._apply_verification_item_state()

    def _apply_verification_item_state(self) -> None:
        """Enable or disable the one item, and give it its own tooltip.

        A QComboBox item is disabled through its model, not the widget: clearing
        the Enabled role greys it and makes it unselectable while the rest of
        the list stays live.
        """
        from PyQt6.QtCore import Qt as _Qt

        selectable = getattr(self, "_verification_selectable", True)
        model = self._type_combo.model()
        for i in range(self._type_combo.count()):
            if self._type_combo.itemData(i) != RUN_TYPE_VERIFICATION:
                continue
            item = model.item(i) if hasattr(model, "item") else None
            if item is None:
                return
            item.setEnabled(selectable)
            item.setToolTip("" if selectable else tr(
                "You cannot choose this on the Build Profile (or Calibration & "
                "Profiling) tab, because a verification never builds a profile. "
                "Change to another tab first."))

    def set_locked(self, locked: bool) -> None:
        """Grey the whole selection out, keeping it readable (Knut, #130
        2026-07-26).

        Check & Refine works on the measurement file you load into it, not on
        this selection, so leaving these boxes live there invites a change that
        appears to do nothing. Locked, they still say which run and run type
        you are on, and their tooltips say where to change it.

        ONLY Check & Refine. Build Profile was locked alongside it until
        beta.157 and is not any more; the one caller is
        `MainWindow._on_tab_changed`, which passes `index == 4`.
        """
        if locked == getattr(self, "_locked", False):
            return
        self._locked = locked
        self._sync_from_controller()

    def set_build_running(self, running: bool) -> None:
        """Grey the selection while a chart or a profile is being built.

        A THIRD REASON, not a rephrasing of the other two. The bar used to lock
        only for a measurement, so during a chart build Delete, Duplicate and
        the run picker all stayed live — on the very run targen was writing
        into. Driven to the end: Delete removed that run under the running
        subprocess, targen then failed with a message that gave no hint the
        person had caused it, and the survivors were renumbered while a
        subprocess still held a path inside the tree.

        NOT DRIVEN BY `ArgyllRunner.is_running`, which is the obvious answer and
        the wrong one: the runner is app-wide, so it is true for every Tools
        subprocess that touches nothing here, and it is FALSE exactly when this
        matters — between targen finishing and printtarg starting, and for the
        whole in-process layout-engine phase, which is when the .ti2 and every
        page image are written. `MainWindow` already keeps the three flags that
        do mean it and already funnels them through one method; this is fed from
        there, so the two cannot drift (#164's "from ONE place").
        """
        if running == getattr(self, "_build_running", False):
            return
        self._build_running = running
        self._sync_from_controller()

    def _building_note(self) -> str:
        return tr("Not while ChromIQ is building. The profile run you are "
                  "looking at is being written to at this very moment, and "
                  "changing it now could damage the chart being made. This "
                  "unlocks on its own as soon as the build finishes.")

    #: How far right the three action pairs sit as a group, in pixels. Grown a
    #: pixel at a time by eye (#130, Basti 2026-08-03). Kept apart from the
    #: per-mark NUDGE values in ui/bar_icons.py, which set the marks' positions
    #: RELATIVE to one another; this moves all of them together.
    CLUSTER_SHIFT = 1

    _LOCK_NOTE = None       # built lazily so tr() runs after the language loads

    _MEASURING_NOTE = None

    def _measuring_note(self) -> str:
        """Why everything on the bar is greyed while a measurement runs."""
        if self._MEASURING_NOTE is None:
            type(self)._MEASURING_NOTE = tr(
                "Not while a measurement is running. It will be available "
                "again as soon as the current measurement finishes or is "
                "stopped.\n\n"
                "Everything on this bar changes which chart is being worked "
                "on, and the instrument is reading one right now. Your place "
                "is kept: the same profile run and run type are still "
                "selected when it comes back.")
        return self._MEASURING_NOTE

    def _lock_note(self) -> str:
        if self._LOCK_NOTE is None:
            # EVERY CLAIM IN HERE WAS READ OFF THE RUNNING WINDOW, because
            # the sentence this replaces was written from another sentence and
            # was wrong about a sibling tab for it. It said "the Build Profile
            # and Check & Refine tabs" while a tester was looking at a live,
            # editable bar on Build Profile: the bar was unlocked there at
            # Knut's request (beta.157, see `MainWindow._on_tab_changed`) and
            # the text never followed.
            #
            # Measured across all five tabs with
            # `scripts/drive_the_bar_on_every_tab.py`:
            #
            #   tab               Profile run   Run type   Verification
            #   1. Create Chart   enabled       enabled    selectable
            #   2. Print Chart    enabled       enabled    selectable
            #   3. Measure        enabled       enabled    selectable
            #   4. Build Profile  enabled       enabled    NOT selectable
            #   5. Check & Refine GREYED        GREYED     selectable
            #
            # So Build Profile belongs in the list of tabs the run CAN be
            # changed on, and it is also the one tab that narrows the run type
            # to Profiling (`set_verification_selectable(index != 3)`). Both
            # are the design authority's specification of 2026-09-17 and both
            # were confirmed against the app before being written down.
            type(self)._LOCK_NOTE = tr(
                "This selection is not used on the Check & Refine tab, which "
                "works on the measurement file you load into it. It is shown "
                "here so you can see where you are, and can be changed on the "
                "Create Chart, Print Chart, Measure and Build Profile tabs. "
                "On Build Profile the profile run can still be changed, but "
                "the run type is Profiling only: a verification run cannot be "
                "selected there.")
        return self._LOCK_NOTE

    @staticmethod
    def _icon_tip(btn, body: str) -> str:
        """The tooltip for an icon-only button: its NAME, then the explanation.

        A button with a label carries its name on its face, so its tooltip could
        start straight into "why this is greyed". These two carry only a drawn
        mark (#130, Knut 2026-07-29), so the name has to come from the tooltip —
        otherwise the first thing a hover tells you about a greyed trash can is
        why you can't use something you were never told the name of.
        """
        name = btn.text()
        return f"{name}\n\n{body}" if name and body else (name or body)

    # ---- stable, readable widths (Knut, #130 2026-07-26) ------------------
    # What the compact_input stylesheet adds around a box's text: 6 px of left
    # padding, 28 px on the right for the arrow, plus the frame. Measured
    # rather than guessed from sizeHint(), because a widget's style-sheet
    # padding is not in its hint until Qt has polished it — which is why a box
    # could come up too narrow and then correct itself on a later visit.
    _COMBO_CHROME = 42
    _BUTTON_CHROME = 30

    @staticmethod
    def _combo_chrome(box) -> int:
        """How much of a combobox's width is NOT available to its text.

        Asked of the style rather than assumed: the arrow, the frame and the
        style sheet's padding differ between platforms and themes, and a guess
        that is a few pixels short shows up as an elided "Run 1 (overwr…".
        Returns 0 when the style cannot say, so the caller can fall back.
        """
        from PyQt6.QtWidgets import QStyle, QStyleOptionComboBox
        try:
            opt = QStyleOptionComboBox()
            opt.initFrom(box)
            opt.frame = True
            field = box.style().subControlRect(
                QStyle.ComplexControl.CC_ComboBox, opt,
                QStyle.SubControl.SC_ComboBoxEditField, box)
            return max(0, box.width() - field.width())
        except Exception:      # noqa: BLE001 — sizing must never raise
            return 0

    def _fit_box(self, box, texts) -> None:
        """Width *box* so every one of *texts* is fully readable, and never let
        it shrink again.

        Widths are computed from the widest text the box can **ever** show, not
        from what it happens to show now, so switching tabs, picking another run
        or a date gaining a measurement cannot change the layout under the
        user's hands.
        """
        # Measure against the font the box will actually be PAINTED with. A
        # stylesheet reaches a widget at polish, which without this happens
        # after the first fit — so the box was sized with the pre-stylesheet
        # font, then re-fitted when the real one arrived, and everything to its
        # right slid sideways as it grew. Measured: the Profile run box went
        # 147 -> 176 px on the first event pass, and the six controls after it
        # moved by exactly that 29 px (Basti, beta.142: *"directly after
        # loading it seems that the run type combobox is adjusting its width a
        # bit. looks like a jump"* — it was its neighbour pushing it).
        box.ensurePolished()
        if not hasattr(box, "_cq_first"):
            box._cq_first = box.minimumWidth()      # as built
        fm = box.fontMetrics()
        widest = max((fm.horizontalAdvance(t) for t in texts if t), default=0)
        # +4 px of air so a text that measures exactly the field width is not
        # elided by a rounding difference between measuring and painting.
        want = widest + (self._combo_chrome(box) or self._COMBO_CHROME) + 4
        want = max(want, box._cq_first, getattr(box, "_cq_floor", 0))
        box._cq_floor = want
        box.setFixedWidth(want)

    def changeEvent(self, event) -> None:      # noqa: N802
        """Re-fit when the style or the font changes.

        A widget's style-sheet padding is not in its metrics until Qt has
        polished it, so the fit done while the bar is being built is too tight.
        Re-fitting here means the correction lands before the first paint —
        this is what made a box "suddenly get wider" on the next tab switch
        (Knut, #130 2026-07-26).
        """
        from PyQt6.QtCore import QEvent
        super().changeEvent(event)
        if event.type() in (QEvent.Type.StyleChange, QEvent.Type.FontChange,
                            QEvent.Type.PaletteChange):
            self._fit_widths(getattr(self, "_last_labels", ()))

    #: How narrow a box may be squeezed when the rail cannot hold the row at
    #: its comfortable width. Elided text is a poor second best — but it is far
    #: better than boxes climbing over each other, or over the version.
    _SQUEEZE_FLOOR = 150

    #: The absolute floor, used only when the comfortable one still leaves the
    #: row too wide for the rail. Below this a box shows almost nothing, so it
    #: is a last resort — but still better than a row that runs under the
    #: version text (the beta.29 overlap).
    _SQUEEZE_HARD_FLOOR = 96

    def wants_full_width(self) -> bool:
        """Whether the bar should be given the whole rail rather than just its
        own preferred width.

        True while no project is open and no name is typed: the sentence
        that says so then has the room up to the version text, in the row or
        in the line under it. At every other time the bar is exactly as wide
        as its boxes need, which is what keeps them packed left.
        """
        return self._location.is_sentence() or self._sentence_in_the_row()

    def set_available_width(self, px: int) -> None:
        """Tell the bar how much room it has, so it can give way gracefully.

        Called by the masthead before it places the bar. With plenty of room
        every box shows its longest entry in full; with too little, the widest
        box gives up width first, down to a floor — the bar never demands more
        than it has been given (Knut, #130 2026-07-26).
        """
        px = int(px)
        if px <= 0 or px == getattr(self, "_avail", 0):
            return
        self._avail = px
        self._share_the_row(getattr(self, "_last_labels", ()))
        self._pin_row_when_alone()

    def _share_the_row(self, verify_labels) -> None:
        """Decide what stands in the row, then size the boxes for that.

        For a new width AND for a new run type: Verification adds a label and
        a box, and the labels used to be asked only when the width changed. At
        1000 px they stayed, and all three boxes were squeezed to three
        characters each beside them (4.3.123)."""
        # The sentence shown with no project has no say in any of it: labels and
        # boxes stand where they stand with one (the owner, 2026-12-29).
        # First the widths the boxes want: still squeezed for a narrower window
        # they asked for too little, and labels came back into a row that could
        # not hold them, until the next refresh (opening a project, say).
        self._fit_boxes(verify_labels)
        self._place_labels()     # a label is the cheapest thing to lose
        self._fit_widths(verify_labels)   # … then size the boxes for that
        self._place_sentence()   # … and the sentence takes what is left
        self.layout().activate()

    #: How tall the row of marks is, and so all the sentence may take: two
    #: small lines.
    _ROW_BAND = 34

    #: Hysteresis on every step: a step is given up at its own threshold and
    #: taken back only this much wider, so dragging the window edge across the
    #: boundary cannot make the bar chatter between layouts.
    _RUNG_HYSTERESIS = 24

    def _label_pairs(self):
        """Each label with the box it names.

        A label is WANTED only when its box is on screen. ``_verify_label`` is
        in the row at all times and merely hidden in Profiling, so counting it
        unconditionally overstated the row by ~90 px and dropped the other two
        a whole breakpoint early.
        """
        return ((self._run_label, self._run_combo),
                (self._type_label, self._type_combo),
                (self._verify_label, self._verify_combo))

    def _wanted_labels(self):
        return [lbl for lbl, box in self._label_pairs()
                if lbl is not None and box is not None and box.isVisibleTo(self)]

    def _fixed_row_width(self, with_labels: bool) -> int:
        """The width the row needs, WITHOUT the hint sentence.

        Summed from size hints rather than read off the live layout, because
        every caller uses it to decide something that would CHANGE the live
        layout. ``row.minimumSize().width()`` moves 141 px the moment the hint
        leaves the row, so a predicate reading it is bistable — which is what
        made the placement oscillate. A hidden widget's size hint does not
        move, so this number is stable whatever the decision turns out to be.
        """
        row = self.layout().itemAt(0).layout()
        wanted = self._wanted_labels()
        total = count = 0
        for i in range(row.count()):
            w = row.itemAt(i).widget()
            if w is None or w is self._hint:
                continue
            if w in wanted:
                if not with_labels:
                    continue
            elif not w.isVisibleTo(self):
                continue
            # The Profile run box counts as wide as it was made: its own hint
            # follows its entries, and they are the project's.
            total += (w.minimumWidth() if w is self._run_combo
                      else max(w.sizeHint().width(), w.minimumWidth()))
            count += 1
        return total + row.spacing() * max(0, count - 1)

    def _place_labels(self) -> None:
        """Drop "Profile run:" / "Run type:" / "Verification:" when the row
        cannot hold them, and bring them back when it can.

        The labels go before the boxes do, because a box's contents are the
        user's data and a label is a name the box's own tooltip already gives.
        In Verification at the minimum window width the three labels cost
        219 px in English and 331 px in Spanish — which is the whole of the
        overrun that put the Delete icon on top of the version number.

        Decided on ``_fixed_row_width``, which does not move when the decision
        fires, and with hysteresis so a drag cannot chatter.
        """
        avail = getattr(self, "_avail", 0)
        if not avail:
            return
        need = self._fixed_row_width(True)
        was = getattr(self, "_labels_on", True)
        on = (avail >= need - self._RUNG_HYSTERESIS) if was else (avail >= need)
        if on == was:
            return
        self._labels_on = on
        for lbl in self._wanted_labels():
            lbl.setVisible(on)

    # ---- while no project is open -----------------------------------------
    def _no_project_sentences(self) -> "list[str]":
        """What to say while no project is open, the fullest first; empty with
        a project. THE ONE SOURCE of these words (4.3.135).

        Seen on all five tabs, so it says where a name is entered. With
        "Calibration" offered in Preferences it adds that a calibration needs
        no run, because "Run type" can be used right away then; not on Check &
        Refine, where the whole selection is greyed.
        """
        if self._has_project:
            return []
        shorter = [tr("No project open. Open or create one."),
                   tr("No project open")]
        if self._ctl.target.is_calibration():
            return [tr("No project open. Open one, or enter a name in Create "
                       "Chart and create your calibration chart."), *shorter]
        plain = tr("No project open. Open one, or enter a name in Create "
                   "Chart and create your first chart.")
        if self._ctl.calibration_allowed and not getattr(self, "_locked", False):
            return [tr("No project open. Open one, or enter a name in Create "
                       "Chart and create your first chart. A calibration "
                       "needs no run."), plain, *shorter]
        return [plain, *shorter]

    def _sentence_in_the_row(self) -> bool:
        """The line under the boxes says it when there is one; else the row."""
        return not self._has_project and not self._settings_show_location()

    def _place_sentence(self) -> None:
        """Show as much of the sentence as fits in the room the row leaves
        beside its marks: the fullest form that fits, or nothing. The hints of
        the greyed boxes say all of it in any case (`_sync_from_controller`).

        It never moves a label or a box, and is decided from the room and from
        size hints alone, so it cannot flip back and forth.
        """
        said = self._no_project_sentences() if self._sentence_in_the_row() else []
        if tuple(said) != self._step_of:
            # a new sentence has no past
            self._step, self._step_of = len(said), tuple(said)
            margin = 0
        else:
            margin = self._RUNG_HYSTERESIS
        avail = getattr(self, "_avail", 0)
        free = (avail - self._drawn_row_width()
                - self.layout().itemAt(0).layout().spacing())
        self._step = next(
            (i for i, text in enumerate(said)
             if not avail or self._sentence_fits(
                 text, free - (margin if i < self._step else 0),
                 text == said[-1])), len(said))
        if self._step < len(said):
            self._hint.setText(said[self._step])
        self._hint.setVisible(self._step < len(said))

    def _sentence_fits(self, text: str, free: int, one_line: bool) -> bool:
        """Does *text* stand in *free* px, in at most two lines (or one)?"""
        if free <= 0:
            return False
        self._hint.ensurePolished()
        fm = self._hint.fontMetrics()
        if one_line:
            return fm.horizontalAdvance(text) < free
        need = fm.boundingRect(
            QRect(0, 0, free, 10_000),
            int(Qt.AlignmentFlag.AlignLeft) | int(Qt.TextFlag.TextWordWrap),
            text)
        return need.width() <= free and need.height() <= self._ROW_BAND

    def _drawn_row_width(self) -> int:
        """What the row takes as it stands, without the no-project sentence,
        which only gets what is left over."""
        row = self.layout().itemAt(0).layout()
        row.activate()
        return (row.minimumSize().width()
                - (0 if self._hint.isHidden() else row.spacing()))

    def _squeeze_to_fit(self) -> None:
        """Take width off the widest box until the row fits the space given."""
        avail = getattr(self, "_avail", 0)
        if not avail:
            return
        excess = self._drawn_row_width() - avail
        if excess <= 0:
            return
        # The verification box is both the widest and the one whose entries
        # elide most gracefully — a shortened date still reads as a date.
        # Two passes with two floors. The comfortable floor is tried first, so
        # in the ordinary case nothing is squeezed harder than it has to be. If
        # the row STILL does not fit, the boxes give up more rather than let it
        # climb over the version text — that overrun is the beta.29 fault, and
        # a shortened date is a far smaller price than overlapping widgets.
        # The second floor became necessary when the Delete button joined the
        # row (#130, 2026-07-28): it and its ⓘ cost about 110 px, which is
        # exactly what a tight window did not have spare.
        # The comfortable floor is now PER BOX and is the box's own longest
        # entry: give up width, but never below what you must show. One number
        # for three boxes with three different contents in thirteen languages
        # could not do that job — at 150 px the Verification run box already
        # clipped, so the pass that is meant never to lose information lost it
        # on its first step.
        # A middle pass (beta 15 follow-up): before anything is cut, every box
        # gives up what it holds beyond the text it SHOWS. A closed box shows
        # only its current entry, and the list it opens is never narrower than
        # its entries. Without it, Russian and Ukrainian at 1280 px cut the
        # Verification box to "2027-" while Run type kept room for
        # "Профилирование" behind "Проверка".
        # In the last pass the Run box is cut first: what it loses is the end
        # of "Run N (overwrite)", while the Verification box, which shows a
        # date and nothing else since beta 15, would lose the time.
        passes = (
            (self._readable_width, (self._verify_combo, self._run_combo,
                                    self._type_combo)),
            (self._current_width, (self._verify_combo, self._run_combo,
                                   self._type_combo)),
            (lambda _b: self._SQUEEZE_HARD_FLOOR,
             (self._run_combo, self._verify_combo, self._type_combo)),
        )
        for floor_of, boxes in passes:
            for box in boxes:
                if excess <= 0:
                    return
                if not box.isVisible():
                    continue
                floor = floor_of(box)
                # minimumWidth, not width(): setFixedWidth pins both bounds,
                # while the live geometry is whatever the last (too narrow)
                # layout left.
                have = box.minimumWidth()
                give = min(excess, max(0, have - floor))
                if give > 0:
                    box.setFixedWidth(have - give)
                    excess -= give

    def _current_width(self, box) -> int:
        """The narrowest *box* may be while the entry it shows still fits, and
        in the Profile run box any of the usual runs: which of them it is must
        not move what stands beside the box."""
        fm = box.fontMetrics()
        texts = [box.currentText()]
        if box is self._run_combo:
            texts = self._run_texts([box.currentIndex()])
        return (max(map(fm.horizontalAdvance, texts))
                + (self._combo_chrome(box) or self._COMBO_CHROME) + 4)

    def _readable_width(self, box) -> int:
        """The narrowest *box* may be while every entry it can show still fits."""
        fm = box.fontMetrics()
        texts = [box.itemText(i) for i in range(box.count())]
        if box is self._run_combo:
            texts = self._run_texts(range(box.count()))
        widest = max(map(fm.horizontalAdvance, texts), default=0)
        return widest + (self._combo_chrome(box) or self._COMBO_CHROME) + 4

    def _run_texts(self, rows) -> "list[str]":
        """What the Profile run box is measured with: the entries *rows* and
        the runs 1 to 9, there or not, all as they read in number order. So
        neither a project nor its own order decides how wide the box is."""
        box = self._run_combo
        ids = [box.itemData(i) for i in rows if i >= 0]
        return ([self._run_entry_label(rid, {}) for rid in
                 [f"run{n}" for n in range(1, 10)]
                 + [rid for rid in ids if rid not in (_NEW, _CAL, None)]]
                + [box.itemText(i) for i in rows
                   if i >= 0 and box.itemData(i) in (_NEW, _CAL, None)])

    def _width_for_an_order(self) -> int:
        """How wide the Profile run box has to be for the entries of a custom
        order ("#2 (run 3, overwrite)"), or 0 where the window has no room
        for that AND the short no-project sentence beside the marks.

        Asked of the window's width, the language and the calibration option
        alone, for the row of a profiling run with all its marks: with a
        project, without one and whatever its order the answer is the same.
        """
        box, row = self._run_combo, self.layout().itemAt(0).layout()
        fm = box.fontMetrics()
        wide = (max(fm.horizontalAdvance(
                    self._run_entry_label(f"run{n}", {f"run{n}": n}))
                    for n in range(1, 10))
                + (self._combo_chrome(box) or self._COMBO_CHROME) + 4)
        need = 0
        for i in range(row.count()):
            item, w = row.itemAt(i), row.itemAt(i).widget()
            if w is None:
                need += item.minimumSize().width()
            elif w is box:
                need += wide + row.spacing()
            elif w is self._type_combo:
                need += w._cq_floor + row.spacing()
            elif w not in (self._verify_label, self._verify_combo, self._hint):
                need += min(max(w.sizeHint().width(), w.minimumWidth()),
                            w.maximumWidth()) + row.spacing()
        self._hint.ensurePolished()
        need += self._hint.fontMetrics().horizontalAdvance(
            tr("No project open")) + 1
        # A sentence that had given way comes back only with this much to
        # spare (`_place_sentence`): the box must not take it first.
        need += self._RUNG_HYSTERESIS
        return wide if getattr(self, "_avail", 0) >= need else 0

    def _fit_widths(self, verify_labels=()) -> None:
        """Give every box a width that stays put, and squeeze the boxes when
        the rail cannot hold the row at those widths."""
        self._fit_boxes(verify_labels)
        self.layout().activate()
        self._squeeze_to_fit()

    def _fit_boxes(self, verify_labels=()) -> None:
        """Give every box the width its longest entry needs."""
        self._last_labels = tuple(verify_labels)
        self._fit_box(self._run_combo,
                      self._run_texts(range(self._run_combo.count()))
                      # "Project calibration" is longer than "Run 8
                      # (overwrite)", which is what this box's floor was sized
                      # for. Included whatever is selected, so the box does not
                      # resize as the user moves between run types.
                      + ([tr("Project calibration")]
                         if self._ctl.calibration_allowed else []))
        self._fit_box(self._type_combo,
                      [self._type_combo.itemText(i)
                       for i in range(self._type_combo.count())])
        self._run_combo.setFixedWidth(max(self._run_combo._cq_floor,
                                          self._width_for_an_order()))
        # The verification box is measured against BOTH labels every date can
        # carry — "<date>" and "<date> — no measurement yet" — so a
        # date gaining a measurement never resizes it.
        self._fit_box(self._verify_combo, list(verify_labels) or
                      [self._verify_combo.itemText(i)
                       for i in range(self._verify_combo.count())])
        self._labels_before_the_order()
        # Restore Used Chart and Delete need no width fitting any more: they
        # carry no text, so their size is the fixed square BarIconButton asks
        # for (#130, Knut 2026-07-29). Nothing here may widen them — a label
        # that isn't painted must not reserve room.


    def _labels_before_the_order(self) -> None:
        """The room the Profile run box keeps for the entries of a custom order
        is given back where, in Verification, it would cost "Profile run:",
        "Run type:" and "Verification:" (4.3.136: gone at 1366 px).

        Not in a project whose runs have such an order: there the name of the
        run would be cut instead, "#1 (run 3, overwr"."""
        box, avail = self._run_combo, getattr(self, "_avail", 0)
        if not avail or not self._verify_combo.isVisibleTo(self):
            return
        wide, usual = box.minimumWidth(), box._cq_floor
        shown = max((box.fontMetrics().horizontalAdvance(box.itemText(i))
                     for i in range(box.count())), default=0)
        if shown + (self._combo_chrome(box) or self._COMBO_CHROME) + 4 > usual:
            return
        need = self._fixed_row_width(True)
        slack = self._RUNG_HYSTERESIS if getattr(self, "_labels_on", True) else 0
        if need > avail and need - (wide - usual) <= avail + slack:
            box.setFixedWidth(usual)

    def _mk_label(self, text: str) -> QLabel:
        lbl = QLabel(text, self)
        lbl.setObjectName("target_bar_label")
        return lbl

    def set_accent(self, color: str) -> None:
        """Tint the combobox highlight and the ⓘ icon to follow the active
        tab's accent colour (called by the main window on tab change). Only the
        accent bits are set here so the #compact_input height/padding still win."""
        self._accent = color
        qss = (
            f"QComboBox#compact_input:hover, QComboBox#compact_input:focus "
            f"{{ border: 1px solid {color}; }}"
            f"QComboBox#compact_input QAbstractItemView "
            f"{{ selection-background-color: {color}; }}"
        )
        for c in (self._run_combo, self._type_combo, self._verify_combo):
            c.setStyleSheet(qss)
        # EVERY ⓘ in the bar follows the active tab, not just the last one —
        # the Restore button's icon kept the Measure tab's green everywhere
        # else (Knut, #130 2026-07-27), and the Delete button's icon did the
        # same when it was added (Knut, #130 2026-07-28). Anything added to the
        # bar in future belongs in this tuple too.
        # Found by hand, twice by Knut and once by Sebastian, so it is now
        # found by looking rather than by remembering: every TooltipButton that
        # is a child of this bar, whoever added it.
        for tip in self.findChildren(TooltipButton):
            tip.set_color(color)
        # …and the two icon-only buttons, for the same reason: everything on
        # this bar follows the tab you are looking at. They ARE their marks now,
        # so this is the only place their colour comes from.
        self._restore_btn.set_accent(color)
        self._duplicate_btn.set_accent(color)
        self._delete_btn.set_accent(color)
        # …and the Change Order line under the open Profile run list.
        self._run_combo.set_note_accent(color)

    def _confirm_restore_losing_pages(self) -> bool:
        """Ask before a restore removes page images it cannot put back.

        Knut ruled on this (#130, 2026-08-02): *"I prefer option '1. Warn and
        let it proceed', but that the warning allow user to make the informed
        choice (The warning window must ask the user to investigate the
        specific files in question to make an informed decision)"* — so the
        files are named, the folders are named, and each button says what it
        does.

        Returns True to go ahead.
        """
        from PyQt6.QtWidgets import QMessageBox
        from workflow.verify_chart_snapshot import restore_would_lose_pages
        try:
            slot = self._ctl.restore_slot_or_none()
            at_risk = restore_would_lose_pages(slot) if slot else []
        except Exception:      # noqa: BLE001 — never block a restore on this
            return True
        if not at_risk:
            return True
        names = "\n".join(f"    •  {p.name}" for p in at_risk)
        run_folder = at_risk[0].parent
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.NoIcon)
        title = tr("The printable pages of this chart cannot be brought back")
        box.setWindowTitle(title)
        box.setText(title + "\n\n" + tr(
            "Restoring replaces everything in the run with the stored copy. "
            "The stored copy has no page images, and this chart carries no "
            "layout recipe for ChromIQ to redraw them from — so the "
            "following images would be removed and can not be recreated:\n\n"
            "{names}\n\n"
            "Please look at both folders before you decide:\n\n"
            "    the run:           {run}\n"
            "    the stored chart:  {stored}\n\n"
            "What each button does:\n\n"
            "•  Restore chart files anyway — the stored chart files are put "
            "back and the page images listed above are deleted. You would need "
            "to create the chart again to print it.\n\n"
            "•  Cancel and keep the current chart files — nothing is changed. "
            "The run keeps the chart and the pages it has now."
        ).format(
            names=names, run=run_folder,
            stored=run_folder / CHART_SNAPSHOT_DIRNAME))
        go = box.addButton(tr("Restore chart files anyway"),
                           QMessageBox.ButtonRole.DestructiveRole)
        keep = box.addButton(tr("Cancel and keep the current chart files"),
                             QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(keep)
        from ui.widgets import fit_message_box_buttons
        from ui.widgets import widen_message_box
        widen_message_box(box)
        from ui.widgets import keep_message_box_inside_the_work_area
        keep_message_box_inside_the_work_area(box, widen_when_it_fits=False)
        fit_message_box_buttons(box)
        box.exec()
        return box.clickedButton() is go

    def _restore_cht_sentence(self) -> str:
        """What the restore does with the run's ``.cht``, for the confirmation
        window, or "" when the run has none (or a verification date is
        selected).

        Knut, #182 5958921500: *"The popup window (after clicking Restore Used
        Chart), which lists what will happen should specify if the cht file in
        the run folder is removed or kept."*
        """
        try:
            plan = self._ctl.restore_cht_plan()
        except Exception:      # noqa: BLE001 — wording, never a lost restore
            log.warning("could not word the .cht's fate", exc_info=True)
            return ""
        parts = []
        if plan.keep:
            names = ", ".join(p.name for p in plan.keep)
            parts.append((tr(
                "The scanner recognition file {names} in this run matches the "
                "chart being restored, so it is kept in the run.")
                if len(plan.keep) == 1 else tr(
                "The scanner recognition files {names} in this run match the "
                "chart being restored, so they are kept in the run.")
            ).format(names=names))
        if plan.remove:
            names = ", ".join(p.name for p in plan.remove)
            parts.append((tr(
                "The scanner recognition file {names} in this run was not "
                "made from the chart being restored. It is moved to the run's "
                "“old” folder and removed from the run.")
                if len(plan.remove) == 1 else tr(
                "The scanner recognition files {names} in this run were not "
                "made from the chart being restored. They are moved to the "
                "run's “old” folder and removed from the run.")
            ).format(names=names))
        return "\n\n".join(parts)

    def _on_restore_clicked(self) -> None:
        """Restore the selected verification's used chart, warning first when
        the chart currently in place is a different one (#130)."""
        from PyQt6.QtWidgets import QMessageBox
        if self._ctl.restore_needs_confirmation():
            box = QMessageBox(self)
            verif = self._ctl.target.is_verification()
            box.setWindowTitle(
                tr("Restore the chart this verification used?") if verif else
                tr("Restore the chart this profile run was measured with?"))
            # WHETHER THERE IS A MEASUREMENT AT ALL CHANGES WHAT IS TRUE HERE.
            #
            # Knut, #130 2026-08-01: he restored on a run whose `.ti3` had been
            # removed by a Save-Partial that read nothing, and was told "Your
            # measurements are not affected" about measurements that did not
            # exist — and "the one this run was measured with" about a run that
            # currently holds no measurement. *"the message is inaccurate …
            # the message above should ask if I want to restore the previously
            # used chart, although no measurement currently exist."*
            has_measurement = self._ctl.selection_has_measurement()
            if verif and has_measurement:
                body = (tr(
                    "The verification chart currently in this run will be "
                    "replaced by the one this verification date was measured "
                    "with.\n\n"
                    "Your measurements are not affected: only the chart files "
                    "are replaced.")
                    + " " + _restore_archive_sentence())
            elif verif:
                body = (tr(
                    "The verification chart currently in this run will be "
                    "replaced by the stored copy kept for this verification "
                    "date.\n\n"
                    "There is no measurement in this run at the moment, so "
                    "nothing is at risk: this simply puts the earlier chart "
                    "back.")
                    + " " + _restore_archive_sentence())
            elif has_measurement:
                body = (tr(
                    "The chart currently in this profile run will be replaced "
                    "by the one this run was measured with.\n\n"
                    "Your measurements are not affected: only the chart files "
                    "are replaced.")
                    + " " + _restore_archive_sentence())
            else:
                body = (tr(
                    "The chart currently in this profile run will be replaced "
                    "by the stored copy kept when a measurement was last "
                    "started here.\n\n"
                    "There is no measurement in this run at the moment, so "
                    "nothing is at risk: this simply puts that earlier chart "
                    "back.")
                    + " " + _restore_archive_sentence())
            cht_note = self._restore_cht_sentence()
            if cht_note:
                body += "\n\n" + cht_note
            box.setText(body)
            restore = box.addButton(tr("Restore Chart"),
                                    QMessageBox.ButtonRole.AcceptRole)
            # K44 (beta 43): destructive (it replaces the current chart), so
            # never drawn filled.
            from ui.default_button import mark_destructive
            mark_destructive(restore)
            cancel = box.addButton(tr("Cancel"),
                                   QMessageBox.ButtonRole.RejectRole)
            # Knut, #182 5835722977 (beta 43): "I think Cancel as the default is
            # the safest." Return presses Cancel; the destructive action stays
            # plain (B8-1156) and is reached by a click.
            box.setDefaultButton(cancel)
            from ui.widgets import widen_message_box
            widen_message_box(box)
            from ui.widgets import keep_message_box_inside_the_work_area
            keep_message_box_inside_the_work_area(box, widen_when_it_fits=False)
            box.exec()
            if box.clickedButton() is not restore:
                return
        if not self._confirm_restore_losing_pages():
            return
        result = self._ctl.restore_used_chart()
        if result is None:
            # Knut, #130: the button was enabled, he clicked it, and nothing
            # happened at all — no chart restored and no word about why. A
            # control that can silently do nothing is a fault whatever the
            # cause underneath, so it now says so instead of returning quietly.
            inform(
                self, tr("There is nothing to restore right now"),
                tr("ChromIQ could not work out which run's stored chart to put "
                   "back, so nothing has been changed.\n\n"
                   "This usually means the Profile run or Verification date "
                   "selection has moved on since the button was last enabled. "
                   "Pick the run you want in the bar and try again — your files "
                   "are exactly as they were."))
            return
        if not result.ok:
            warn(
                self, tr("The chart could not be restored"),
                tr("Nothing was changed — the chart in this run is exactly as "
                   "it was.\n\nChromIQ could not read the stored copy: "
                   "{reason}\n\nThe stored chart is still in the run's "
                   "“chart” folder, so nothing is lost. If this keeps "
                   "happening, the folder may be read-only or on a drive that "
                   "is no longer connected — have a look at it in {manager}, "
                   "then try again.").format(
                       reason=result.error or tr("no reason given"),
                       manager=file_manager_name()))
            return
        if result.needs_regeneration:
            # The words live in workflow/verify_chart_snapshot so every branch
            # can be read back in a test, and so the sentence about reproducing
            # a shuffled chart (Knut, #130 2026-07-29) stays with the code that
            # knows whether this chart WAS shuffled.
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Icon.NoIcon)
            box.setWindowTitle(tr("Chart restored — the pages need rebuilding"))
            box.setText(tr("Chart restored — the pages need rebuilding"))
            box.setInformativeText(result.regeneration_message)
            box.addButton(tr("OK"), QMessageBox.ButtonRole.AcceptRole)
            from ui.widgets import fit_message_box_buttons
            from ui.widgets import widen_message_box
            widen_message_box(box)
            from ui.widgets import keep_message_box_inside_the_work_area
            keep_message_box_inside_the_work_area(box, widen_when_it_fits=False)
            fit_message_box_buttons(box)
            box.exec()
        elif result.should_rebuild:
            # The pages are being redrawn from the chart's own recipe; the
            # finished build shows itself in the preview.
            log.info("restored chart: rebuilding its pages")

    @staticmethod
    def _duplicate_group_label(group: str) -> str:
        """How each copied group is named in the confirmation window.

        Written as a mapping of ``tr("…")`` calls rather than a dict of bare
        strings translated later: ``tr(some_variable)`` is invisible to
        ``scripts/i18n_extract.py``, so those six words would have sat in every
        catalogue's blind spot and shipped in English for ever.
        """
        return {
            "chart":       tr("Chart"),
            "measurement": tr("Measurement"),
            "profile":     tr("Profile"),
            "refinement":  tr("Refinement starting point"),
            "reports":     tr("Reports"),
            "exports":     tr("Export files"),
        }.get(group, group)

    @staticmethod
    def _pretty_size(n: int) -> str:
        """A size a person can judge at a glance. Knut asked to be shown what
        is being copied; bytes would not be showing him anything."""
        if n >= 1024 ** 3:
            return tr("{v:.1f} GB").format(v=n / 1024 ** 3)
        if n >= 1024 ** 2:
            return tr("{v:.1f} MB").format(v=n / 1024 ** 2)
        if n >= 1024:
            return tr("{v:.0f} KB").format(v=n / 1024)
        return tr("{v} bytes").format(v=n)

    def _duplicate_summary(self, plan) -> str:
        """The "what will be copied" list, built from what is really there."""
        from core.i18n import count_phrase
        lines = []
        for group, files, size in plan:
            label = self._duplicate_group_label(group)
            lines.append("    •  {name} — {count}, {size}".format(
                name=label,
                count=count_phrase(len(files), tr("1 file"), tr("{n} files")),
                size=self._pretty_size(size)))
        return "\n".join(lines)

    def request_duplicate(self) -> None:
        """Run the bar's Duplicate from somewhere else in the app (§6).

        The Build Profile warning offers "Duplicate the run and build there";
        it comes here rather than duplicating on its own, so there is one
        implementation, one confirmation window and one set of guards.
        """
        self._on_duplicate_clicked()

    def _on_duplicate_clicked(self) -> None:
        """Duplicate the selected run, after showing exactly what will be copied.

        Knut's point 7: *"Our principle throughout the app is that user shall be
        informed about what will happen and the consequences of an action, so a
        confirmation window is good. Must also allow Canceling."*
        """
        from PyQt6.QtWidgets import QMessageBox

        source = self._ctl.duplicate_source()
        proj = self._ctl.project_or_none()
        if source is None or proj is None:
            return                       # greyed; nothing to do
        plan = proj.duplicate_run_plan(source)
        total = sum(size for _g, _f, size in plan)

        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.NoIcon)
        title = tr("Duplicate this run?")
        box.setWindowTitle(title)
        box.setText(title + "\n\n" + tr(
            "This makes a NEW run containing a copy of everything in {run} "
            "that describes your work so far — the chart, the measurement, and "
            "the profile built from it.\n\n"
            "The run you are duplicating is not changed in any way. Nothing is "
            "moved, and nothing is overwritten.\n\n"
            "What will be copied ({total} in total):\n\n{summary}\n\n"
            "Not copied: verification runs and their chart, so the new run is "
            "free to use a different one — and anything ChromIQ can rebuild by "
            "itself.\n\n"
            "Afterwards, ChromIQ switches to the new run and shows its chart "
            "in Create Chart.\n\n"
            "What each button does:\n\n"
            "•  Duplicate run — makes the copy now, and moves you to it.\n\n"
            "•  Cancel — nothing is copied and nothing is changed."
        ).format(run=self._run_phrase(source.id),
                 total=self._pretty_size(total),
                 summary=self._duplicate_summary(plan)))
        go = box.addButton(tr("Duplicate run"),
                           QMessageBox.ButtonRole.AcceptRole)
        cancel = box.addButton(tr("Cancel"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(go)
        from ui.widgets import fit_message_box_buttons
        from ui.widgets import widen_message_box
        widen_message_box(box)
        from ui.widgets import keep_message_box_inside_the_work_area
        keep_message_box_inside_the_work_area(box, widen_when_it_fits=False)
        fit_message_box_buttons(box)
        box.exec()
        if box.clickedButton() is not go:
            return
        try:
            new_id = self._ctl.duplicate_run()
        except OSError as exc:
            warn(
                self, tr("The run could not be duplicated"),
                tr("Nothing was copied and nothing was changed — the run you "
                   "selected is exactly as it was.\n\nReason: {reason}"
                   ).format(reason=str(exc)))
            return
        if new_id:
            self.run_duplicated.emit(new_id)
            self._say_what_the_copy_lacks()

    def _say_what_the_copy_lacks(self) -> None:
        """Extra profiles that could not be read are not in the copy; the rest
        is (4.3.134). They are named, never left out in silence."""
        names = list(getattr(self._ctl, "duplicate_left_out", None) or [])
        if not names:
            return
        from workflow import measurement_messages as M
        warn(self, *M.M_DUPLICATE_NOT_EVERY_FILE.render(
            names="\n".join(f"•  {n}" for n in names)))

    def _run_phrase(self, run_id: str) -> str:
        """"run 3" for a run id, for use inside a sentence.

        NOT ``_run_label`` — that name is already the bar's own QLabel widget.
        """
        import re as _re
        m = _re.match(r"run(\d+)$", run_id or "")
        return tr("run {n}").format(n=m.group(1)) if m else str(run_id)

    def _on_delete_clicked(self) -> None:
        """Delete the selected run, or the selected run's verification files.

        Every branch asks first and names exactly what will go — see
        :mod:`core.run_delete`, which holds the rules and the words so both can
        be tested without a window.
        """
        from PyQt6.QtWidgets import QMessageBox

        import core.run_delete as rd
        plan = self._ctl.delete_plan(pressed=True)
        if isinstance(plan, str):
            # NOT RIGHT NOW IS SAID, NOT SWALLOWED (2026-11-30). The button is
            # greyed while ChromIQ works, but a press can still arrive (a
            # click queued as a build starts, a tool the bar is not told
            # about), and a press that does nothing at all reads as broken.
            if plan in rd.REFUSED_IN_A_WINDOW:
                self._refuse_delete_while_busy(plan)
            return                       # greyed; nothing to do

        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.NoIcon)
        box.setWindowTitle(rd.title_for(plan))
        box.setText(rd.title_for(plan) + "\n\n" + rd.message_for(plan))
        if plan.kind == rd.KIND_LAST_RUN:
            empty_btn = box.addButton(
                tr("Empty run {n}").format(n=rd.run_number(plan.run_id)),
                QMessageBox.ButtonRole.DestructiveRole)
            project_btn = box.addButton(tr("Delete the whole project"),
                                        QMessageBox.ButtonRole.DestructiveRole)
            go_btn = None
        else:
            empty_btn = project_btn = None
            go_btn = box.addButton(rd.confirm_label(plan),
                                   QMessageBox.ButtonRole.DestructiveRole)
        cancel = box.addButton(tr("Cancel"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(cancel)     # never the destructive one
        # "Delete run 4 permanently" is a long label, and a button sizes itself
        # before the font swap widens it — fit every one of them (Knut, #130
        # 2026-07-28).
        from ui.widgets import fit_message_box_buttons, widen_message_box
        # This window carries several paragraphs now — what the run keeps in its
        # "old" folder, the chart copy a measurement was taken with, where the
        # files go. Without a measure to wrap at, a QMessageBox sizes itself
        # from its buttons and turns all of that into a tall narrow column.
        # Widened BEFORE the work-area helper, which then counts the lines at
        # the width the box really opens with (4.3.16).
        widen_message_box(box)
        from ui.widgets import keep_message_box_inside_the_work_area
        keep_message_box_inside_the_work_area(box, widen_when_it_fits=False)
        fit_message_box_buttons(box)
        box.exec()
        clicked = box.clickedButton()
        if clicked is cancel or clicked is None:
            return
        # ASKED AGAIN AFTER THE ANSWER. The question can stay open for as long
        # as the person likes, and work can start meanwhile (a measurement
        # does, from the instrument's own button). Moving folders under it is
        # exactly what this refusal exists to prevent.
        busy = self._ctl.busy_reason(pressed=True)
        if busy:
            self._refuse_delete_while_busy(busy)
            return

        try:
            if clicked is empty_btn:
                rd.empty_run(self._ctl.project_or_none(), plan.run_id)
            elif clicked is project_btn:
                self._delete_whole_project(plan)
                return
            elif plan.kind == rd.KIND_RUN:
                landed = rd.delete_run(self._ctl.project_or_none(), plan)
                # The manifest now says the last run is current, but the BAR
                # reads its selection from the target — which still named the
                # run that has just gone, so the dropdown kept showing a stale
                # choice and never jumped (Knut, #130 2026-07-28: "the Profile
                # run selection did not jump to last run in the list").
                # NOTHING IS FILED FOR A RUN THAT NO LONGER EXISTS. See
                # `set_profile_run`: the ordinary save-on-leave would write the
                # deleted run's screen into the surviving run's store.
                self._ctl.set_profile_run(landed, save_outgoing=False)
                self._ctl.set_verification_id("")
            else:
                rd.delete_verification(plan)
        except rd.DeleteFailed as exc:
            # SAY WHY, WHEN THERE IS A WHY. `DeleteFailed` carries a plain
            # explanation now — a disk with no recycle folder, a read-only
            # parent — and this handler used to ignore it and print its own
            # guess instead, which is how the person got "ChromIQ deleted what
            # it could" for an operation that had deleted nothing at all.
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Icon.NoIcon)
            box.setWindowTitle(tr("Could not delete everything"))
            if getattr(exc, "message", None):
                # A §M MESSAGE OF ITS OWN (re-challenge R2, #1): headline
                # first, as the confirmation above it has, and no list
                # heading, because its folders were never to be removed.
                box.setWindowTitle(exc.message[0])
                box.setText(exc.message[0] + "\n\n" + exc.message[1])
            elif getattr(exc, "reason", ""):
                box.setText(exc.reason + "\n\n"
                            + tr("This is what ChromIQ tried to remove:")
                            + "\n\n" + "\n".join(exc.paths))
            else:
                box.setText(tr(
                    "ChromIQ deleted what it could, but some files could not be "
                    "removed:\n\n{paths}\n\nThis usually means a file is open "
                    "in another program, or the folder is on a disk that is "
                    "currently read-only. Close anything that might be using "
                    "these files and try again.\n\nNothing else was changed — "
                    "the run numbering has been left exactly as it was, so no "
                    "run has moved.").format(paths="\n".join(exc.paths)))
            box.addButton(tr("OK"), QMessageBox.ButtonRole.AcceptRole)
            from ui.widgets import widen_message_box
            widen_message_box(box)
            from ui.widgets import keep_message_box_inside_the_work_area
            keep_message_box_inside_the_work_area(box, widen_when_it_fits=False)
            box.exec()
        self._after_delete()

    def _refuse_delete_while_busy(self, code: str) -> None:
        """Say why Delete cannot run now (one of ``rd.REFUSED_IN_A_WINDOW``):
        §M M-RUN-DELETE-BUSY, headline first as in every Delete window."""
        from PyQt6.QtWidgets import QMessageBox

        import core.run_delete as rd
        log.info("Delete refused: not right now (%s)", code)
        title, body = rd.busy_message(code)
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.NoIcon)
        box.setWindowTitle(title)
        box.setText(title + "\n\n" + body)
        box.addButton(tr("OK"), QMessageBox.ButtonRole.AcceptRole)
        from ui.widgets import keep_message_box_inside_the_work_area, \
            widen_message_box
        widen_message_box(box)
        keep_message_box_inside_the_work_area(box, widen_when_it_fits=False)
        box.exec()

    def _delete_whole_project(self, plan) -> None:
        """The second way out of the last-run case: remove the project folder
        and return to the state a freshly started ChromIQ has (Knut's D1)."""
        from PyQt6.QtWidgets import QMessageBox
        proj = self._ctl.project_or_none()
        root = getattr(proj, "root", None)
        if root is None:
            return
        # TO THE TRASH, NOT DESTROYED (Basti, 2026-08-28).
        #
        # `shutil.rmtree` removes everything it can reach and raises only at the
        # end, so ONE unwritable sub-folder was enough to leave the project half
        # gone behind a window saying nothing had happened. Measured on screen:
        # 10 of 29 files destroyed, `project.json` among them — so the 19
        # survivors could no longer be opened by ChromIQ at all — while the
        # person read "Nothing was changed." and reasonably concluded their
        # project was still there.
        #
        # A Trash move is a rename, so the unwritable child never gets the
        # chance to defeat it, and when there is nowhere to put the files Qt
        # changes nothing at all — which is what finally makes that sentence
        # true.
        from core.trash import move_to_trash
        res = move_to_trash(root)
        if not res.ok:
            warn(
                self, tr("Could not delete the project"),
                res.reason or tr("Nothing was changed. Every file is still "
                                 "exactly where it was."))
            return
        log.info("Moved project folder %s to the Trash", root)
        self.project_deleted.emit()

    def _after_delete(self) -> None:
        """Rebuild the dropdowns from what is now on disk and tell the tabs."""
        try:
            self.refresh()
        except Exception:      # noqa: BLE001
            log.warning("Could not refresh the bar after a delete",
                        exc_info=True)
        self._ctl.notify_changed()

    #: Space above and below the tallest control in the selection row, on top
    #: of the control itself. **Zero**, and measured rather than chosen: with
    #: the location line shown — the state Basti judged as right — the row is
    #: exactly as tall as the tallest mark in it (34 px, the icon buttons), and
    #: the rail's own padding provides all the breathing room there is.
    #:
    #: Six was tried first, from a run of the app that had not been given
    #: main.py's fonts and Fusion style. Unstyled, the same row measures 40, and
    #: building the fix on that number reproduced the very gap it was meant to
    #: remove (Basti: *"with location being edited on the distance on top is
    #: still smaller than with it off"*). Measure the styled app.
    ROW_BREATHING = 0

    def _row_content_height(self) -> int:
        """How tall the selection row needs to be for the controls in it.

        With the location line shown, the column has two things to fit and the
        row ends up at exactly this height. With the line hidden the row is the
        only thing in the column, so it takes all of the bar and centres its
        controls in the slack — which pushes them 5 px further from the masthead
        than they sit with the line on. Basti, beta.142: *"when location being
        edited is on then the distance of the elements in the bar to the
        masthead above it is smaller than with location being edited is off. i
        want this smaller distance as well when location being edited is off and
        the same distance then at the bottom as well."*

        So the row is pinned to what it needs, and the two states differ only by
        the line itself.
        """
        # Only the controls that draw the row's visual band are asked. A label
        # in a QHBoxLayout is given the whole row height, so including labels
        # would measure the slack this method exists to remove.
        band = (self._run_combo, self._type_combo, self._verify_combo,
                self._restore_btn, self._duplicate_btn, self._delete_btn)
        tallest = 0
        for control in band:
            if control is None or not control.isVisibleTo(self):
                continue
            # Its real height, not its hint: these controls are pinned — the
            # marks by setFixedSize, the boxes by #compact_input's max-height —
            # and a QToolButton's hint is ten pixels above what it is drawn at.
            tallest = max(tallest, control.height() or control.sizeHint().height())
        if not tallest:
            return 0
        return tallest + self.ROW_BREATHING

    def showEvent(self, event) -> None:        # noqa: N802
        """Re-measure the boxes the first time the bar is shown.

        The widths are first worked out in ``__init__``, where the widget has
        no stylesheet yet — one reaches a widget at polish, and the app's is
        applied after this window is built. The re-fit did happen, on the
        StyleChange that followed, but that lands during the first pass of the
        event loop, which is to say AFTER the first paint: the Profile run box
        went 147 -> 176 px on screen and the six controls to its right slid
        29 px sideways with it (Basti, beta.142: *"directly after loading it
        seems that the run type combobox is adjusting its width a bit. looks
        like a jump"* — it was its neighbour pushing it).

        ``showEvent`` runs after polish and before the first paint, so the
        numbers are right the first time they are drawn.

        Every later show re-measures too (dup1, beta 9): this class used to
        define ``showEvent`` twice, and the first definition, which re-fitted
        on EVERY show (#130, 2026-07-26, "stays that width" on a later visit),
        was silently replaced by this one, which only fitted once. Both are
        kept: the polish and the pin the first time, the fit every time.
        """
        super().showEvent(event)
        if not getattr(self, "_fitted_on_show", False):
            self._fitted_on_show = True
            self.ensurePolished()
            self._refit()
            self._pin_row_when_alone()
        else:
            self._refit()

    def _refit(self) -> None:
        self._share_the_row(getattr(self, "_last_labels", ()))

    def _pin_row_when_alone(self) -> None:
        """Stop the selection row taking the whole bar when it is alone in it.

        With the location line shown, the column has two things to fit and the
        row settles at exactly the height its controls need. With the line
        hidden the row is the only item, takes the whole bar, and centres its
        controls in the slack — which is why the boxes sat further from the
        masthead with the line off than with it on, and why the space under
        them did not match the space over them.
        """
        needed = self._row_content_height()
        if self._location.isVisible() or needed <= 0:
            self.setMaximumHeight(_QWIDGETSIZE_MAX)
        else:
            self.setMaximumHeight(needed)
        self.updateGeometry()

    def _settings_calibration_allowed(self) -> bool:
        """Whether Preferences offers the Calibration run type.

        Read here as well as being fanned out by MainWindow, because the
        fan-out is deferred to the first pass of the event loop — which is
        after the first paint. The Profile run box is measured against
        "Project calibration" when this is on, so learning it late made the box
        grow from 147 to 176 px on screen and shoved the six controls to its
        right 29 px sideways (Basti, beta.142). Defaults to OFF, which is the
        preference's own default.
        """
        try:
            settings = getattr(self._ctl._fm, "_settings", None)
            if settings is None:
                return False
            return bool(settings.get("calibration_mode", False))
        except Exception:      # noqa: BLE001 — never break the bar over a setting
            return False

    def _settings_show_location(self) -> bool:
        """Whether Preferences says to show the "Location being edited" line.

        Reached through the controller's file manager: the bar has no settings
        of its own, and giving it one would mean changing every place that
        builds a bar. Defaults to showing it — the line is what answers "where
        are my files?", so a lookup that fails must not silently hide it.
        """
        try:
            settings = getattr(self._ctl._fm, "_settings", None)
            if settings is None:
                return True
            return bool(settings.get("show_location_being_edited", True))
        except Exception:      # noqa: BLE001 — never break the bar over a setting
            return True

    def _update_location(self) -> None:
        """Refresh the line under the boxes: the folder of the current
        selection (#130, Knut) or, with no project and no name typed, the
        sentence that says so (4.3.135). It is there or not there by the
        preference ALONE, so no project can change the bar's height."""
        # Asked once for everything the bar decides with it, also at a later
        # resize: every question goes to the disk.
        proj = self._ctl.project_or_none()
        self._has_project = proj is not None
        # Turned off in Preferences → General, the line goes entirely — Knut
        # settled the polarity (#130, 2026-07-31): *"I prefer 'Show the location
        # being edited', enabled shows."* Read here rather than cached, so the
        # bar follows the preference the moment it is changed.
        show = bool(self._settings_show_location())
        self._location.setVisible(show)
        self._pin_row_when_alone()
        # Emptied while it is hidden, so it can never surface a stale path if
        # something shows it again later, and the disk is not asked in vain.
        sections, project, main, outside = (
            self._ctl.location_sections(proj) if show else ([], -1, None, None))
        say = self._no_project_sentences() if show and not sections else []
        self._location.set_location(sections, project, main,
                                    outside, sentence=say)
        self.updateGeometry()

    # ---- rebuild the run + verification lists from the project -----------
    def refresh(self) -> None:
        """Repopulate from the loaded project — call when the project or its
        runs change (e.g. a new run was created)."""
        self._sync_from_controller()

    def _sync_from_controller(self) -> None:
        self._update_location()
        self._syncing = True
        try:
            t = self._ctl.target
            # Hole 7 (State B): with no profile project loaded, grey the
            # selectors and say what to do; a project enables them.
            has_project = self._has_project
            # Two different reasons to go quiet, and they read differently:
            # the tab-lock says "this selection isn't used here", measuring
            # says "not right now". Either disables; measuring explains.
            measuring = bool(self._ctl.is_measuring())
            building = bool(getattr(self, "_build_running", False))
            tab_locked = getattr(self, "_locked", False)
            locked = tab_locked or measuring or building
            # Restore and Delete already explain the measurement lock through
            # their own state(); the boxes and Duplicate had nothing, so they
            # get the same words rather than a second phrasing of them.
            # Three reasons, three sentences. "Not while a measurement is
            # running" is simply false during a chart build, and it is the
            # sentence the person would have read.
            if measuring:
                note = self._measuring_note()
            elif building:
                note = self._building_note()
            else:
                note = self._lock_note()
            for w in (self._run_label, self._run_combo,
                      self._verify_label, self._verify_combo):
                w.setEnabled(has_project and not locked)
            # …but "Run type" stays live with no project open, so a calibration
            # can be started from a clean app (Knut, #130 2026-08-05, ruling on
            # option 2). Calibration is the first step of the work and the one
            # run type that does not use the Profile run box — requiring a
            # profiling chart first in order to reach it had the order of the
            # job backwards. The project is created at Generate from the name
            # field, exactly as a first profiling chart creates it.
            type_live = ((has_project or self._ctl.calibration_allowed)
                         and not locked)
            self._type_label.setEnabled(type_live)
            self._type_combo.setEnabled(type_live)
            # A disabled widget still shows its tooltip, so the explanation is
            # reachable exactly where the user tries to click. The box's own
            # tooltip is put back the moment the bar is live again.
            for w in (self._run_combo, self._type_combo, self._verify_combo):
                if not hasattr(w, "_cq_tip"):
                    w._cq_tip = own_tooltip(w)
                w.setToolTip(note if locked else w._cq_tip)
            # …and the run box goes quiet while Calibration is selected: there
            # is exactly one calibration, so there is nothing to choose. AFTER
            # the loop above, which would otherwise put the general tooltip
            # straight back over this one.
            if self._ctl.target.is_calibration():
                self._run_combo.setEnabled(False)
                if not locked:
                    self._run_combo.setToolTip(self._run_combo_cal_tip)
            # With no project the greyed boxes say what to do as well: the
            # only place left for it when the row has no room, and while a
            # typed name's path stands in the line under the boxes.
            said = self._no_project_sentences()
            if said:
                for w in (self._run_combo, self._type_combo,
                          self._verify_combo):
                    if not w.isEnabled():
                        w.setToolTip(said[0] + "\n\n" + own_tooltip(w))
            # Run dropdown: "Run N (overwrite)" per existing run + "New run".
            self._run_combo.clear()
            is_cal = t.is_calibration()
            if is_cal:
                # ONE CALIBRATION PER PROJECT, so there is no run to pick
                # (#137 A1). The box stays visible and shows what will be
                # worked on, rather than disappearing and moving everything
                # else along the bar.
                #
                # t.profile_run is deliberately NOT written back from here:
                # the user's run selection has to survive the round trip to
                # Calibration and back (#137 R3).
                self._run_combo.addItem(tr("Project calibration"), _CAL)
                self._run_combo.setCurrentIndex(0)
            else:
                # Change Order: "#2 (run 3, overwrite)" while the project
                # has a custom order, and exactly today's label otherwise.
                # A stale order (an older ChromIQ renumbered the runs) is
                # dropped here, and the person told once.
                self._forget_stale_order()
                places = self._ctl.run_positions()
                for rid in self._ctl.run_ids():
                    self._run_combo.addItem(self._run_entry_label(rid, places), rid)
                self._run_combo.addItem(tr("New run"), _NEW)
                self._select_data(self._run_combo, t.profile_run or _NEW)

            # Run type. The third value is offered only while the preference is
            # on; with it off this loop rebuilds the two-value box the app has
            # always had, so nothing about that case changes (#137 E1).
            self._rebuild_type_combo()
            self._select_data(self._type_combo, t.run_type)

            # Verification dropdown (only for verification + when allowed here).
            is_verif = t.is_verification()
            show = self._show_verification and is_verif
            self._verify_label.setVisible(
                show and getattr(self, "_labels_on", True))
            self._verify_combo.setVisible(show)
            # The date box belongs to Verification, but the chart a run was
            # measured with can be restored for EITHER run type (#130, Knut
            # 2026-07-27) — so the button follows the bar, not the date box.
            show_restore = self._show_verification
            self._restore_btn.setVisible(show_restore)
            self._restore_tip.setVisible(show_restore)
            if show_restore:
                enabled, tip = self._ctl.restore_state()
                self._restore_btn.setEnabled(enabled and not locked)
                self._restore_btn.setToolTip(self._icon_tip(
                    self._restore_btn,
                    self._lock_note() if tab_locked else tip))
            # Duplicate follows the same rule as Restore and Delete: shown
            # wherever the bar carries the Verification box, greyed with its
            # own reason. `locked` is a measurement in progress — Knut's point
            # 4: not while one is running.
            self._duplicate_btn.setVisible(show_restore)
            self._duplicate_tip.setVisible(show_restore)
            if show_restore:
                u_enabled, u_tip = self._ctl.duplicate_state()
                self._duplicate_btn.setEnabled(u_enabled and not locked)
                self._duplicate_btn.setToolTip(self._icon_tip(
                    self._duplicate_btn,
                    note if locked else u_tip))
            # The Change Order line under the open Profile run list is there
            # exactly where the button it replaced was usable: wherever the
            # bar carries the Verification box, with two runs or more, not in
            # Calibration and not while a measurement or a build runs.
            self._run_combo.set_order_link(
                show_restore and self._ctl.can_change_order() and not locked)
            # Delete follows the same rule as Restore: shown wherever the bar
            # carries the Verification box, greyed with its own reason.
            self._delete_btn.setVisible(show_restore)
            self._delete_tip.setVisible(show_restore)
            if show_restore:
                d_enabled, d_tip = self._ctl.delete_state()
                self._delete_btn.setEnabled(d_enabled and not locked)
                self._delete_btn.setToolTip(self._icon_tip(
                    self._delete_btn,
                    self._lock_note() if tab_locked else d_tip))
            every_label: list[str] = []
            if show:
                self._verify_combo.clear()
                run_id = t.profile_run
                for vid in self._ctl.verification_ids(run_id):
                    # The date alone. Choosing a date only LOOKS at that
                    # verification (b15 item 9 opens the box on the latest
                    # one), so the entry must not read like a destructive act:
                    # it said "Overwrite <date>" from #130 phase 4, when the
                    # box opened on "New verification" and picking a date was
                    # the deliberate step towards measuring over it. Measuring
                    # over a date that holds readings is still asked about at
                    # Start Measurement, which is where it really happens.
                    label = self._pretty_date(vid)
                    # Both forms this date could show, so the box is sized for
                    # the wider one whichever it currently is.
                    every_label += [label, tr("{when} — no measurement yet").format(
                        when=self._pretty_date(vid))]
                    if not self._ctl.verification_has_measurement(run_id, vid):
                        # Created when a measurement started, but never finished
                        # — say so, so an empty date is not mistaken for a result
                        # (#130, Knut). Its chart can still be restored.
                        label = tr("{when} — no measurement yet").format(
                            when=self._pretty_date(vid))
                    self._verify_combo.addItem(label, vid)
                self._verify_combo.addItem(tr("New verification"), _NEW)
                every_label.append(tr("New verification"))
                self._select_data(self._verify_combo, t.verification_id or _NEW)
            self._share_the_row(every_label)
        finally:
            self._syncing = False

    # ---- user edits → controller -----------------------------------------
    def _on_run_changed(self, _i: int) -> None:
        if self._syncing:
            return
        data = self._run_combo.currentData()
        if data == _CAL:
            # THE ONE THING THAT MUST NEVER HAPPEN (#137 R3): writing the
            # calibration sentinel into profile_run would destroy the run the
            # user had selected, and they would come back from Calibration to
            # the wrong one. The box is disabled while Calibration is selected,
            # so this is belt and braces — but it is the failure that would be
            # silent and would cost work, so it is guarded rather than assumed.
            return
        self._ctl.set_profile_run("" if data == _NEW else str(data))

    def _rebuild_type_combo(self) -> None:
        """Repopulate "Run type", with Calibration only while it is allowed.

        Rebuilt rather than shown/hidden because a QComboBox cannot hide one
        item; and rebuilt in place (signals blocked by the caller's _syncing
        guard) so no spurious selection change escapes to the tabs.
        """
        # Calibration first, because it comes first in the work: you calibrate
        # the printer, then you profile it, then you verify the profile. The
        # list reads as the order of the job rather than as the order the
        # features were built (Basti, beta.142). It is not the default — that
        # is still Profiling, set by the controller, because most sessions are
        # profiling sessions and a calibration is an occasional thing.
        want = []
        if self._ctl.calibration_allowed:
            want.append((tr("Calibration"), RUN_TYPE_CALIBRATION))
        want += [(tr("Profiling"), RUN_TYPE_PROFILING),
                 (tr("Verification"), RUN_TYPE_VERIFICATION)]
        have = [(self._type_combo.itemText(i), self._type_combo.itemData(i))
                for i in range(self._type_combo.count())]
        if have == want:
            return
        self._type_combo.clear()
        for label, data in want:
            self._type_combo.addItem(label, data)
        # The items are new objects, so the greyed state has to be put back.
        self._apply_verification_item_state()

    def set_calibration_allowed(self, allowed: bool) -> None:
        """Follow Preferences → Calibration options (#137).

        Called by MainWindow's existing fan-out, so the bar changes at exactly
        the same moment the tabs do.
        """
        if bool(allowed) != self._ctl.calibration_allowed:
            # The option adds an entry to two boxes. A box never shrinks by
            # itself (`_fit_box`), so without the entry it kept its room until
            # ChromIQ was started again.
            for box in (self._run_combo, self._type_combo):
                box._cq_floor = 0
        self._ctl.set_calibration_allowed(allowed)
        self.refresh()

    def _on_type_changed(self, _i: int) -> None:
        if self._syncing:
            return
        self._ctl.set_run_type(str(self._type_combo.currentData()))

    def _on_verify_changed(self, _i: int) -> None:
        if self._syncing:
            return
        data = self._verify_combo.currentData()
        self._ctl.set_verification_id("" if data == _NEW else str(data))

    # ---- helpers ----------------------------------------------------------
    @staticmethod
    def _select_data(combo: NoScrollComboBox, data) -> None:
        idx = combo.findData(data)
        combo.setCurrentIndex(idx if idx >= 0 else max(0, combo.count() - 1))

    @classmethod
    def _run_entry_label(cls, run_id: str, places: "dict[str, int]") -> str:
        """One run's entry: "#2 (run 3, overwrite)" while the project has a
        custom order (*places*), "Run 3 (overwrite)" as always otherwise."""
        if run_id in places:
            n = run_id[3:] if run_id.startswith("run") else run_id
            return tr("#{pos} (run {n}, overwrite)").format(
                pos=places[run_id], n=n)
        return tr("{run} (overwrite)").format(run=cls._pretty_run(run_id))

    def _forget_stale_order(self) -> None:
        """A custom order that no longer fits the runs is dropped, and the
        person told ONCE (§M M-RUN-ORDER-RESET): the bar is refreshed often,
        and the project forgets the order on the first call."""
        proj = self._ctl.project_or_none()
        if proj is None:
            return
        try:
            dropped = proj.forget_stale_run_order()
        except Exception:      # noqa: BLE001 — display only
            log.warning("could not check the run order", exc_info=True)
            return
        if dropped:
            from PyQt6.QtCore import QTimer
            QTimer.singleShot(0, self._say_order_was_reset)

    def _say_order_was_reset(self) -> None:
        import workflow.measurement_messages as M
        title, body = M.CATALOGUE["M-RUN-ORDER-RESET"].render()
        self._show_message(title, body)

    def _show_message(self, title: str, body: str) -> None:
        """A headline-first window with OK, as the Delete windows are."""
        from PyQt6.QtWidgets import QMessageBox
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.NoIcon)
        box.setWindowTitle(title)
        box.setText(title + "\n\n" + body)
        box.addButton(tr("OK"), QMessageBox.ButtonRole.AcceptRole)
        from ui.widgets import keep_message_box_inside_the_work_area, \
            widen_message_box
        widen_message_box(box)
        keep_message_box_inside_the_work_area(box, widen_when_it_fits=False)
        box.exec()

    # ---- Change Order (Knut, 2026-11-30) ---------------------------------
    def _on_change_order_clicked(self) -> None:
        """Open the Change Order window; Apply stores the order.

        NOT a change of target: the selection, the per-target settings and
        the tabs are untouched, so no ``changed`` is emitted, only this
        bar and its siblings are refreshed (the project's file has one key
        more or less). Cancel writes nothing."""
        proj = self._ctl.project_or_none()
        if proj is None or not self._ctl.can_change_order() \
                or self._ctl.is_measuring():
            return
        from ui.dialogs.run_order_dialog import RunOrderDialog
        dlg = RunOrderDialog(self._ctl.run_ids(),
                             description_for=self._ctl.run_description,
                             selected=self._ctl.target.profile_run,
                             parent=self.window(), accent=self._accent)
        self._order_dialog = dlg
        try:
            if dlg.exec() != dlg.DialogCode.Accepted:
                log.info("Change Order: cancelled, nothing written")
                return
            ids = dlg.result_ids()
        finally:
            self._order_dialog = None
        try:
            proj.set_run_order(ids)
        except (OSError, ValueError) as exc:
            log.warning("Change Order could not be saved: %s", exc)
            import workflow.measurement_messages as M
            title, body = M.CATALOGUE["M-RUN-ORDER-NOT-SAVED"].render(
                reason=getattr(exc, "strerror", None) or str(exc))
            self._show_message(title, body)
            return
        log.info("Change Order: runs are now listed as %s", ", ".join(ids))
        self._ctl.notify_run_order_changed()

    @staticmethod
    def _pretty_run(run_id: str) -> str:
        # "run1" → "Run 1"
        n = run_id[3:] if run_id.startswith("run") else run_id
        return tr("Run {n}").format(n=n)

    @staticmethod
    def _pretty_date(vid: str) -> str:
        # One formatter for the dropdown and for every message that names a
        # verification date, so they can never drift apart.
        from core.measurement_target import pretty_verification_date
        return pretty_verification_date(vid)
