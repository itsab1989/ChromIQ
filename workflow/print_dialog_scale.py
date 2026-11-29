"""Would the macOS print dialog print the chart at anything but 100 %? (item 73)

The dialog route opens the macOS print dialog at 100 % (``print_frames`` sets
``scalingFactor`` 1.0 and the chart's own paper). Until 4.3.73 nothing looked
at what the person changed in it, so a chart could go out scaled and every
patch land somewhere the instrument does not expect. A chart is never
measurable scaled, so ChromIQ refuses BEFORE anything is sent and says what to
change (M-PRINT-DIALOG-SCALED).

What the dialog can change that changes the chart's size on paper, and where
each is read back after it closed (keys from Apple's ``PMPrintSettingsKeys.h``,
PrintCore; the values live in ``NSPrintInfo.printSettings()``):

``printSettings()`` spells every dot of a key as an underscore
(``com_apple_print_PageToPaperMappingType``); both spellings are read.

* the Scale field (``NSPrintPanelShowsScaling``): ``NSPrintInfo.scalingFactor``;
* Paper Handling, "Scale to fit paper size" with a destination paper:
  ``com.apple.print.PageToPaperMappingType`` 2 (``kPMPageToPaperMappingScaleToFit``)
  and ``com.apple.print.PageToPaperMappingMediaName``. Ticked with the very
  paper the chart is formatted for it changes nothing, so that is let through;
* Layout, "Pages per Sheet": ``com.apple.print.PrintSettings.PMLayoutNUp`` with
  ``PMLayoutRows`` x ``PMLayoutColumns``;
* ``fit-to-page`` (``kPMFitToPageKey``, "true"), and the CUPS options a saved
  preset can carry into the ticket (``number-up``, ``scaling``,
  ``natural-scaling``, ``print-scaling`` fit / fill).

Not here, because they are already checked: a paper smaller than the chart
(``workflow.overhang``, ``ChartOverPaper``), a paper the PostScript printer
does not take (``PaperNotOnPrinter``), the colour matching (locked before and
after the dialog and read back from CUPS, ``workflow.print_ticket``). A paper
LARGER than the chart is not a fault: the chart is centred on it at 100 %.

Pure Python on plain values, so it is tested on any platform with planted
dialog states; ``faults_of_print_info`` is the one place that reads them from
a real ``NSPrintInfo``.
"""
from __future__ import annotations

import re

from core.logger import get_logger

log = get_logger(__name__)

KEY_MAPPING_TYPE = "com.apple.print.PageToPaperMappingType"
KEY_MAPPING_MEDIA = "com.apple.print.PageToPaperMappingMediaName"
KEY_NUP = "com.apple.print.PrintSettings.PMLayoutNUp"
KEY_ROWS = "com.apple.print.PrintSettings.PMLayoutRows"
KEY_COLUMNS = "com.apple.print.PrintSettings.PMLayoutColumns"
KEY_FIT_TO_PAGE = "fit-to-page"
#: kPMPageToPaperMappingScaleToFit
MAPPING_SCALE_TO_FIT = 2

#: a scale closer to 100 % than this is 100 % (the field takes whole percent)
SCALE_TOLERANCE = 0.005
#: points; a paper this close to the chart's is the same paper
PAPER_TOLERANCE_PT = 1.5

FAULT_SCALE = "scale"
FAULT_SCALE_TO_FIT_PAPER = "scale_to_fit_paper"
FAULT_PAGES_PER_SHEET = "pages_per_sheet"
FAULT_FIT_TO_PAGE = "fit_to_page"


def _number(value) -> "float | None":
    if isinstance(value, bool):
        return float(value)
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return None


def _truthy(value) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    n = _number(value)
    if n is not None:
        return n != 0
    return str(value).strip().lower() in ("true", "yes", "on")


def _percent(scaling: float) -> str:
    p = scaling * 100.0
    return f"{p:.0f}" if abs(p - round(p)) < 0.05 else f"{p:.1f}"


def media_size_pt(name: str, ppd_text: "str | None") -> "tuple[float, float] | None":
    """The size of the paper called *name* in points: from the PPD's
    ``*PaperDimension`` (by keyword, case ignored), else from a PWG
    self-describing name ("iso_a4_210x297mm", "na_letter_8.5x11in"); None
    when it cannot be told."""
    if not name:
        return None
    want = name.strip().lower()
    if ppd_text:
        for key, w, h in re.findall(
                r'^\*PaperDimension\s+([^/:\s]+)[^:]*:\s*"\s*([\d.]+)\s+([\d.]+)\s*"',
                ppd_text, re.M):
            if key.lower() == want:
                return float(w), float(h)
    m = re.search(r"_([\d.]+)x([\d.]+)(mm|in)$", want)
    if m:
        per = 72.0 / 25.4 if m.group(3) == "mm" else 72.0
        return float(m.group(1)) * per, float(m.group(2)) * per
    return None


