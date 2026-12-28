"""Runs profcheck and parses its output for quality assessment."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Callable

from PyQt6.QtCore import QThread, pyqtSignal

from core.i18n import tr
from core.logger import get_logger
from core.strip_utils import letter_to_idx
from core.text_io import read_text

if TYPE_CHECKING:
    from core.argyll_runner import ArgyllRunner

log = get_logger(__name__)

_SUMMARY_RE   = re.compile(r"max\.\s*=\s*([\d.]+).*?avg\.\s*=\s*([\d.]+)", re.IGNORECASE)
#: "[ΔE] <SAMPLE_ID> @ <SAMPLE_LOC>:", or "[ΔE] <SAMPLE_ID>:" for a file
#: without locations (profcheck.c 1189). Groups: ΔE, id, location or None.
_PATCH_RE     = re.compile(r"^\s*\[([\d.]+)\]\s+([^\s:]+)(?:\s+@\s+([^:\n]*?[^\s:]))?:",
                           re.MULTILINE)
_STRIP_LETTER = re.compile(r"^([A-Za-z]+)")


# Structured error / warning patterns for profcheck (Argyll 3.5.0
# spectro/profile/profcheck.c). Many error()s are per-field "Input file
# doesn't contain field X" variants — we collapse them into a single
# pattern below.
_PROFCHECK_ERROR_PATTERNS: list[tuple[re.Pattern[str], str, str]] = [
    # L307 / L353 — wrong illuminant for the measurement reference type
    (re.compile(r"(?:Target|CIE) illuminant '([^']+)' is wrong measurement type"),
     "illum_type",
     "The illuminant '{0}' isn't compatible with the reference data in the "
     ".ti3 file. Change or clear the illuminant in the Check & Refine "
     "options."),
    # L433
    (re.compile(r"CGATS file read error on '([^']+)'\s*:\s*(.+)$"),
     "ti3_read",
     "The measurement file ({0}) could not be read.\n\nArgyll reported: {1}"),
    # L501
    (re.compile(r"Input file '([^']+)' doesn't contain keyword COLOR_REPS"),
     "ti3_no_color_reps",
     "The file '{0}' isn't a measured .ti3 file — it's missing the "
     "COLOR_REPS keyword. Did you pick a chart definition (.ti1/.ti2) "
     "instead?"),
    # L578
    (re.compile(r"Device input file '([^']+)' has unhandled color representation '([^']+)'"),
     "unhandled_colorrep",
     "profcheck doesn't know how to handle the colour representation '{1}' "
     "in '{0}'. Use a chart in RGB, CMYK or another standard colour space."),
    # L583
    (re.compile(r"Input file '([^']+)' has no sets of data"),
     "ti3_empty",
     "The measurement file '{0}' contains no data sets. Re-measure the chart."),
    # L608-655 — all "Input file 'X' doesn't contain field Y" / "field Y is wrong type"
    (re.compile(r"Input file(?: '([^']+)')? (?:doesn't contain field|field) (\S+)(?: is wrong type)?"),
     "field_missing",
     "The measurement file is missing or has the wrong type for a required "
     "field ({1}). Re-measure the chart, or check the .ti3 wasn't edited."),
]

_PROFCHECK_WARNING_PATTERNS: list[tuple[re.Pattern[str], str, str]] = [
    # L465
    (re.compile(r"-i illuminant ignored for emissive reference type"),
     "illum_ignored_emissive",
     "Illuminant setting was ignored — this measurement was made in emissive mode."),
    # L468
    (re.compile(r"-f FWA compensation ignored for emissive reference type"),
     "fwa_ignored_emissive",
     "FWA compensation was ignored — this measurement was made in emissive mode."),
]

REFINE_DE_THRESHOLD          = 2.0   # flag a strip if any single patch exceeds this ΔE

# The start-over rule and the choice of strips moved to workflow/refine_plan.py
# with the Check & Refine redesign Knut approved (#182 5963903650): start over
# is advised only above half of ALL patches, and the strip-count rule ("more
# than three quarters of the strips") is gone.


@dataclass
class ProfcheckParams:
    ti3_path: Path
    icc_path: Path
    #: The M0/M1/M2 Beta: the SAME readings under the condition the profile
    #: was built from, which profcheck reads instead of ``ti3_path``; reports
    #: and names stay on ``ti3_path``. None = today.
    readings_from: "Path | None" = None
    de_formula: str = ""          # "" = CIE76,  "-c" = CIE94,  "-k" = CIEDE2000
    intent: str = "a"              # "a" = absolute (default),  "r" = relative
    sort: bool = True
    verbosity: str = "2"          # "1" = summary only,  "2" = per-patch
    fwa_enabled: bool = False
    fwa_illum: str = "D50"
    illum: str = "D50"
    observer: str = "1931_2"
    prune_enabled: bool = False
    prune_value: float = 3.0
    x3dom: bool = False


@dataclass
class ProfcheckResult:
    avg_de: float | None = None
    peak_de: float | None = None
    patch_errors: list[tuple[str, float]] = field(default_factory=list)
    #: (SAMPLE_ID, SAMPLE_LOC or "", ΔE) per line, in profcheck's order
    patch_rows: list[tuple[str, str, float]] = field(default_factory=list)
    raw_log: str = ""


def _ti3_device_channels(ti3_path: Path) -> int:
    """Number of device channels from the .ti3 COLOR_REP (0 if unreadable)."""
    try:
        head = read_text(Path(ti3_path), lenient=True)[:8000]
    except OSError:
        return 0
    m = re.search(r'^COLOR_REP\s+"([^"]+)"', head, re.M)
    return len(m.group(1).split("_")[0]) if m else 0


class _NChannelWorker(QThread):
    """Runs the Python +N accuracy check off the UI thread, streaming
    profcheck-format lines."""
    line = pyqtSignal(str)
    done = pyqtSignal(int)

    def __init__(self, params: "ProfcheckParams", bin_dir: Path, parent=None):
        super().__init__(parent)
        # numpy's OpenBLAS needs more than a QThread's 512 KiB (Knut #182
        # 5956290893: Bus error in numpy.linalg.solve). core/thread_stack.py
        from core.thread_stack import roomy
        roomy(self)
        self._params = params
        self._bin_dir = bin_dir

    def run(self) -> None:                       # noqa: D102 — QThread worker
        from workflow.profcheck_nchannel import (NChannelCheckError,
                                                 run_check)
        p = self._params
        try:
            lines = run_check(
                p.readings_from or p.ti3_path, p.icc_path, bin_dir=self._bin_dir,
                de_formula=p.de_formula, intent=p.intent, sort=p.sort,
                verbosity=p.verbosity, illum=p.illum, observer=p.observer,
                fwa=p.fwa_enabled, fwa_illum=p.fwa_illum)
        except NChannelCheckError as exc:
            self.line.emit(tr("[ERROR] {msg}").format(msg=exc))
            self.done.emit(1)
            return
        for ln in lines:
            self.line.emit(ln)
        self.done.emit(0)


class ProfcheckRunner:
    def __init__(self, runner: "ArgyllRunner") -> None:
        self._runner   = runner
        self._last_log = ""
        self._matched_errors: list[tuple[str, str]] = []
        self._matched_warnings: list[tuple[str, str]] = []
        self._nchan_worker: _NChannelWorker | None = None
        #: The command the last `run` started, for the saved report
        #: (issue 217: a report records the settings its check used).
        self.last_command: str = ""

    def run(
        self,
        params: ProfcheckParams,
        on_line: Callable[[str], None],
        on_finish: Callable[[int], None],
    ) -> None:
        self._last_log = ""
        self._matched_errors = []
        self._matched_warnings = []
        self.last_command = ""
        from workflow.cal_repair import repair_embedded_cal
        repair_embedded_cal(params.ti3_path)

        def _accumulate(line: str) -> None:
            self._last_log += line + "\n"
            self._scan_line(line)
            on_line(line)

        # THE FWA GATE (`workflow.fwa_gate`): -f on a measurement it refuses
        # is left out with a line in the log, whichever door the switch came
        # through. Before the N-channel route, so that is covered too. The
        # Check & Refine tab normally drops it first and greys the option.
        from workflow.fwa_gate import without_refused_fwa
        params, refusal = without_refused_fwa(params)
        if refusal is not None:
            log.info("profcheck: -f left out for %s (FWA gate: %s)",
                     params.ti3_path, refusal.kind)
            on_line(refusal.log_line)

        # >4-ink profiles: stock profcheck refuses the colourspace, so run the
        # Python N-channel check (icclu forward lookup + ΔE) — same output
        # format, so all downstream parsing / grading / refine-strip flagging
        # works unchanged. Spectral options (FWA / illuminant / observer) are
        # honoured: `profcheck_nchannel.run_check` recomputes the patch
        # colours from the spectra with spec2cie when they are not the
        # defaults.
        if _ti3_device_channels(params.ti3_path) > 4:
            bin_dir = Path(self._runner._settings.get(
                "argyll_bin_path", "/Applications/Argyll/bin"))
            log.info("profcheck (N-channel): %s vs %s",
                     params.ti3_path.name, params.icc_path.name)
            self._nchan_worker = w = _NChannelWorker(params, bin_dir)
            w.line.connect(_accumulate)

            def _finished(code: int) -> None:
                self._nchan_worker = None
                on_finish(code)

            w.done.connect(_finished)
            w.finished.connect(w.deleteLater)
            w.start()
            return

        args = self._build_args(params)
        cwd  = params.ti3_path.parent
        # file NAMES only: a report is a file people send to others
        self.last_command = "Command: profcheck " + " ".join(
            args[:-2] + [Path(a).name for a in args[-2:]])
        log.info("profcheck: %s  [cwd=%s]", " ".join(args), cwd)
        self._runner.run(
            "profcheck",
            args,
            cwd,
            on_line=_accumulate,
            on_finish=on_finish,
        )

    def _scan_line(self, line: str) -> None:
        for pattern, key, fmt in _PROFCHECK_ERROR_PATTERNS:
            m = pattern.search(line)
            if m:
                groups = tuple(g or "" for g in m.groups())
                self._matched_errors.append((key, fmt.format(*groups)))
        for pattern, key, fmt in _PROFCHECK_WARNING_PATTERNS:
            m = pattern.search(line)
            if m:
                self._matched_warnings.append((key, fmt.format(*m.groups())))

    def primary_failure(self) -> tuple[str, str] | None:
        return self._matched_errors[0] if self._matched_errors else None

    def captured_warnings(self) -> list[tuple[str, str]]:
        return list(self._matched_warnings)

    @property
    def last_log(self) -> str:
        return self._last_log

    def parse_results(self, log_text: str = "") -> ProfcheckResult:
        from workflow.refine_plan import mend_split_lines
        text = log_text or self._last_log
        result = ProfcheckResult(raw_log=text)
        # A line the capture cut in two is put back first, or its patch is
        # lost to every figure below (Knut's run2, B26; see mend_split_lines).
        text = mend_split_lines(text)

        m = _SUMMARY_RE.search(text)
        if m:
            result.peak_de = float(m.group(1))
            result.avg_de  = float(m.group(2))

        # One entry per line profcheck printed, never merged by location
        # (#211: a converted measurement can file four pages' patches under
        # the same A1 … T21). A reading without a location is named by its
        # SAMPLE_ID, as profcheck names it.
        for m in _PATCH_RE.finditer(text):
            de_val   = float(m.group(1))
            loc = m.group(3) or ""
            result.patch_errors.append((loc or m.group(2), de_val))
            result.patch_rows.append((m.group(2), loc, de_val))

        return result

    # ------------------------------------------------------------------

    def _build_args(self, p: ProfcheckParams) -> list[str]:
        args: list[str] = [f"-v{p.verbosity}"]
        if p.de_formula:
            args.append(p.de_formula)
        if p.intent and p.intent != "a":
            args += ["-I", p.intent]
        if p.sort:
            args.append("-s")
        if p.fwa_enabled:
            args.append(f"-f{p.fwa_illum}" if p.fwa_illum else "-f")
        if p.illum and p.illum != "D50":
            args += ["-i", p.illum]
        if p.observer and p.observer != "1931_2":
            args += ["-o", p.observer]
        if p.prune_enabled:
            args += ["-P", f"{p.prune_value:.2f}"]
        if p.x3dom:
            args.append("-w")
        args.append(str(p.readings_from or p.ti3_path))
        args.append(str(p.icc_path))
        return args


# ---------------------------------------------------------------------------
# Quality assessment helpers
# ---------------------------------------------------------------------------

def _grade_from_value(value: float, thresholds: tuple[float, float, float]) -> int:
    """Return 0=Excellent, 1=Good, 2=Acceptable, 3=Needs Work."""
    t1, t2, t3 = thresholds
    if value < t1:
        return 0
    if value < t2:
        return 1
    if value < t3:
        return 2
    return 3


_GRADE_LABELS    = ("Excellent", "Good", "Acceptable", "Needs Work")
_AVG_THRESHOLDS  = (1.0, 2.0, 4.0)
_PEAK_THRESHOLDS = (3.0, 5.0, 8.0)


def quality_grade(avg_de: float | None, peak_de: float | None) -> str:
    if avg_de is None:
        return "Unknown"
    avg_rank  = _grade_from_value(avg_de, _AVG_THRESHOLDS)
    peak_rank = _grade_from_value(peak_de, _PEAK_THRESHOLDS) if peak_de is not None else 0
    return _GRADE_LABELS[max(avg_rank, peak_rank)]


def grade_display(grade: str) -> str:
    """Translated display form of a quality grade (grades stay English
    internally — they are dict keys and comparison values)."""
    return {
        "Excellent": tr("Excellent"),
        "Good": tr("Good"),
        "Acceptable": tr("Acceptable"),
        "Needs Work": tr("Needs Work"),
        "Unknown": tr("Unknown"),
    }.get(grade, grade)


def quality_explanation(avg_de: float | None, peak_de: float | None) -> str:
    if avg_de is None:
        return tr(
            "profcheck did not return summary statistics. "
            "Make sure the .ti3 and .icc files match and that "
            "per-patch verbosity is enabled."
        )

    avg_rank  = _grade_from_value(avg_de, _AVG_THRESHOLDS)
    peak_rank = _grade_from_value(peak_de, _PEAK_THRESHOLDS) if peak_de is not None else 0
    limiting  = "peak" if peak_rank > avg_rank else "avg"

    lines: list[str] = []
    lines.append(
        tr("Average \u0394E: {avg:.2f}  |  Peak \u0394E: {peak:.2f}").format(avg=avg_de, peak=peak_de)
        if peak_de is not None else tr("Average \u0394E: {avg:.2f}").format(avg=avg_de)
    )

    overall_rank = max(avg_rank, peak_rank)
    if overall_rank == 0:
        lines.append(tr(
            "Your profile is excellent. Both average and peak colour errors are very low — "
            "typical for a well-measured printer/paper combination."
        ))
    elif overall_rank == 1:
        if limiting == "peak":
            lines.append(tr(
                "Your profile is good overall (average \u0394E {avg:.2f}), but one or more "
                "individual patches have higher errors (peak \u0394E {peak:.2f}). "
                "Most colours will reproduce accurately; the outlier patches may cause "
                "subtle shifts in specific colours."
            ).format(avg=avg_de, peak=peak_de))
        else:
            lines.append(tr(
                "Your profile is good. Most colours will reproduce accurately. "
                "Small errors may be visible only in critical colour-matching situations."
            ))
    elif overall_rank == 2:
        if limiting == "peak":
            lines.append(tr(
                "Your profile's average accuracy is reasonable (\u0394E {avg:.2f}), but "
                "there are individual patches with significant errors (peak \u0394E {peak:.2f}). "
                "These outliers will likely cause noticeable colour shifts in specific areas. "
                "Re-measuring the flagged strips can help."
            ).format(avg=avg_de, peak=peak_de))
        else:
            lines.append(tr(
                "Your profile is acceptable but has room for improvement. "
                "Some colours may look slightly off in prints. "
                "Re-measuring the strips with the highest error can help."
            ))
    else:
        if limiting == "peak":
            avg_label = grade_display(_GRADE_LABELS[avg_rank]).lower()
            lines.append(tr(
                "Your average colour accuracy is {avg_label} (\u0394E {avg:.2f}), but "
                "one or more individual patches have very high errors (peak \u0394E {peak:.2f}). "
                "These outliers will cause clearly visible colour shifts in specific areas. "
                "Re-measuring the worst strips — or re-printing and measuring "
                "a fresh chart — is strongly recommended."
            ).format(avg_label=avg_label, avg=avg_de, peak=peak_de))
        else:
            lines.append(tr(
                "Your profile needs work. Colour accuracy is low and prints "
                "will likely show noticeable colour shifts. "
                "Re-measuring the worst strips — or re-printing and measuring "
                "a fresh chart — is strongly recommended."
            ))

    return "\n\n".join(lines)


def quality_explanation_body(avg_de: float | None, peak_de: float | None,
                             de_name: str = "\u0394E") -> str:
    """The grade's sentence without its first line of numbers, every "ΔE" in
    it named after the formula the check used (ΔE00 by default).

    The Check & Refine window shows the numbers on a line of its own, under
    the same name (Knut, #182 5963903650: one formula, named on every number).
    "Re-measuring the flagged strips can help" stays (Knut, 5963360295).
    """
    text = quality_explanation(avg_de, peak_de)
    parts = text.split("\n\n")
    body = "\n\n".join(parts[1:]) if len(parts) > 1 else text
    return body.replace("\u0394E", de_name)

def strips_to_refine(
    patch_errors: list[tuple[str, float]],
    threshold: float = REFINE_DE_THRESHOLD,
) -> list[tuple[str, float]]:
    """Return (strip_letter, max_dE) for strips where any patch exceeds threshold,
    sorted in chartread order (A, B … Z, AA, AB …) for forward-only navigation."""
    strip_max: dict[str, float] = {}
    for patch_id, de in patch_errors:
        if patch_id.isdigit():
            continue        # a reading named by its SAMPLE_ID: no strip
        m = _STRIP_LETTER.match(patch_id)
        letter = m.group(1).upper() if m else patch_id.upper()
        if de > threshold:
            strip_max[letter] = max(strip_max.get(letter, 0.0), de)
    return sorted(strip_max.items(), key=lambda x: letter_to_idx(x[0]))


def total_strip_count(patch_errors: list[tuple[str, float]]) -> int:
    """Count the total number of distinct strips present in the measurement data."""
    strips: set[str] = set()
    for patch_id, _ in patch_errors:
        if patch_id.isdigit():
            continue        # a reading named by its SAMPLE_ID: no strip
        m = _STRIP_LETTER.match(patch_id)
        strips.add(m.group(1).upper() if m else patch_id.upper())
    return len(strips)


def write_named_report(
    folder: Path,
    prefix: str,
    stem: str,
    summary_text: str,
    raw_log: str,
    log_title: str = "Full output",
) -> Path:
    """Write ``<prefix>_<n>_<stem>.txt`` into *folder*, incrementing *n* until
    the name is free — so repeated runs keep a little history instead of
    overwriting each other. Shared by the quality check and the two Verify
    tools (Knut, beta.5: verification runs should leave a report in
    ``reports/`` just like quality checks do)."""
    n = 1
    while True:
        candidate = folder / f"{prefix}_{n}_{stem}.txt"
        if not candidate.exists():
            target = candidate
            break
        n += 1

    target.write_text(
        f"{summary_text}\n\n{'─' * 60}\n\n{log_title}:\n\n{raw_log}",
        encoding="utf-8",
    )
    log.info("Report written to %s", target)
    return target


def write_quality_report(
    folder: Path,
    stem: str,
    summary_text: str,
    raw_log: str,
) -> Path:
    """Write Quality_Check_<n>_<stem>.txt, incrementing n until the name is free."""
    return write_named_report(folder, "Quality_Check", stem, summary_text,
                              raw_log, log_title="Full profcheck output")


#: A patch line of a Refine_Strips file (#211): a comment to older readers.
PATCH_LINE_PREFIX = "#P "


#: The line a Refine_Strips file names its chart with (4.3.14, Basti,
#: 2026-10-25). A comment line, so every ChromIQ reads the strips unchanged.
CHART_LINE_PREFIX = "# Chart fingerprint: "


def chart_fingerprint(chart: "str | Path | None") -> "str | None":
    """A SHA-256 of what a chart IS: its data format and its patch rows, the
    location and device values of every patch. Header lines such as the
    creation date are left out, so rebuilding the very same chart keeps its
    fingerprint and a chart whose patches moved gets another. None when the
    file cannot be read."""
    import hashlib
    try:
        text = Path(chart).read_text(encoding="latin-1")
    except (OSError, TypeError, ValueError):
        return None
    keep: list[str] = []
    inside = False
    for raw in text.splitlines():
        line = " ".join(raw.split())
        if line in ("BEGIN_DATA_FORMAT", "BEGIN_DATA"):
            inside = True
            keep.append(line)
            continue
        if line in ("END_DATA_FORMAT", "END_DATA"):
            inside = False
            keep.append(line)
            continue
        if inside and line:
            keep.append(line)
    if not keep:
        return None
    return hashlib.sha256("\n".join(keep).encode("utf-8")).hexdigest()


def chart_for_measurement(ti3: "str | Path") -> "Path | None":
    """The chart a measurement was read from: the ``.ti2`` beside it, or for a
    dated verification the run's verification chart one folder up."""
    ti3 = Path(ti3)
    for cand in (ti3.with_suffix(".ti2"),
                 ti3.parent.parent / (ti3.stem + ".ti2")):
        if cand.is_file():
            return cand
    return None


def refine_list_fingerprint(path: "str | Path") -> "str | None":
    """The chart fingerprint a Refine_Strips file records, or None (a file
    written before 4.3.14 records none)."""
    try:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if line.startswith(CHART_LINE_PREFIX):
                return line[len(CHART_LINE_PREFIX):].strip() or None
    except (OSError, UnicodeDecodeError):
        return None
    return None


def refine_list_fits_chart(path: "str | Path", chart: "str | Path | None"
                           ) -> str:
    """Whether a Refine_Strips file belongs to *chart*: ``""`` when it does
    (or when there is no chart to compare with), ``"other_chart"`` when its
    fingerprint names a different chart, ``"older_than_chart"`` when it
    records none and the chart was written after it (Basti, 2026-10-25: an
    old list counts as not matching then)."""
    if chart is None or not Path(chart).is_file():
        return ""
    recorded = refine_list_fingerprint(path)
    if recorded:
        current = chart_fingerprint(chart)
        return "" if current is None or current == recorded else "other_chart"
    try:
        if Path(chart).stat().st_mtime > Path(path).stat().st_mtime + 1.0:
            return "older_than_chart"
    except OSError:
        return ""
    return ""


#: The readings a Refine_Strips file was made from, one comment line per
#: listed patch: ``#R A1<tab>XYZ<tab>x y z``. A ChromIQ before 4.3.133 reads
#: past them.
READING_LINE_PREFIX = "#R "
#: Two readings this close are the same reading written twice: files carry six
#: decimals, and one rounded to four still agrees. A patch read again differs
#: far more (sensor noise alone is some thousandths). Not wider: at 0.0005, 0 to
#: 3 of up to 1,944 patches of two real readings agreed by chance, and one
#: is enough to tick an old list.
_SAME_READING = 0.00006


def _patch_readings(ti3: "str | Path") -> "dict[str, list[tuple]]":
    """``{location: [(kind, a, b, c), ...]}`` of a measurement's first table:
    its XYZ values, else its Lab values. Empty when it cannot be read."""
    try:
        text = Path(ti3).read_text(encoding="latin-1")
    except (OSError, TypeError, ValueError):
        return {}
    fields: "list[str]" = []
    where = ""
    loc_at, kind, at = -1, "", (0, 0, 0)
    out: "dict[str, list[tuple]]" = {}
    for raw in text.splitlines():
        line = raw.strip()
        if line in ("BEGIN_DATA_FORMAT", "BEGIN_DATA"):
            where = line
            if line == "BEGIN_DATA":
                for k in ("XYZ", "LAB"):
                    names = [f"{k}_{c}" for c in k]
                    if "SAMPLE_LOC" in fields and all(n in fields for n in names):
                        loc_at, kind = fields.index("SAMPLE_LOC"), k
                        at = tuple(fields.index(n) for n in names)
                        break
                if not kind:
                    return {}
            continue
        if line == "END_DATA":
            break
        if line == "END_DATA_FORMAT":
            where = ""
            continue
        if where == "BEGIN_DATA_FORMAT":
            fields += line.split()
        elif where == "BEGIN_DATA" and line:
            parts = re.findall(r'"[^"]*"|\S+', line)
            try:
                vals = tuple(float(parts[i]) for i in at)
                loc = parts[loc_at].strip('"')
            except (IndexError, ValueError):
                continue
            out.setdefault(loc, []).append((kind, *vals))
    return out


def refine_list_readings(path: "str | Path") -> "list[tuple]":
    """The readings a Refine_Strips file records: ``(location, kind, a, b, c)``
    each. Empty for a file written before 4.3.133."""
    out: "list[tuple]" = []
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError, TypeError, ValueError):
        return out
    for line in lines:
        if not line.startswith(READING_LINE_PREFIX):
            continue
        parts = line[len(READING_LINE_PREFIX):].split("\t")
        try:
            a, b, c = (float(v) for v in parts[2].split())
            out.append((parts[0].strip(), parts[1].strip(), a, b, c))
        except (IndexError, ValueError):
            continue
    return out


