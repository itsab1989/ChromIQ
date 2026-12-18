"""ChromIQ chart-reading engine (issue #126) — helper discovery + protocol.

The heavy lifting lives in the bundled ``chromiq-chartread`` binary, a fork
of ArgyllCMS chartread with a JSON event/command protocol, per-strip
autosave, direct strip jumps and fixed-order recognition. This module
locates the binary and decodes its event stream; `MeasureManager` drives it
through the ordinary ArgyllRunner (plain pipes — no PTY needed).

With the Settings option on "Argyll chartread" nothing in here is used.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from core.logger import get_logger
from core.resource_path import argyll_binary, resource_path

log = get_logger(__name__)


class EngineUnavailable(RuntimeError):
    """The bundled chart-reading engine is missing or unrunnable."""


def helper_path() -> Path:
    """Locate the bundled ``chromiq-chartread`` binary.

    Search order: ``$CHROMIQ_CHARTREAD`` override (dev/testing), the local
    CMake build tree (source checkouts), then the bundled ``native/``
    location for frozen runs.
    """
    override = os.environ.get("CHROMIQ_CHARTREAD")
    if override:
        p = Path(override)
        if p.exists():
            return p
        raise EngineUnavailable(f"$CHROMIQ_CHARTREAD points at a missing file: {p}")

    dev = Path(__file__).resolve().parents[1] / "native" / "chartread_helper" \
        / "build" / argyll_binary("chromiq-chartread")
    if dev.exists():
        return dev

    p = resource_path("native/" + argyll_binary("chromiq-chartread"))
    if not p.exists():
        raise EngineUnavailable(f"chart-reading engine not found at {p}")
    _ensure_executable(p)
    return p


def _ensure_executable(p: Path) -> None:
    if os.name == "nt":
        return
    try:
        if not os.access(p, os.X_OK):
            os.chmod(p, os.stat(p).st_mode | 0o111)
    except OSError as exc:
        log.debug("could not chmod helper %s: %s", p, exc)


def is_available() -> bool:
    """True if the engine binary can be located (cheap existence check)."""
    try:
        helper_path()
        return True
    except EngineUnavailable:
        return False


_CAPS_CACHE: "dict[tuple[str, int], frozenset]" = {}


def helper_caps(helper: "Path | None" = None) -> frozenset:
    """What this build of the helper can do, from ``--caps`` (cached per
    binary). An older helper has no such flag and answers with nothing."""
    try:
        p = Path(helper) if helper is not None else helper_path()
        key = (str(p), p.stat().st_mtime_ns)
    except (EngineUnavailable, OSError):
        return frozenset()
    if key in _CAPS_CACHE:
        return _CAPS_CACHE[key]
    caps: frozenset = frozenset()
    try:
        from core.proc_text import run_text
        # A fraction of a second when the helper knows the flag. One that does
        # not (built before 4.3.3-beta.7) takes "--caps" for a chart and waits
        # for an instrument, so it is cut short: asked only for a sheet printed
        # with the old labels, on Start, and remembered per binary.
        import subprocess as _sp
        res = run_text([str(p), "--caps"], capture_output=True,
                       stdin=_sp.DEVNULL, timeout=8)
        if res.returncode == 0:
            for line in (res.stdout or "").splitlines():
                line = line.strip()
                if line.startswith("{"):
                    try:
                        doc = json.loads(line)
                    except ValueError:
                        continue
                    caps = frozenset(str(c) for c in doc.get("caps", ()))
                    _BUILD_CACHE[key] = str(doc.get("build") or "")
                    break
    except Exception as exc:   # noqa: BLE001 — no answer is "cannot"
        log.debug("could not ask the helper what it can do: %s", exc)
    _CAPS_CACHE[key] = caps
    return caps


#: The helper's build string, as its --caps line gives it (4.3.37: for the
#: ruler diagnostics file's "engine_build", which was always empty).
_BUILD_CACHE: dict = {}


def helper_build_cached(helper: "Path | None" = None) -> str:
    """The helper's build string ONLY if an earlier --caps call already learnt
    it ("" otherwise): never starts the helper (4.3.50, for the app log's
    measurement-start line on the GUI thread). Never raises."""
    try:
        p = Path(helper) if helper is not None else helper_path()
        return _BUILD_CACHE.get((str(p), p.stat().st_mtime_ns), "")
    except Exception:      # noqa: BLE001
        return ""


def helper_build(helper: "Path | None" = None) -> str:
    """The helper's build string ("" when it cannot say)."""
    helper_caps(helper)
    try:
        p = Path(helper) if helper is not None else helper_path()
        return _BUILD_CACHE.get((str(p), p.stat().st_mtime_ns), "")
    except (EngineUnavailable, OSError):
        return ""


