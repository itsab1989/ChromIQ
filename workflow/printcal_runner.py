"""Orchestrates printcal to create a printer calibration file (.cal)."""
from __future__ import annotations

import os
import re
import shlex
import shutil
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Callable

from core.logger import get_logger

if TYPE_CHECKING:
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings

log = get_logger(__name__)


# Errors / warnings that printcal can produce. Line refs target
# Argyll 3.5.0 spectro/profile/printcal.c.
_PRINTCAL_ERROR_PATTERNS: list[tuple[re.Pattern[str], str, str]] = [
    # L918 — caller forgot a mode flag
    (re.compile(r"One of -i, -r -e or -I must be set"),
     "no_mode",
     "No printcal mode was selected. Pick Initial / Re-calibrate / Verify / "
     "Imitation in the Calibration & Profiling tab."),
    # L942 — input .ti3 unreadable
    (re.compile(r"CGATS file read error\s*:\s*(.+)$"),
     "ti3_read",
     "The measurement file (.ti3) could not be read.\n\nArgyll reported: {0}"),
    # L978 — wrong file (.ti1 instead of .ti3 etc.)
    (re.compile(r"Input file doesn't contain keyword COLOR_REPS"),
     "ti3_no_color_reps",
     "The file you selected isn't a measured .ti3 file — it's missing the "
     "COLOR_REPS keyword. Did you accidentally pick a chart definition (.ti1/"
     ".ti2) instead?"),
    # L986/L994/L1000 — colour space mismatch / unsupported
    (re.compile(r"COLOR_REP '([^']+)' invalid(?: \(([^)]+)\))?"),
     "color_rep_invalid",
     "The colour space '{0}' in the measurement file isn't valid for "
     "printcal{1}. Use an RGB or CMYK chart."),
    # L1023 — re-calibrate against missing prev .cal
    (re.compile(r"No cal target '([^']+)' found for re-calibrate"),
     "no_prev_cal",
     "Re-calibrate / verify mode needs a previous calibration file, but "
     "'{0}' couldn't be found. Pick an existing .cal file to base the new "
     "calibration on."),
    # L1032 — prev .cal unreadable
    (re.compile(r"Reading cal target '([^']+)' failed"),
     "prev_cal_read",
     "The previous calibration file '{0}' could not be read. It may be "
     "corrupt or in an older format."),
    # L1035 — colorspace mismatch between chart and prev cal
    (re.compile(r"Target '([^']+)' colorspace '([^']+)' doesn't match '([^']+)' colorspace '([^']+)'"),
     "colorspace_mismatch",
     "Your chart's colour space ('{3}') doesn't match the previous "
     "calibration's colour space ('{1}'). Use a chart in the same colour "
     "space as the calibration you're re-using."),
    # L1056 / L1062 — missing field in prev cal
    (re.compile(r"Can't find field (\S+) in '([^']+)' table 3"),
     "cal_field_missing",
     "The previous calibration file is missing the '{0}' field. The file "
     "may be from an incompatible Argyll version."),
    # L1204 / L1237 — missing field in input
    (re.compile(r"(?:Can't find|Input file doesn't contain) field (\S+)"),
     "input_field_missing",
     "The measurement file is missing the '{0}' field. Re-measure the chart "
     "or check that the .ti3 wasn't edited."),
    # L1388 — no white patch found (the calibration needs at least one)
    (re.compile(r"Can't find even one white patch in '([^']+)'"),
     "no_white_patch",
     "No white patch was found in your measurements. printcal needs a "
     "100% white patch to anchor the calibration — re-measure the chart "
     "with the white patches included."),
    # L2808 / L2847 — permission to write
    (re.compile(r"(?:Couldn't open '([^']+)' for writing|Write error to file '([^']+)':\s*(.+)$)"),
     "write_failed",
     "Could not write the calibration file. Check that the folder is "
     "writable and not in use by another application."),
]

