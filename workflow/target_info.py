"""Target information: the printer, the inks, the paper and the media setting
a chart is printed with (4.3.94; pharmacist's request, printerknowledge forum
post 150610).

ONE PLACE FOR THE FOUR FIELDS. The Create Chart group, the chart's sidecar,
the per-target store (``create_chart_ui["target_info"]``), the presets, the
placeholders and the clip border's Notes box all read the names from here.

* The values print on the Notes box's existing lines
  (``raster.notes_rows``); a field left empty stays a line to write on, so a
  chart whose four fields are empty is byte-identical to one made before
  this existed.
* They are the placeholders ``{printer}``, ``{ink}``, ``{paper_type}`` and
  ``{media}`` (``{paper}`` is the paper SIZE and keeps that meaning).
* What a person typed is remembered, newest first, per field, in one global
  list (``AppSettings["target_info_history"]``): it is "your setup", not a
  run's (per_target_settings.md §1.1). Forgetting an entry only edits that
  list; no run, chart or preset is touched.
"""
from __future__ import annotations

import json
import logging

log = logging.getLogger(__name__)

#: The four fields, in the order the group and the Notes box show them.
FIELDS: tuple[str, ...] = ("printer", "ink", "paper_type", "media")

#: The key in ``create_chart_ui``, the chart's sidecar and a user preset.
KEY = "target_info"

#: The AppSettings key of the remembered (typed) entries.
HISTORY_KEY = "target_info_history"

#: How many typed entries each field remembers.
HISTORY_MAX = 15

#: The longest value the Notes box prints whole; a longer one is shortened
#: with "…" there (the placeholders print the full text).
BAND_MAX_CHARS = 60


def clean(info) -> dict:
    """*info* as the four fields, each a trimmed single-line string ("" when
    absent). Anything that is not a dict is no information at all."""
    out = {k: "" for k in FIELDS}
    if not isinstance(info, dict):
        return out
    for k in FIELDS:
        v = info.get(k, "")
        if v is None:
            v = ""
        out[k] = " ".join(str(v).split())
    return out


def is_empty(info) -> bool:
    """True when none of the four fields holds anything."""
    return not any(clean(info).values())


def placeholder_values(info) -> dict:
    """The placeholder values for *info*: the four tokens, "" when unknown
    (the `{rundescription}` rule, T7.4)."""
    return clean(info)


def band_value(text: str) -> str:
    """*text* as the Notes box prints it: whole up to `BAND_MAX_CHARS`, else
    shortened with an ellipsis."""
    t = " ".join(str(text or "").split())
    if len(t) <= BAND_MAX_CHARS:
        return t
    return t[:BAND_MAX_CHARS - 1].rstrip() + "…"


# ---------------------------------------------------------------- history --

def _parse_history(raw) -> dict:
    if isinstance(raw, dict):
        doc = raw
    else:
        try:
            doc = json.loads(raw) if raw else {}
        except (ValueError, TypeError):
            log.warning("target information: the remembered entries could "
                        "not be read; starting with none")
            doc = {}
    out: dict = {}
    for k in FIELDS:
        vals = doc.get(k) if isinstance(doc, dict) else None
        seen: list[str] = []
        for v in vals if isinstance(vals, list) else []:
            t = " ".join(str(v).split())
            if t and t.casefold() not in {s.casefold() for s in seen}:
                seen.append(t)
        out[k] = seen[:HISTORY_MAX]
    return out


def history(settings) -> dict:
    """The remembered entries, ``{field: [newest first]}``."""
    try:
        return _parse_history(settings.get(HISTORY_KEY, ""))
    except Exception:      # noqa: BLE001 - a list is never worth a failure
        log.debug("target information: history unreadable", exc_info=True)
        return {k: [] for k in FIELDS}


def _store(settings, doc: dict) -> None:
    settings.set(HISTORY_KEY, json.dumps(
        {k: list(doc.get(k) or []) for k in FIELDS}, ensure_ascii=False,
        sort_keys=True))


def remember(settings, field: str, value: str,
             *, not_typed: "list[str] | tuple[str, ...]" = ()) -> bool:
    """Put *value* at the top of *field*'s remembered list. Entries that are
    offered anyway (*not_typed*: an installed printer, a driver's media) are
    not remembered. Returns whether the list changed."""
    if field not in FIELDS:
        return False
    v = " ".join(str(value or "").split())
    if not v or v.casefold() in {str(s).casefold() for s in not_typed}:
        return False
    doc = history(settings)
    vals = [s for s in doc[field] if s.casefold() != v.casefold()]
    new = ([v] + vals)[:HISTORY_MAX]
    if new == doc[field]:
        return False
    doc[field] = new
    _store(settings, doc)
    return True


