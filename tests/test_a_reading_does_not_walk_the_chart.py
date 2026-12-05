"""4.3.94: ONE READING NO LONGER WALKS THE WHOLE CHART, AND NOTHING ELSE CHANGED.

crismi2's i1iO table run of a 1960-patch honeycomb stalled at row AC ("blocked on row AC"):
on every reading `TabMeasure._note_patches_read` asked which strips are complete, and that
walked every patch of the chart about twice, and each step asked the chart's ``.ti2`` on disk
for its labels again (`labels_for_chart`: an ``is_file`` and a ``stat``). About 15,800
file-system calls per reading on that chart: 85-110 ms here, about 3.6 s on the tester's Mac,
so the GUI fell behind the table. The cost had been there since 4.3.3.

Now the labels are asked ONCE per event (`_chart_labels_once`), each patch's strip is worked
out once per chart (`_read_map_geometry`, keyed on the labels and the patch boxes), the read
patches are counted per strip as they arrive, and the chart's patch total is asked once per
change of the ``.ti2`` (`_expected_total`).

Basti's rule for speedups (5 Dec 2026): prove IDENTICAL behaviour. So the old methods are kept
here VERBATIM (as they were on 272ad3899) and bound onto a second tab, and both tabs are fed the
same readings: an i1iO table run patch by patch with a row dropped and read again, a resume
("Complete it") from a partial measurement on disk, and a hand-read chart in strips and patch
by patch. After every event the two must have made the same preview calls (read map,
progress, table rows, ring, page, overlay, patch info) and hold the same read set, the same
read strips and the same progress figure.
"""
from __future__ import annotations

import json
import os
import random
import types
from dataclasses import replace
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


# ---- the old code, verbatim (ui/tabs/tab_measure.py on 272ad3899) -----------------------------

def _old_chart_labels(self):
    from workflow.layout_engine.labels import labels_for_chart
    try:
        return labels_for_chart(
            self._chart_file_for(getattr(self, "_ti1_path", None)))
    except Exception:      # noqa: BLE001 — labels never block the tab
        from workflow.layout_engine.labels import ChartLabels
        return ChartLabels()


def _old_letters_fully_read(self) -> set:
    got = self._engine_patch_read
    if not got:
        return set()
    need: "dict[str, int]" = {}
    have: "dict[str, int]" = {}
    for boxes in self._patch_boxes:
        for loc in boxes:
            letter = self._strip_of(loc)
            if not letter:
                continue
            need[letter] = need.get(letter, 0) + 1
            if loc in got:
                have[letter] = have.get(letter, 0) + 1
    return {s for s, n in need.items() if n and have.get(s, 0) >= n}


def _old_strip_letters(self) -> list:
    letters = {self._strip_name(s.get("strip", ""))
               for s in self._engine_strips}
    letters |= {self._strip_of(loc)
                for boxes in self._patch_boxes for loc in boxes}
    return sorted(l for l in letters if l)


def _old_update_engine_read_map(self, page: "int | None" = None) -> None:
    page = self._preview.current_page() if page is None else int(page)
    done = self._letters_fully_read()
    eng = {self._strip_name(k): v for k, v in self._engine_read.items()}
    read_map = {}
    for letter in self._strip_letters():
        pg, li, _r = self._locate_strip(letter)
        if pg != page:
            continue
        read_map[li] = bool(eng.get(letter, False) or letter in done)
    self._preview.set_stripe_read_map(read_map)


def _old_refresh_progress(self) -> None:
    import ui.tabs.tab_measure as TM
    preview = getattr(self, "_preview", None)
    if preview is None or not hasattr(preview, "set_measurement_progress"):
        return
    if getattr(self, "_fd9_scan_preview", None):
        self._fd9_update_scan_grid()
    if not self._progress_enabled():
        preview.set_measurement_progress(None, tracking=False)
        return
    try:
        from workflow.measurement_state import (expected_patches,
                                                progress_percent)
        _ti3, ti2 = self._progress_files()
        total = expected_patches(ti2)
        preview.set_measurement_progress(
            progress_percent(self._progress_measured(total), total),
            tracking=True)
    except Exception:      # noqa: BLE001
        TM.log.debug("could not refresh the progress bar", exc_info=True)