_PRINTCAL_WARNING_PATTERNS: list[tuple[re.Pattern[str], str, str]] = [
    # L1003 — chart probably wrong type
    (re.compile(r"COLOR_REP '([^']+)' is probably not suitable for print calibration"),
     "wrong_color_rep",
     "Note: the chart's colour space ('{0}') is unusual for print calibration "
     "— printcal will continue but the result may not be optimal."),
    # L1010 — re-calibrate ignores target overrides
    (re.compile(r"Command line calibration target paramers ignored on re-calibrate"),
     "targets_ignored",
     "Per-channel target overrides are ignored in re-calibrate / verify / "
     "imitate modes — they only apply to a fresh Initial calibration."),
    # L1787 — channel max clipped to monotonicity limit
    (re.compile(r"Chan (\d+), intended device max ([\d.]+) is beyond monotonicity limit of ([\d.]+)"),
     "max_clipped",
     "Channel {0}: requested max ({1}) is beyond the printer's monotonicity "
     "limit ({2}). printcal clipped it automatically."),
]


# What a finished run was (`PrintcalRunner.outcome`). None = it failed.
CREATED = "created"                  # a new .cal (initial, imitation)
RECALIBRATED = "recalibrated"        # a new .cal from an earlier one
VERIFIED = "verified"                # verify: every channel within range
VERIFY_DIFFERS = "verify_differs"    # verify: at least one channel is not
DRY_RUN = "dry_run"                  # -d: calculated, nothing written

#: printcal.c 3.5.0, "End verify": its verdict line, printed only with -v1 or
#: more. Then exit 0 / 1; an error is exit 1 too, without this line.
_VERIFY_FAILED = "Verification FAILED"


def prev_cal_base(prev_cal: str) -> str:
    """The previous calibration as printcal wants it: WITHOUT ``.cal``.

    printcal appends ``.cal`` itself (printcal.c 924), so the full path that
    Browse and a drop give became ``name.cal.cal`` and was never found. Only
    that one ending goes; any other dot belongs to the name."""
    return prev_cal[:-4] if prev_cal.lower().endswith(".cal") else prev_cal


@dataclass
class ChannelTarget:
    """Per-channel initial target overrides for printcal (-x/-m/-n/-t flags)."""
    ch: int                     # channel index 0-7
    max_pct: float | None = None   # -x: max device % (override auto)
    dev_pct: float | None = None   # -m: dev target as % of auto max
    white_de: float | None = None  # -n: white minimum deltaE target
    t50_pct: float | None = None   # -t: 50% transfer curve percentage


@dataclass
class PrintcalParams:
    ti3_path: Path                   # input measurement file (base name also used for output .cal)
    mode: str = "initial"            # "initial" | "recalibrate" | "verify" | "imitation"
    prev_cal: str = ""               # previous .cal path (used in recalibrate/verify mode)
    verbosity: int = 1
    smoothing: float = 1.0
    resolution: int = 256
    manufacturer: str = ""
    model: str = ""
    description: str = ""
    copyright: str = ""
    dry_run: bool = False            # -d: simulate without writing files
    channel_targets: list[ChannelTarget] = field(default_factory=list)
    extra_args: str = ""