def forget(settings, field: str, value: str) -> bool:
    """Remove *value* from *field*'s remembered list (only that list: a run,
    a chart or a preset that holds the value keeps it). Returns whether it
    was there."""
    if field not in FIELDS:
        return False
    doc = history(settings)
    v = " ".join(str(value or "").split()).casefold()
    vals = [s for s in doc[field] if s.casefold() != v]
    if len(vals) == len(doc[field]):
        return False
    doc[field] = vals
    _store(settings, doc)
    log.info("target information: forgot a typed %s entry", field)
    return True


# ------------------------------------------------- printer / driver media --

def installed_printers() -> list[tuple[str, str]]:
    """``[(display name, queue)]`` of the printers this computer has: CUPS on
    macOS and Linux (the name macOS shows, its printer-info), the spooler on
    Windows. Empty when nothing can be read; never raises."""
    try:
        from workflow.print_manager import PrintModule
        queues = PrintModule().detect_printers()
    except Exception:      # noqa: BLE001
        log.debug("target information: no printer list", exc_info=True)
        return []
    infos: dict = {}
    try:
        import cups      # type: ignore[import-not-found]
        infos = cups.Connection().getPrinters()
    except Exception:      # noqa: BLE001 - Windows, or no CUPS
        infos = {}
    out = []
    for q in queues:
        name = str((infos.get(q) or {}).get("printer-info") or q)
        out.append((name, q))
    return out


#: The option names (and label words) that carry the media type and the
#: print quality, as Print Chart's reader names them
#: (`PrintModule._CATEGORY_SEARCHES`, rows 3 and 4).
def _media_and_quality(options: dict) -> tuple[list[tuple[str, str]],
                                               list[tuple[str, str]], str, str]:
    from workflow.print_manager import PrintModule
    media_names = PrintModule._CATEGORY_SEARCHES[2][0]
    qual_names = PrintModule._CATEGORY_SEARCHES[3][0]
    media: list = []
    qual: list = []
    m_opt = q_opt = ""
    for name, (label, pairs) in options.items():
        lab = str(label).lower()
        if not media and (name in media_names or any(
                w in lab for w in PrintModule._CATEGORY_SEARCHES[2][1])):
            media, m_opt = list(pairs), name
        elif not qual and (name in qual_names or any(
                w in lab for w in PrintModule._CATEGORY_SEARCHES[3][1])):
            qual, q_opt = list(pairs), name
    return media, qual, m_opt, q_opt


def driver_media(queue: str) -> list[str]:
    """The media types the printer's driver offers (Print Chart's own
    reader, `PrintModule.query_options`), as their labels. Windows: only a
    PostScript driver's PPD has them. Empty when unknown; never raises."""
    if not queue:
        return []
    try:
        from workflow.print_manager import PrintModule
        media, _q, _m, _qo = _media_and_quality(
            PrintModule().query_options(queue))
        return [str(lbl) for lbl, _raw in media if str(lbl).strip()]
    except Exception:      # noqa: BLE001
        log.debug("target information: no media list", exc_info=True)
        return []


def from_print_settings(print_settings: dict,
                        options_reader=None,
                        display_name=None) -> dict:
    """What a run's stored Print Chart settings say about the printer and
    the media (per_target_settings.md §5a): ``{"printer": …, "media": …}``,
    either "" when not known. *options_reader(queue)* gives the driver's
    option table (default: `PrintModule.query_options`) so a raw value can be
    named by its label; *display_name(queue)* names a queue."""
    out = {"printer": "", "media": ""}
    if not isinstance(print_settings, dict):
        return out
    queue = str(print_settings.get("printer") or "").strip()
    if not queue:
        return out
    try:
        if display_name is None:
            names = dict((q, n) for n, q in installed_printers())
            out["printer"] = names.get(queue, queue)
        else:
            out["printer"] = str(display_name(queue) or queue)
    except Exception:      # noqa: BLE001
        out["printer"] = queue
    rows = (print_settings.get("printer_options") or {}).get(queue) or {}
    if not isinstance(rows, dict) or not rows:
        return out
    try:
        if options_reader is None:
            from workflow.print_manager import PrintModule
            options_reader = PrintModule().query_options
        media, qual, m_opt, q_opt = _media_and_quality(options_reader(queue))
    except Exception:      # noqa: BLE001
        return out
    parts = []
    for opt, pairs in ((m_opt, media), (q_opt, qual)):
        raw = rows.get(opt) if opt else None
        if raw is None:
            continue
        lbl = next((str(lb) for lb, rv in pairs if str(rv) == str(raw)), "")
        if lbl:
            parts.append(lbl)
    out["media"] = " / ".join(parts)
    return out