def refine_list_fits_measurement(path: "str | Path",
                                 ti3: "str | Path | None") -> str:
    """Whether a Refine_Strips file still speaks about the measurement *ti3*:
    ``""`` when it does, ``"other_measurement"`` when every patch it lists has
    another reading now, ``"older_than_measurement"`` when it records no
    readings and the measurement was written after it.

    BY THE READINGS, NOT BY THE CLOCK (4.3.133). Duplicate copies reports/ to
    the new run, and after a fresh measurement there the old run's list sent a
    tester to strips that were never checked. The readings also stay right
    where file times do not: a copied project, a restored backup. ONE listed
    patch with the reading that was checked is enough: a refinement that was
    stopped half way goes on with the same list. When all of them were read
    again (a fresh measurement, a new average, the refinement is done), the
    list has nothing left to say; the next check writes a new one."""
    if ti3 is None or not Path(ti3).is_file():
        return ""
    recorded = refine_list_readings(path)
    if recorded:
        now = _patch_readings(ti3)
        if not now:
            return ""
        for loc, kind, *vals in recorded:
            for k, *cur in now.get(loc, ()):
                if k == kind and all(abs(x - y) <= _SAME_READING
                                     for x, y in zip(vals, cur)):
                    return ""
        return "other_measurement"
    try:
        if Path(ti3).stat().st_mtime > Path(path).stat().st_mtime + 1.0:
            return "older_than_measurement"
    except OSError:
        return ""
    return ""