_OLD = {"_chart_labels": _old_chart_labels,
        "_letters_fully_read": _old_letters_fully_read,
        "_strip_letters": _old_strip_letters,
        "_update_engine_read_map": _old_update_engine_read_map,
        "_refresh_progress": _old_refresh_progress}


# ---- charts -------------------------------------------------------------------------------------

def _ti1(folder: Path, n: int) -> Path:
    """RGB patches WITH expected XYZ, so the readings look like a measurement."""
    m = ((0.4360747, 0.3850649, 0.1430804), (0.2225045, 0.7168786, 0.0606169),
         (0.0139322, 0.0971045, 0.7141733))
    lines = ['CTI1', '', 'DESCRIPTOR "t"', 'ORIGINATOR "t"', 'NUMBER_OF_FIELDS 7',
             'BEGIN_DATA_FORMAT', 'SAMPLE_ID RGB_R RGB_G RGB_B XYZ_X XYZ_Y XYZ_Z',
             'END_DATA_FORMAT', f'NUMBER_OF_SETS {n}', 'BEGIN_DATA']
    for i in range(n):
        rgb = ((i * 37) % 101, (i * 53) % 101, (i * 71) % 101)
        lin = [((c / 100) / 12.92 if c / 100 <= 0.04045 else ((c / 100 + 0.055) / 1.055) ** 2.4)
               for c in rgb]
        xyz = [100 * sum(m[k][j] * lin[j] for j in range(3)) + 0.4 for k in range(3)]
        lines.append(f"{i + 1} {rgb[0]:.1f} {rgb[1]:.1f} {rgb[2]:.1f} "
                     f"{xyz[0]:.4f} {xyz[1]:.4f} {xyz[2]:.4f}")
    lines.append('END_DATA')
    p = folder / "t.ti1"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p


def _build(tmp_path: Path, kind: str, n: int) -> Path:
    """The chart's ``.ti2``: an i1iO honeycomb (straight or zigzag strips), an i1iO
    rectangular chart, or an i1Pro hand-read strip chart."""
    from workflow.layout_engine.chart import build_from_recipe
    from workflow.layout_engine.presets import default_recipe
    out = tmp_path / kind
    out.mkdir()
    if kind in ("hex_straight", "hex_zigzag"):
        import test_knut_4390_check as K
        r = K._knut_recipe(area_min_patch_mm=5.6 if kind == "hex_straight" else 5.8,
                           margin_top=7.0, margin_right=4.0, margin_bottom=4.0,
                           margin_left=7.5, text_edge_top_mm=4.0, text_edge_mm=4.0,
                           text_edge_clip_mm=4.0, indicator_size_mm=8.0,
                           i1io_hex_turned=(kind == "hex_straight"))
    elif kind == "rect":
        from workflow.layout_engine.page_frame import recipe_to_landscape
        r = replace(recipe_to_landscape(default_recipe("IO2", "A4")), seed=1, dpi=200)
    else:
        r = replace(default_recipe("i1", "A4"), seed=1, dpi=200)
    stem = out / "Trace"
    build_from_recipe(_ti1(out, n), stem, r)
    Path(str(stem) + ".channels.json").write_text(json.dumps(
        {"layout": {"engine": "chromiq", "recipe": r.to_dict()}}), encoding="utf-8")
    return Path(str(stem) + ".ti2")


# ---- the two tabs and what they do --------------------------------------------------------------

_SPIED = ("set_stripe_read_map", "set_measurement_progress", "set_table_rows",
          "highlight_patch", "show_page", "set_patch_overlay", "set_patch_info",
          "forget_patches", "highlight_stripe")


