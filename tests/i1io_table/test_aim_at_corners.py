"""AIM AT: OUTER PATCH CORNERS (the i1iO table Beta, 2026-11-29; the table owner on issue 129).

On a page without aiming crosses the person may aim at the OUTER CORNER of each corner patch
instead of its centre (the Measure tab's "Aim at (charts without crosses)"). Only the three sheet
points the p1 readings are fitted to change (``scan.aims_of``):

* the corner point is the printed patch's corner on every layout (the page image itself);
* with the corners aimed, every patch and run-end target is the one the centres give, and the
  wire is the wire of the centres, except the front creep's X (half a patch along the row,
  for the safety review); centres mode is 4.3.69's wire (tools: the study folder's wire compare);
* the mix-up (centres aimed while corners are expected, or the reverse) is refused, its cause
  named, and never switched by itself; crosses are never changed;
* the aimed front grows by at most half a strip; the arm's targets do not move;
* the Measure tab's box: only with the Beta and a table chart, greyed for a chart with crosses
  on every page, stored per target and by Save as Defaults, read at START, as tall as the
  Manual panel's other combo boxes in every appearance;
* the aiming page names the corner and its patch, and the preview rings that point.
"""
from __future__ import annotations

import json

import pytest

from tests.i1io_table import job_harness as H
from tests.i1io_table import reader_sim as RS
from tests.i1io_table.test_window import open_window, settings  # noqa: F401
from tests.i1io_table.test_window_in_the_measure_tab import beta, tab  # noqa: F401
from tests.i1io_table.window_sim import WindowSim
from workflow import measurement_messages as M
from workflow.i1io.table import geometry as geo
from workflow.i1io.table import job as J
from workflow.i1io.table import scan as sc
from workflow.i1io.table import spot as sp

pytestmark = pytest.mark.timeout(300, method="thread")

#: the layouts a chart without crosses can have (page 0 of each is aimed at its corner patches)
LAYOUTS = {
    "standard 10x8": (552, {}),
    "compact 8x8": (1000, dict(patch_w=8.0, patch_h=8.0, i1io_limits=2)),
    "no spacers": (1000, dict(spacer_mode="none")),
    "5.5 mm strips, 3 mm gap": (1000, dict(patch_w=5.5, patch_h=10.0, strip_gap=3.0,
                                           i1io_limits=2)),
    "inter-patch gap": (500, dict(inter_patch=1.0, i1io_limits=2)),
    "edge spacers": (1000, dict(edge_spacers=True)),
    "Letter": (520, dict(paper="Letter")),
}