def reads_legacy_labels(helper: "Path | None" = None) -> bool:
    """True when the helper reads a sheet printed with ChromIQ's labels from
    before 4.3.3-beta.7 as printed (Knut, #182 5965589190)."""
    return "legacy_labels" in helper_caps(helper)


def parse_engine_line(line: str) -> dict | None:
    """Decode one stdout line into an event dict, or None for prose.

    The helper starts every JSON object at column 0; anything else is
    chartread's ordinary console text (kept for the log window).
    """
    # A BEL ("\a", 0x07) is Argyll's beep on Linux and is not whitespace to
    # str.strip(). The engine writes every JSON line on its own line, so a BEL
    # cannot precede one today, but if it ever did the whole event would be
    # dropped (review P_review2_beta1): strip it here as well.
    s = line.strip().strip("\x07").strip()
    if not s.startswith("{"):
        return None
    try:
        ev = json.loads(s)
    except json.JSONDecodeError:
        log.warning("engine: undecodable event line: %.120s", s)
        return None
    return ev if isinstance(ev, dict) and "event" in ev else None


#: 4.3.59: what the helper's "wavelength" event's "source" means, for the log
WAVELENGTH_SOURCES = {
    "calibration": "fitted by a wavelength calibration in this reader process",
    "file": "restored from the saved calibration file",
    "factory": "the instrument's factory filters (no wavelength calibration in use)",
}


#: 4.3.59: the offset the helper reports is the one the STANDARD-resolution filters use. A
#: high-resolution read (-H) reads through filters of their own, whose offset the driver does
#: not record; it normally holds the same value, but the line must not claim to know it.
HIGH_RES_NOTE = ("this read uses the high-resolution (-H) filters, whose offset is not "
                 "recorded; the value above is the standard-resolution filters' "
                 "(normally the same)")


def wavelength_text(ev: dict, high_res: bool = False) -> str:
    """4.3.59: one log line for the helper's "wavelength" event (an i1Pro 2): the wavelength
    offset its filters use and where it came from. Diagnostics only: the helper reports it
    after opening the instrument and after each calibration, and sends nothing for it.
    *high_res*: the reader was started with -H (:data:`HIGH_RES_NOTE`). Never raises."""
    try:
        src = str(ev.get("source") or "?")
        nm = float(ev.get("offset_nm") or 0.0)
        raw = float(ev.get("offset_raw") or 0.0)
        age = ev.get("age_s")
        age_txt = (f", calibrated {int(age)} s ago" if isinstance(age, (int, float)) and age >= 0
                   else "")
        return (f"wavelength offset {nm:+.3f} nm ({raw:+.3f} raw bins) at {ev.get('when', '?')}: "
                f"{WAVELENGTH_SOURCES.get(src, src)}{age_txt}; calibration file: "
                f"{ev.get('restore', '?')}, {ev.get('modes_restored', '?')} modes restored, "
                f"{ev.get('modes_skipped', '?')} not (settings differ)"
                + (f"; {HIGH_RES_NOTE}" if high_res else ""))
    except Exception:      # noqa: BLE001 - a log line never stands in the way
        return f"wavelength event {ev!r}"[:400]


def log_wavelength(ev: dict, where: str, high_res: bool = False) -> None:
    """The app log's line for a "wavelength" event (*where*: "table" or "hand"). The offset
    is the standard-resolution filters'; *high_res* (-H) adds filters=standard_only, as the
    high-resolution filters' own offset is not recorded. Never raises."""
    try:
        from core.app_log import line
        extra = {"filters": "standard_only"} if high_res else {}
        line("i1pro2 wavelength", where=where, when=ev.get("when"), source=ev.get("source"),
             offset_nm=ev.get("offset_nm"), offset_raw=ev.get("offset_raw"),
             restore=ev.get("restore"), modes_restored=ev.get("modes_restored"),
             modes_skipped=ev.get("modes_skipped"), age_s=ev.get("age_s"), **extra)
    except Exception:      # noqa: BLE001
        pass


def log_dual_tile_restore(restore: str, detail: str, where: str) -> None:
    """2026-11-24: the app log's line for a reader that looked for the dual calibration kept
    for its white (the helper's "restore" word and its values). Never raises."""
    try:
        from core.app_log import line
        line("i1pro2 dual tile", where=where, restore=restore, detail=detail)
    except Exception:      # noqa: BLE001
        pass


#: 4.3.115 (issue 226): the factory-table values a refused dual calibration
#: carries (chromiq_dualscan.c ``cq_dual_cal_detail``, in the hand path's
#: dual_calibration and the i1iO table's tdual_calibration); written in a line
#: of their own (:func:`log_dual_factory_tables`), not as "[18 items]"
DUAL_TABLE_KEYS = ("tables_nm", "kA", "kD")