def _ser(v):
    from PyQt6.QtCore import QPoint, QPointF, QRect, QRectF
    from PyQt6.QtGui import QColor
    if isinstance(v, QRect):
        return ["R", v.x(), v.y(), v.width(), v.height()]
    if isinstance(v, QRectF):
        return ["RF", v.x(), v.y(), v.width(), v.height()]
    if isinstance(v, (QPoint, QPointF)):
        return ["P", v.x(), v.y()]
    if isinstance(v, QColor):
        return ["C", v.name()]
    if isinstance(v, dict):
        return {str(k): _ser(x) for k, x in sorted(v.items(), key=lambda kv: str(kv[0]))}
    if isinstance(v, (set, frozenset)):
        return sorted((_ser(x) for x in v), key=lambda x: json.dumps(x, sort_keys=True))
    if isinstance(v, (list, tuple)):
        return [_ser(x) for x in v]
    if v is None or isinstance(v, (int, float, str, bool)):
        return v
    return type(v).__name__


class _Side:
    """One tab and the record of what it showed."""

    def __init__(self, tmp_path, name, old):
        from PyQt6.QtCore import QSettings
        from core.argyll_runner import ArgyllRunner
        from core.settings import AppSettings
        from ui.tabs.tab_measure import TabMeasure
        s = AppSettings()
        s._qs = QSettings(str(tmp_path / f"{name}.ini"), QSettings.Format.IniFormat)
        s.set("custom_output_path", str(tmp_path / f"out-{name}"))
        s.set("sound_enabled", False)
        self.tab = TabMeasure(ArgyllRunner(s), s)
        self.calls: list = []
        for meth in _SPIED:
            real = getattr(self.tab._preview, meth)

            def spy(*a, _real=real, _m=meth, **k):
                self.calls.append([_m, _ser(list(a)), _ser(k)])
                return _real(*a, **k)
            setattr(self.tab._preview, meth, spy)
        if old:
            for meth, fn in _OLD.items():
                setattr(self.tab, meth, types.MethodType(fn, self.tab))

    def state(self):
        t = self.tab
        return {"read": sorted(t._engine_patch_read),
                "done": sorted(t._letters_fully_read()),
                "letters": t._strip_letters(),
                "progress": len(getattr(t, "_progress_locs", ())),
                "measured": t._progress_measured(),
                "rows_done": sorted(getattr(t, "_table_rows_done", None) or [])}

    def close(self):
        self.tab.close()
        self.tab.deleteLater()


def _step(sides, what, fn):
    for s in sides:
        s.calls.clear()
        fn(s.tab)
    old, new = sides
    assert new.calls == old.calls, f"{what}: the preview was told something else"
    assert new.state() == old.state(), f"{what}: the tab holds something else"


