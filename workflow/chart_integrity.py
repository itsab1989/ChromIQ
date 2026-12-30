"""What replacing a chart would cost the run it lives in.

Specification §4 and §4a — ``docs/design/unified_measurement_management.md``.
The decision half only: it answers *"is there something here to lose, and
what"*, so every row of §4 and §4a is testable without a window.

**The premise.** A `.ti3` describes one chart, and a profile describes one
`.ti3`. Change the chart and the set stops belonging together — the same
problem §5 has from the other end.

**Why the chart definition is imported rather than written again.**
``workflow/chart_slot.py`` is what Restore Used Chart compares and copies. A
second opinion here would mean a warning that talks about files a restore does
not touch, or silence about files it does.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path

from core.logger import get_logger
from workflow.chart_slot import has_layout_recipe, slot_for_run
from workflow.measurement_state import Ti3State, classify

log = get_logger(__name__)


class Blast(Enum):
    """How far replacing the chart reaches — §4's table, one row each."""

    #: Nothing on disk depends on the chart.
    NONE = "none"
    #: A measurement, and possibly a profile, would stop matching.
    RUN = "run"
    #: …and the run's dated verification measurements lose the profile they
    #: were made through. §4's W4 — "the widest blast radius of the three".
    RUN_AND_HISTORY = "run_and_history"
    #: Replacing the *verification* chart under dated verification
    #: measurements. §4's W5 — the same shape, one level down.
    VERIFY_HISTORY = "verify_history"


@dataclass(frozen=True)
class ChartCost:
    """What §4 says about replacing this chart, and the numbers its message
    needs. Everything is a count or a name; no sentence is built here."""

    blast: Blast = Blast.NONE
    #: Readings in the measurement that would stop matching, if there is one.
    readings: int = 0
    #: True when that measurement covers the whole chart (§5's COMPLETE).
    complete: bool = False
    #: A measurement file is present, whatever state it is in.
    has_measurement: bool = False
    #: A profile built from that measurement is present.
    has_profile: bool = False
    #: Dated verification measurements with readings in them.
    verifications: int = 0
    #: Page images that exist now.
    pages: int = 0
    #: False for §4a rows 3 and 5 — there is no `.channels.json`, so ChromIQ
    #: cannot redraw the pages and the printed sheets are the only copy.
    can_redraw_pages: bool = True
    #: Which of Duplicate's four requirements are absent, by name. Non-empty →
    #: the message must not recommend Duplicate (M-DUPLICATE-BLOCKED).
    duplicate_blocked_by: "list[str]" = field(default_factory=list)
    reason: str = ""
    #: Pages of an i1iO chart of several pages imported so far, while the
    #: run has no measurement yet (the i1iO Beta, `Run.i1io_pages_dir`), and
    #: the chart's page count. Readings of real sheets, archived with the
    #: chart they belong to, so a new chart must say so.
    imported_pages: int = 0
    chart_pages: int = 0

    @property
    def warn(self) -> bool:
        return self.blast is not Blast.NONE

    @property
    def can_duplicate(self) -> bool:
        return not self.duplicate_blocked_by

    @property
    def pages_are_the_only_copy(self) -> bool:
        """§4a row 5 — page images that cannot be redrawn from anything."""
        return self.pages > 0 and not self.can_redraw_pages


def _attr(run, name):
    """*run*.*name*, or None. ``getattr`` with a default only swallows
    AttributeError, and a Run backed by a vanished folder can raise OSError."""
    try:
        return getattr(run, name, None)
    except Exception:      # noqa: BLE001
        return None


def _exists(path) -> bool:
    try:
        return path.exists()
    except Exception:      # noqa: BLE001
        return False


def _profile_exists(run) -> bool:
    """The run's profile, however this object spells it.

    ``built_profile_icc()`` is the real name and prefers ``merged.icc``; the
    plain ``profile_icc`` is the fallback so a partial stand-in for a Run — or
    a future one — still gets an honest answer instead of a silent no.
    """
    for attr in ("built_profile_icc", "profile_icc"):
        try:
            value = getattr(run, attr)
            path = value() if callable(value) else value
            return path.exists()
        except Exception:      # noqa: BLE001
            continue
    return False


def _bw_profile_exists(run) -> bool:
    """A black and white profile (`Run.greyscale_files`): not the run's
    profile, but as much lost with the chart as one."""
    try:
        return run.has_greyscale
    except Exception:      # noqa: BLE001 - a partial stand-in for a Run
        return False


