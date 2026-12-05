"""Target information (4.3.94; pharmacist, printerknowledge forum post 150610).

The printer, the inks, the paper and the media setting a chart is printed
with: typed in Create Chart > Target information, printed on the clip
border's Notes box lines and in `{printer}` / `{ink}` / `{paper_type}` /
`{media}`, kept per run, with the chart and in presets; typed entries are
remembered and can be forgotten (Basti, 2026-12-05).

What must NOT change is tested first: a chart without target information is
byte-identical to one made before this existed.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from workflow import target_info as TI

FILLED = {"printer": "Epson SC-P900", "ink": "OEM UltraChrome PRO10",
          "paper_type": "Canson Baryta Photographique II 310 gsm",
          "media": "Premium Glossy Photo Paper / High Quality"}
EMPTY = {k: "" for k in TI.FIELDS}


class _Settings:
    """The two calls `workflow.target_info` makes on AppSettings."""

    def __init__(self):
        self.d: dict = {}

    def get(self, key, default=None):
        return self.d.get(key, default)

    def set(self, key, value):
        self.d[key] = value


def _ti1(path: Path, n: int = 120) -> Path:
    rows = "\n".join(f"{i + 1} {i % 100:.1f} {(i * 7) % 100:.1f} "
                     f"{(i * 13) % 100:.1f}" for i in range(n))
    path.write_text(
        "CTI1\n\nDESCRIPTOR \"t\"\nCOLOR_REP \"RGB\"\n\n"
        "NUMBER_OF_FIELDS 4\nBEGIN_DATA_FORMAT\n"
        "SAMPLE_ID RGB_R RGB_G RGB_B\nEND_DATA_FORMAT\n\n"
        f"NUMBER_OF_SETS {n}\nBEGIN_DATA\n{rows}\nEND_DATA\n",
        encoding="utf-8")
    return path


def _files(folder: Path) -> dict:
    """The files' hashes, a .ti2's CREATED clock line left out (two builds
    a second apart differ only there)."""
    out = {}
    for p in sorted(folder.iterdir()):
        if p.is_file():
            data = p.read_bytes()
            if p.suffix in (".ti1", ".ti2"):
                data = b"\n".join(ln for ln in data.split(b"\n")
                                   if not ln.startswith(b'CREATED "'))
            out[p.name] = hashlib.sha256(data).hexdigest()
    return out


def _build(tmp_path: Path, name: str, **kw) -> dict:
    from workflow.layout_engine import chart
    out = tmp_path / name
    out.mkdir()
    ti1 = _ti1(tmp_path / f"{name}.ti1")
    chart.build_chart(ti1, out / "c", instrument="i1", paper="A4", dpi=60,
                      project="TI-Test", chart_date="2026-12-05", seed=7,
                      clip_content_mode="notes", **kw)
    return _files(out)


# ---- nothing changes without it ------------------------------------------
def test_an_empty_band_is_the_band_before(tmp_path):
    from workflow.layout_engine import raster
    ctx = {"count": "525", "instrument": "i1Pro", "paper": "A4 portrait",
           "page": "page 1/1", "strips": "21", "date": "2026-12-05",
           "project": "P"}
    before = raster._render_notes_strip(200, 2400, 150, ctx, "Inter")
    for info in (EMPTY, {k: "   " for k in TI.FIELDS}):
        after = raster._render_notes_strip(
            200, 2400, 150, {**ctx, **info}, "Inter")
        assert after.tobytes() == before.tobytes()
    _l, _r, row2, row3 = raster.notes_rows(raster.notes_context(ctx))
    assert row2[1:] == [("rule", "printer:"), ("rule", "ink set:"),
                        ("rule", "paper brand / type:")]
    assert row3[0] == ("rule", "media / resolution setting:")


def test_a_chart_without_target_information_is_byte_identical(tmp_path):
    none = _build(tmp_path, "none")
    empty = _build(tmp_path, "empty", target_info=dict(EMPTY))
    assert none == empty
    filled = _build(tmp_path, "filled", target_info=dict(FILLED))
    # the page carries the band, so the filled one differs there
    assert any(none[k] != filled[k] for k in none if k.endswith(".tif"))


def test_the_sidecar_says_nothing_without_it():
    from workflow.chart_creator import ChartParams, _target_info_record
    assert ChartParams().target_info == {}
    assert _target_info_record(ChartParams()) == {}
    assert _target_info_record(ChartParams(target_info=dict(EMPTY))) == {}
    assert _target_info_record(ChartParams(target_info=dict(FILLED))) == FILLED


# ---- the band and the placeholders ---------------------------------------
def test_the_band_fills_its_lines_and_keeps_the_empty_ones():
    from workflow.layout_engine import raster
    c = raster.notes_context({"printer": "Epson SC-P900",
                              "media": "Matte / 1440 dpi"})
    _l, _r, row2, row3 = raster.notes_rows(c)
    assert ("text", "printer: Epson SC-P900") in row2
    assert ("rule", "ink set:") in row2
    assert ("rule", "paper brand / type:") in row2
    assert row3[0] == ("text", "media / resolution setting: Matte / 1440 dpi")


def test_a_long_value_is_shortened_on_the_band_only():
    long = "x" * 200
    assert len(TI.band_value(long)) == TI.BAND_MAX_CHARS
    assert TI.band_value(long).endswith("…")
    from workflow.layout_engine.chart import text_placeholder_context
    assert text_placeholder_context(
        target_info={"ink": long})["ink"] == long


def test_the_placeholders_are_filled_and_kept_as_typed_when_empty():
    from workflow.layout_engine.chart import text_placeholder_context
    from workflow.layout_engine.raster import resolve_placeholders
    ctx = text_placeholder_context(project="P", paper="A4",
                                   target_info=FILLED)
    t = "{printer} | {ink} | {paper_type} | {media} | {paper}"
    assert resolve_placeholders(t, ctx) == (
        "Epson SC-P900 | OEM UltraChrome PRO10 | Canson Baryta "
        "Photographique II 310 gsm | Premium Glossy Photo Paper / High "
        "Quality | " + ctx["paper"])
    assert ctx["paper"] != FILLED["paper_type"]     # {paper} is the size
    # AN EMPTY FIELD LEAVES ITS TOKEN AS TYPED (review M4): a text saved
    # before 4.3.94 with "{printer}" in it builds as it did
    bare = text_placeholder_context(project="P")
    assert resolve_placeholders("[{printer}] {media}", bare) == \
        "[{printer}] {media}"
    half = text_placeholder_context(project="P",
                                    target_info={"printer": "P1"})
    assert resolve_placeholders("[{printer}] {media}", half) == \
        "[P1] {media}"


def test_the_chart_notes_line_gets_the_values():
    from workflow.chart_creator import ChartCreator, ChartParams
    p = ChartParams(target_info=dict(FILLED), chart_notes="on {printer}")
    ctx = ChartCreator.notes_context(object.__new__(ChartCreator), p, 1, 1)
    assert ctx["printer"] == "Epson SC-P900"


def test_the_insert_menu_offers_the_new_tokens_without_an_em_dash():
    from ui.dialogs.layout_options_panel import SHEET_TOKENS, token_menu_label
    names = [t for t, _d in SHEET_TOKENS]
    for t in ("printer", "ink", "paper_type", "media", "paper"):
        assert t in names
    for t, d in SHEET_TOKENS:
        assert "—" not in token_menu_label(t, d)
        assert token_menu_label(t, d).startswith("{%s}: " % t)


# ---- the remembered list --------------------------------------------------
def test_typed_entries_are_remembered_newest_first_and_forgotten():
    st = _Settings()
    assert TI.remember(st, "printer", "Club P700")
    assert TI.remember(st, "printer", "  Lab   Z9 ")
    assert TI.remember(st, "printer", "CLUB P700")     # moved to the top
    assert TI.history(st)["printer"][0].casefold() == "club p700"
    assert not TI.remember(st, "printer", "Epson SC-P900",
                           not_typed=["Epson SC-P900"])
    assert "Epson SC-P900" not in TI.history(st)["printer"]
    for i in range(30):
        TI.remember(st, "paper_type", f"paper {i}")
    assert len(TI.history(st)["paper_type"]) == TI.HISTORY_MAX
    assert TI.history(st)["paper_type"][0] == "paper 29"
    assert TI.forget(st, "printer", "Lab Z9")
    assert TI.history(st)["printer"] == ["CLUB P700"]
    assert not TI.forget(st, "printer", "never typed")


def test_a_broken_history_is_no_history():
    st = _Settings()
    st.set(TI.HISTORY_KEY, "{not json")
    assert TI.history(st) == {k: [] for k in TI.FIELDS}


# ---- NO LINK TO PRINT CHART (Basti, 2026-12-05) ---------------------------
def test_nothing_here_reads_print_charts_settings():
    """Basti: no link from the Print Chart tab into these fields ("i fear
    it has potential to cause bugs and regressions"). The module, the list
    and the tab's own Target information code never read a run's print
    settings or the Print Chart tab."""
    import inspect

    import ui.target_info_combo as combo_mod
    from ui.tabs.tab_chart import TabChart
    sources = [inspect.getsource(TI), inspect.getsource(combo_mod)]
    sources += [inspect.getsource(getattr(TabChart, n)) for n in dir(TabChart)
                if ("target_info" in n or n.startswith("_ti_"))
                and callable(getattr(TabChart, n))]
    assert len(sources) > 6
    for src in sources:
        for word in ("print_settings", "tab_print", "_print_tab",
                     "from_print_settings", "prefill"):
            assert word not in src, word


def test_no_printer_system_means_empty_lists(monkeypatch):
    from workflow import print_manager

    def boom(*_a, **_k):
        raise OSError("no spooler")
    monkeypatch.setattr(print_manager.PrintModule, "detect_printers", boom)
    monkeypatch.setattr(print_manager.PrintModule, "query_options", boom)
    assert TI.installed_printers() == []
    assert TI.driver_media("ANY") == []


def test_without_cups_the_queue_names_are_shown(monkeypatch):
    """Windows (the spooler) has no `cups` module: the queue is its name."""
    import builtins
    from workflow import print_manager
    monkeypatch.setattr(print_manager.PrintModule, "detect_printers",
                        lambda self: ["Canon PRO-1000 series"])
    real = builtins.__import__

    def no_cups(name, *a, **k):
        if name == "cups":
            raise ImportError("no cups")
        return real(name, *a, **k)
    monkeypatch.setattr(builtins, "__import__", no_cups)
    assert TI.installed_printers() == [("Canon PRO-1000 series",
                                        "Canon PRO-1000 series")]


def test_a_windows_raster_driver_offers_no_media(monkeypatch):
    from workflow import print_manager
    monkeypatch.setattr(print_manager.PrintModule, "query_options",
                        lambda self, q: {})
    assert TI.driver_media("Canon PRO-1000 series") == []


# ---- the widgets -----------------------------------------------------------
def test_insert_puts_the_token_at_the_cursor(qapp):
    from PyQt6.QtWidgets import QLineEdit, QWidget
    from ui.dialogs.layout_options_panel import make_insert_button
    host = QWidget()
    edit = QLineEdit("AB", host)
    edit.setCursorPosition(1)
    btn = make_insert_button(host, edit)
    act = next(a for a in btn.menu().actions()
               if a.text().startswith("{printer}: "))
    act.trigger()
    assert edit.text() == "A{printer}B"


def _combo(qapp, offered=("Epson SC-P900",), typed=("Club P700", "Lab Z9")):
    from ui.target_info_combo import TargetInfoCombo
    st = _Settings()
    for t in reversed(typed):
        TI.remember(st, "printer", t)
    c = TargetInfoCombo("printer", st, offered=lambda: list(offered),
                        offered_title="Installed printers",
                        other_label="Other printer (type its name)…")
    c.rebuild()
    return c, st


def test_the_list_has_installed_typed_and_other(qapp):
    c, _st = _combo(qapp)
    kinds = [(c.kind_at(r), c.model().item(r).text())
             for r in range(c.model().rowCount())]
    assert kinds[0][0] == "header"
    assert ("offered", "Epson SC-P900") in kinds
    assert ("typed", "Club P700") in kinds and ("typed", "Lab Z9") in kinds
    assert kinds[-1][0] == "other"


def test_delete_forgets_a_typed_entry_but_never_an_installed_one(qapp):
    from PyQt6.QtCore import QEvent, Qt
    from PyQt6.QtGui import QKeyEvent
    c, st = _combo(qapp)
    c.set_value("Club P700")
    rows = {c.model().item(r).text(): r for r in range(c.model().rowCount())}
    view = c.view()
    view.setCurrentIndex(c.model().index(rows["Epson SC-P900"], 0))
    c._list_filter.eventFilter(view, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Delete,
                                  Qt.KeyboardModifier.NoModifier))
    assert c.kind_at(rows["Epson SC-P900"]) == "offered"
    view.setCurrentIndex(c.model().index(rows["Club P700"], 0))
    assert c._list_filter.eventFilter(view, QKeyEvent(
        QEvent.Type.KeyPress, Qt.Key.Key_Delete,
        Qt.KeyboardModifier.NoModifier))
    assert TI.history(st)["printer"] == ["Lab Z9"]
    # the text in the field stays as it is
    assert c.value() == "Club P700"


def test_the_x_forgets_the_entry(qapp):
    from PyQt6.QtCore import QEvent, QPointF, Qt
    from PyQt6.QtGui import QMouseEvent
    from ui.target_info_combo import x_rect
    c, st = _combo(qapp)
    c.showPopup()
    try:
        row = next(r for r in range(c.model().rowCount())
                   if c.model().item(r).text() == "Lab Z9")
        rect = x_rect(c.view().visualRect(c.model().index(row, 0)))
        pos = QPointF(rect.center())
        for et in (QEvent.Type.MouseButtonPress,
                   QEvent.Type.MouseButtonRelease):
            ev = QMouseEvent(et, pos, pos, Qt.MouseButton.LeftButton,
                             Qt.MouseButton.LeftButton,
                             Qt.KeyboardModifier.NoModifier)
            assert c._list_filter.eventFilter(c.view().viewport(), ev)
    finally:
        c.hidePopup()
    assert TI.history(st)["printer"] == ["Club P700"]


def test_other_empties_the_field_for_typing(qapp):
    c, _st = _combo(qapp)
    c.set_value("Epson SC-P900")
    other = c.model().rowCount() - 1
    c._on_activated(other)
    assert c.value() == ""


# ---- the tab ---------------------------------------------------------------
@pytest.fixture
def tab(qapp, tmp_path):
    from core.argyll_runner import ArgyllRunner
    from core.file_manager import FileManager
    from core.settings import AppSettings
    from ui.measurement_target_bar import MeasurementTargetController
    from ui.tabs.tab_chart import TabChart

    class _S(AppSettings):
        def get(self, key, default=None):
            if key == "custom_output_path":
                return str(tmp_path)
            return super().get(key, default)

    st = _S()
    fm = FileManager(st)
    fm.set_target_name("TI-Tab")
    project = fm.project()
    project.new_run()
    ctl = MeasurementTargetController(fm)
    widget = TabChart(ArgyllRunner(st), fm, st, None)
    widget.set_target_controller(ctl)
    return widget, ctl, project


def test_the_group_and_the_chart_notes_insert_button_exist(tab):
    w, _ctl, _p = tab
    assert set(w._target_info_combos) == set(TI.FIELDS)
    grp = w._target_info_grp
    assert grp.is_collapsed() is True          # collapsed when the app starts
    w._set_target_info(None)
    assert grp.collapsed_title() == "Target information (empty)"
    w._set_target_info({"printer": "Epson SC-P900", "ink": "OEM"})
    assert grp.collapsed_title() == ("Target information: Epson SC-P900, "
                                     "OEM")
    grp.set_collapsed(False)
    assert grp.title() == "Target information"
    assert w._manual_chart_notes_insert_btn.menu() is not None


def test_the_run_keeps_its_own_target_information(tab):
    w, _ctl, _p = tab
    assert "target_info" not in w._collect_ui_state()
    w._set_target_info(FILLED)
    assert w._collect_ui_state()["target_info"] == FILLED
    w._stack.setCurrentIndex(1)                  # Manual, where the group is
    assert w._current_mode() == "manual"
    assert w._collect_params().target_info == FILLED
    # a record without it (every run before 4.3.94) opens EMPTY, never on
    # the previous run's values
    w._apply_ui_state({})
    assert w._current_target_info() == EMPTY
    w._apply_ui_state({"target_info": FILLED})
    assert w._current_target_info() == FILLED


def test_a_preset_carries_it_and_an_old_preset_leaves_it(tab):
    w, _ctl, _p = tab
    w._set_target_info(FILLED)
    cap = w._preset_capture()
    assert cap["target_info"] == FILLED
    w._set_target_info(None)
    w._restore_user_preset(cap)
    assert w._current_target_info() == FILLED
    old = {k: v for k, v in cap.items() if k != "target_info"}
    w._set_target_info({"printer": "kept"})
    w._restore_user_preset(old)
    assert w._current_target_info()["printer"] == "kept"


def test_a_restored_old_chart_leaves_the_fields(tab, tmp_path):
    w, _ctl, _p = tab
    w._set_target_info(FILLED)
    ti2 = tmp_path / "old.ti2"
    ti2.write_text("CTI2\n", encoding="utf-8")
    ti2.with_suffix(".channels.json").write_text(json.dumps(
        {"chart_notes": "", "stamp_commands": False}), encoding="utf-8")
    w._restore_chart_settings(ti2)
    assert w._current_target_info() == FILLED
    ti2.with_suffix(".channels.json").write_text(json.dumps(
        {"target_info": {"printer": "Canon PRO-1000"}}), encoding="utf-8")
    w._restore_chart_settings(ti2)
    assert w._current_target_info()["printer"] == "Canon PRO-1000"
    assert w._current_target_info()["ink"] == ""


def test_a_run_with_print_settings_opens_empty_and_writes_nothing(tab):
    """Review B1: a run whose Print Chart settings name a printer opens with
    the fields EMPTY, and loading it never writes target information into
    its meta.json or onto its chart."""
    w, ctl, _project = tab
    ctl.set_profile_run("run1")
    store = w._target_settings_store()
    meta = store.load_meta()
    meta.print_settings = {"printer": "EPSON_P900"}
    meta.create_chart_ui = {"mode": "manual"}
    store.save_meta(meta)
    w._ti_printer_cache = (1e18, [("Epson SC-P900", "EPSON_P900")])
    w._set_target_info(None)
    w._stack.setCurrentIndex(1)
    w.load_target_settings()
    assert w._current_target_info() == EMPTY
    assert "target_info" not in w._collect_ui_state()
    assert w._collect_params().target_info == {}
    again = store.load_meta()
    assert "target_info" not in (getattr(again, "create_chart_ui", None)
                                 or {})


def test_a_guided_chart_never_carries_it(tab):
    """Review S3: the group is in Manual only (Basti, 2026-12-05)."""
    w, _ctl, _p = tab
    w._set_target_info(FILLED)
    w._current_mode = lambda: "guided"
    assert w._collect_params().target_info == {}


def test_a_preset_saved_with_empty_fields_leaves_the_run_alone(tab):
    """Review S4: only a preset with something filled carries it."""
    w, _ctl, _p = tab
    w._set_target_info(None)
    cap = w._preset_capture()
    assert "target_info" not in cap
    w._set_target_info({"printer": "kept"})
    w._restore_user_preset(cap)
    assert w._current_target_info()["printer"] == "kept"


def test_other_never_leaves_its_label_in_the_title(tab):
    """Review N3."""
    w, _ctl, _p = tab
    c = w._target_info_combos["printer"]
    c.rebuild()
    c.setCurrentIndex(c.model().rowCount() - 1)
    c._on_activated(c.model().rowCount() - 1)
    assert w._target_info_grp.collapsed_title() == \
        "Target information (empty)"


# ---- every file a chart build writes, against 4.3.93 (review M5) ------------
GOLDEN = Path(__file__).parent / "data" / "target_info_4393_golden.json"


@pytest.mark.parametrize("case", sorted(json.loads(
    GOLDEN.read_text(encoding="utf-8"))))
def test_a_chart_without_it_writes_what_4393_wrote(case, tmp_path, monkeypatch):
    """Built through `ChartCreator.load_ti1_and_generate_preview` (the
    .ti1, .ti2, .tif, .pdf, .channels.json and the i1iO / i1iSis files),
    with `{printer}`, `{ink}`, `{paper_type}` and `{media}` in the Sheet
    text, the clip text and the Chart Notes and every field empty: each file
    as ChromIQ 4.3.93 wrote it. The reference hashes were made by running
    `tests/_target_info_golden_cases.py` against a checkout of v4.3.93
    (2026-12-05). Kinds: a standard chart with the Notes box, the same with
    clip text and the vector PDF, a 148 mm wide page, CMYK, a SpectroScan
    hex chart, an i1iO chart, an i1iSis chart with its notes band."""
    from tests._target_info_golden_cases import build
    # The chart stamps "ChromIQ <version>" into its TIFF, so the reference
    # holds 4.3.93's version string. Build with that string: what is compared
    # is everything else, and a release bump must not turn this red (4.3.94).
    import core.version
    monkeypatch.setattr(core.version, "APP_VERSION", "4.3.93")
    want = json.loads(GOLDEN.read_text(encoding="utf-8"))[case]
    assert build(case, tmp_path / case) == want
    assert build(case, tmp_path / "e", target_info=dict(EMPTY)) == want
    filled = build(case, tmp_path / "f", target_info={"printer": "P1"})
    assert filled != want            # the control: the values do print


def test_long_values_keep_the_band_size_and_fit_their_line():
    """Review M2: four 60-character values on the smallest band (148 x 15
    mm, 300 dpi): the text keeps the size it has without them, and each row
    fits its length, the values shortened with "…"."""
    from PIL import Image, ImageDraw

    from workflow.layout_engine import raster as R
    mm = 300 / 25.4
    L, T = round(148 * mm), round(15 * mm)
    d = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    base = {"date": "2026-12-05", "project": "Profile name of some length"}
    empty = R._notes_metrics(d, L, T, mm, R.notes_context(base), "Inter")
    vals = {k: TI.band_value("Wide " * 20) for k in TI.FIELDS}
    assert all(len(v) == TI.BAND_MAX_CHARS for v in vals.values())
    m = R._notes_metrics(d, L, T, mm, R.notes_context({**base, **vals}),
                         "Inter")
    assert m["size"] == empty["size"]
    assert m["rows"][:2] == empty["rows"][:2]
    gap = max(2, round(3.0 * mm))
    for row in m["rows"][2:]:
        need = sum(R._seg_length(d, t, m["font"]) + gap for _k, t in row)
        assert need <= m["x_end"] - m["x0"]
        assert any(t.endswith("…") for _k, t in row if t.startswith(
            ("printer:", "ink set:", "paper brand", "media")))
    assert ("text", "date: 2026-12-05") in m["rows"][2]
    assert ("text", "profile name: Profile name of some length") in \
        m["rows"][3]


def test_japanese_and_chinese_values_are_never_boxes():
    """Review S2: a character the band's font lacks is drawn in a system
    CJK face, or as "?" when there is none; never as the empty box."""
    from workflow.layout_engine import raster as R
    font = R._font(40, "Inter")
    runs = R._text_runs("キヤノン 写真 PRO", font)
    assert "".join(t for _f, t in runs).endswith(" PRO")
    for f, t in runs:
        for ch in t:
            assert ch == "?" or R._glyph_covered(f, ch), ch
    assert R._text_runs("printer: Epson", font) == [(font, "printer: Epson")]


def test_the_list_filter_lives_on_the_view_and_ignores_other_events(qapp):
    """The everyday tier of 2026-12-05 lost two workers to a segfault in
    the combo's own eventFilter while widgets were destroyed. The filter is
    now a child of the list view that holds the combo weakly and looks only
    at mouse presses and key presses."""
    from PyQt6.QtCore import QEvent
    from PyQt6.QtWidgets import QWidget

    from ui.target_info_combo import TargetInfoCombo, _ListKeys
    c, _st = _combo(qapp)
    f = c._list_filter
    assert isinstance(f, _ListKeys) and f.parent() is c.view()
    assert "eventFilter" not in TargetInfoCombo.__dict__
    assert f.eventFilter(c.view(), QEvent(QEvent.Type.ChildRemoved)) is False
    # build and destroy many, as the dialogs' teardown does
    for _ in range(40):
        host = QWidget()
        TargetInfoCombo("printer", _st, host, offered=lambda: ["A"],
                        offered_title="T", other_label="Other").rebuild()
        host.deleteLater()
    qapp.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qapp.processEvents()


# ---- re-review (2026-12-05) -------------------------------------------------
def _drawn_title(grp) -> str:
    from PyQt6.QtWidgets import QGroupBox
    return QGroupBox.title(grp)          # what the frame shows, not computed


def test_the_drawn_collapsed_title_follows_every_app_change(tab):
    """R1: set_value blocks the signals, so the folded title went stale when
    the app filled or emptied the fields."""
    w, _ctl, _p = tab
    grp = w._target_info_grp
    grp.set_collapsed(True)
    w._set_target_info(FILLED)
    assert "Epson SC-P900" in _drawn_title(grp)
    w._apply_ui_state({})                           # a run without it
    assert "(empty)" in _drawn_title(grp)
    w._restore_user_preset({"target_info": {"ink": "Preset ink"}})
    assert "Preset ink" in _drawn_title(grp)
    w._restore_defaults_impl()                      # Factory Defaults
    assert w._current_target_info() == EMPTY
    assert "(empty)" in _drawn_title(grp)


def test_a_preset_with_values_differs_from_empty_fields(tab):
    """N-c: an empty screen leaves `target_info` out of the capture, which
    the compare skipped, so a preset that carries values read as equal."""
    w, _ctl, _p = tab
    w._set_target_info(None)
    now = w._preset_capture()
    saved = dict(now, target_info={"printer": "P1"})
    w._load_presets_from_settings = lambda: {"p": saved}
    w._preset_combo.addItem("p", "p")
    i = w._preset_combo.findData("p")
    assert w._screen_differs_from_saved_preset(i) is True


def test_the_list_filter_is_only_there_while_the_list_is_open(qapp):
    """R3: no teardown path can deliver an event through it."""
    c, _st = _combo(qapp)
    sent = []
    orig = c.handle_list_event
    c.handle_list_event = lambda o, e: sent.append(e.type()) or orig(o, e)
    from PyQt6.QtCore import QEvent, Qt
    from PyQt6.QtGui import QKeyEvent
    from PyQt6.QtWidgets import QApplication

    def key():
        QApplication.sendEvent(c.view(), QKeyEvent(
            QEvent.Type.KeyPress, Qt.Key.Key_Down,
            Qt.KeyboardModifier.NoModifier))
    key()
    assert sent == []
    c.showPopup()
    key()
    assert sent == [QEvent.Type.KeyPress]
    c.hidePopup()
    key()
    assert sent == [QEvent.Type.KeyPress]


def test_the_open_list_shrinks_when_an_entry_is_forgotten(qapp):
    """R4: no empty row is left at the bottom of the open list."""
    from PyQt6.QtCore import QEvent, Qt
    from PyQt6.QtGui import QKeyEvent
    c, st = _combo(qapp)
    c.showPopup()
    try:
        qapp.processEvents()
        before = c.view().window().height()
        rows = {c.model().item(r).text(): r
                for r in range(c.model().rowCount())}
        c.view().setCurrentIndex(c.model().index(rows["Club P700"], 0))
        assert c._list_filter.eventFilter(c.view(), QKeyEvent(
            QEvent.Type.KeyPress, Qt.Key.Key_Delete,
            Qt.KeyboardModifier.NoModifier))
        qapp.processEvents()
        assert c.view().isVisible()
        assert c.view().window().height() < before
        assert c.view().currentIndex().data() == "Lab Z9"
    finally:
        c.hidePopup()


def test_backspace_never_forgets_the_entry_in_the_field(qapp):
    """N-d: the list opens with the field's entry highlighted; Backspace
    there means editing, so only Delete forgets it."""
    from PyQt6.QtCore import QEvent, Qt
    from PyQt6.QtGui import QKeyEvent
    c, st = _combo(qapp)
    c.set_value("Club P700")
    rows = {c.model().item(r).text(): r for r in range(c.model().rowCount())}
    view = c.view()

    def press(k):
        return c._list_filter.eventFilter(view, QKeyEvent(
            QEvent.Type.KeyPress, k, Qt.KeyboardModifier.NoModifier))
    view.setCurrentIndex(c.model().index(rows["Club P700"], 0))
    assert not press(Qt.Key.Key_Backspace)
    assert "Club P700" in TI.history(st)["printer"]
    view.setCurrentIndex(c.model().index(rows["Lab Z9"], 0))
    assert press(Qt.Key.Key_Backspace)
    assert TI.history(st)["printer"] == ["Club P700"]
    rows = {c.model().item(r).text(): r for r in range(c.model().rowCount())}
    view.setCurrentIndex(c.model().index(rows["Club P700"], 0))
    assert press(Qt.Key.Key_Delete)
    assert TI.history(st)["printer"] == []


def test_a_cjk_value_uses_the_fallback_and_a_cjk_name_does_not():
    """R2: only the four values take the CJK face; the profile name is
    drawn as 4.3.93 drew it."""
    from workflow.layout_engine import raster as R
    font = R._font(40, "Inter")
    assert R._seg_runs("profile name: 写真", font) == [
        (font, "profile name: 写真")]
    assert len(R._seg_runs("printer: キヤノン", font)) >= 2 or \
        "?" in R._seg_runs("printer: キヤノン", font)[0][1]
