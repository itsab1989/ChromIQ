"""Ambient light readings for Tools > Read single patches (issue #224).

``spotread -a`` measures the light falling on the instrument, not a colour.
After its usual ``Result is XYZ: ...`` line (or ``Result is Y: ...`` on a
sensor that measures brightness only) it prints a block of lines that say
what the light is (ArgyllCMS 3.5.0, ``spectro/spotread.c`` 2964-3105)::

     Result is XYZ: 486.100000 502.300000 389.000000, D50 Lab: 181.2 3.4 9.9
     Ambient = 502.3 Lux, CCT = 4890K (Duv 0.0021)
     Suggested EV @ ISO100 for 502.3 Lux incident light = 7.6
     Closest Planckian temperature = 4885K (DE2K 1.2)
     Closest Daylight temperature  = 4930K (DE2K 0.8)
     Color Rendering Index (Ra) = 95.1 [ R9 = 80.2 ]
      R1  = 96.0  R2  = ...
      R8  = 94.0  R9  = ...
     Television Lighting Consistency Index 2012 (Qa) = 90.0
     IES TM-30-15 Rf = 93.00 Rg = 101.00 CCT = 4890 Duv = 0.002100

Every line after the first is optional: a sensor that measures brightness
only (Huey, the Spyders) prints ``Ambient = %.1f Lux`` and the EV line and
nothing else; a light too far from white prints ``(Bad CCT)`` in place of
its colour temperature and ``(Bad Planckian temperature)`` /
``(Bad Daylight temperature)`` lines; only a spectral instrument prints the
colour rendering lines, with `` (Caution)`` when the light is too far from
the locus for them to mean much. So the block is read line by line, by what
each line starts with, never by its position.

The D50 L*a*b* in the Result line is meaningless for light (absolute lux
against a white of 100), so it is not kept.

THE HOMEMADE DIFFUSER (4.3.113). An i1Pro or i1Pro 2 sold without the
ambient head has no ambient capability in its EEPROM, and ``spotread -a``
refuses it (i1pro_imp.c 1487-1501: no runtime override). It can still read
the COLOUR of the light through a piece of white PTFE over its measuring
opening, in Emissive mode with ``-T`` (spotread.c 1007-1009). Then spotread
prints, after the same Result line (spotread.c 3061-3075, 3077-3101)::

     Result is XYZ: 120.000000 124.000000 98.000000, D50 Lab: ...
                               CCT = 4890K (Duv 0.0021)
     Closest Planckian temperature = 4885K (DE2K 1.2)
     Closest Daylight temperature  = 4930K (DE2K 0.8)
     Color Rendering Index (Ra) = 95.1 [ R9 = 80.2 ]
      R1  = ...
     Television Lighting Consistency Index 2012 (Qa) = 90.0
     IES TM-30-15 Rf = 93.00 Rg = 101.00 CCT = 4890 Duv = 0.002100

There is no "Ambient = ... Lux" line and no EV line, a bad CCT is
``(Bad CCT)`` alone on its line, and ``(Bad Daylight temperature)`` is
printed WITHOUT a newline (spotread.c 3071), so the Ra line can follow it on
the same line. The colour rendering lines come from the spectrum, which
spotread asks a spectral instrument for by itself (spotread.c 1586-1589).
The Y of such a reading is the diffuser's radiance, not the illuminance:
how much light a homemade diffuser passes is not known, so a diffuser
reading has NO lux (``lux`` is None) and its XYZ is not saved.
"""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path

_NUM = r"([-+]?\d+(?:\.\d*)?)"

RESULT_XYZ_RE = re.compile(r"Result is XYZ:\s*" + _NUM + r"\s+" + _NUM
                           + r"\s+" + _NUM, re.IGNORECASE)
#: a sensor that measures brightness only (``inst2_ambient_mono``)
RESULT_Y_RE = re.compile(r"Result is Y:\s*" + _NUM, re.IGNORECASE)

_AMBIENT_RE = re.compile(r"^Ambient\s*=\s*" + _NUM + r"\s*Lux(?!-)(.*)$",
                         re.IGNORECASE)
_CCT_RE = re.compile(r"CCT\s*=\s*" + _NUM + r"\s*K\s*\(Duv\s*" + _NUM + r"\)",
                     re.IGNORECASE)