def _table_stream(tmp_path, ti2, sides_factory):
    """A table run patch by patch (rows from the chart's i1iO side file): row 3 dropped and
    read again, half the rows, then a new tab resumes from the partial .ti3 on disk."""
    side = json.loads(ti2.with_suffix(".i1io.json").read_text(encoding="utf-8"))
    rows = [(pi, ri, [q.get("loc") for q in st.get("patches", [])])
            for pi, pg in enumerate(side["pages"]) for ri, st in enumerate(pg["strips"])]
    rnd = random.Random(7)
    got_xyz: dict = {}

    def begin(tab, from_files):
        tab.set_ti1_path(ti2)
        tab._table_sheet = side
        tab._table_patch_by_patch = True
        tab._table_expected = tab._table_chart_expected(ti2)
        tab._begin_live_expected()
        tab._reset_progress(from_files=from_files)

    sides = sides_factory("a")
    _step(sides, "start", lambda t: begin(t, False))
    exp = sides[0].tab._table_expected

    def read_row(pi, ri, locs):
        _step(sides, f"row_start {ri}", lambda t: t._on_table_progress(
            {"event": "row_start", "page": pi + 1, "row": ri + 1, "locs": locs,
             "kind": "spot"}))
        for loc in locs:
            _step(sides, f"next {loc}", lambda t: t._on_table_progress(
                {"event": "patch_next", "loc": loc}))
            xyz = [round(v * (1 + rnd.uniform(-0.04, 0.04)), 4)
                   for v in (exp.get(loc) or [50.0, 50.0, 50.0])]
            got_xyz[loc] = xyz
            _step(sides, f"read {loc}", lambda t: t._on_table_progress(
                {"event": "patch_read", "loc": loc, "xyz": xyz}))
        _step(sides, f"row_end {ri}", lambda t: t._on_table_progress(
            {"event": "row_end", "page": pi + 1, "row": ri + 1, "status": "read"}))

    half = len(rows) // 2
    for i, (pi, ri, locs) in enumerate(rows[:half]):
        read_row(pi, ri, locs)
        if i == 2:
            _step(sides, "row dropped", lambda t: t._on_table_progress(
                {"event": "row_dropped", "page": pi + 1, "row": ri + 1, "locs": locs,
                 "why": "row_not_in_its_place"}))
            for loc in locs:
                got_xyz.pop(loc, None)
            read_row(pi, ri, locs)
    _step(sides, "end", lambda t: t._on_table_progress({"event": "end"}))
    for s in sides:
        s.close()

    # RESUME ("Complete it"): the partial measurement on disk, a new tab, the rest read
    from workflow.measurement_report import parse_ti3
    d = parse_ti3(ti2)
    sid = {d.sample_locs[i]: s for i, s in enumerate(d.sample_ids)}
    lines = ["CTI3", "", 'DESCRIPTOR "t"', 'ORIGINATOR "t"', "NUMBER_OF_FIELDS 5",
             "BEGIN_DATA_FORMAT", "SAMPLE_ID SAMPLE_LOC XYZ_X XYZ_Y XYZ_Z", "END_DATA_FORMAT",
             f"NUMBER_OF_SETS {len(got_xyz)}", "BEGIN_DATA"]
    lines += [f'{sid[loc]} "{loc}" {x[0]:.4f} {x[1]:.4f} {x[2]:.4f}'
              for loc, x in got_xyz.items()]
    lines.append("END_DATA")
    ti2.with_suffix(".ti3").write_text("\n".join(lines) + "\n", encoding="ascii")
    sides = sides_factory("b")
    _step(sides, "open with a measurement", lambda t: t.set_ti1_path(ti2))
    _step(sides, "read from disk", lambda t: t._note_measurement_on_disk())
    assert sides[1].tab._engine_patch_read, "the resume read nothing from disk"
    _step(sides, "resume", lambda t: begin(t, True))
    for pi, ri, locs in rows[half:]:
        read_row(pi, ri, locs)
    _step(sides, "end", lambda t: t._on_table_progress({"event": "end"}))
    final = sides[1].state()
    for s in sides:
        s.close()
    return final


def _hand_stream(ti2, sides):
    rnd = random.Random(11)
    _step(sides, "open", lambda t: t.set_ti1_path(ti2))
    _step(sides, "progress", lambda t: t._reset_progress(from_files=False))
    t0 = sides[0].tab
    exp = t0._table_chart_expected(ti2)
    by_strip: dict = {}
    for boxes in t0._patch_boxes:
        for loc in boxes:
            by_strip.setdefault(t0._strip_of(loc), []).append(loc)
    strips = sorted(by_strip, key=lambda s: (len(s), s))
    _step(sides, "session map", lambda t: t._on_session_map(
        [{"strip": s, "read": False} for s in strips]))

    def xyz(loc):
        return [round(v * (1 + rnd.uniform(-0.04, 0.04)), 4)
                for v in (exp.get(loc) or [50.0, 50.0, 50.0])]

    half = len(strips) // 2
    for s in strips[:half] + [strips[1]]:            # strip B read again
        pats = [{"loc": loc, "xyz": xyz(loc)} for loc in by_strip[s]]

        def strip(t, s=s, pats=pats):
            t._on_strip_measured({"strip": s, "patches": [dict(p) for p in pats]})
            t._count_strip_progress({"strip": s, "patches": pats})
        _step(sides, f"strip {s}", strip)
    for s in strips[half:]:
        for loc in by_strip[s]:
            x = xyz(loc)

            def patch(t, loc=loc, x=x):
                t._on_patch_measured({"loc": loc, "xyz": list(x)})
                t._count_patch_progress({"loc": loc})
            _step(sides, f"patch {loc}", patch)
    return sides[1].state()