class PrintcalRunner:
    def __init__(self, runner: "ArgyllRunner", settings: "AppSettings") -> None:
        self._runner = runner
        self._settings = settings
        self._on_finish_cb: Callable[[Path | None], None] | None = None
        self._out_cal: Path | None = None
        #: What the last run was (CREATED ... DRY_RUN), None when it failed.
        self.outcome: "str | None" = None
        #: Where the .cal this run replaced is kept, if it replaced one.
        self.kept_cal: "Path | None" = None
        self._before: "tuple[bytes, float] | None" = None
        self._verify_failed = False
        self._prev_copy: "Path | None" = None
        self._matched_errors: list[tuple[str, str]] = []
        self._matched_warnings: list[tuple[str, str]] = []

    def run(
        self,
        params: PrintcalParams,
        on_line: Callable[[str], None],
        on_finish: Callable[[Path | None], None],
    ) -> None:
        """Run printcal; on_finish(cal_path) when it did its job, on_finish(None)
        on failure. ``outcome`` says what the job was: after a verification or
        a dry run NO file was written, whatever ``cal_path`` names."""
        self._on_finish_cb = on_finish
        self._matched_errors = []
        self._matched_warnings = []
        # A calibration chart printed through an earlier calibration carries
        # it too, and printcal loads the .ti3 the same way colprof does.
        from workflow.cal_repair import repair_embedded_cal
        repair_embedded_cal(params.ti3_path)

        work_dir, args = self.command_for(params)
        args = self._with_a_readable_prev(params, work_dir, args)
        self._out_cal = work_dir / f"{params.ti3_path.stem}.cal"
        self.outcome = None
        self.kept_cal = None
        self._verify_failed = False
        self._before = self._read(self._out_cal)

        log.info("printcal args: %s", args)

        def _scan(line: str) -> None:
            if _VERIFY_FAILED in line:
                self._verify_failed = True
            self._scan_line(line)
            on_line(line)

        self._runner.run(
            "printcal",
            args,
            work_dir,
            on_line=_scan,
            on_finish=lambda code: self._done(code, params, on_finish),
        )

    def command_for(self, params: PrintcalParams) -> "tuple[Path, list[str]]":
        """The folder printcal runs in, and the arguments it is given.

        printcal takes the measurement as a bare base name and writes the
        ``.cal`` beside it, so it runs IN the measurement's folder. One answer
        for :meth:`run` and for the Build Profile tab's command box, so the
        command shown is the command run."""
        stem = params.ti3_path.stem  # base name without extension
        return params.ti3_path.parent, self._build_args(params, stem)

    def _scan_line(self, line: str) -> None:
        for pattern, key, fmt in _PRINTCAL_ERROR_PATTERNS:
            m = pattern.search(line)
            if m:
                # ``COLOR_REP '%s' invalid`` has an optional 2nd group — render
                # the parenthetical bit only when it's present.
                groups = tuple(g or "" for g in m.groups())
                if key == "color_rep_invalid" and groups[1]:
                    msg = fmt.format(groups[0], " — " + groups[1])
                elif key == "color_rep_invalid":
                    msg = fmt.format(groups[0], "")
                else:
                    msg = fmt.format(*groups)
                self._matched_errors.append((key, msg))
        for pattern, key, fmt in _PRINTCAL_WARNING_PATTERNS:
            m = pattern.search(line)
            if m:
                self._matched_warnings.append((key, fmt.format(*m.groups())))

    def primary_failure(self) -> tuple[str, str] | None:
        return self._matched_errors[0] if self._matched_errors else None

    def captured_warnings(self) -> list[tuple[str, str]]:
        return list(self._matched_warnings)

    @staticmethod
    def _read(cal: Path) -> "tuple[bytes, float] | None":
        try:
            return cal.read_bytes(), cal.stat().st_mtime
        except OSError:
            return None

    def _with_a_readable_prev(self, p: PrintcalParams, work_dir: Path,
                              args: "list[str]") -> "list[str]":
        """printcal opens ``<base>.cal`` in lower case. Where the file system
        tells ``X.CAL`` from ``X.cal`` (Linux), it gets a temporary copy."""
        base = prev_cal_base(p.prev_cal)
        if p.mode not in ("recalibrate", "verify") or base == p.prev_cal:
            return args
        chosen = work_dir / p.prev_cal
        if (work_dir / (base + ".cal")).exists() or not chosen.is_file():
            return args
        try:
            self._prev_copy = Path(tempfile.mkdtemp(prefix="chromiq-prevcal-"))
            copy = self._prev_copy / (Path(base).name + ".cal")
            shutil.copyfile(chosen, copy)
        except OSError:
            log.warning("could not copy %s for printcal", chosen, exc_info=True)
            return args
        return [*args[:-2], prev_cal_base(str(copy)), args[-1]]

    def _keep_replaced_cal(self) -> None:
        """The .cal this run wrote over goes to ``old/<date-time>/`` beside it.

        Re-calibrate reads the calibration and writes the new one under the
        measurement's name, which in a project is the SAME file. The spec says
        the old one is archived to ``cal/old/`` (calibration_run_type.md, walk
        through C, step 10); only a new chart did that until 4.3.131."""
        cal = self._out_cal
        if self._before is None or cal is None:
            return
        now = self._read(cal)
        data, mtime = self._before
        if now is not None and now[0] == data:
            return
        stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
        dest, n = cal.parent / "old" / stamp, 2
        while dest.exists():
            dest = cal.parent / "old" / f"{stamp}_{n}"
            n += 1
        try:
            dest.mkdir(parents=True)
            kept = dest / cal.name
            kept.write_bytes(data)
            os.utime(kept, (mtime, mtime))
        except OSError:
            log.warning("could not keep the replaced %s", cal, exc_info=True)
            return
        self.kept_cal = kept
        log.info("the replaced calibration is kept as %s", kept)

    def _done(self, code: int, params: PrintcalParams,
              on_finish: Callable[[Path | None], None]) -> None:
        """Read the run by its MODE. Verify writes no file and answers with
        its exit code, and a dry run writes none either, so "exit 0 and the
        .cal is there" called both a failure, or a file created that was only
        an older one lying there."""
        if self._prev_copy is not None:
            shutil.rmtree(self._prev_copy, ignore_errors=True)
            self._prev_copy = None
        self._keep_replaced_cal()
        cal = self._out_cal
        if params.mode == "verify":
            if code == 0:
                self.outcome = VERIFIED
            elif code == 1 and self._verify_failed:
                self.outcome = VERIFY_DIFFERS
        elif code == 0 and params.dry_run:
            self.outcome = DRY_RUN
        elif code == 0 and cal is not None and cal.exists():
            self.outcome = (RECALIBRATED if params.mode == "recalibrate"
                            else CREATED)
        if self.outcome is not None:
            log.info("printcal finished (code %d): %s, %s", code,
                     self.outcome, cal)
            on_finish(cal)
        else:
            log.error("printcal failed (code %d)", code)
            on_finish(None)

    def _build_args(self, p: PrintcalParams, stem: str) -> list[str]:
        args: list[str] = []

        # A verification says "differs" only in words, and only with -v1 up;
        # its exit code alone cannot be told from an error.
        verbosity = max(1, p.verbosity) if p.mode == "verify" else p.verbosity
        args.append(f"-v{verbosity}")
        args.append(f"-s{p.smoothing:.1f}")

        if p.resolution != 256:
            args.append(f"-z{p.resolution}")

        if p.mode == "initial":
            args.append("-i")
        elif p.mode == "recalibrate":
            args.append("-r")
        elif p.mode == "verify":
            args.append("-e")
        elif p.mode == "imitation":
            args.append("-I")

        if p.dry_run:
            args.append("-d")

        if p.manufacturer:
            args += ["-A", p.manufacturer]
        if p.model:
            args += ["-M", p.model]
        if p.description:
            args += ["-D", p.description]
        if p.copyright:
            args += ["-C", p.copyright]

        # Per-channel initial target overrides (only meaningful for initial/imitation modes)
        # Format: flag+channel-code as one arg, value as separate arg (e.g. "-x0" "85.0")
        for ct in p.channel_targets:
            ch = str(ct.ch)
            if ct.max_pct is not None:
                args += [f"-x{ch}", f"{ct.max_pct:.1f}"]
            if ct.dev_pct is not None:
                args += [f"-m{ch}", f"{ct.dev_pct:.1f}"]
            if ct.white_de is not None:
                args += [f"-n{ch}", f"{ct.white_de:.2f}"]
            if ct.t50_pct is not None:
                args += [f"-t{ch}", f"{ct.t50_pct:.1f}"]

        if p.extra_args:
            args += shlex.split(p.extra_args)

        # previous .cal must come before the inoutfile when recalibrating/verifying
        if p.mode in ("recalibrate", "verify") and p.prev_cal:
            args.append(prev_cal_base(p.prev_cal))

        args.append(stem)
        return args