def _build_chart(folder, n, crosses=False, **kw):
    from tests.test_i1io_aiming_marks import _build
    from workflow.i1io import support
    before = support._latched
    support.set_enabled_for_this_process(True)
    try:
        _build(folder, n, i1io_crosses=crosses, **kw)
    finally:
        support._latched = before
    return json.loads(next(folder.glob("*.i1io.json")).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def charts(tmp_path_factory):
    out = {}
    for name, (n, kw) in LAYOUTS.items():
        folder = tmp_path_factory.mktemp("aim_at")
        out[name] = (folder, _build_chart(folder, n, **kw))
    return out


@pytest.fixture(scope="module")
def std(charts):
    return charts["standard 10x8"]


def _aims(sheet, at, origin=H.DEMO_ORIGIN):
    return H.demo_aims(sheet, origin, at=at)


# ---- 1. the corner point is the printed corner ------------------------------------------------

@pytest.mark.parametrize("name", list(LAYOUTS))
def test_the_corner_point_is_the_printed_corner_of_the_patch(charts, name):
    """In the page image: 0.4 mm inside the point (on both axes) is the patch's ink, 0.4 mm
    outside on either axis or both is paper. So the point is the corner of the printed patch
    (not of a spacer, a gap or an edge bar), whichever layout."""
    from PIL import Image
    folder, sheet = charts[name]
    tifs = sorted(folder.glob("*.tif"))
    k = float(sheet["generation"]["dpi"]) / 25.4
    im = Image.open(tifs[0]).convert("L")
    aims = sc.aims_of(sheet, 0, "corners")
    assert [a["target"] for a in aims] == ["patch"] * 3, name
    for a in aims:
        cx, cy = a["centre_mm"]
        x, y = a["page_mm"]
        sx, sy = (1 if x > cx else -1), (1 if y > cy else -1)
        assert abs(abs(x - cx) - sheet["patch_mm"][0] / 2) < 1e-6
        assert abs(abs(y - cy) - sheet["patch_mm"][1] / 2) < 1e-6

        def at(dx, dy):
            return im.getpixel((int(round((x + dx) * k)), int(round((y + dy) * k))))
        assert at(-sx * 0.4, -sy * 0.4) < 200, (name, a["patch"])          # the patch's ink
        for dx, dy in ((sx, sy), (sx, -sy), (-sx, sy)):
            assert at(dx * 0.4, dy * 0.4) == 255, (name, a["patch"], dx, dy)   # paper


@pytest.mark.parametrize("name", list(LAYOUTS))
def test_the_corner_faces_away_from_the_block_on_both_sides(charts, name):
    """Mark 1 lies beyond every patch centre to the table's top left, mark 2 to its bottom
    left, mark 3 to its bottom right (in table mm, as the sheet lies)."""
    _folder, sheet = charts[name]
    cents = [sc.sheet_table_mm(sheet, q["centre_mm"])
             for st in sheet["pages"][0]["strips"] for q in st["patches"]]
    xs, ys = [c[0] for c in cents], [c[1] for c in cents]
    a1, a2, a3 = (sc.sheet_table_mm(sheet, a["page_mm"]) for a in sc.aims_of(sheet, 0, "corners"))
    assert a1[0] < min(xs) and a1[1] < min(ys)
    assert a2[0] < min(xs) and a2[1] > max(ys)
    assert a3[0] > max(xs) and a3[1] > max(ys)


def test_centres_and_crosses_are_never_changed(std):
    _f, sheet = std
    assert sc.aims_of(sheet, 0) is not None
    assert sc.aims_of(sheet, 0, "centres") == sorted(sheet["pages"][0]["aim_points"],
                                                     key=lambda a: a["number"])
    demo = H.demo_sheet()                                    # crosses on its page
    assert sc.aims_of(demo, 0, "corners") == sc.aims_of(demo, 0, "centres")
    assert all("aim_at" not in a for a in sc.aims_of(demo, 0, "corners"))
    with pytest.raises(sc.PlanRefused):
        sc.aims_of(sheet, 0, "middles")
    # the side file is never written into
    before = json.dumps(sheet, sort_keys=True)
    sc.aims_of(sheet, 0, "corners")
    assert json.dumps(sheet, sort_keys=True) == before


# ---- 2. the same targets, the same wire ----------------------------------------------------

@pytest.mark.parametrize("name", list(LAYOUTS))
def test_corner_aims_give_every_target_the_centres_give(charts, name):
    _f, sheet = charts[name]
    fits = {}
    for at in ("centres", "corners"):
        mm = [tuple(sc.sheet_table_mm(sheet, a["page_mm"])) for a in sc.aims_of(sheet, 0, at)]
        fits[at] = geo.fit_alignment(mm, _aims(sheet, at))
    # the person's aims are whole table units (0.1 mm): where half a patch is not a whole
    # number of units (2.75 mm on 5.5 mm strips) a target may lie one unit apart, never more
    exact = all(abs(10 * v / 2 - round(10 * v / 2)) < 1e-9 for v in sheet["patch_mm"])
    worst = 0
    for k in range(sp.rows_on_page(sheet, 0)):
        a = sp.plan_row(sheet, 0, k, fits["centres"], 10 ** 6, kind="spot")
        b = sp.plan_row(sheet, 0, k, fits["corners"], 10 ** 6, kind="spot")
        for p, q in zip(a.patches, b.patches):
            worst = max(worst, abs(p.target[0] - q.target[0]), abs(p.target[1] - q.target[1]))
        assert len(a.patches) == len(b.patches)
    ra = sc.sheet_rows(sheet, 0, fits["centres"], front_y=10 ** 6, cap_y=10 ** 6)
    rb = sc.sheet_rows(sheet, 0, fits["corners"], front_y=10 ** 6, cap_y=10 ** 6)
    for p, q in zip(ra, rb):
        for u, v in ((p.start, q.start), (p.end, q.end)):
            worst = max(worst, abs(u[0] - v[0]), abs(u[1] - v[1]))
        if exact:
            assert (p.m0, p.m2) == (q.m0, q.m2), name
    assert worst == 0 if exact else worst <= 1, (name, worst)


def _sitting(tmp_path, sheet, at, origin):
    job, sim, _helper, _run = RS.make_reading_job(tmp_path, sheet=sheet,
                                                  aims=_aims(sheet, at, origin),
                                                  ask_after_each_step=False)
    assert job.set_options([], aim_at=at).ok
    p = H.Person(job, sim, {J.Confirm.FRONT_CHOICE: "go on"})
    for s in ("open", "calibrate", "align"):
        r = p.drive(getattr(job, s)())
        assert r.ok, (s, r.reason, r.detail)
    crept = job.front_need is not None
    if crept:
        assert p.drive(job.creep()).ok
    r = p.drive(job.read_row())
    assert r.ok and r.detail["read"] == r.detail["patches"], r.reason
    log = job.diag.log_path.read_text(encoding="utf-8")
    job.close()
    return list(sim.received), crept, log, job


@pytest.mark.parametrize("y", [700, 1100])
def test_the_wire_is_the_centres_wire_but_for_the_front_creep_x(std, tmp_path, y):
    """A sitting (open, calibrate, align, the creep when the sheet lies far forward, a row):
    every line sent with the corners aimed is the line sent with the centres, except the front
    creep's m0 X, which follows the frontmost aim: half a patch along the row (5 mm on 10 mm
    patches), never across (safety review: the creep's starting point)."""
    _f, sheet = std
    a, crept_a, _la, _ja = _sitting(tmp_path / "c", sheet, "centres", (1650, y))
    b, crept_b, log, jb = _sitting(tmp_path / "k", sheet, "corners", (1650, y))
    assert crept_a == crept_b == (y == 1100)
    assert len(a) == len(b)
    diff = [(x, z) for x, z in zip(a, b) if x != z]
    if not crept_a:
        assert diff == []
    else:
        assert diff and all(x.startswith(";m0") and z.startswith(";m0") for x, z in diff)
        half = int(round(10 * sheet["patch_mm"][1] / 2))
        assert {int(z[3:7], 16) - int(x[3:7], 16) for x, z in diff} == {half}
        assert {int(z[7:11], 16) - int(x[7:11], 16) for x, z in diff} == {0}
    assert "aimed at the outer corner of each of its three corner patches (aim at: corners)" in log
    assert "(the outer top-left corner of corner patch A1" in log
    assert jb.aimed_ways == {0: "corners"}


def test_the_aimed_front_grows_by_half_a_strip_at_most(std):
    _f, sheet = std
    al = {}
    for at in ("centres", "corners"):
        mm = [tuple(sc.sheet_table_mm(sheet, a["page_mm"])) for a in sc.aims_of(sheet, 0, at)]
        al[at] = geo.fit_alignment(mm, _aims(sheet, at))
    grow = al["corners"].aimed_front_y() - al["centres"].aimed_front_y()
    assert 0 <= grow <= int(round(10 * sheet["patch_mm"][0] / 2)) + 1, grow
    # the frontmost aim: the same X give or take half a patch along, half a strip further front
    fa = max(al["centres"].readings, key=lambda p: p[1])
    fb = max(al["corners"].readings, key=lambda p: p[1])
    assert abs(abs(fb[0] - fa[0]) - 10 * sheet["patch_mm"][1] / 2) <= 1
    assert abs(fb[1] - fa[1] - 10 * sheet["patch_mm"][0] / 2) <= 1


def test_a_sheet_laid_at_the_very_edge_is_refused_with_the_usual_advice(std, tmp_path):
    """fit_alignment keeps the three aims inside CAP_AREA: corners lie a little further out, so
    an edge sheet is refused (lay it further in) a few mm earlier; nothing moves."""
    _f, sheet = std
    mm = [tuple(sc.sheet_table_mm(sheet, a["page_mm"])) for a in sc.aims_of(sheet, 0, "corners")]
    # the sheet laid so far left that the left corner aims lie beyond where the table's own
    # move to the aiming place stops the arm; with the centres the same sheet is accepted
    base = _aims(sheet, "corners")
    shift = geo.CAP_AREA.xmax - base[0][0] + 3
    aims = [(x + shift, y) for x, y in base]
    cmm = [tuple(sc.sheet_table_mm(sheet, a["page_mm"])) for a in sc.aims_of(sheet, 0)]
    geo.fit_alignment(cmm, [(x + shift, y) for x, y in _aims(sheet, "centres")])
    with pytest.raises(geo.AlignmentRefused, match="mark 1 was aimed at"):
        geo.fit_alignment(mm, aims)
    job, sim, _h, _r = RS.make_reading_job(tmp_path, sheet=sheet, aims=aims,
                                           ask_after_each_step=False)
    assert job.set_options([], aim_at="corners").ok
    p = H.Person(job, sim)
    for s in ("open", "calibrate"):
        assert p.drive(getattr(job, s)()).ok
    r = p.drive(job.align())
    assert r.kind == J.Kind.REFUSED and r.reason == "aims_outside_area"
    assert r.detail.get("sheet_move") and r.detail.get("aim_at") == "corners"
    from tests.i1io_table.test_job_safety import moves
    last_aim = [n for _s, c, _d, n, _m in p.asked if c == J.Confirm.AIMED][-1]
    assert moves(sim.received[last_aim:]) == []   # nothing moved over the sheet after the aims
    assert job.alignment is None
    job.close()


# ---- 3. the mix-up is refused, its cause named ---------------------------------------------

@pytest.mark.parametrize("name", ["standard 10x8", "compact 8x8", "5.5 mm strips, 3 mm gap"])
@pytest.mark.parametrize("expected,aimed", [("corners", "centres"), ("centres", "corners")])
def test_the_other_way_aimed_is_refused_and_named(charts, tmp_path, name, expected, aimed):
    from ui import i1io_table_window as W
    _f, sheet = charts[name]
    job, sim, _h, _r = RS.make_reading_job(tmp_path, sheet=sheet, aims=_aims(sheet, aimed),
                                           ask_after_each_step=False)
    assert job.set_options([], aim_at=expected).ok
    p = H.Person(job, sim)
    for s in ("open", "calibrate"):
        assert p.drive(getattr(job, s)()).ok
    r = p.drive(job.align())
    assert r.kind == J.Kind.REFUSED and r.reason.startswith("aims_distance"), r.reason
    want = "patch_centres" if aimed == "centres" else "patch_corners"
    assert r.detail["aimed_at"] == want and r.detail["aim_at"] == expected
    assert job.alignment is None and job.aim_at == expected       # never switched by itself
    text = W.reason_text(r.reason, {**r.detail, "aim_target": "patch"})
    msg = (M.M_I1IO_DRIVE_AIMS_WERE_CENTRES if aimed == "centres"
           else M.M_I1IO_DRIVE_AIMS_WERE_CORNERS)
    assert msg.render()[1] in text
    assert "printed smaller or larger" not in text and "%" not in text
    job.close()


def test_the_right_way_is_not_named_as_a_mix_up(std, tmp_path):
    _f, sheet = std
    for at in ("centres", "corners"):
        job, sim, _h, _r = RS.make_reading_job(tmp_path / at, sheet=sheet,
                                               aims=_aims(sheet, at), ask_after_each_step=False)
        assert job.set_options([], aim_at=at).ok
        p = H.Person(job, sim)
        for s in ("open", "calibrate", "align"):
            assert p.drive(getattr(job, s)()).ok, s
        job.close()


def test_an_unknown_way_is_refused_and_the_way_is_kept_for_the_sitting(std, tmp_path):
    _f, sheet = std
    job, sim, _h, _r = RS.make_reading_job(tmp_path, sheet=sheet, aims=_aims(sheet, "corners"),
                                           ask_after_each_step=False)
    r = job.set_options([], aim_at="middles")
    assert r.kind == J.Kind.REFUSED and r.reason == "aim_at_unknown"
    assert job.aim_at == "centres"
    assert job.set_options([], aim_at="corners").ok
    assert job.set_options([]).ok and job.aim_at == "corners"       # None keeps it
    p = H.Person(job, sim)
    assert p.drive(job.open()).ok
    assert job.set_options([], aim_at="centres").reason == "already_opened"
    assert job.aim_at == "corners"
    job.close()


# ---- 4. the window: the aiming page, the ring's point, the refusal words -----------------

def test_the_aiming_page_names_the_corner_and_its_patch(qtbot, monkeypatch, tmp_path, settings,
                                                        std):
    _f, sheet = std
    win, sim, run, p, saved, finished = open_window(
        qtbot, monkeypatch, tmp_path, settings, asking=True, sheet=sheet, aim_at="corners",
        sim=WindowSim(press=True, aims=_aims(sheet, "corners")))
    events = []
    win.progress.connect(events.append)
    p.script.update({"front_choice": "Go forward carefully, my hands are away"})
    aims = sc.aims_of(sheet, 0, "corners")
    seen = []
    for _ in range(80):
        page = p.page()
        if page == "aimed":
            seen.append((win._title.text(), win._text.text()))
        if p.at_the_rows(page) or (page == "first_visit"
                                   and win._last.detail.get("what", "").startswith("row")):
            break
        p.answer_page(page)
    corners = ("top-left", "bottom-left", "bottom-right")
    assert [t for t, _b in seen] == [f"Aim at the {c} corner of patch {a['patch']}"
                                     for c, a in zip(corners, aims)]
    for (_t, body), c, a in zip(seen, corners, aims):
        assert f"exactly on the {c} corner of patch {a['patch']}" in body
        assert "two outer edges meet" in body and "ringed" in body
        assert "thin coloured bar" in body and "light patch" in body
        assert "centre of patch" not in body
        assert f"sit on the {c} corner of patch {a['patch']}" in body       # the button line
    rings = [e for e in events if e.get("event") == "aim"]
    assert [e.get("point_mm") for e in rings] == [list(a["page_mm"]) for a in aims]
    assert win.job.aim_at == "corners"


def test_with_centres_the_aiming_page_is_unchanged(qtbot, monkeypatch, tmp_path, settings, std):
    _f, sheet = std
    win, sim, run, p, saved, finished = open_window(
        qtbot, monkeypatch, tmp_path, settings, asking=False, sheet=sheet,
        sim=WindowSim(aims=_aims(sheet, "centres")))
    events = []
    win.progress.connect(events.append)
    p.drive_until("aimed")
    assert win._title.text() == f"Aim at patch {sc.aims_of(sheet, 0)[0]['patch']}"
    assert "centre of patch" in win._text.text()
    assert all("point_mm" not in e for e in events if e.get("event") == "aim")


def test_the_refusal_words_follow_the_way_chosen():
    from ui import i1io_table_window as W
    d = {"aim_target": "patch", "lengths": {"marks": [1, 2], "table_mm": 170.0,
                                            "sheet_mm": 178.0, "allowed_mm": 2.7}}
    corners = W.reason_text("aims_distance_1_2", {**d, "aim_at": "corners"})
    centres = W.reason_text("aims_distance_1_2", {**d, "aim_at": "centres"})
    assert "outer corner of each corner patch" in corners and "centre" not in corners
    assert "centre of each corner patch" in centres and "outer corner" not in centres
    generic = W.reason_text("sheet_turned", {"aim_target": "patch", "aim_at": "corners"})
    assert "outer corner of each patch" in generic


def test_the_ring_sits_on_the_corner_point(tab, beta, std):
    """A 5 mm ring centred on the corner point itself, by the chart raster's rounding (as the
    crosses' frame); never the whole patch."""
    from workflow.i1io import table_facts as F
    folder, sheet = std
    tab.set_ti1_path(folder / "c.ti1")
    tab._table_sheet = sheet
    pv = tab._preview
    k = float(sheet["generation"]["dpi"]) / 25.4
    half = F.MARK_FRAME_MM.value / 2
    for a in sc.aims_of(sheet, 0, "corners"):
        tab._table_aim_on_preview({"event": "aim", "mark": a["number"], "patch": a["patch"],
                                   "page": 1, "point_mm": a["page_mm"]})
        box = pv._active_patch_box
        x, y = a["page_mm"]
        assert (box.x(), box.y()) == (int(round((x - half) * k)), int(round((y - half) * k)))
        assert box.width() == int(round((x + half) * k)) - box.x()
        assert box != tab._patch_boxes[0][a["patch"]]


# ---- 5. the Measure tab's box -----------------------------------------------------------------

def _rows(tab):
    return tab._aim_at_widgets()


def _load(tab, tmp_path, sheet):
    """The chart of a profile run whose side file is *sheet* (as the Measure tab loads it)."""
    from tests.i1io_table.test_window_in_the_measure_tab import table_run
    run, _s = table_run(tmp_path, sheet)
    tab.set_ti1_path(run.artefact(".ti1"))
    return run


def test_without_the_beta_or_a_table_chart_the_box_never_exists(tab, std, tmp_path):
    import workflow.i1io.support as sup
    _folder, sheet = std
    sup.set_enabled_for_this_process(False)
    try:
        _load(tab, tmp_path, sheet)
        assert _rows(tab) == []
        assert not tab.findChildren(type(tab), "aim_at_row_manual")
    finally:
        sup.set_enabled_for_this_process(None)


def test_the_box_is_beside_only_these_strips_and_explained_behind_the_i(tab, beta, std,
                                                                        tmp_path):
    from PyQt6.QtWidgets import QLabel
    _folder, sheet = std
    _load(tab, tmp_path, sheet)
    rows = _rows(tab)
    assert [m for m, _r, _c in rows] == ["guided", "manual"]
    strips = {m: row for m, row, _t, _f in tab._only_strips_widgets()}
    for module, row, combo in rows:
        lay = row.parentWidget().layout()
        assert not row.isHidden() and combo.isEnabled()
        assert [combo.itemData(i) for i in range(combo.count())] == ["centres", "corners"]
        assert [combo.itemText(i) for i in range(combo.count())] == ["Patch centres",
                                                                     "Outer patch corners"]
        assert combo.currentData() == "centres"                      # the default
        labels = [w.text() for w in row.findChildren(QLabel)]
        assert labels == ["Aim at (charts without aiming marks):"]   # no note in the panel
        assert row.parentWidget() is strips[module].parentWidget()
        from ui.tooltip_button import TooltipButton
        assert row.findChildren(TooltipButton)
        del lay


def test_a_chart_with_brackets_on_every_page_greys_the_box_with_its_reason(tab, beta,
                                                                          tmp_path):
    _load(tab, tmp_path, H.demo_sheet())                      # brackets on its page
    rows = _rows(tab)
    assert rows
    for _m, row, combo in rows:
        assert not row.isHidden() and not combo.isEnabled()
        assert combo.toolTip() == ("This chart has corner brackets. Aim at applies only to "
                                   "charts without aiming marks.")
    # greyed with corners shown: START still aims at the brackets (nothing to choose)
    rows[1][2].setCurrentIndex(1)
    assert tab._aim_at_value() == "centres"


def test_the_two_modules_show_one_value_and_start_reads_it(tab, beta, std, monkeypatch,
                                                            tmp_path):
    _folder, sheet = std
    _load(tab, tmp_path, sheet)
    rows = _rows(tab)
    rows[1][2].setCurrentIndex(rows[1][2].findData("corners"))
    assert rows[0][2].currentData() == "corners"
    for mode in ("guided", "manual"):
        monkeypatch.setattr(tab, "_current_mode", lambda m=mode: m)
        assert tab._aim_at_value() == "corners"


def test_the_value_is_stored_per_target_and_saved_as_the_tables_default(tab, beta, std,
                                                                         tmp_path):
    from workflow import measure_settings as MS
    _folder, sheet = std
    _load(tab, tmp_path, sheet)
    rows = _rows(tab)
    rows[0][2].setCurrentIndex(rows[0][2].findData("corners"))
    assert MS.snapshot(tab)[MS.AIM_AT_KEY] == {"value": "corners"}
    # another target's record puts its own value on screen, the tab's default otherwise
    tab._aim_at_from_record({MS.AIM_AT_KEY: {"value": "centres"}})
    assert rows[1][2].currentData() == "centres"
    tab._aim_at_from_record({MS.AIM_AT_KEY: {"value": "corners"}})
    assert rows[1][2].currentData() == "corners"
    tab._aim_at_from_record(None)
    assert rows[1][2].currentData() == "centres"            # the saved default: centres
    # Save as Defaults (a table chart loaded) keeps the table's own default
    rows[0][2].setCurrentIndex(rows[0][2].findData("corners"))
    tab._on_save_defaults()
    assert tab._settings.get("i1io_table_aim_at") == "corners"
    tab._aim_at_from_record(None)
    assert rows[1][2].currentData() == "corners"
    tab._aim_at_from_record({MS.AIM_AT_KEY: {"value": "centres"}})
    assert rows[1][2].currentData() == "centres"            # the target's own value first
    assert MS.apply(tab, {MS.AIM_AT_KEY: {"value": "corners"}}) == []      # never "unknown"


def test_without_the_box_a_stored_value_is_carried_through_unchanged():
    from workflow import measure_settings as MS

    class NoBox:
        def _aim_at_widgets(self):
            return []
    stored = {MS.AIM_AT_KEY: {"value": "corners"}}
    assert MS.carry_aim_at_key(NoBox(), {}, stored) == stored
    assert MS.carry_aim_at_key(NoBox(), {}, {}) == {}


@pytest.mark.parametrize("appearance", ["light", "dark", "neutral"])
def test_the_box_is_exactly_as_tall_as_the_manual_panels_other_combo_boxes(
        tab, beta, std, qapp, qtbot, appearance, tmp_path):
    """Basti, 2026-11-29: the Aim at box has the compact height of the Manual panels' combo
    boxes (and of the Only these strips field), in every appearance."""
    from ui.light_styles import LIGHT_STYLESHEET
    from ui.neutral_styles import NEUTRAL_STYLESHEET
    from ui.styles import APP_STYLESHEET
    sheet = {"light": LIGHT_STYLESHEET, "dark": APP_STYLESHEET,
             "neutral": NEUTRAL_STYLESHEET}[appearance]
    _folder, side = std
    before = qapp.styleSheet()
    qapp.setStyleSheet(sheet)
    try:
        _load(tab, tmp_path, side)
        tab.resize(1400, 900)
        tab._switch_mode("manual")      # measured as shown: a hidden page is not laid out
        tab.show()
        qtbot.waitExposed(tab)
        qtbot.wait(300)
        combo = _rows(tab)[1][2]
        assert combo.objectName() == "compact_input"
        field = tab._only_strips_widgets()[1][3]
        for other in (tab._m_overlay_mode, field):
            assert combo.height() == other.height(), (appearance, type(other).__name__,
                                                       combo.height(), other.height())
        assert combo.height() < 30
    finally:
        qapp.setStyleSheet(before)


# ---- 6. the Good to know paragraph ---------------------------------------------------------

def test_the_good_to_know_paragraph_follows_the_way():
    details = {"aim": "corner patches", "labels": True,
               "pages": [{"page": 1, "aim": "corner patches", "patches": ["A1", "W1", "W24"]}]}
    plain = M.i1io_aim_text(details)
    assert plain == M.M_I1IO_AIM_CORNERS.render(pages="  •  " + M.tr(
        M._I1IO_AIM_PAGE_PATCHES).format(page=1, first="A1", second="W1", third="W24"))[1]
    centres = M.i1io_aim_text(details, "centres")
    assert centres.startswith(plain) and M.M_I1IO_AIM_CORNERS_CHOICE.render()[1] in centres
    corners = M.i1io_aim_text(details, "corners")
    assert "outer corners" in corners and "patch A1 (top-left corner)" in corners
    assert "centre of" not in corners
    assert "outer corners" in M.i1io_aim_text({**details, "labels": False}, "corners")
    # a chart printed with crosses (4.3.79 or earlier): the refusal's words (1 Dec 2026)
    assert M.i1io_aim_text({"aim": "crosses"}, "corners") == \
        M.M_I1IO_CHART_HAS_CROSSES.render()[1]
    assert M.i1io_aim_text({"aim": "corner brackets"}, "corners") == \
        M.M_I1IO_AIM_BRACKETS.render()[1]


# ---- 7. START: the tab's value reaches the job, and the app log says which way -------------

@pytest.mark.parametrize("way", ["centres", "corners"])
def test_start_takes_the_way_for_the_sitting_and_the_app_log_records_it(
        tab, beta, std, tmp_path, monkeypatch, qtbot, caplog, way):
    import logging
    from tests.i1io_table.test_window_in_the_measure_tab import start, table_run
    _folder, sheet = std
    run, side = table_run(tmp_path, sheet)
    tab.set_ti1_path(run.artefact(".ti1"))
    rows = _rows(tab)
    rows[1][2].setCurrentIndex(rows[1][2].findData(way))
    with caplog.at_level(logging.INFO, logger="chromiq.events"):
        sim = start(tab, run, monkeypatch, sim=WindowSim(aims=_aims(side, way)))
        win = tab._table_window
        assert win is not None and win._aim_at == way
        from tests.i1io_table.test_fix10_review10 import _person
        p = _person(win, sim, qtbot)
        p.drive_until("aimed")
        assert win.job.aim_at == way
    m = [r.getMessage() for r in caplog.records if r.name == "chromiq.events"]
    (line,) = [x for x in m if x.startswith("table aim at:")]
    assert f"way={way}" in line and "pages_without_crosses=1" in line
    assert any(x.startswith("table session:") and f"aim_at={way}" in x for x in m), m
    said = M.M_I1IO_DRIVE_AIM_AT_CORNERS_START.render()[1] in tab._log.toPlainText()
    assert said is (way == "corners")


# ---- 8. every page of the sitting keeps the way (safety review of 2026-11-29, item 6) -------

@pytest.fixture(scope="module")
def two_pages(tmp_path_factory):
    folder = tmp_path_factory.mktemp("aim_at_two_pages")
    sheet = _build_chart(folder, 1104)                 # two full A4 pages, no crosses
    assert [[a["target"] for a in p["aim_points"]] for p in sheet["pages"]] == \
        [["patch"] * 3] * 2
    return sheet


def test_page_two_of_a_sitting_is_aimed_at_its_corners_too(two_pages, tmp_path):
    """A two-page chart without crosses, Outer patch corners: page 1 and then page 2 are each
    asked at their corner points (the aiming question carries aim_at and the corner's page
    mm), and page 2's alignment is fitted to page 2's corner points, never its centres."""
    sheet = two_pages
    job, sim, _h, _r = RS.make_reading_job(tmp_path, sheet=sheet,
                                           aims=_aims(sheet, "corners"),
                                           ask_after_each_step=False)
    assert job.set_options([], aim_at="corners").ok
    p = H.Person(job, sim, {J.Confirm.FRONT_CHOICE: "go on"})
    for s in ("open", "calibrate", "align"):
        assert p.drive(getattr(job, s)()).ok, s
    assert p.drive(job.home()).ok and job.next_page().ok and job.page == 1
    sim.aims = list(H.demo_aims(sheet, page=1, at="corners"))   # page 2 laid as page 1 was
    n = len(p.asked)
    assert p.drive(job.align()).ok
    asked = [d for _s, c, d, _n, _m in p.asked[n:] if c == J.Confirm.AIMED]
    corners = sc.aims_of(sheet, 1, "corners")
    assert [(d.get("aim_at"), d.get("page_mm")) for d in asked] == \
        [("corners", list(a["page_mm"])) for a in corners]
    want = [tuple(sc.sheet_table_mm(sheet, a["page_mm"])) for a in corners]
    assert [tuple(u) for u in job.alignment.aims_mm] == pytest.approx(want)
    centres = [tuple(sc.sheet_table_mm(sheet, a["page_mm"])) for a in sc.aims_of(sheet, 1)]
    assert [tuple(u) for u in job.alignment.aims_mm] != pytest.approx(centres)
    assert job.aimed_ways == {0: "corners", 1: "corners"} and job.aim_at == "corners"
    log = job.diag.log_path.read_text(encoding="utf-8")
    assert "page 2: aimed at the outer corner of each of its three corner patches" in log
    job.close()