@pytest.fixture
def beta():
    import workflow.i1io.support as sup
    sup.set_enabled_for_this_process(True)
    yield
    sup.set_enabled_for_this_process(None)


@pytest.mark.parametrize("kind,n", [("hex_straight", 300), ("hex_zigzag", 300), ("rect", 400)])
def test_a_table_run_shows_exactly_what_it_showed_before(qapp, beta, tmp_path, kind, n):
    ti2 = _build(tmp_path, kind, n)

    def sides(tag):
        return [_Side(tmp_path, f"old-{tag}", True), _Side(tmp_path, f"new-{tag}", False)]
    final = _table_stream(tmp_path, ti2, sides)
    # and the stream really did something: patches read, strips completed
    assert final["read"] and final["done"]


def test_a_hand_read_chart_shows_exactly_what_it_showed_before(qapp, tmp_path):
    ti2 = _build(tmp_path, "hand", 300)
    sides = [_Side(tmp_path, "old", True), _Side(tmp_path, "new", False)]
    try:
        final = _hand_stream(ti2, sides)
    finally:
        for s in sides:
            s.close()
    assert final["done"] and final["read"]


# ---- the cost of one reading ----------------------------------------------------------------------

def _fs_calls_per_reading(qapp, tmp_path, kind, n):
    """os.stat / open calls made while the tab takes one table reading."""
    import builtins
    import io
    ti2 = _build(tmp_path, kind, n)
    side = _Side(tmp_path, f"fs-{kind}-{n}", False)
    t = side.tab
    t.set_ti1_path(ti2)
    t._table_sheet = json.loads(ti2.with_suffix(".i1io.json").read_text(encoding="utf-8"))
    t._table_patch_by_patch = True
    t._table_expected = t._table_chart_expected(ti2)
    t._begin_live_expected()
    t._reset_progress(from_files=False)
    locs = [loc for boxes in t._patch_boxes for loc in boxes]
    count = {"n": 0}
    real_stat, real_open = os.stat, builtins.open

    def stat(*a, **k):
        count["n"] += 1
        return real_stat(*a, **k)

    def opn(*a, **k):
        count["n"] += 1
        return real_open(*a, **k)
    per = []
    try:
        for loc in locs[:40]:
            x = list(t._table_expected.get(loc) or [50.0, 50.0, 50.0])
            os.stat, builtins.open, io.open = stat, opn, opn
            count["n"] = 0
            try:
                t._on_table_progress({"event": "patch_read", "loc": loc, "xyz": x})
            finally:
                os.stat, builtins.open, io.open = real_stat, real_open, real_open
            per.append(count["n"])
    finally:
        side.close()
    return per


def test_one_reading_makes_a_few_file_system_calls_whatever_the_chart_size(
        qapp, beta, tmp_path):
    """Before the fix: about 8 calls per patch of the chart per reading (15,800 on 1960
    patches). Now a small constant that does not grow with the chart (13 on 5 Dec 2026: the
    labels once, the patch total once, the settings the reading's judgement asks)."""
    small = _fs_calls_per_reading(qapp, tmp_path, "hex_straight", 300)
    large = _fs_calls_per_reading(qapp, tmp_path / "l", "hex_straight", 1960) \
        if (tmp_path / "l").mkdir() is None else None
    assert max(small[1:]) <= 30, small
    assert max(large[1:]) <= 30, large
    assert max(large[1:]) == max(small[1:]), (small, large)