def write_refine_strips(
    folder: Path,
    stem: str,
    strips: list[tuple[str, float]],
    target: "Path | None" = None,
    patches: "list[tuple[str, float]] | None" = None,
    chart: "Path | None" = None,
    colour_note: str = "",
    measurement: "Path | None" = None,
) -> Path:
    """Write Refine_Strips_<n>_<stem>.txt, incrementing n until the name is free.

    NUMBERED, LIKE THE QUALITY REPORT BESIDE IT. This wrote one fixed name and
    overwrote it in place, so a second check destroyed the first one's strip
    list without a word — against the project's own absolute rule that nothing
    the user created is deleted, only archived. A challenge round proved it by
    hand-editing the file and watching the next check take it away
    (2026-09-01). `write_named_report` already solves this for
    `Quality_Check`, and the two belong together: they describe the same run.

    An existing UNNUMBERED file from an older version is left exactly where it
    is. It is the user's, and renaming it would be the same fault wearing a
    politer face.
    """
    # *target* rewrites the file THIS check wrote a moment ago, when the user
    # picks "all strips above your limit" instead of the default in its result
    # window: the same check, the same file, never an older one.
    if target is None:
        n = 1
        while (folder / f"Refine_Strips_{n}_{stem}.txt").exists():
            n += 1
        target = folder / f"Refine_Strips_{n}_{stem}.txt"
    lines = ["# CHROMIQ_REFINE_STRIPS_V1"]
    # WHICH CHART THIS LIST IS FOR (jctay, forum 149834): a list from a check
    # of an earlier layout was ticked by itself on a rebuilt chart, and the
    # guide sent him to strips that had moved or no longer existed.
    _fp = chart_fingerprint(chart) if chart is not None else None
    if _fp:
        lines.append(f"{CHART_LINE_PREFIX}{_fp}")
    # Issue 217 (review m5): a list from a check run with other colour
    # settings than the profile was built with says so, as a comment line
    # every ChromIQ reads past (`refine_strips_colour_note`).
    if colour_note:
        lines.append(COLOUR_NOTE_PREFIX + " ".join(colour_note.split()))
    lines.append("# Strip\tMaxDE")
    for letter, avg_de in strips:
        lines.append(f"{letter}\t{avg_de:.2f}")
    # #211: the patches above the limit in those strips, which guided
    # refinement visits one by one in patch-by-patch mode. As COMMENT lines
    # ("#P"), so a ChromIQ that only knows strips reads the file unchanged.
    if patches:
        lines.append("# Patches above the limit (patch-by-patch guidance):")
        for loc, de in patches:
            lines.append(f"{PATCH_LINE_PREFIX}{loc}\t{de:.2f}")
        # WHICH MEASUREMENT IT WAS MADE FROM, see refine_list_fits_measurement.
        if measurement is not None:
            readings = _patch_readings(measurement)
            for loc in dict.fromkeys(loc for loc, _de in patches):
                for kind, *v in readings.get(loc, ()):
                    lines.append(f"{READING_LINE_PREFIX}{loc}\t{kind}\t"
                                 + " ".join(f"{x:.6f}" for x in v))
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    log.info("Refine strips file written to %s", target)
    return target