_EV_RE = re.compile(r"^Suggested EV @ ISO100 for .*=\s*" + _NUM,
                    re.IGNORECASE)
_PLANCK_RE = re.compile(r"^Closest Planckian temperature\s*=\s*" + _NUM
                        + r"\s*K\s*\(DE2K\s*" + _NUM + r"\)", re.IGNORECASE)
_DAYLIGHT_RE = re.compile(r"^Closest Daylight temperature\s*=\s*" + _NUM
                          + r"\s*K\s*\(DE2K\s*" + _NUM + r"\)", re.IGNORECASE)
_BAD_RE = re.compile(r"^\(Bad (?:Planckian|Daylight) temperature\)",
                     re.IGNORECASE)
#: Emissive with -T (the homemade diffuser): the CCT on a line of its own
_CCT_ONLY_RE = re.compile(r"^CCT\s*=\s*" + _NUM + r"\s*K\s*\(Duv\s*" + _NUM
                          + r"\)", re.IGNORECASE)
_BAD_CCT_ONLY_RE = re.compile(r"^\(Bad CCT\)\s*$", re.IGNORECASE)
_CRI_RE = re.compile(r"^Color Rendering Index \(Ra\)\s*=\s*" + _NUM
                     + r"\s*\[\s*R9\s*=\s*" + _NUM + r"\s*\](.*)$",
                     re.IGNORECASE)
_R_VALUES_RE = re.compile(r"^R\d+\s*=", re.IGNORECASE)
_OTHER_BLOCK_RE = re.compile(
    r"^(?:Television Lighting Consistency Index|IES TM-30-15)", re.IGNORECASE)

#: spotread's refusal of ``-a`` on an instrument without an ambient mode
#: (spotread.c 1427-1431): "Requested ambient light capability," and then
#: "and instrument doesn't support it.", after which it exits.
AMBIENT_REFUSED_RE = re.compile(r"Requested ambient light capability",
                                re.IGNORECASE)
#: The reason spotread prints in brackets on the line after "Spot read failed
#: due to the sensor being in the wrong position" (spotread.c 2324-2326).
REASON_LINE_RE = re.compile(r"^\s*\((.+)\)\s*$")


@dataclass
class AmbientReading:
    """One reading of the light: what spotread said about it, nothing more.

    *xyz* is None for a sensor that measures brightness only; the colour
    temperature fields are None wherever spotread printed none. *lux* is
    None for a reading through a homemade diffuser (*diffuser*), whose
    brightness is not lux."""
    name: str
    lux: "float | None"
    xyz: "tuple[float, float, float] | None" = None
    cct: "float | None" = None
    duv: "float | None" = None
    planckian: "float | None" = None
    planckian_de: "float | None" = None
    daylight: "float | None" = None
    daylight_de: "float | None" = None
    ra: "float | None" = None
    r9: "float | None" = None
    ra_caution: bool = False
    ev: "float | None" = None
    #: brightness only (``Result is Y:``): no colour temperature at all
    mono: bool = False
    #: when the reading was taken (the window sets it), to the second
    taken: "object | None" = None
    #: Never a colour condition; kept so code that walks a list of readings
    #: can ask every entry the same question.
    condition: "str | None" = None
    conditions: "dict | None" = None
    keeps_several: bool = False
    #: read in Emissive mode through a homemade diffuser (an i1Pro without
    #: its ambient head): colour temperature and Ra only, approximate, no lux
    diffuser: bool = False


