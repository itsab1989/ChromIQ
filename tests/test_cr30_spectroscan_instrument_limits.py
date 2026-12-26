"""The CR30 and the SpectroScan get Instrument Limits rows (4.3.95).

Measured on screen on 4.3.94 (`~/Desktop/ChromIQ-work/2026-12-05_release_4394/
CR30_DEFAULTS.md`): a fresh Create Chart > Manual chart at the defaults
printed every strip letter onto the first row of patches on these two
instruments, in both shapes. They had no row, so "Use instrument margins"
filled the boxes with the engine's 6 mm top, while the letters hang from "T"
under "Text distance from edge" and end at 11.26 mm (CR30) / 9.23 mm
(SpectroScan), and at 12.45 mm on a CR30 chart long enough to print a Q.

What is pinned here:

* the seed rows: Top 13 / 10 mm; Right and Bottom exactly what the boxes
  showed until now (the built-in values, as the one-decimal box shows them);
  Left 33.5 / 30.2 mm, what the row numbers need rounded UP (Basti,
  2026-12-06), so a new chart at the defaults is not widened, its labels keep
  their automatic size and the red left-margin warning does not fire
  (SpectroScan Tabloid Landscape keeps its 11.2: see `core/settings.py`);
* a new chart at the defaults built from the row keeps its letters off the
  patches, in both shapes, on every paper of the table, with a Q printed;
* schema 37 adds the rows to a stored table only where it has none and never
  touches a row a person stored, nor any other instrument's rows;
* a saved chart, preset or target keeps the margins it was saved with
  (per_target_settings.md §4c-1, IM-3), so it builds as before;
* every other instrument's seed rows are byte for byte what 4.3.94 shipped.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
LONG_TI1 = (ROOT / "assets/charts/knut/rgb/i1pro75/"
            "i1_w75_a4_2592p_4pages_portrait_w7_5mm/chart.ti1")
TOP = {"CR30": 13.0, "SpectroScan": 10.0}
CODE = {"CR30": "CR30", "SpectroScan": "SS"}

#: sha256 of the seed rows of every OTHER instrument, as 4.3.94 shipped them
#: (json.dumps(rows, sort_keys=True) of `default_margin_thresholds()` minus
#: the CR30 / SpectroScan keys, worked out on origin/master a66a6d006).
OTHER_ROWS_SHA256 = (
    "3368c891dbc791ea6c21345e2712f6d91fe6faa1af8053588c3878a78cf27a6b")


#: What the Create Chart tab sets on top of the panel's own defaults for a
#: new Manual chart (only the keys that differ; margins come from the row).
APP_START = {
    "dpi": 300, "chart_text_font": "Inter", "clip_text_font": "Inter",
    "clip_border_width_mm": 26.0, "clip_content_mode": "notes",
    "clip_content_when_on": "notes", "helper_marker_edge_mm": 2.0,
    "helper_marker_len_mm": 2.0, "helper_marker_per_patch": 3,
    "underline_gap_mm": 0.5, "underline_thickness_mm": 0.5,
}


def _rows(label):
    from core.settings import default_margin_thresholds
    return {k: v for k, v in default_margin_thresholds().items()
            if k.startswith(f"{label}|")}


def _dims(name, orient):
    from core.settings import _CANON_PAPER_BY_DIMS
    short, long_ = next(d for d, n in _CANON_PAPER_BY_DIMS.items()
                        if n == name)
    return (long_, short) if orient == "Landscape" else (short, long_)


# ---- the seed rows ------------------------------------------------------------

@pytest.mark.parametrize("label", ["CR30", "SpectroScan"])
def test_every_paper_and_orientation_has_a_row(label):
    from core.settings import _ALL_COMBOS
    rows = _rows(label)
    assert set(rows) == {f"{label}|{p} {o}" for p, o in _ALL_COMBOS}
    for key, r in rows.items():
        assert r["T"] == TOP[label], key
        assert "—" not in r["desc"] and r["desc"], key


LEFT = {"CR30": 33.5, "SpectroScan": 30.2}
#: the one row whose Left stays the built-in value (`_SS_LEFT_KEPT`)
LEFT_KEPT = {"SpectroScan|Tabloid Landscape": 11.2}


@pytest.mark.parametrize("label", ["CR30", "SpectroScan"])
def test_right_and_bottom_are_what_the_boxes_showed_until_now(label):
    """Right and Bottom are the built-in values "Use instrument margins"
    filled without a row, as the one-decimal box shows them; Left is the
    row-number raise rounded up, except the one row that keeps its own."""
    from workflow.layout_engine import papers
    from workflow.layout_engine.instruments import builtin_instrument_margins
    for key, r in _rows(label).items():
        name, orient = key.split("|", 1)[1].rsplit(" ", 1)
        own = builtin_instrument_margins(CODE[label],
                                         papers.code_of(_dims(name, orient)))
        assert (r["R"], r["B"]) == (
            round(own["r"], 1), round(own["b"], 1)), key
        assert own["t"] == 6.0, key     # the top they had, which is the fault
        if key in LEFT_KEPT:
            assert r["L"] == LEFT_KEPT[key] == round(own["l"], 1), key
        else:
            assert r["L"] == LEFT[label], key


@pytest.mark.parametrize("label", ["CR30", "SpectroScan"])
@pytest.mark.parametrize("hexagonal", [False, True])
def test_left_is_the_row_number_raise_rounded_up(qapp, label, hexagonal):
    """On every paper of the table, a new chart at the defaults asks for at
    least what the row numbers need and less than 0.1 mm more: nothing is
    widened (no red warning), "Size = auto" keeps its size (a Left just below
    the raise would shrink the labels, §R8), and the patch area starts less
    than 0.1 mm further right than the widened 4.3.94 chart."""
    from workflow.layout_engine import instruments, papers
    from workflow.layout_engine.presets import LayoutRecipe
    inst = CODE[label]
    base = _default_recipe_from_the_row(qapp, inst, "A4", hexagonal).to_dict()
    for key, r in _rows(label).items():
        if key in LEFT_KEPT:
            continue
        name, orient = key.split("|", 1)[1].rsplit(" ", 1)
        code = papers.code_of(_dims(name, orient))
        rec = dict(base, paper=code, margin_left=r["L"], margin_top=r["T"],
                   margin_right=r["R"], margin_bottom=r["B"])
        g = instruments.geom_from_build_kwargs(
            LayoutRecipe.from_dict(rec).build_kwargs())
        old = instruments.geom_from_build_kwargs(LayoutRecipe.from_dict(
            dict(rec, margin_left=14.5)).build_kwargs())
        assert g.rlwi > 0, key
        assert g.margin_l == r["L"], (key, g.margin_l)       # not widened
        assert g.row_label_size_mm == old.row_label_size_mm == 0.0, key
        assert old.margin_l <= r["L"] < old.margin_l + 0.1, (key, old.margin_l)


def test_every_other_instrument_keeps_its_rows_byte_for_byte():
    from core.settings import default_margin_thresholds
    other = {k: v for k, v in default_margin_thresholds().items()
             if not k.startswith(("CR30|", "SpectroScan|"))}
    # (4.3.131 raised the top of the i1Pro and i1Pro 3+ rows that were
    # 9 / 9 / 9 / 9, `_I1_LETTERS_TOP`, and nothing else)
    from core.settings import _I1_LETTERS_TOP, _I1_PLAIN, _PRIMARY_COMBOS
    for k, row in other.items():
        label, combo = k.split("|")
        if label in _I1_LETTERS_TOP and combo not in _PRIMARY_COMBOS:
            assert row["T"] == _I1_LETTERS_TOP[label], k
            row["T"] = _I1_PLAIN["T"]
    digest = hashlib.sha256(
        json.dumps(other, sort_keys=True).encode()).hexdigest()
    assert digest == OTHER_ROWS_SHA256


# ---- the letters stay off the patches ------------------------------------------

def _default_recipe_from_the_row(qapp, inst, paper, hexagonal):
    """What Create Chart > Manual builds for a new chart on *inst*: the
    panel's own defaults, "Use instrument margins" ticked, the boxes filled
    from the seed row through the same lookup the Create Chart tab wires."""
    from core.settings import default_margin_thresholds, thresholds_for_combo
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    from workflow.layout_engine import papers
    table = default_margin_thresholds()
    p = LayoutOptionsPanel(with_selectors=True)
    p.set_threshold_lookup(lambda i, pp: thresholds_for_combo(
        table, i, *papers.dimensions_mm(pp)))
    p.instr.setCurrentIndex(p.instr.findData(inst))
    k = p.paper.findData(paper)
    assert k >= 0, paper
    p.paper.setCurrentIndex(k)
    if hexagonal:
        p.mode.setCurrentIndex(p.mode.findData("hex"))
    p.use_instr_margins.setChecked(False)
    p.use_instr_margins.setChecked(True)
    r = p.get_recipe()
    p.deleteLater()
    # the bare panel is not the app's starting point: the rest of the recipe
    # as the Create Chart tab gives it on a fresh start (read from the
    # on-screen drive of 4.3.94, `.../limits95/before/runs/CR30-rect`)
    from workflow.layout_engine.presets import LayoutRecipe
    return LayoutRecipe.from_dict(dict(r.to_dict(), **APP_START))


@pytest.mark.parametrize("label", ["CR30", "SpectroScan"])
@pytest.mark.parametrize("paper", ["A4", "A4R", "Letter", "LetterR"])
@pytest.mark.parametrize("hexagonal", [False, True])
@pytest.mark.parametrize("dpi", [200, 300])
def test_a_new_chart_at_the_defaults_keeps_its_letters_off_the_patches(
        qapp, tmp_path, label, paper, hexagonal, dpi):
    from workflow.layout_engine import chart as le
    inst = CODE[label]
    r = _default_recipe_from_the_row(qapp, inst, paper, hexagonal)
    assert r.use_instrument_margins and r.margin_top == TOP[label]
    assert bool(r.hflag) == hexagonal
    shutil.copy(LONG_TI1, tmp_path / "c.ti1")
    kw = dict(r.build_kwargs(), seed=1, dpi=dpi)
    le.build_chart(str(tmp_path / "c.ti1"), tmp_path / "c", **kw)
    sj = json.loads((tmp_path / "c.strips.json").read_text(encoding="utf-8"))
    letters = {p["loc"][0] for p in sj["patches"]}
    assert "Q" in letters, "the chart must print a Q, the lowest letter ink"
    mm = 25.4 / float(sj["dpi"])
    band = sj["label_band_bottom_px"] * mm
    tops = [t * mm for t in sj["patch_ink_top_px"] if t is not None]
    assert tops
    # the clearance the engine keeps between letter ink and patch ink
    from workflow.layout_engine.geometry import LABEL_INK_CLEARANCE_MM
    assert min(tops) - band >= LABEL_INK_CLEARANCE_MM, (band, min(tops))


# ---- schema 37 -----------------------------------------------------------------

def _settings(tmp_path):
    from PyQt6.QtCore import QSettings

    from core.settings import AppSettings
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    return s


def test_the_rows_are_added_only_where_there_is_none():
    from core.settings import add_cr30_spectroscan_rows
    mine = {"L": 20.0, "R": 5.0, "T": 8.0, "B": 7.0, "desc": "my jig"}
    table = {"CR30|A4 Portrait": dict(mine),
             "SpectroScan|Letter Landscape": {"L": 0, "R": 0, "T": 6.0,
                                              "B": 0, "desc": ""},
             "i1Pro|A4 Portrait": {"L": 1, "R": 2, "T": 3, "B": 4,
                                   "desc": "x"}}
    before_other = json.dumps(table["i1Pro|A4 Portrait"])
    table, changed = add_cr30_spectroscan_rows(table)
    assert changed
    assert table["CR30|A4 Portrait"] == mine           # a person's row stays
    assert table["SpectroScan|Letter Landscape"]["T"] == 6.0   # so does this
    assert json.dumps(table["i1Pro|A4 Portrait"]) == before_other
    assert table["CR30|A4 Landscape"]["T"] == 13.0
    assert table["SpectroScan|A4 Portrait"]["T"] == 10.0
    assert not any(k.startswith("ColorMunki|") for k in table), \
        "no other instrument's seed is added by this step"
    _, again = add_cr30_spectroscan_rows(table)
    assert not again


def test_schema_37_adds_the_rows_to_a_stored_table(tmp_path):
    from core.settings import SETTINGS_SCHEMA, serialize_margin_thresholds
    assert SETTINGS_SCHEMA >= 37
    s = _settings(tmp_path)
    stored = {"CR30|A3 Landscape": {"L": 15.0, "R": 26.0, "T": 17.0,
                                    "B": 12.0, "desc": "Knut's jig"},
              "ColorMunki|A4 Portrait": {"L": 8, "R": 8, "T": 45, "B": 7,
                                         "desc": "mine"}}
    s._qs.setValue("margin_thresholds", serialize_margin_thresholds(stored))
    s._qs.setValue("settings_schema", 36)
    s.migrate()
    t = s.get_margin_thresholds()
    assert t["CR30|A3 Landscape"] == stored["CR30|A3 Landscape"]
    assert t["ColorMunki|A4 Portrait"] == stored["ColorMunki|A4 Portrait"]
    assert t["CR30|A4 Portrait"]["T"] == 13.0
    assert t["SpectroScan|A4 Portrait"]["T"] == 10.0
    assert int(s._qs.value("settings_schema")) == SETTINGS_SCHEMA


def test_schema_37_writes_nothing_when_no_table_is_stored(tmp_path):
    s = _settings(tmp_path)
    s._qs.setValue("settings_schema", 36)
    s.migrate()
    assert s._qs.value("margin_thresholds", None) in (None, "")
    assert s.get_margin_thresholds()["CR30|A4 Portrait"]["T"] == 13.0


def test_a_user_already_on_schema_37_is_not_migrated_again(tmp_path):
    """A row the person removed after the step ran (all zeros, so dropped by
    Preferences) is not put back by a later start."""
    from core.settings import SETTINGS_SCHEMA, serialize_margin_thresholds
    s = _settings(tmp_path)
    s._qs.setValue("margin_thresholds", serialize_margin_thresholds({}))
    s._qs.setValue("settings_schema", SETTINGS_SCHEMA)
    s.migrate()
    assert "CR30|A4 Portrait" not in s.get_margin_thresholds()


# ---- old saves -----------------------------------------------------------------

@pytest.mark.parametrize("inst", ["CR30", "SS"])
@pytest.mark.parametrize("hexagonal", [False, True])
def test_a_saved_chart_keeps_its_margins_and_builds_as_before(
        qapp, inst, hexagonal):
    """A chart, preset or target saved on 4.3.94 with "Use instrument
    margins" ticked holds the 6 mm top the boxes had. Loaded with the new row
    present it keeps those numbers (IM-3) and its build arguments are byte
    for byte the saved recipe's."""
    from core.settings import default_margin_thresholds, thresholds_for_combo
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    from workflow.layout_engine import papers
    from workflow.layout_engine.presets import LayoutRecipe
    left = 14.5 if inst == "CR30" else 11.2
    # saved by a 4.3.94 panel: no row, the built-in values filled the boxes
    old = LayoutOptionsPanel(with_selectors=True)
    old.set_threshold_lookup(lambda i, pp: None)
    old.instr.setCurrentIndex(old.instr.findData(inst))
    if hexagonal:
        old.mode.setCurrentIndex(old.mode.findData("hex"))
    old.use_instr_margins.setChecked(False)
    old.use_instr_margins.setChecked(True)
    saved = json.loads(json.dumps(old.get_recipe().to_dict()))
    old.deleteLater()
    assert (saved["margin_top"], saved["margin_left"]) == (6.0, left)
    assert bool(saved["hflag"]) == hexagonal
    table = default_margin_thresholds()
    p = LayoutOptionsPanel(with_selectors=True)
    p.set_threshold_lookup(lambda i, pp: thresholds_for_combo(
        table, i, *papers.dimensions_mm(pp)))
    p.set_recipe(LayoutRecipe.from_dict(saved))
    again = p.get_recipe()
    assert p.use_instr_margins.isChecked()
    assert (again.margin_top, again.margin_right, again.margin_bottom,
            again.margin_left) == (6.0, 6.0, 6.0, left)
    assert again.build_kwargs() == LayoutRecipe.from_dict(saved).build_kwargs()
    p.deleteLater()


def test_no_built_in_cr30_or_spectroscan_preset_reads_the_row():
    """The built-in presets carry their own margins, so the rows cannot reach
    them and their certificates stay as they are."""
    from ui.tabs.tab_chart import KNUT_PRESETS
    seen = set()
    for pr in KNUT_PRESETS:
        if pr.instrument not in ("CR30", "SS"):
            continue
        rec = pr.layout_recipe
        assert isinstance(rec, dict) and rec, pr.key
        seen.add(pr.instrument)
        assert rec.get("use_instrument_margins") is False, pr.key
    assert seen == {"CR30", "SS"}, "the CR30 and scanner families must stay"
