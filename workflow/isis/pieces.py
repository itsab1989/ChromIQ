"""AN i1iSis CHART ON A SHEET ITS MODEL CANNOT TAKE: which pieces it is cut into.

THE RULE (the owner's rulings of 25 Nov 2026, no choice for the person):

* a paper the chosen model takes is ONE chart, as before: its short side is
  no wider than the model's slot (230 mm, XL 330 mm) and its long side no
  longer than 660 mm. Whether it fits is decided from the paper and the model
  ONLY (never from the margins or from whether the chart could be fed as
  printed). A landscape code of such a paper (A4R, LetterR; on the XL also
  420 x 297 and 483 x 329) is the same sheet: one chart, laid out upright,
  never cut (`page_mm`);
* any other paper is cut into pieces, each a chart page of its own with
  today's 5 mm margins, cut along a thin grey line that has 5 mm of white on
  both sides. A sheet a little too wide becomes ONE piece trimmed to the
  model's width at the sheet's full length;
* pieces are at most 226 x 356 mm (XL 326 x 483.5): the slot with room to
  spare, and no longer than the charts on record as read. Which pieces: the
  most patches, less `LAYING_COSTS` for every piece fed and `CUT_COSTS` for
  every cut, among equal shares of the sheet, the same shares trimmed to the
  largest piece, and A4 / Letter (XL also A3 / Tabloid) cut out of it;
* ON A PIECE THE INSTRUMENT'S REACH COUNTS `CUT_ROOM_MM` LESS
  (`workflow.isis.chart.Options.piece_room`): a piece is cut by hand, and a
  cut that strays outward into the 5 mm of white beyond its grey line moves
  the right markers that much further from the edge that guides the piece.

THE DIVISION IS RESOLVED ONCE, AT GENERATE, AND STORED in the chart's own
record and nowhere else: its token (``isis1;<model>;...``) in the recipe kept
with the chart (``channels.json``), the ``.ti2`` keyword `KEYWORD` and the
side file (schema 2, a ``sheet`` block). Never in presets, defaults or the
per-target settings. A stored chart is drawn again only as its record says,
and only when the recipe kept with it agrees with that record (`judge`).

Shared with the i1iO table: only `workflow.i1io.pieces.Plan` (places, cuts,
turn, `to_sheet` / `from_sheet`), and the composing of the printed sheets
(`workflow.i1io.sheets`, through its ``record`` keyword). Qt free.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from core.logger import get_logger
from workflow.i1io.pieces import Plan

from . import chart_facts as F
from .support import MODEL_STANDARD, MODEL_XL, model_of

log = get_logger(__name__)

#: The recipe field / build-kwargs key: "" = today's rule, else the token of
#: the division a stored chart was made with (or `NOT_TRUSTED`).
PIECES_KEY = "isis_pieces"
#: A stored chart of one sheet (no division).
ONE = "one"
#: What a stored recipe carries when the chart's own record contradicts it,
#: is damaged, or is an earlier version's on a sheet that now divides: never
#: a division, refused wherever a chart is built from it. Written with the
#: reason after it (``not-trusted;earlier``), so the refusal can say why.
NOT_TRUSTED = "not-trusted"


def is_not_trusted(token) -> bool:
    """Whether *token* is `NOT_TRUSTED`, with or without its reason."""
    t = str(token or "")
    return t == NOT_TRUSTED or t.startswith(NOT_TRUSTED + ";")


def reason_of(token) -> str:
    """The reason a `NOT_TRUSTED` token carries ("damaged" without one)."""
    t = str(token or "")
    return t.split(";", 1)[1] if t.startswith(NOT_TRUSTED + ";") else \
        "damaged"
#: The build-kwargs key under which a build hands on the page it resolved.
PIECE_MM_KEY = "_isis_piece_mm"
#: The ``.ti2`` keyword of a chart in pieces (the token).
KEYWORD = "CHROMIQ_ISIS_PIECES"
#: The token's first field (the version of this record).
TOKEN_PREFIX = "isis1"
#: The side file's schema of a chart in pieces (one sheet: `chart.SCHEMA`).
SCHEMA_PIECES = 2
#: The largest piece, across and along the feed.
WIDEST_MM = {MODEL_STANDARD: 226.0, MODEL_XL: 326.0}
LONGEST_MM = {MODEL_STANDARD: 356.0, MODEL_XL: 483.5}
#: The white beside a cut line, and what a cut may stray into it. WHY 5 mm:
#: it is the WHOLE white on the far side of the line (the neighbour's 5 mm
#: margin), the most a cut can take outward without cutting into the next
#: piece; nothing measured says a person strays that far. It is the
#: conservative choice: it only costs columns (a 226 mm piece gets 30, not
#: 31), it never lets a marker leave the reach. The texts ask for a cut
#: "not more than 2 mm off"; a 2 mm allowance alone would allow 31 columns
#: there (the marker would end exactly at 218 mm), with no room for a cut
#: that strays a little more. The design's pinned table rests on 5 mm.
CUT_ROOM_MM = 5.0
#: About what one more piece fed, and one more cut, costs, in patches.
LAYING_COSTS = 100
CUT_COSTS = 50
#: No piece is narrower than this (X-Rite's narrowest chart).
NARROWEST_MM = 60.0
#: No sheet is longer than this (a whole roll).
LONGEST_SHEET_MM = 20000.0
#: The sheet image's TIFF Software tag (`workflow.i1io.sheets`).
SHEET_MARK = "ChromIQ i1iSis sheet of pieces"
#: The side file of the chart (`workflow.i1io.sheets` reads the page count).
SIDE_SUFFIX = ".isis.json"
_EPS = 0.01


class PieceRecordError(ValueError):
    """The recorded division of a chart cannot be trusted: nothing is built
    or read by it. ``reason``: "damaged", "contradiction", "earlier" or
    "newer" (`refusal_text`)."""

    def __init__(self, message: str, reason: str = "damaged") -> None:
        super().__init__(message)
        self.reason = reason


def _side(model: str) -> "tuple[float, float]":
    return F.PAPER_W_MM.value[model][1], F.PAPER_LEN_MM.value[1]


def fits_model(sheet_mm, model) -> bool:
    """Whether the model takes the sheet as it is (either way round): from
    the paper and the model only."""
    s, l_ = sorted(float(v) for v in sheet_mm)
    wide, long_ = _side(model_of(model))
    return s <= wide + 1e-6 and l_ <= long_ + 1e-6


def page_mm(sheet_mm, model) -> "tuple[float, float]":
    """The page a chart on a sheet the model takes is laid out on: the sheet
    upright (a landscape code is the same sheet, fed short side first)."""
    w, h = (float(v) for v in sheet_mm)
    if fits_model((w, h), model) and w > h:
        return h, w
    return w, h


@lru_cache(maxsize=1024)
def _patches(short: float, long_: float, model: str) -> int:
    """The patches of i1Profiler's default chart (6 mm patches, 5 mm margins)
    on a piece of this size; 0 when none can be read from it."""
    from . import chart as C
    try:
        o = C.Options(model=model, piece_room=CUT_ROOM_MM)
        c, r = C.limits(o, short, long_)
        if c < 1 or r < 1:
            return 0
        g = C.grid_for(c * r, short, long_, o)
        s = C.sheet_for(g, short, long_, o)
        C.check_sheet(s)
        if s.cut_reasons:
            return 0
        return c * r
    except Exception:     # noqa: BLE001 - no layout, no piece
        return 0


def _cuts(c: int, r: int, w: float, h: float, cw: float, ch: float) -> int:
    return (sum(1 for i in range(1, c + 1) if cw * i < w - _EPS)
            + sum(1 for j in range(1, r + 1) if ch * j < h - _EPS))


def _sizes(w: float, h: float, model: str):
    """Every piece size (short, long) that is tried."""
    wide, long_ = WIDEST_MM[model], LONGEST_MM[model]
    out = set()
    for c in range(1, 10):
        for r in range(1, 10):
            s, l_ = sorted((round(w / c, 3), round(h / r, 3)))
            out.add((round(min(s, wide), 3), round(min(l_, long_), 3)))
    trims = [(210.0, 297.0), (215.9, 279.4)]
    if model == MODEL_XL:
        trims += [(297.0, 420.0), (279.4, 431.8)]
    out.update(trims)
    return sorted(out)


def _candidates(w: float, h: float, model: str):
    """``(score, -pieces, -cuts, cols, rows, cell w, cell h)`` of every
    division of the sheet."""
    for s, l_ in _sizes(w, h, model):
        if s < NARROWEST_MM - 1e-6 or s > WIDEST_MM[model] + 1e-6 \
                or l_ > LONGEST_MM[model] + 1e-6:
            continue
        n = _patches(s, l_, model)
        if n < 1:
            continue
        for cw, ch in {(s, l_), (l_, s)}:
            c = int(math.floor(w / cw + 1e-6))
            r = int(math.floor(h / ch + 1e-6))
            if c < 1 or r < 1:
                continue
            k = _cuts(c, r, w, h, cw, ch)
            yield (n * c * r - LAYING_COSTS * c * r - CUT_COSTS * k,
                   -(c * r), -k, c, r, cw, ch)


def _grid(w: float, h: float, c: int, r: int, cw: float, ch: float,
          turn: int) -> Plan:
    """The plan of *c* by *r* cells of *cw* x *ch* mm from the sheet's top
    left corner, in the order a person holding the sheet so that its pieces
    stand upright reads them: left to right, then down (a sheet whose pieces
    lie turned is held turned a quarter counter-clockwise)."""
    if turn:
        order = [(i, j) for i in reversed(range(c)) for j in range(r)]
    else:
        order = [(i, j) for j in range(r) for i in range(c)]
    cut_x = [round(cw * i, 3) for i in range(1, c + 1) if cw * i < w - _EPS]
    cut_y = [round(ch * j, 3) for j in range(1, r + 1) if ch * j < h - _EPS]
    return Plan((round(w, 3), round(h, 3)),
                (round(min(cw, ch), 3), round(max(cw, ch), 3)), turn,
                tuple((round(cw * i, 3), round(ch * j, 3)) for i, j in order),
                tuple(cut_x), tuple(cut_y))


@lru_cache(maxsize=256)
def _plan(w: float, h: float, model: str) -> "Plan | None":
    if fits_model((w, h), model):
        return None
    best = max(_candidates(w, h, model), default=None, key=lambda b: b[:3])
    if best is None:
        return None
    _s, _n, _k, c, r, cw, ch = best
    return _grid(w, h, c, r, cw, ch, 1 if cw > ch + _EPS else 0)


def rule_plan(sheet_mm, model) -> "Plan | None":
    """Today's division of a sheet for the model (None: one chart, or a
    sheet no piece can be cut from)."""
    w, h = (round(float(v), 3) for v in sheet_mm)
    return _plan(w, h, model_of(model))


# ---- the token -------------------------------------------------------------

def token_of(plan: Plan, model) -> str:
    """``isis1;<model>;sheet=...;piece=...;turn=..;at=...;cut_x=..;cut_y=..``."""
    return f"{TOKEN_PREFIX};{model_of(model)};" + plan.token.split(";", 1)[1]


def _sound(plan: Plan, model: str) -> bool:
    """Whether *plan* is a division this rule could make: every number finite
    and in range, a sheet the model does not take, pieces upright and within
    the largest piece, in a full grid from the sheet's corner, in reading
    order, cut where they end."""
    flat = (*plan.sheet_mm, *plan.piece_mm, *plan.cut_x, *plan.cut_y,
            *(v for p in plan.places for v in p))
    if not plan.places or not all(0.0 <= v <= LONGEST_SHEET_MM for v in flat):
        return False                                   # (nan is neither)
    pw, ph = plan.piece_mm
    if not (NARROWEST_MM - _EPS <= pw <= ph + _EPS) \
            or pw > WIDEST_MM[model] + _EPS or ph > LONGEST_MM[model] + _EPS \
            or fits_model(plan.sheet_mm, model):
        return False
    cw, ch = plan.cell_mm
    # every cell of the sheet that holds a whole piece is a piece
    c = int(math.floor(plan.sheet_mm[0] / cw + 1e-6))
    r = int(math.floor(plan.sheet_mm[1] / ch + 1e-6))
    if c < 1 or r < 1 or c * r != plan.count:
        return False
    want = _grid(*plan.sheet_mm, c, r, cw, ch, plan.turn)

    def same(a, b):
        return len(a) == len(b) and all(abs(x - y) <= 0.05
                                        for x, y in zip(a, b))
    return (same(plan.cut_x, want.cut_x) and same(plan.cut_y, want.cut_y)
            and len(plan.places) == len(want.places)
            and all(same(p, q) for p, q in zip(plan.places, want.places)))


def from_token(token) -> "tuple[str, Plan] | None":
    """``(model, plan)`` of a token this version writes and could have made,
    else None."""
    text = str(token or "")
    parts = text.split(";")
    if len(parts) < 3 or parts[0] != TOKEN_PREFIX \
            or parts[1] not in (MODEL_STANDARD, MODEL_XL):
        return None
    try:
        f = dict(p.split("=", 1) for p in parts[2:])

        def pair(s, sep="x"):
            a, b = s.split(sep)
            return float(a), float(b)

        def nums(s):
            return tuple(float(v) for v in s.split(",") if v)
        plan = Plan(pair(f["sheet"]), pair(f["piece"]), int(f["turn"]),
                    tuple(pair(p, ",") for p in f["at"].split("/")),
                    nums(f["cut_x"]), nums(f["cut_y"]))
    except (KeyError, ValueError, AttributeError, TypeError):
        return None
    if plan.turn not in (0, 1) or not _sound(plan, parts[1]):
        return None
    return parts[1], plan


def stored_plan(token, sheet_mm, model) -> Plan:
    """The division *token* names, of this very sheet and model;
    `PieceRecordError` for anything else."""
    got = from_token(token)
    if got is None:
        raise PieceRecordError(f"no division of this version: {token!r}")
    m, plan = got
    if m != model_of(model) or not all(
            abs(a - float(b)) < 0.02 for a, b in zip(plan.sheet_mm, sheet_mm)):
        raise PieceRecordError("the division is of another sheet or model",
                               "contradiction")
    return plan


def plan_for(sheet_mm, model, choice: str = "") -> "Plan | None":
    """The pieces of a sheet (None: one chart): today's rule for *choice* "",
    else the stored division (ONE: none). `PieceRecordError` for one that
    cannot be trusted (NOT_TRUSTED, damaged, another sheet's)."""
    text = str(choice or "")
    if not text:
        return rule_plan(sheet_mm, model)
    if text == ONE:
        return None
    if is_not_trusted(text):
        raise PieceRecordError("the chart's record is not trusted",
                               reason_of(text))
    return stored_plan(text, sheet_mm, model)


# ---- the one door ----------------------------------------------------------

def _of(source, key: str, default=None):
    if isinstance(source, dict):
        return source.get(key, default)
    return getattr(source, key, default)


def _is_isis(source) -> bool:
    if str(_of(source, "instrument") or "") != "XRISIS":
        return False
    from .support import isis_enabled
    return isis_enabled()


def _sheet_mm(source) -> "tuple[float, float] | None":
    from workflow.layout_engine.papers import dimensions_mm
    try:
        return dimensions_mm(str(_of(source, "paper") or "A4"))
    except (ValueError, TypeError):
        return None


def plan_of(source, *, strict: bool = False) -> "Plan | None":
    """The plan of build kwargs or of a `LayoutRecipe` (None: one chart).
    *strict* (a build): a division that cannot be trusted raises
    `PieceRecordError`; otherwise (an estimate) today's rule stands in."""
    sheet = _sheet_mm(source)
    if sheet is None:
        return None
    model = model_of(_of(source, "isis_model"))
    choice = str(_of(source, PIECES_KEY) or "")
    try:
        return plan_for(sheet, model, choice)
    except PieceRecordError:
        if strict:
            raise
        return rule_plan(sheet, model)


def piece_mm_of(source) -> "tuple[float, float]":
    """What one chart page is laid out on: the piece of a divided sheet, the
    sheet upright when the model takes it."""
    if isinstance(source, dict) and source.get(PIECE_MM_KEY):
        w, h = source[PIECE_MM_KEY]
        return float(w), float(h)
    plan = plan_of(source)
    if plan is not None:
        return plan.piece_mm
    sheet = _sheet_mm(source) or (210.0, 297.0)
    return page_mm(sheet, model_of(_of(source, "isis_model")))


def is_piece(source) -> bool:
    """Whether the page of *source* is a piece of a divided sheet."""
    if isinstance(source, dict) and source.get(PIECE_MM_KEY):
        return bool(source.get("_isis_divided"))
    return plan_of(source) is not None


def pieces_on(source) -> int:
    """The pieces of one printed sheet (1 for a chart of one sheet)."""
    plan = plan_of(source)
    return plan.count if plan is not None else 1


def sheets_of(pages: int, source) -> int:
    return -(-int(pages) // pieces_on(source))


def patches_on_a_sheet(per_piece: int, source) -> int:
    return int(per_piece) * pieces_on(source)


# ---- the chart's own record ------------------------------------------------

def _ti2_keyword(ti2: Path) -> "str | None":
    try:
        with open(ti2, encoding="utf-8", errors="replace") as fh:
            head = fh.read(12000)
    except OSError:
        return None
    m = re.search(r'^%s\s+"([^"]*)"' % KEYWORD, head, re.M)
    return m.group(1) if m else None


def record_of(chart_ti2) -> "tuple[str, Plan | None] | None":
    """``(model, plan)`` recorded with the i1iSis chart *chart_ti2* (plan
    None: a chart of one sheet); None for a chart that is not an i1iSis
    chart (its ``.ti2`` does not name the i1iSis, whatever lies beside it).
    `PieceRecordError` when the record cannot be trusted."""
    from .support import chart_names_isis, read_side_file, side_file_for
    ti2 = Path(chart_ti2)
    if chart_names_isis(ti2) is not True:
        return None
    try:
        return _record_of(ti2, read_side_file, side_file_for)
    except PieceRecordError:
        raise
    except Exception as exc:      # noqa: BLE001 - any damage is the one answer
        raise PieceRecordError(f"damaged: {type(exc).__name__}: {exc}") \
            from exc


def _record_of(ti2: Path, read_side_file, side_file_for):
    from .chart import SCHEMA
    side_path = side_file_for(ti2)
    doc = read_side_file(ti2)
    if side_path.is_file() and not isinstance(doc, dict):
        raise PieceRecordError("the side file cannot be read")
    in_ti2 = _ti2_keyword(ti2)
    if not isinstance(doc, dict):
        if in_ti2 is not None:
            raise PieceRecordError("the side file of a chart in pieces is "
                                   "missing")
        raise PieceRecordError("the chart has no side file")
    schema = doc.get("schema")
    if isinstance(schema, (int, float)) and not isinstance(schema, bool) \
            and schema > SCHEMA_PIECES:
        raise PieceRecordError(f"schema {schema!r}", "newer")
    model = model_of(doc.get("model"))
    if schema == SCHEMA:
        if in_ti2 is not None or doc.get("sheet") is not None:
            raise PieceRecordError("the side file and the .ti2 disagree",
                                   "contradiction")
        return model, None
    if schema != SCHEMA_PIECES:
        raise PieceRecordError(f"schema {schema!r}")
    block = doc.get("sheet")
    token = block.get("token") if isinstance(block, dict) else None
    if not token or token != in_ti2:
        raise PieceRecordError("the side file and the .ti2 disagree",
                               "contradiction")
    got = from_token(token)
    if got is None or got[0] != model:
        raise PieceRecordError("the recorded division is damaged")
    plan = got[1]

    def near(a, b) -> bool:                # (nan is near nothing)
        return len(a) == len(b) and all(abs(float(x) - float(y)) <= 0.05
                                        for x, y in zip(a, b))
    if not near(plan.piece_mm, doc["paper_mm"]):
        raise PieceRecordError("the pages are not the pieces' size")
    pages = doc["pages_detail"]
    if not pages or len(pages) != int(doc["pages"]):
        raise PieceRecordError("the pages are not recorded")
    for n, page in enumerate(pages):
        at, place = plan.sheet_of(n)
        p = page["piece"]
        if (p["sheet"], p["place"], p["turn"]) != (at + 1, place + 1,
                                                   plan.turn) \
                or not near(plan.places[place], p["place_mm"]):
            raise PieceRecordError("a page is another piece's")
    return model, plan


@dataclass(frozen=True)
class Verdict:
    """What a stored recipe may be built as: *token* (ONE, a division, or
    NOT_TRUSTED with the reason), and why not (*reason*, "" when it may)."""
    token: str
    reason: str = ""

    @property
    def trusted(self) -> bool:
        return not self.reason


def _refused(reason: str) -> Verdict:
    return Verdict(f"{NOT_TRUSTED};{reason}", reason)


def judge(stored, chart_ti2, *, paper=None, model=None) -> Verdict:
    """THE ONE CHECK OF A STORED i1iSis RECIPE against its chart's own record
    (Restore Used Chart, Regenerate, the patch set editor, Manual after a
    Restore). The record's division when the recipe agrees with it (a recipe
    without one takes the record's); NOT_TRUSTED, with the reason, when they
    contradict each other, the record is damaged or a newer version's, or
    the chart is an earlier version's on a sheet that today is cut into
    pieces or laid out turned. *paper* / *model*: the recipe's."""
    stored = str(stored or "")
    try:
        got = record_of(chart_ti2)
    except PieceRecordError as exc:
        log.warning("i1iSis: %s: the pieces' record is not trusted: %s",
                    Path(chart_ti2).name, exc)
        return _refused(exc.reason)
    if got is None:
        return Verdict(stored or ONE)
    rec_model, plan = got
    own = token_of(plan, rec_model) if plan is not None else ONE
    if stored not in ("", own) or (model is not None
                                   and model_of(model) != rec_model):
        log.warning("i1iSis: %s: the stored recipe and the chart's record "
                    "disagree", Path(chart_ti2).name)
        return _refused("contradiction")
    if paper is not None:
        from workflow.layout_engine.papers import dimensions_mm
        try:
            sheet = dimensions_mm(str(paper))
        except (ValueError, TypeError):
            return _refused("damaged")
        if plan is not None:
            if not all(abs(a - b) < 0.02 for a, b in zip(plan.sheet_mm, sheet)):
                return _refused("contradiction")
        else:
            from .support import read_side_file
            side = read_side_file(chart_ti2) or {}
            try:
                made = tuple(float(v) for v in side["paper_mm"])
            except (KeyError, TypeError, ValueError):
                return _refused("damaged")
            if rule_plan(sheet, rec_model) is not None or any(
                    abs(a - b) > 0.05
                    for a, b in zip(made, page_mm(sheet, rec_model))):
                return _refused("earlier")
    return Verdict(own)


def recipe_token(stored, chart_ti2=None, *, paper=None, model=None) -> str:
    """`judge`'s token for a recipe stored with a chart; without the chart's
    files there, as stored ("" stays today's rule: a sheet the model cannot
    take is never laid out whole again)."""
    stored = str(stored or "")
    if chart_ti2 is None or not Path(chart_ti2).is_file():
        return stored
    return judge(stored, chart_ti2, paper=paper, model=model).token


# ---- words -----------------------------------------------------------------

def refusal_text(reason: str) -> str:
    """M-ISIS-PIECES-REFUSED: why a stored i1iSis chart is not drawn again."""
    from core.i18n import tr
    from workflow import measurement_messages as mm
    return tr({"earlier": mm._ISIS_PIECES_EARLIER,
               "newer": mm._ISIS_PIECES_NEWER}.get(reason,
                                                   mm._ISIS_PIECES_RECORD_BAD))


def info_text(plan: Plan, sheets: int, patches: int) -> str:
    """M-ISIS-PIECES-INFO: what is printed, cut and fed (behind the (i))."""
    from core.i18n import count_phrase, tr
    from workflow import measurement_messages as mm
    w, h = plan.piece_mm
    return tr(mm._ISIS_PIECES_INFO).format(
        sheets=count_phrase(sheets, tr("1 sheet"), tr("{n} sheets")),
        pieces=count_phrase(sheets * plan.count, tr("1 piece"),
                            tr("{n} pieces")),
        patches=patches, piece=f"{w:g} x {h:g} mm")


def summary_line(plan: Plan, pages: int) -> str:
    """The plain count line (no explanation): "2 pieces of 210 x 297 mm on
    each sheet, 1 sheet"."""
    from core.i18n import count_phrase, tr
    w, h = plan.piece_mm
    sheets = -(-int(pages) // plan.count)
    return tr("{pieces} of {piece} on each sheet, {sheets}").format(
        pieces=count_phrase(plan.count, tr("1 piece"), tr("{n} pieces")),
        piece=f"{w:g} x {h:g} mm",
        sheets=count_phrase(sheets, tr("1 sheet"), tr("{n} sheets")))