class AmbientBlock:
    """Collects the lines of one ambient reading.

    :meth:`start` with the Result line, :meth:`feed` every later line (True
    while the line belongs to the block), :meth:`finish` when a line that is
    not part of it arrives, at the next prompt, or when the session ends."""

    def __init__(self) -> None:
        self._r: "AmbientReading | None" = None
        #: the session reads through a homemade diffuser (emissive, -T)
        self.diffuser = False

    @property
    def open(self) -> bool:
        return self._r is not None

    def start(self, line: str) -> bool:
        """Begin a block if *line* is an ambient Result line."""
        m = RESULT_XYZ_RE.search(line)
        if m:
            xyz = (float(m.group(1)), float(m.group(2)), float(m.group(3)))
            if self.diffuser:
                # the Y is the diffuser's radiance, never lux
                self._r = AmbientReading(name="", lux=None, xyz=xyz,
                                         diffuser=True)
            else:
                self._r = AmbientReading(name="", lux=xyz[1], xyz=xyz)
            return True
        m = RESULT_Y_RE.search(line)
        if m:
            self._r = AmbientReading(name="", lux=float(m.group(1)), mono=True)
            return True
        return False

    def feed(self, line: str) -> bool:
        """Take *line* into the open block; False when it is not part of it."""
        r = self._r
        if r is None:
            return False
        s = line.strip()
        if not s:
            return True
        m = _AMBIENT_RE.match(s)
        if m:
            r.lux = float(m.group(1))
            c = _CCT_RE.search(m.group(2))
            if c:
                r.cct, r.duv = float(c.group(1)), float(c.group(2))
            return True
        m = _EV_RE.match(s)
        if m:
            r.ev = float(m.group(1))
            return True
        m = _PLANCK_RE.match(s)
        if m:
            r.planckian, r.planckian_de = float(m.group(1)), float(m.group(2))
            return True
        m = _DAYLIGHT_RE.match(s)
        if m:
            r.daylight, r.daylight_de = float(m.group(1)), float(m.group(2))
            return True
        m = _CRI_RE.match(s)
        if m:
            r.ra, r.r9 = float(m.group(1)), float(m.group(2))
            r.ra_caution = "caution" in m.group(3).lower()
            return True
        m = _CCT_ONLY_RE.match(s)
        if m:
            r.cct, r.duv = float(m.group(1)), float(m.group(2))
            return True
        if _BAD_CCT_ONLY_RE.match(s):
            return True
        m = _BAD_RE.match(s)
        if m:
            # Emissive -T prints "(Bad Daylight temperature)" without a
            # newline, so the Ra line may follow on the same line
            rest = s[m.end():].strip()
            if rest:
                self.feed(rest)
            return True
        if _R_VALUES_RE.match(s) or _OTHER_BLOCK_RE.match(s):
            return True
        return False

    def finish(self) -> "AmbientReading | None":
        r, self._r = self._r, None
        return r

    def drop(self) -> None:
        self._r = None


# ---------------------------------------------------------------------------
# Compared with the light for judging prints (ISO 3664:2009)
# ---------------------------------------------------------------------------
#: ISO 3664:2009 P2, practical appraisal of prints: 500 lux +- 125.
P2_LUX = (375.0, 625.0)
#: ISO 3664:2009 P1, critical comparison: 2000 lux +- 500.
P1_LUX = (1500.0, 2500.0)


def lux_band(lux: float) -> str:
    """Where *lux* falls against ISO 3664: "dark", "p2", "between", "p1" or
    "bright"."""
    if lux < P2_LUX[0]:
        return "dark"
    if lux <= P2_LUX[1]:
        return "p2"
    if lux < P1_LUX[0]:
        return "between"
    if lux <= P1_LUX[1]:
        return "p1"
    return "bright"


def viewing_note(r: AmbientReading) -> str:
    """The plain-words line under a reading: its brightness against the
    light for judging prints, and its colour temperature against D50."""
    from workflow import measurement_messages as M
    if r.diffuser or r.lux is None:
        # through a homemade diffuser: no lux, so no verdict on the
        # brightness; the colour temperature part only
        parts = [M.M_SPOT_DIFFUSER_NOTE.render()[1]]
        if r.cct is not None:
            parts.append(M.M_SPOT_DIFFUSER_CCT.render(cct=f"{r.cct:.0f}")[1])
        else:
            parts.append(M.M_SPOT_AMBIENT_BAD_CCT.render()[1])
        if r.ra is not None and r.ra_caution:
            parts.append(M.M_SPOT_AMBIENT_RA_CAUTION.render()[1])
        return " ".join(parts)
    msg = {"dark": M.M_SPOT_AMBIENT_LUX_DARK, "p2": M.M_SPOT_AMBIENT_LUX_P2,
           "between": M.M_SPOT_AMBIENT_LUX_BETWEEN,
           "p1": M.M_SPOT_AMBIENT_LUX_P1,
           "bright": M.M_SPOT_AMBIENT_LUX_BRIGHT}[lux_band(r.lux)]
    parts = [msg.render()[1]]
    if r.cct is not None:
        parts.append(M.M_SPOT_AMBIENT_CCT.render(cct=f"{r.cct:.0f}")[1])
    elif r.mono:
        parts.append(M.M_SPOT_AMBIENT_MONO.render()[1])
    if r.ra is not None and r.ra_caution:
        parts.append(M.M_SPOT_AMBIENT_RA_CAUTION.render()[1])
    return " ".join(parts)