#: The comment line a Refine_Strips file carries when its check used other
#: colour settings than the profile was built with (issue 217, review m5).
COLOUR_NOTE_PREFIX = "# Checked with other colour settings than the profile: "


def refine_strips_colour_note(path: "Path | None") -> str:
    """The text after `COLOUR_NOTE_PREFIX` in a Refine_Strips file, or ""."""
    try:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if line.startswith(COLOUR_NOTE_PREFIX):
                return line[len(COLOUR_NOTE_PREFIX):].strip()
    except (OSError, TypeError, ValueError):
        pass
    return ""


def parse_refine_patches(path: Path) -> "list[str]":
    """The patches a Refine_Strips file lists for patch-by-patch guidance, in
    the order written (chart order), or [] for a file written before #211."""
    out: "list[str]" = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith(PATCH_LINE_PREFIX):
            loc = line[len(PATCH_LINE_PREFIX):].split("\t")[0].strip()
            # A location listed twice (#211: a measurement whose pages share
            # their locations) is one place to go to, visited once.
            if loc and loc not in out:
                out.append(loc)
    return out


def parse_refine_strips(path: Path) -> list[str]:
    """Read a Refine_Strips file and return strip letters in order."""
    strips: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        strips.append(line.split()[0].upper())
    return strips