def _measurement_created(ti3) -> "datetime | None":
    """The ``CREATED`` moment of the measurement *ti3*, local and naive, or
    None when it is absent or has no time of day.

    chartread (ArgyllCMS's and ChromIQ's own reader, ``native/chartread_helper/
    chromiq_chartread.c``) stamps it with the current time each time it
    WRITES the file, a resumed or refined read included, so it says when this
    version of the measurement came to be. Only the header is searched.
    """
    import re

    from core.cgats_date import parse_created_datetime
    from core.text_io import read_text
    try:
        head = read_text(ti3, lenient=True)
    except OSError:
        return None
    head = head.split("BEGIN_DATA", 1)[0]
    m = re.search(r'^\s*CREATED\s+"?(.*?)"?\s*$', head, re.MULTILINE)
    return parse_created_datetime(m.group(1)) if m else None


def _profile_path(run) -> "Path | None":
    """The run's profile file as :func:`_profile_exists` finds it, or None."""
    for attr in ("built_profile_icc", "profile_icc"):
        try:
            value = getattr(run, attr)
            path = value() if callable(value) else value
            return path if path.exists() else None
        except Exception:      # noqa: BLE001
            continue
    return None


def profile_built_from_measurement(ti3) -> bool:
    """Whether a profile built from the measurement *ti3* is present (§5).

    Asked when a FINISHED measurement is about to be replaced, to choose
    between M-REPLACE-COMPLETE (the run's profile was built from it and will
    stop matching) and M-REPLACE-COMPLETE-NO-PROFILE (there is no such
    profile). Basti, 2026-12-18, after M-REPLACE-COMPLETE spoke of "this
    run's profile" on a run that had none.

    **Which profile.** No new notion of "the run's profile": the one
    :func:`_profile_exists` finds (``built_profile_icc()``, what
    :class:`ChartCost` reports as ``has_profile``, and what the Measure tab's
    refinement and verification guards ask). Where no run owns the file:

    * a dated verification (``verifications/``) and a calibration (``cal/``)
      are never built into a profile, so the answer is no;
    * a chart outside a project: the ``.icc`` (or ``.icm``) colprof writes
      beside ``<name>.ti3``, the same pairing :attr:`Run.profile_icc` uses.

    **Built from THIS measurement** (independent review, 2026-12-18). A profile left
    from an earlier measurement does not count: after a re-measure (the old
    ``.ti3`` goes to ``old/``, the ``.icc`` stays) or a resume or refinement
    after the build, the profile was built from a measurement that is no
    longer this one. The test is the one ``workflow.verification_profile_match``
    already uses: the ICC header's creation time
    (:func:`~workflow.verification_profile_match.profile_created`, written in
    UTC by ArgyllCMS and by the profile engine, read back as local time) and
    the ``.ti3``'s ``CREATED`` (local time, rewritten by chartread at every
    save). The profile counts when it was made at or after that moment.

    **When either date cannot be read** (an imported file dated without a
    time, a header with no date) the profile counts, which is the text the
    window showed before this change. Of the two possible mistakes that one is
    the smaller: wrongly saying "this run's profile was built from that
    measurement" only adds a reminder to build again, while wrongly leaving it
    out hides the one consequence the user would not think of.

    Never raises: it picks a text, and an unreadable folder answers no.
    """
    from core.file_manager import (VERIFICATIONS_DIRNAME, Run,
                                   is_greyscale_icc, profile_file)
    from workflow.verification_profile_match import profile_created
    try:
        ti3 = Path(ti3)
        parent = ti3.parent
        if VERIFICATIONS_DIRNAME in (parent.name, parent.parent.name):
            return False
        if parent.name == "cal":
            return False
        if parent.parent.name == "runs":
            run = Run.for_dir(parent)
            if _bw_profile_exists(run):
                from workflow.bw_mode.profile import load
                bw = load(run.dir)
                return bw is not None and not bw.stale
            icc = _profile_path(run)
        else:
            icc = profile_file(ti3.with_suffix(".icc"), ti3.with_suffix(".icm"))
            icc = (icc if icc.exists() and not is_greyscale_icc(icc)
                   else None)
        if icc is None:
            return False
        made = profile_created(icc)
        measured = _measurement_created(ti3)
        if made is None or measured is None:
            return True
        return made >= measured
    except Exception:      # noqa: BLE001 - a text choice, never a crash
        log.debug("could not tell whether %s has a profile", ti3,
                  exc_info=True)
        return False


def _pages(files) -> int:
    return sum(1 for p in files if p.suffix.lower() in (".tif", ".tiff"))


def _missing_for_duplicate(run) -> "list[str]":
    """Duplicate's requirement, §4a row 6 — reused so a message never
    recommends a control the user would find greyed out."""
    from workflow.profile_rebuild_guard import DUPLICATE_REQUIRES

    missing = []
    for attr, label in DUPLICATE_REQUIRES:
        try:
            if not getattr(run, attr).exists():
                missing.append(label)
        except Exception:      # noqa: BLE001
            missing.append(label)
    try:
        if not run.chart_tiffs():
            missing.append("at least one printed page (.tif)")
    except Exception:      # noqa: BLE001
        pass
    return missing


def _dated_verifications(run) -> int:
    try:
        return sum(1 for v in run.verifications() if v.exists())
    except Exception:      # noqa: BLE001
        return 0