# ---------------------------------------------------------------------------
# Saving: a CSV of its own, never a .ti3
# ---------------------------------------------------------------------------
CSV_HEAD = ["name", "time", "lux", "CCT_K", "Duv", "planckian_K", "planckian_DE2K",
            "daylight_K", "daylight_DE2K", "Ra", "Ra_caution", "R9", "EV_ISO100",
            "X", "Y", "Z"]
#: added as the LAST column only when the list holds a reading through a
#: homemade diffuser, so a file of ambient readings alone stays exactly as
#: it was: "diffuser" or "ambient" in each row
CSV_MEASURED_WITH = "measured_with"


def _cell(v: "float | None", fmt: str) -> str:
    return "" if v is None else format(v, fmt)


def write_ambient_csv(path: Path, readings: "list[AmbientReading]") -> Path:
    """Write light readings as ``CSV_HEAD``, one row each; an empty cell
    wherever spotread gave no value. Light is never written as a ``.ti3``:
    every ArgyllCMS tool would read that as the colours of a surface."""
    path = Path(path)
    with_diffuser = any(getattr(r, "diffuser", False) for r in readings)
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(CSV_HEAD + ([CSV_MEASURED_WITH] if with_diffuser else []))
        for r in readings:
            diffuser = bool(getattr(r, "diffuser", False))
            # a diffuser reading's XYZ is the diffuser's radiance: not saved,
            # so nobody reads its Y as lux
            x, y, z = (r.xyz if r.xyz is not None and not diffuser
                       else (None, None, None))
            taken = r.taken.isoformat() if r.taken is not None else ""
            row = [
                r.name, taken, _cell(r.lux, ".1f"), _cell(r.cct, ".0f"),
                _cell(r.duv, ".4f"), _cell(r.planckian, ".0f"),
                _cell(r.planckian_de, ".1f"), _cell(r.daylight, ".0f"),
                _cell(r.daylight_de, ".1f"), _cell(r.ra, ".1f"),
                # ArgyllCMS's "(Caution)" after the Ra: "yes" / "no", empty
                # when there is no Ra (#224 review, finding 2)
                "" if r.ra is None else ("yes" if r.ra_caution else "no"),
                _cell(r.r9, ".1f"), _cell(r.ev, ".1f"),
                _cell(x, ".4f"), _cell(y, ".4f"), _cell(z, ".4f"),
            ]
            if with_diffuser:
                row.append("diffuser" if diffuser else "ambient")
            w.writerow(row)
    return path


# ---------------------------------------------------------------------------
# Which kind of instrument, for the words of the windows
# ---------------------------------------------------------------------------
def ambient_kind(model: "str | None") -> "str | None":
    """How the instrument named *model* (spotread's "Instrument Type:")
    measures light: "dial" (ColorMunki / i1Studio / ColorChecker Studio:
    the dial at its top position), "i1pro" (i1Pro, i1Pro 2: a head ArgyllCMS
    cannot see), "i1pro3" (a head it can see), or None (anything else, or
    unknown: general words)."""
    if not model:
        return None
    from core.measure_pace import model_key
    key = model_key(model)
    if key in ("i1pro3", "i1pro3plus"):
        return "i1pro3"
    if key in ("i1pro", "i1pro2"):
        return "i1pro"
    low = model.lower()
    if "colormunki" in low and "display" not in low and "smile" not in low:
        return "dial"
    return None


def position_reason_kind(reason: str) -> "str | None":
    """Which instrument a wrong-position reason comes from (ArgyllCMS 3.5.0):
    "dial" (munki.c: "Sensor should be in ambient position"), "i1pro3"
    (i1pro3.c: "Ambient measurement adapter should be fitted"), "filter"
    (i1d3.c: "Ambient filter should be used"), or None."""
    low = (reason or "").lower()
    if "ambient position" in low:
        return "dial"
    if "ambient measurement adapter" in low:
        return "i1pro3"
    if "ambient filter" in low:
        return "filter"
    return None