def log_dual_factory_tables(ev: dict, where: str = "") -> None:
    """4.3.115 (issue 226): when the helper refused the i1Pro 2's factory
    tables, the app log gets WHICH rule refused and the 18 values of kA and
    kD with their wavelengths, one line, so a tester's chromiq.log says what
    the instrument holds: ``dual factory tables: why=bad_uv_tables
    rule="kA>0 outside 410-550 nm at 400 nm" kA=380:0,390:0,...
    kD=380:0,...``. Only the factory values and the rule: never the serial
    number or any other identifier (the event carries none, and only these
    keys are read). *where*: "table" for the i1iO table's reader. Never raises."""
    try:
        if not isinstance(ev, dict) or ev.get("ok"):
            return
        nm, ka, kd = (ev.get(k) for k in DUAL_TABLE_KEYS)
        if not (isinstance(nm, list) and isinstance(ka, list) and isinstance(kd, list)
                and len(nm) == len(ka) == len(kd) and nm):
            return

        def num(v) -> str:
            if v is None:
                return "nan"           # the helper writes a non-finite value as null
            try:
                return format(float(v), ".9g")
            except (TypeError, ValueError):
                return "?"

        def pairs(vals) -> str:
            return ",".join(f"{num(w)}:{num(v)}" for w, v in zip(nm, vals))

        from core.app_log import line
        extra = {"where": where} if where else {}
        line("dual factory tables", **extra, why=str(ev.get("why") or ""),
             rule=str(ev.get("rule") or ""), kA=pairs(ka), kD=pairs(kd))
    except Exception:      # noqa: BLE001 - a log line never stops a measurement
        log.debug("dual scan: factory tables not logged", exc_info=True)


def log_dual_calibration_refused(ev: dict, where: str) -> None:
    """4.3.115 (issue 226, review of 2026-12-18): a dual calibration a reader outside the
    Measure tab's manager saw refused (the i1iO table's tdual_calibration or dual_calibration):
    the app log's line with WHICH rule refused, and for the factory tables their values
    (:func:`log_dual_factory_tables`). Only "why" and "rule" are read here. Never raises."""
    try:
        from core.app_log import line
        line("i1pro2 dual calibration refused", where=where, why=str(ev.get("why") or ""),
             rule=str(ev.get("rule") or ""))
        log_dual_factory_tables(ev, where)
    except Exception:      # noqa: BLE001
        pass


# Keystroke → command translation. The engine understands the same key
# semantics as chartread's console — this map keeps MeasureManager's
# existing send_key('f'|'\r'|…) call sites working unchanged when the
# engine is active.
KEY_TO_COMMAND: dict[str, dict] = {
    "\r": {"cmd": "ok"},           # Return: accept / "any key" prompts
    "f":  {"cmd": "forward"},
    "b":  {"cmd": "back"},
    "n":  {"cmd": "next_unread"},  # doubles as 'no' — same key in chartread
    # "Hit Return to use it anyway, ANY OTHER KEY to retry" (chartread.c:1855).
    # The failure and warning windows spell that "any other key" as a space, and
    # the keyboard forwarder passes a real space through unchanged — so on stock
    # chartread both retry. Neither was mapped here, so on the engine they went
    # nowhere and the prompt stayed open with the instrument waiting.
    #
    # Knut, beta.138, after "Wrong Strip Read" → Retry: *"The instrument now
    # stopped responding (no button press reacting and no sound), so I cannot
    # measure strips anymore."* His log ends on ChromIQ's own watchdog line,
    # "No response from chartread after sending a key".
    " ":  {"cmd": "retry"},
    "r":  {"cmd": "retry"},
    "d":  {"cmd": "done"},
    "y":  {"cmd": "yes"},
    "s":  {"cmd": "skip"},
    "q":  {"cmd": "quit"},
    "\x1b": {"cmd": "quit"},
}


#: Keys that move ten units at a time. chartread implements them itself
#: ('F' → incflag 2, 'B' → −2, chartread.c:2319-2327); the ChromIQ helper's
#: command vocabulary has only single steps, so ten of those are sent instead —
#: the same movement, without waiting on a helper rebuild. Knut, beta.135:
#: *"'F' move forward 10, and 'B; to move back 10 does not work at all"*, and
#: his log names the reason: "engine: no command mapping for key 'F'".
KEY_TO_REPEATED_COMMAND: dict[str, tuple[dict, int]] = {
    "F": ({"cmd": "forward"}, 10),
    "B": ({"cmd": "back"}, 10),
}


def command_for_key(key: str) -> dict | None:
    return KEY_TO_COMMAND.get(key)


def repeated_command_for_key(key: str) -> "tuple[dict, int] | None":
    """(command, how many times) for a key that moves in tens, or None."""
    return KEY_TO_REPEATED_COMMAND.get(key)