def _imported_pages(run) -> "tuple[int, int]":
    """(pages of an i1iO chart of several pages imported so far, the chart's
    pages): only while the run holds no measurement, and only where the
    folder exists, which only the i1iO Beta's import makes."""
    try:
        d = run.i1io_pages_dir
        if not d.is_dir() or run.measurement_ti3.exists():
            return 0, 0
        n = sum(1 for _ in d.glob("page*.ti3"))
        if not n:
            return 0, 0
        from workflow.i1io.pages import page_count
        return n, page_count(run.chart_ti2)
    except Exception:      # noqa: BLE001 - a warning, never a crash
        return 0, 0


def assess_profiling_chart(run) -> ChartCost:
    """§4's table for replacing the **profiling** chart of *run*.

    *run* may be ``None`` — Generate Chart also works with no project open, and
    that case has nothing on disk to strand.
    """
    if run is None:
        return ChartCost(reason="no run — nothing on disk to lose")
    try:
        files = slot_for_run(run).live_files()
    except Exception:      # noqa: BLE001 — a warning, never a crash
        log.warning("could not read the chart of %s", run, exc_info=True)
        files = []

    # Each of the three is asked for on its own. A run whose measurement cannot
    # be read must still be warned about for the profile it holds, and the
    # other way round — one unreadable file is not a reason to fall silent
    # about everything else.
    ti3 = _attr(run, "measurement_ti3")
    has_measurement = bool(ti3 is not None and _exists(ti3))
    facts = None
    if has_measurement:
        try:
            facts = classify(ti3, _attr(run, "chart_ti2"))
        except Exception:      # noqa: BLE001
            log.warning("could not read the measurement of %s", run,
                        exc_info=True)
    has_profile = _profile_exists(run) or _bw_profile_exists(run)

    readings = 0
    complete = False
    if facts is not None and facts.state in (Ti3State.PARTIAL,
                                             Ti3State.COMPLETE,
                                             Ti3State.MISMATCHED):
        readings = facts.held or 0
        complete = facts.state is Ti3State.COMPLETE

    verifications = _dated_verifications(run)
    imported, chart_pages = _imported_pages(run)
    if not has_measurement and not has_profile and verifications == 0 \
            and not imported:
        # §4 rows 1 and 2, and §4a rows 1, 2, 7 and 8: a chart with nothing
        # under it, a patch list, a stray image, nothing at all. Regenerating
        # costs a reprint, and the user is the one who asked for a new chart.
        return ChartCost(reason="nothing has been measured in this run")

    # Note that the test above asks whether the measurement FILE is there, not
    # whether it could be read. A file holding no usable readings is still
    # something this run holds and something the archive would move, and going
    # quiet about it is precisely Knut's #131 complaint. Its state only decides
    # whether the message can put a number on it.

    # Note what does NOT appear above: whether the run still holds a complete
    # chart. It was tempting to stay silent without a `.ti1` and `.ti2` — but
    # the loss this warning is about is the *measurement*, and a run can hold
    # one while its chart files are incomplete. Staying quiet there is exactly
    # Knut's #131 complaint, where a measurement was archived without a word.
    # Chart completeness only decides whether the pages can be drawn again.

    blast = Blast.RUN_AND_HISTORY if verifications else Blast.RUN
    return ChartCost(
        blast=blast,
        readings=readings, complete=complete, has_measurement=has_measurement,
        has_profile=has_profile,
        verifications=verifications,
        pages=_pages(files), can_redraw_pages=has_layout_recipe(files),
        duplicate_blocked_by=_missing_for_duplicate(run),
        imported_pages=imported, chart_pages=chart_pages,
        reason="work in this run was made with the chart being replaced")


def assess_verification_chart(run) -> ChartCost:
    """§4's W5 — replacing the **verification** chart of *run*.

    One level down and a different loss: no measurement in the run stops
    matching, but the dated verification measurements lose the chart they were
    readings *of*.
    """
    if run is None:
        return ChartCost(reason="no run — nothing on disk to lose")
    try:
        if not run.has_verify_chart():
            return ChartCost(reason="no verification chart to replace")
        n = _dated_verifications(run)
    except Exception:      # noqa: BLE001
        log.warning("could not read the verification chart", exc_info=True)
        return ChartCost(reason="the verification chart could not be read")

    if not n:
        return ChartCost(
            reason="a verification chart with no measurements is just a chart")

    try:
        files = [p for p in run.verifications_dir.iterdir()
                 if p.is_file() and not p.name.startswith(".")]
    except Exception:      # noqa: BLE001
        files = []
    return ChartCost(
        blast=Blast.VERIFY_HISTORY,
        verifications=n,
        pages=_pages(files), can_redraw_pages=has_layout_recipe(files),
        duplicate_blocked_by=_missing_for_duplicate(run),
        reason="the run's verification measurements were made with this chart")