def _same_size(a, b, tol: float = PAPER_TOLERANCE_PT) -> bool:
    return ((abs(a[0] - b[0]) <= tol and abs(a[1] - b[1]) <= tol)
            or (abs(a[0] - b[1]) <= tol and abs(a[1] - b[0]) <= tol))


def scale_faults(scaling: "float | None", settings: "dict | None",
                 paper_pt: "tuple[float, float] | None" = None,
                 ppd_text: "str | None" = None) -> "list[tuple[str, dict]]":
    """Every setting of the closed dialog that would print the chart at
    anything but 100 %, as ``(fault, values)``: *scaling* is
    ``NSPrintInfo.scalingFactor`` (1.0 = 100 %), *settings* its
    ``printSettings()``, *paper_pt* the paper the chart is formatted for
    after the dialog, *ppd_text* the chosen printer's PPD. Empty: 100 %."""
    # NSPrintInfo.printSettings() hands the PrintCore keys over with their
    # dots as underscores ("com_apple_print_PageToPaperMappingType"; measured
    # 2026-11-29, macOS 27.2), so both spellings are read as one
    s = {str(k).replace(".", "_"): v for k, v in dict(settings or {}).items()}
    s.update({k: s[k.replace(".", "_")] for k in (
        KEY_MAPPING_TYPE, KEY_MAPPING_MEDIA, KEY_NUP, KEY_ROWS, KEY_COLUMNS)
        if k.replace(".", "_") in s})
    faults: "list[tuple[str, dict]]" = []
    if scaling is not None and abs(float(scaling) - 1.0) > SCALE_TOLERANCE:
        faults.append((FAULT_SCALE, {"percent": _percent(float(scaling))}))
    for key in ("scaling", "natural-scaling"):
        n = _number(s.get(key)) if key in s else None
        if n is not None and abs(n - 100.0) > 0.5 and not any(
                f == FAULT_SCALE for f, _ in faults):
            faults.append((FAULT_SCALE, {"percent": _percent(n / 100.0)}))

    if _number(s.get(KEY_MAPPING_TYPE)) == MAPPING_SCALE_TO_FIT:
        dest = media_size_pt(str(s.get(KEY_MAPPING_MEDIA) or ""), ppd_text)
        if dest is None or paper_pt is None or not _same_size(dest, paper_pt):
            faults.append((FAULT_SCALE_TO_FIT_PAPER, {}))

    rows = _number(s.get(KEY_ROWS)) or 1.0
    cols = _number(s.get(KEY_COLUMNS)) or 1.0
    nup_said = s.get(KEY_NUP)
    sheets = int(round(rows * cols))
    cups_nup = _number(s.get("number-up"))
    if sheets > 1 and (nup_said is None or _truthy(nup_said)):
        faults.append((FAULT_PAGES_PER_SHEET, {"n": sheets}))
    elif cups_nup is not None and cups_nup > 1:
        faults.append((FAULT_PAGES_PER_SHEET, {"n": int(cups_nup)}))

    if _truthy(s.get(KEY_FIT_TO_PAGE)) or str(
            s.get("print-scaling") or "").strip().lower() in ("fit", "fill"):
        faults.append((FAULT_FIT_TO_PAGE, {}))
    return faults


def faults_of_print_info(print_info, ppd_text: "str | None" = None):
    """:func:`scale_faults` read from a real ``NSPrintInfo`` after the dialog.
    A value that cannot be read is left out (never a fault by itself)."""
    try:
        scaling = float(print_info.scalingFactor())
    except Exception:  # noqa: BLE001
        scaling = None
    try:
        settings = dict(print_info.printSettings())
    except Exception:  # noqa: BLE001
        settings = {}
    try:
        size = print_info.paperSize()
        paper = (float(size.width), float(size.height))
    except Exception:  # noqa: BLE001
        paper = None
    return scale_faults(scaling, settings, paper, ppd_text)


class ChartWouldBeScaled(RuntimeError):
    """The print dialog closed with settings that print the chart at anything
    but 100 % (:func:`scale_faults`). Nothing was sent."""

    def __init__(self, faults: "list[tuple[str, dict]]"):
        super().__init__("the print dialog would scale the chart: " + ", ".join(
            f"{f} {v}" if v else f for f, v in faults))
        self.faults = list(faults)


def changes_text(faults: "list[tuple[str, dict]]") -> str:
    """The lines of M-PRINT-DIALOG-SCALED's {changes}, translated, one per
    fault, in the order the dialog shows them."""
    from core.i18n import tr
    from workflow import measurement_messages as MM
    line = {FAULT_SCALE: MM._SCALED_SCALE,
            FAULT_SCALE_TO_FIT_PAPER: MM._SCALED_TO_FIT_PAPER,
            FAULT_PAGES_PER_SHEET: MM._SCALED_PAGES_PER_SHEET,
            FAULT_FIT_TO_PAGE: MM._SCALED_FIT_TO_PAGE}
    out = []
    for fault, values in faults:
        text = line.get(fault)
        if text:
            out.append("• " + tr(text).format(**values))
    return "\n".join(out)
