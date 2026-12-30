"""Pages kept for an existing chart carry every patch where its .ti2 says.

Up to 4.3.127 the pages of a chart imported without any were drawn with
printtarg's standard settings and kept unseen. A chart laid out any other way
got another sheet: `tests/data/b1_basti_et8550_1005` (33 strips of 28) came out
as 52 strips of 18. Printed and measured, each reading would be filed under
another patch. The colours are looked up in the TIFFs themselves here, at the
places the page map gives, and compared with the imported file.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.argyll_env import suite_bin
from workflow.chart_import import chart_page_tiffs, rebuild_missing_pages

_BIN = suite_bin()
_ET = Path(__file__).parent / "data" / "b1_basti_et8550_1005" / "chart.ti2"

#: only where a chart is made or drawn by an ArgyllCMS tool; everything else
#: here runs on a machine without it
needs_argyll = pytest.mark.skipif(not (_BIN / "printtarg").exists(),
                                  reason="no ArgyllCMS on this machine")


def _printtarg_chart(d: Path, *options: str) -> Path:
    d.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(_BIN / "targen"), "-d2", "-f200", "c"], cwd=d,
                   check=True, capture_output=True, timeout=300)
    subprocess.run([str(_BIN / "printtarg"), "-pA4", "-t100", *options, "c"],
                   cwd=d, check=True, capture_output=True, timeout=300)
    return d / "c.ti2"


def _alone(ti2: Path, folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    return Path(shutil.copy2(ti2, folder / "Imported.ti2"))


def _patches_out_of_place(ti2: Path, pages) -> "tuple[int, int]":
    """``(patches in the .ti2, how many the TIFFs show in another colour)``."""
    from workflow.ti2_relayout import ChartSpec
    boxes = {p["loc"]: p for p in json.loads(
        ti2.with_suffix(".strips.json").read_text(
            encoding="utf-8"))["patches"]}
    img = [np.asarray(Image.open(p).convert("RGB")) for p in pages]
    patches = ChartSpec.from_ti2(ti2).patches
    bad = 0
    for p in patches:
        b = boxes.get(p.loc)
        if b is None:
            bad += 1
            continue
        x, y = int(b["x"] + b["w"] / 2), int(b["y"] + b["h"] / 2)
        seen = img[int(b["page"])][y, x] / 255 * 100
        bad += bool(np.abs(seen - np.array(p.dev)).max() > 0.6)
    return len(patches), bad


def test_the_et8550_chart_comes_back_as_itself(tmp_path):
    ti2 = _alone(_ET, tmp_path)
    before = ti2.read_bytes()
    pages = rebuild_missing_pages(ti2, _BIN)
    assert len(pages) == 1                      # it was 4
    assert _patches_out_of_place(ti2, pages) == (924, 0)
    assert ti2.read_bytes() == before


@needs_argyll
@pytest.mark.parametrize("options", [
    ("-ii1", "-P"), ("-ii1", "-L", "-a1.2"), ("-iCM", "-n"),
    ("-iCM", "-h", "-a0.9"), ("-iSS", "-a1.3"), ("-i3p", "-n")],
    ids=" ".join)
def test_printtarg_charts_made_with_options(options, tmp_path):
    ti2 = _alone(_printtarg_chart(tmp_path / "made", *options), tmp_path / "in")
    pages = rebuild_missing_pages(ti2, _BIN)
    assert pages
    assert _patches_out_of_place(ti2, pages)[1] == 0


@needs_argyll
@pytest.mark.parametrize("instrument", ["i1", "CM", "SS"])
def test_a_chart_drawn_right_before_is_the_same_to_the_pixel(instrument, tmp_path):
    from workflow.ti2_relayout import ChartSpec, default_program, regenerate
    ti2 = _alone(_printtarg_chart(tmp_path / "made", f"-i{instrument}"),
                 tmp_path / "in")
    spec = ChartSpec.from_ti2(ti2)
    old = regenerate(spec, default_program(spec), tmp_path / "old", _BIN,
                     basename=ti2.stem, with_twin=False)
    pages = rebuild_missing_pages(ti2, _BIN)
    assert len(pages) == len(old.tiffs) > 0
    for new, was in zip(pages, sorted(old.tiffs)):
        a, b = np.asarray(Image.open(new)), np.asarray(Image.open(was))
        assert a.shape == b.shape
        # printtarg prints the time of day and a chart number that follows the
        # clock in its one line of text beside the chart. When the number gains
        # a digit (9, then 10) the whole centred line moves (2026-12-25), so
        # the band is as high as the line, 47 pixels. No patch may differ.
        differs = (a != b).any(axis=2)
        rows, cols = np.nonzero(differs)
        assert len(rows) == 0 or min(np.ptp(rows), np.ptp(cols)) < 60, new.name
        # the block of patches: everything between the outermost colours
        colour = np.nonzero(np.ptp(b[..., :3].astype(int), axis=2) > 30)
        y0, x0 = (int(v.min()) for v in colour)
        y1, x1 = (int(v.max()) + 1 for v in colour)
        assert (y1 - y0) * (x1 - x0) > 0.05 * b.shape[0] * b.shape[1]
        assert not differs[y0:y1, x0:x1].any(), new.name


def test_printtargs_rounding_is_not_another_colour():
    """printtarg writes the colours rounded to 8 bits. A chart file with the
    exact values (every chart of ChromIQ's own engine) is still that sheet, and
    was always drawn by printtarg: it must not be drawn another way now."""
    from dataclasses import replace
    from workflow.chart_pages import places_of, same_places
    a = places_of(_ET)
    rounded = {k: tuple(round(v * 2.55) / 2.55 for v in dev)
               for k, dev in a.cells.items()}
    assert rounded != a.cells
    assert same_places(a, replace(a, cells=rounded))


@needs_argyll
def test_a_dtp_chart_is_drawn_for_its_own_reader(tmp_path):
    from workflow.chart_pages import draw
    ti2 = _alone(_printtarg_chart(tmp_path / "made", "-i41"), tmp_path / "in")
    got = draw(ti2, tmp_path, _BIN)
    assert got is not None and got.how == "printtarg"


@needs_argyll
@pytest.mark.parametrize("reader, patches", [("41", 200), ("41", 600),
                                             ("51", 200), ("51", 600)])
def test_a_dtp_sheet_that_is_cut_into_pieces(reader, patches, tmp_path):
    """Its PASSES_IN_STRIPS2 counts the strips of each piece of paper, and
    several pieces share a page: that is no reason to refuse the pages."""
    from workflow import chart_pages
    d = tmp_path / "made"
    d.mkdir()
    for tool in (["targen", "-d2", f"-f{patches}"],
                 ["printtarg", f"-i{reader}", "-pA4", "-t100"]):
        subprocess.run([str(_BIN / tool[0]), *tool[1:], "c"], cwd=d,
                       check=True, capture_output=True, timeout=300)
    pieces = chart_pages.places_of(d / "c.ti2").strips
    pages = chart_page_tiffs(d / "c.ti2")
    if patches > 200:
        assert len(pieces) > len(pages)
    got = rebuild_missing_pages(_alone(d / "c.ti2", tmp_path / "alone"), _BIN)
    assert len(got) == len(pages)


def test_no_page_is_kept_when_none_matches(tmp_path, monkeypatch):
    from workflow import chart_pages
    ti2 = _alone(_ET, tmp_path)
    monkeypatch.setattr(chart_pages, "_from_the_file", lambda *a: None)
    assert rebuild_missing_pages(ti2, _BIN) == []
    assert [p.name for p in tmp_path.iterdir()] == ["Imported.ti2"]


def test_what_counts_as_the_same_sheet():
    from dataclasses import replace
    from workflow.chart_pages import places_of, same_places
    a = places_of(_ET)
    locs = list(a.cells)
    swapped = dict(a.cells)
    i = next(n for n in range(1, len(locs))
             if a.cells[locs[n]] != a.cells[locs[0]])
    swapped[locs[0]], swapped[locs[i]] = a.cells[locs[i]], a.cells[locs[0]]
    assert same_places(a, a)
    assert not same_places(a, replace(a, cells=swapped))
    assert not same_places(a, replace(a, steps=18))
    assert not same_places(a, replace(a, strips=(20, 13)))
    assert not same_places(a, None)
    assert same_places(a, replace(a, cells={**a.cells, "ZZ1": (100.,) * 3}))
    assert not same_places(a, replace(a, cells={**a.cells, "ZZ1": (0.,) * 3}))


@pytest.mark.parametrize("rep, dev, white", [
    ("CMY", (0., 0., 0.), True), ("CMY", (100.,) * 3, False),
    ("iRGB", (100.,) * 3, True), ("iRGB", (0.,) * 3, False),
    ("W", (100.,), True), ("K", (100.,), False), ("K", (0.,), True),
    ("CMYK", (0.,) * 4, True), ("CMYK", (100.,) * 4, False)])
def test_what_fills_up_a_strip_is_paper_by_the_kind_of_colour(rep, dev, white):
    """Three channels are not always light: CMY 100 100 100 is black. It was
    judged by the number of channels."""
    from dataclasses import replace
    from workflow.chart_pages import places_of, same_places
    n = len(dev)
    a = replace(places_of(_ET), rep=rep, steps=2, strips=None,
                cells={"A1": (50.,) * n, "A2": (20.,) * n, "B1": (30.,) * n})
    assert same_places(a, replace(a, cells={**a.cells, "B2": dev})) is white


@pytest.mark.parametrize("damage", ["short row", "missing row", "cut off"])
def test_a_file_with_other_rows_than_it_says_gets_no_pages(damage, tmp_path):
    ti2 = _alone(_ET, tmp_path)
    lines = ti2.read_text(encoding="utf-8").splitlines(keepends=True)
    row = next(i for i, x in enumerate(lines) if x.startswith("BEGIN_DATA\n")) + 500
    if damage == "short row":
        lines[row] = " ".join(lines[row].split()[:3]) + "\n"
    elif damage == "missing row":
        del lines[row]
    else:
        end = next(i for i, x in enumerate(lines) if x.startswith("END_DATA\n"))
        del lines[end - 10:end]
    ti2.write_text("".join(lines), encoding="utf-8")
    assert rebuild_missing_pages(ti2, _BIN) == []
    assert [p.name for p in tmp_path.iterdir()] == ["Imported.ti2"]


# -- Restore Used Chart --------------------------------------------------------
@pytest.fixture
def tab_and_run(tmp_path, qapp):
    from tests.test_no_chart_preview_guidance import _tab_with_project
    tab, ctl = _tab_with_project(tmp_path)
    tab._settings.set("argyll_bin_path", str(_BIN))
    ctl.set_profile_run("run1")
    run = ctl.project_or_none().current_run()
    shutil.copy2(_ET, run.chart_ti2)
    yield tab, ctl, run
    tab.deleteLater()


def _redraw_lays_out_another_sheet(tab, run):
    """What the redraw after Restore Used Chart leaves when the options lay
    the patches out differently: its own .ti2 and its own pages."""
    from ui.tabs.tab_chart import _ChartRebuildGuard
    from workflow.layout_engine.chart import build_chart
    from workflow.layout_engine.presets import default_recipe
    from workflow.ti2_relayout import ChartSpec, write_ti1
    tab._rebuild_guard = _ChartRebuildGuard(run.chart_ti2)
    spec = ChartSpec.from_ti2(run.chart_ti2)
    write_ti1(spec, [p.dev for p in spec.patches], run.chart_ti1)
    res = build_chart(run.chart_ti1, run.dir / run.stem,
                      **default_recipe("CM", "A4").build_kwargs())
    assert len(res.tiff_paths) > 1


def test_restore_replaces_the_pages_of_another_sheet(tab_and_run):
    tab, _ctl, run = tab_and_run
    _redraw_lays_out_another_sheet(tab, run)
    run.chart_channels_json.write_text('{"layout": {"of": "the redraw"}}',
                                       encoding="utf-8")
    tab._release_rebuild_guard()
    assert run.chart_ti2.read_bytes() == _ET.read_bytes()
    assert not run.chart_channels_json.exists()
    pages = chart_page_tiffs(run.chart_ti2)
    assert len(pages) == 1
    assert _patches_out_of_place(run.chart_ti2, pages) == (924, 0)
    assert "drawn from the chart file" in tab._log.toPlainText()


def test_restore_keeps_no_page_that_does_not_match(tab_and_run, monkeypatch):
    tab, _ctl, run = tab_and_run
    _redraw_lays_out_another_sheet(tab, run)
    monkeypatch.setattr("workflow.chart_import.rebuild_missing_pages",
                        lambda *a: [])
    tab._release_rebuild_guard()
    assert chart_page_tiffs(run.chart_ti2) == []
    assert "nothing to print" in tab._log.toPlainText()


def test_a_chart_without_pages_is_not_called_no_chart(tab_and_run):
    """The preview says what is so, and the chart file still goes to Measure:
    a sheet of it may be printed already."""
    tab, _ctl, run = tab_and_run
    sent = []
    tab.chart_finished.connect(lambda t, ti2, x: sent.append((list(t), ti2)))
    tab._shown_chart_ti2 = None
    tab._on_target_changed()
    text = tab._preview._notice_lbl.text()
    assert "This chart has no pages to show or print" in text
    assert "No chart for this profile run" not in text
    assert sent == [([], run.chart_ti2)]


def test_showing_a_chart_without_pages_does_not_speak_of_a_preview(tab_and_run):
    tab, _ctl, run = tab_and_run
    tab._display_run_chart(run.chart_ti2, [], run.chart_ti1)
    log = tab._log.toPlainText()
    assert "This chart has no pages to show or print" in log
    assert "exactly as it is" not in log
    assert "no pages" in tab._preview._notice_lbl.text()


def test_reopening_a_project_whose_chart_has_no_pages(tab_and_run):
    tab, ctl, run = tab_and_run
    tab._on_target_changed()
    sent = []
    tab.chart_finished.connect(lambda t, ti2, x: sent.append(ti2))
    tab.open_project_manifest(ctl.project_or_none().root / "project.json")
    assert None not in sent                 # Print and Measure keep the chart
    assert "no pages" in tab._preview._notice_lbl.text()


def test_pages_moved_away_and_put_back_reach_print_and_measure(tab_and_run):
    """The chart file is the same, so the chart counted as shown already:
    Print Chart kept pages that were gone, and never got them back."""
    tab, _ctl, run = tab_and_run
    pages = rebuild_missing_pages(run.chart_ti2, _BIN)
    sent = []
    tab.chart_finished.connect(lambda t, ti2, x: sent.append((len(t), ti2)))
    tab._on_target_changed()
    away = run.dir.parent / pages[0].name
    pages[0].rename(away)
    assert tab._margin_tiffs
    tab.open_project_manifest(_ctl.project_or_none().root / "project.json")
    assert not tab._margin_tiffs        # "Measured from Preview" is empty too
    tab._on_target_changed()                            # said once
    assert "no pages" in tab._preview._notice_lbl.text()
    away.rename(pages[0])
    tab._on_target_changed()
    assert sent == [(1, run.chart_ti2), (0, run.chart_ti2), (1, run.chart_ti2)]


def test_starting_a_measurement_does_not_hand_the_chart_over_again(tab_and_run):
    """A START only changes the run bar's controls. Loading the chart anew in
    Measure then would give Start back while the reader runs."""
    tab, ctl, run = tab_and_run
    ctl.changed.connect(tab._on_target_changed)
    tab._shown_chart_ti2 = tab._shown_chart_stamp = None
    sent = []
    tab.chart_finished.connect(lambda t, ti2, x: sent.append(ti2))
    ctl.set_measuring(True)
    ctl.set_measuring(False)
    assert sent == []
    tab._on_target_changed()                # a real change still does
    assert sent == [run.chart_ti2]


def test_restore_draws_the_pages_without_argyllcms(tab_and_run, tmp_path):
    """ChromIQ's own layout engine needs no ArgyllCMS, so a missing folder is
    no reason to leave the restored chart without pages."""
    tab, _ctl, run = tab_and_run
    tab._settings.set("argyll_bin_path", str(tmp_path / "nowhere"))
    _redraw_lays_out_another_sheet(tab, run)
    tab._release_rebuild_guard()
    pages = chart_page_tiffs(run.chart_ti2)
    assert _patches_out_of_place(run.chart_ti2, pages) == (924, 0)


@pytest.mark.parametrize("engine", [True, False], ids=["ChromIQ", "original"])
def test_measure_still_says_it_after_a_reading(qapp, tmp_path, engine):
    """The line about saved strips takes the place of the sentence during a
    reading. Afterwards the preview was empty without a word."""
    from core.argyll_runner import ArgyllRunner
    from tests.test_182_strip_read_twice import _Settings
    from ui.tabs.tab_measure import TabMeasure
    s = _Settings()
    tab = TabMeasure(ArgyllRunner(s), s)
    said = lambda: tab._preview._notice_lbl.text()   # noqa: E731
    tab._tiff_pages = []
    tab.set_chart_notice("This chart has no pages")
    tab._manager._engine_active = engine
    tab._set_autosave_banner()
    # (since 4.3.141 the saved strips stand in the page row)
    assert bool(tab._preview._row_note) is engine
    assert ("no pages" in said()) is not engine
    tab._show_standing_notice()                      # the reading has ended
    assert "no pages" in said() and not tab._preview._notice_lbl.isHidden()
    tab._tiff_pages = [tmp_path / "x_01.tif"]        # a chart with pages
    tab._show_standing_notice()
    assert "no pages" not in said() or tab._preview._notice_lbl.isHidden()
    tab.deleteLater()


def test_the_end_of_a_reading_brings_it_back():
    import inspect
    from ui.tabs.tab_measure import TabMeasure
    src = inspect.getsource(TabMeasure._on_measure_done)
    assert "_show_standing_notice()" in src
    assert "set_notice(None)" not in src


def test_the_sentence_is_true_for_pages_that_were_moved():
    """Showing a chart never draws it, so moved pages can only be put back."""
    from workflow import measurement_messages as M
    _title, body = M.M_CHART_WITHOUT_PAGES.render(generate="Generate Chart")
    assert "moved or deleted" in body and "put them back" in body
    assert "could not draw pages that match" in body
