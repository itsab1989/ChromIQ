"""The Usage scenario list tells the scanner and the camera apart while the
camera Beta is on (4.3.112, approved by Basti on 2026-12-15).

* Beta OFF: nothing changes: the same three entries, words and keys, no
  camera row, the same title, line under it and help.
* Beta ON: the first entry reads "A profile for my scanner, for everyday
  scanning" (key "everyday" as before); a new "A profile for my camera, for
  everyday photos" (key "camera_everyday") opens the camera block and sets
  what everyday sets; the "For camera photos" group shows only in the three
  camera entries, with a line of its own there; nothing of the group acts in
  a scanner entry.
* Saved state: "everyday" stays the scanner's; camera values saved beside
  an everyday bucket load without trouble; a stored "camera_everyday" read
  with the Beta off is the Custom state.
* Two bugs: the camera reference entry's line under the title read the
  camera printer line, and the scanner printer scenario's log note ("Note:
  the scanner profile you pick ...") stood under the camera entries picked
  after it.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QSettings                       # noqa: E402

from core.i18n import tr                                 # noqa: E402
from core.settings import AppSettings                    # noqa: E402
from ui.dialogs import camera_printer_help as H          # noqa: E402
from ui.dialogs import scanner_colprof as sc             # noqa: E402
from workflow.camera_printer import support              # noqa: E402

SCANNER = [sc.SCENARIO_EVERYDAY, sc.SCENARIO_INSTRUMENT, sc.SCENARIO_PRINTER]
CAMERA = [sc.SCENARIO_CAMERA_EVERYDAY, sc.SCENARIO_CAMERA_INSTRUMENT,
          sc.SCENARIO_CAMERA_PRINTER]
#: the words of the three entries as every release before 4.3.112 had them
OLD_LABELS = [
    "A profile for my scanner or camera, for everyday scanning",
    "A profile for my scanner, so it can stand in for a measuring instrument",
    "A profile for my printer, measured with this scanner",
]
SCANNER_NOTE_START = "Note: the scanner profile you pick has to have been"
OLD_GROUP_LINE = ("Meant for photos taken with a camera. What you set here is "
                  "used for scans too, so for a scanner, set them to Off and "
                  "ICC profile.")
NEW_STRINGS = [H.scanner_everyday_label(), H.camera_everyday_label(),
               H.scanner_everyday_detail(), H.camera_everyday_detail(),
               H.camera_everyday_subtitle(), H.camera_reference_subtitle(),
               H.camera_group_line()]


def _round_two():
    from ui.dialogs import scanin_dialog as S
    return [S.SCENARIO_ORDER_SIX, S.EVERYDAY_BULLET_SPLIT,
            S.SCANNER_DESCRIPTION]


class _Runner:
    is_running = False

    def run(self, *a, **k):
        raise AssertionError("no Argyll in this test")


def _settings(tmp_path, **values) -> AppSettings:
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "t.ini"), QSettings.Format.IniFormat)
    for k, v in values.items():
        s.set(k, v)
    return s


def _open(qapp, tmp_path, on: bool, **values):
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    support.set_enabled_for_this_process(on)
    d = ScannerProfileDialog(_Runner(), _settings(tmp_path, **values))
    d.resize(1240, 936)
    d.show()
    _settle(qapp)
    return d


def _settle(qapp):
    for _ in range(4):
        qapp.processEvents()


def _close(d):
    d.close()
    d.deleteLater()
    support.set_enabled_for_this_process(None)


def _pick(qapp, d, key):
    c = d._scenario_combo
    i = c.findData(key)
    assert i >= 0, key
    c.setCurrentIndex(i)
    c.activated.emit(i)
    _settle(qapp)


def _camera_rows(d) -> dict:
    out = {}
    for name in ("_camera_group", "_fall_off_box", "_lens_box",
                 "_light_box", "_dcp_box"):
        w = getattr(d, name, None)
        out[name] = None if w is None else w.isVisibleTo(d)
    return out


# ------------------------------------------------------------ Beta off
def test_off_the_list_the_rows_and_the_words_are_the_old_ones(qapp, tmp_path):
    d = _open(qapp, tmp_path, False)
    try:
        c = d._scenario_combo
        assert d._scenario_keys() == SCANNER
        assert [c.itemText(i) for i in range(c.count())] == \
            [tr(t) for t in OLD_LABELS]
        assert getattr(d, "_camera_group", None) is None
        assert d._known_scenario(sc.SCENARIO_CAMERA_EVERYDAY) is None
        helptext = d._scenario_help()
        for text in NEW_STRINGS + _round_two():
            assert text not in helptext
            assert text not in d.HELP
        assert "The three are listed in the order" in helptext
        assert d.HELP == type(d).HELP
        for key in SCANNER + [SCANNER[0]]:
            _pick(qapp, d, key)
            assert d._body.text() == d.DESCRIPTION
            assert not d._scanner_entry_lit()
    finally:
        _close(d)


def test_off_the_welcome_card_has_no_camera_entries_note():
    from ui.dialogs import welcome_dialog as W
    support.set_enabled_for_this_process(False)
    try:
        assert W._camera_scenarios_note() is None
    finally:
        support.set_enabled_for_this_process(None)


# ------------------------------------------------------------- Beta on
def test_on_the_list_tells_the_scanner_and_the_camera_apart(qapp, tmp_path):
    d = _open(qapp, tmp_path, True)
    try:
        c = d._scenario_combo
        assert d._scenario_keys() == SCANNER + CAMERA
        assert [c.itemText(i) for i in range(c.count())] == [
            H.scanner_everyday_label(), tr(OLD_LABELS[1]), tr(OLD_LABELS[2]),
            H.camera_everyday_label(), H.camera_reference_label(),
            H.camera_printer_label()]
        assert H.scanner_everyday_label() == \
            "A profile for my scanner, for everyday scanning"
        assert H.camera_everyday_label() == \
            "A profile for my camera, for everyday photos"
        # a fresh window opens on the scanner's everyday entry, as before
        assert d._lit_scenario() == sc.SCENARIO_EVERYDAY
        helptext = d._scenario_help()
        for text in (H.scanner_everyday_label(), H.scanner_everyday_detail(),
                     H.camera_everyday_label(), H.camera_everyday_detail()):
            assert text in helptext
        assert tr(OLD_LABELS[0]) not in helptext
    finally:
        _close(d)


@pytest.mark.parametrize("backwards", [False, True],
                         ids=["forwards", "backwards"])
def test_on_the_camera_rows_show_only_in_the_camera_entries(
        qapp, tmp_path, backwards):
    d = _open(qapp, tmp_path, True)
    try:
        keys = SCANNER + CAMERA
        for key in (list(reversed(keys)) if backwards else keys):
            _pick(qapp, d, key)
            rows = _camera_rows(d)
            if key in SCANNER:
                assert not any(rows.values()), (key, rows)
                assert d._scanner_entry_lit()
            else:
                assert rows["_camera_group"], (key, rows)
                assert rows["_fall_off_box"] and rows["_lens_box"], key
                assert rows["_light_box"] == (key != sc.SCENARIO_CAMERA_EVERYDAY)
                assert rows["_dcp_box"] == (key != sc.SCENARIO_CAMERA_PRINTER)
                assert d._camera_group_line.text() == H.camera_group_line()
    finally:
        _close(d)


def test_on_nothing_chosen_keeps_the_group_and_its_old_line(qapp, tmp_path):
    d = _open(qapp, tmp_path, True)
    try:
        _pick(qapp, d, sc.SCENARIO_CAMERA_EVERYDAY)
        d._select_scenario(None)
        d._sync_camera_ui()
        _settle(qapp)
        assert d._lit_scenario() is None
        assert d._camera_group.isVisibleTo(d)
        assert d._camera_group_line.text() == tr(OLD_GROUP_LINE)
    finally:
        _close(d)


@pytest.mark.parametrize("count", [None, 24, 288])
def test_the_camera_everyday_entry_sets_what_everyday_sets(
        qapp, tmp_path, count, monkeypatch):
    assert sc.scenario_setup(sc.SCENARIO_CAMERA_EVERYDAY, count) == \
        sc.scenario_setup(sc.SCENARIO_EVERYDAY, count)
    d = _open(qapp, tmp_path, True)
    try:
        monkeypatch.setattr(type(d), "_known_patch_count", lambda self: count)
        got = {}
        for key in (sc.SCENARIO_EVERYDAY, sc.SCENARIO_CAMERA_EVERYDAY):
            _pick(qapp, d, sc.SCENARIO_INSTRUMENT)    # something else first
            _pick(qapp, d, key)
            got[key] = (d._ptype.currentData(), d._pq.currentData(),
                        str(d._adv_vals.get("wp_mode", "")))
            assert not d._scenario_note.isVisibleTo(d), key
        want = sc.setup_for_patch_count(count) or sc.SETUP_EVERYDAY_UNKNOWN
        assert got[sc.SCENARIO_EVERYDAY] == got[sc.SCENARIO_CAMERA_EVERYDAY] \
            == (want["ptype"], want["quality"], want["wp_mode"])
        # it is not a camera printer scenario: no camera note, no -ua
        assert d._camera_scenario() is None
        assert not d._camera_note.isVisibleTo(d)
        assert not d._is_measuring_scenario()
    finally:
        _close(d)


def _camera_values() -> dict:
    from workflow import dcp_profile, fall_off, lens_window
    return {"scanner_colprof_configs": {
                "chart": {"main": {"ptype": "s", "quality": "m",
                                   "description": ""},
                          "adv": {}, "scenario": sc.SCENARIO_EVERYDAY}},
            "scanner_dcp": {"format": dcp_profile.FORMAT_ICC_DCP,
                            "camera": "Some Camera", "light": "D55",
                            "table": dcp_profile.TABLE_DEFAULT},
            fall_off.SETTING: fall_off.SHEET,
            lens_window.SETTING: lens_window.CHART}


def test_camera_values_saved_beside_everyday_load_and_act_only_for_the_camera(
        qapp, tmp_path):
    from workflow import fall_off, lens_window
    d = _open(qapp, tmp_path, True, **_camera_values())
    try:
        assert d._lit_scenario() == sc.SCENARIO_EVERYDAY
        # kept, not shown, and not used for a scan
        assert d._lens.currentData() == lens_window.CHART
        assert d._fall_off.currentData() == fall_off.SHEET
        assert d._fall_off_mode() == fall_off.OFF
        assert d._lens_mode() == lens_window.OFF
        assert not d._dcp_wanted()
        _pick(qapp, d, sc.SCENARIO_CAMERA_EVERYDAY)
        assert d._fall_off_mode() == fall_off.SHEET
        assert d._lens_mode() == lens_window.CHART
        assert d._dcp_wanted()
        _pick(qapp, d, sc.SCENARIO_EVERYDAY)
        assert d._fall_off_mode() == fall_off.OFF
        assert not d._dcp_wanted()
    finally:
        _close(d)


def test_camera_values_saved_beside_everyday_load_with_the_beta_off(
        qapp, tmp_path):
    d = _open(qapp, tmp_path, False, **_camera_values())
    try:
        assert d._lit_scenario() == sc.SCENARIO_EVERYDAY
        assert getattr(d, "_camera_group", None) is None
        assert not d._dcp_wanted()
    finally:
        _close(d)


def _stored(scenario) -> dict:
    return {"scanner_colprof_configs": {
        "chart": {"main": {"ptype": "s", "quality": "m", "description": ""},
                  "adv": {}, "scenario": scenario}}}


def test_a_stored_camera_everyday_is_nothing_chosen_with_the_beta_off(
        qapp, tmp_path):
    d = _open(qapp, tmp_path, False, **_stored(sc.SCENARIO_CAMERA_EVERYDAY))
    try:
        assert d._lit_scenario() is None
        assert d._scenario_note.isVisibleTo(d)        # "Your own settings"
    finally:
        _close(d)


def test_a_stored_camera_everyday_comes_back_with_the_beta_on(qapp, tmp_path):
    d = _open(qapp, tmp_path, True, **_stored(sc.SCENARIO_CAMERA_EVERYDAY))
    try:
        assert d._lit_scenario() == sc.SCENARIO_CAMERA_EVERYDAY
        assert d._camera_group.isVisibleTo(d)
        d._snapshot_context("chart")
        assert d._ctx_cfg["chart"]["scenario"] == sc.SCENARIO_CAMERA_EVERYDAY
    finally:
        _close(d)


def test_a_stored_everyday_stays_the_scanner_entry(qapp, tmp_path):
    d = _open(qapp, tmp_path, True, **_stored(sc.SCENARIO_EVERYDAY))
    try:
        assert d._lit_scenario() == sc.SCENARIO_EVERYDAY
        assert d._scenario_combo.currentText() == H.scanner_everyday_label()
        assert not d._camera_group.isVisibleTo(d)
    finally:
        _close(d)


# ------------------------------------------------- the two bugs (4a, 4b)
def test_every_entry_has_its_own_line_under_the_title(qapp, tmp_path):
    from ui.dialogs import scanin_dialog as S
    d = _open(qapp, tmp_path, True)
    try:
        want = {
            # 4.3.112: the scanner entries' own line, with the camera ones
            # beside them (the general line names the camera too)
            sc.SCENARIO_EVERYDAY: S.SCANNER_DESCRIPTION,
            sc.SCENARIO_INSTRUMENT: S.SCANNER_DESCRIPTION,
            sc.SCENARIO_PRINTER: S.SCANNER_DESCRIPTION,
            sc.SCENARIO_CAMERA_EVERYDAY: H.camera_everyday_subtitle(),
            sc.SCENARIO_CAMERA_INSTRUMENT: H.camera_reference_subtitle(),
            sc.SCENARIO_CAMERA_PRINTER: tr(
                "Turn photos of charts you printed into a profile for your "
                "printer, using your camera as the measuring instrument."),
        }
        for order in (SCANNER + CAMERA, list(reversed(SCANNER + CAMERA))):
            for key in order:
                _pick(qapp, d, key)
                assert d._body.text() == want[key], key
                printer = key in sc.PRINTER_SCENARIOS
                assert d.windowTitle() == (
                    tr("Build printer profile") if printer
                    else tr("Build profile with scanner or camera")), key
    finally:
        _close(d)


@pytest.mark.parametrize("camera", CAMERA)
def test_the_scanner_printer_note_does_not_stay_under_a_camera_entry(
        qapp, tmp_path, camera):
    d = _open(qapp, tmp_path, True)
    try:
        _pick(qapp, d, sc.SCENARIO_PRINTER)
        assert SCANNER_NOTE_START in d._log.toPlainText()
        _pick(qapp, d, camera)
        assert SCANNER_NOTE_START not in d._log.toPlainText(), camera
        # back on the scanner printer scenario it is said again, once
        _pick(qapp, d, sc.SCENARIO_PRINTER)
        assert d._log.toPlainText().count(SCANNER_NOTE_START) == 1
    finally:
        _close(d)


def test_off_the_scanner_printer_note_is_kept_as_it_always_was(
        qapp, tmp_path):
    d = _open(qapp, tmp_path, False)
    try:
        _pick(qapp, d, sc.SCENARIO_PRINTER)
        _pick(qapp, d, sc.SCENARIO_EVERYDAY)
        assert SCANNER_NOTE_START in d._log.toPlainText()
    finally:
        _close(d)


NOTHING_LOADED = "Nothing is loaded yet, so ChromIQ starts from"


def test_on_the_everyday_line_is_not_said_twice_in_a_row(qapp, tmp_path):
    """Found on screen: printer, then the camera's everyday entry, left the
    opening everyday line twice under each other (the printer note was taken
    back, then the same line said again)."""
    d = _open(qapp, tmp_path, True)
    try:
        for key in (sc.SCENARIO_PRINTER, sc.SCENARIO_CAMERA_EVERYDAY,
                    sc.SCENARIO_EVERYDAY, sc.SCENARIO_CAMERA_EVERYDAY):
            _pick(qapp, d, key)
        lines = [ln for ln in d._log.toPlainText().splitlines() if ln]
        assert all(not (a.startswith(NOTHING_LOADED) and a == b)
                   for a, b in zip(lines, lines[1:])), lines
    finally:
        _close(d)


# ------------------------------------------------------- help and guides
def test_on_the_help_names_the_entries_the_list_has():
    from ui.dialogs import camera_beta_help as CB
    from ui.dialogs import scanin_dialog as S
    from ui.dialogs import welcome_dialog as W
    support.set_enabled_for_this_process(True)
    try:
        text = CB.beta_help()
        assert CB.scenario_list_paragraph() in text
        assert "gets two more entries" not in text
        for label in (H.scanner_everyday_label(), H.camera_everyday_label(),
                      H.camera_reference_label(), H.camera_printer_label()):
            assert label in CB.scenario_list_paragraph()
        assert S.CAMERA_SCENARIO_TIP in S._camera_help()
        assert H.camera_everyday_label() in S.CAMERA_SCENARIO_TIP
        note = W._camera_scenarios_note()
        assert note is not None
        assert H.camera_everyday_label() in note[1]
        assert H.scanner_everyday_label() in note[1]
    finally:
        support.set_enabled_for_this_process(None)


def test_nothing_chosen_keeps_the_general_line(qapp, tmp_path):
    d = _open(qapp, tmp_path, True)
    try:
        d._select_scenario(None)
        _settle(qapp)
        d._apply_mode_title()
        assert d._body.text() == d.DESCRIPTION
    finally:
        _close(d)


def test_on_the_window_help_speaks_of_six_entries_and_both_everyday_ones(
        qapp, tmp_path):
    from ui.dialogs import scanin_dialog as S
    d = _open(qapp, tmp_path, True)
    try:
        helptext = d._scenario_help()
        assert S.SCENARIO_ORDER_SIX in helptext
        assert "The three are listed in the order" not in helptext
        assert S.EVERYDAY_BULLET_SPLIT in d.HELP
        assert tr(OLD_LABELS[0]) not in d.HELP
        assert d.HELP.count(S.EVERYDAY_BULLET_SPLIT) == 1
        for label in (H.scanner_everyday_label(), H.camera_everyday_label()):
            assert label in S.EVERYDAY_BULLET_SPLIT
    finally:
        _close(d)


def _catalogues():
    import json
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "data" / "i18n"
    return {p.stem: json.loads(p.read_text(encoding="utf-8"))
            for p in sorted(root.glob("*.json"))}


def _english_sources():
    """The English keys of the two Beta-off texts the Beta-on help edits."""
    import ast
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "ui" / "dialogs"
           / "scanin_dialog.py").read_text(encoding="utf-8")
    head = first = None
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Call) and n.args and \
                isinstance(n.args[0], ast.Constant) and \
                isinstance(n.args[0].value, str):
            v = n.args[0].value
            if v.startswith("What you are going to do with the profile"):
                head = v
            if "Three steps, in this order" in v:
                first = v
    assert head and first
    return head, first


@pytest.mark.parametrize("lang", sorted(_catalogues()))
def test_every_translation_has_the_paragraph_and_the_line_that_are_replaced(
        lang):
    """The Beta-on help replaces ONE paragraph of the scenario help and ONE
    line of the window help by their place; a translation shaped otherwise
    would keep the old words, so every one is checked."""
    from ui.dialogs import scanin_dialog as S
    cat = _catalogues()[lang]
    head, first = _english_sources()
    new_order = next(v for k, v in cat.items() if k.startswith(
        "The scanner entries come first, in the order you would do them"))
    replaced = S._replace_paragraph(cat[head], S._ORDER_PARAGRAPH, 5,
                                    new_order)
    assert replaced != cat[head] and new_order in replaced
    old_par = cat[head].split("\n\n")[S._ORDER_PARAGRAPH]
    assert old_par not in replaced
    bullet = next(v for k, v in cat.items()
                  if k.startswith("• “A profile for my scanner, for everyday "
                                  "scanning” is the usual choice for a "))
    help_on = S._replace_line_holding(cat[first], cat[OLD_LABELS[0]], bullet)
    assert help_on != cat[first] and cat[OLD_LABELS[0]] not in help_on
    for label in (H.scanner_everyday_label(), H.camera_everyday_label()):
        assert cat[label] in bullet, (lang, label)


# ------------------------------------------- review: a camera entry carried
def _to_standard(qapp, d):
    d._mode_standard.setChecked(True)
    _settle(qapp)


def _to_chart(qapp, d):
    d._mode_chromiq.setChecked(True)
    _settle(qapp)


@pytest.mark.parametrize("camera", [sc.SCENARIO_CAMERA_EVERYDAY,
                                    sc.SCENARIO_CAMERA_INSTRUMENT])
def test_a_bought_target_chosen_under_a_camera_entry_stays_a_camera_profile(
        qapp, tmp_path, camera):
    """Found in review: "A profile for my camera, for everyday photos", then
    "A standard target I own" (a ColorChecker, the common camera case) left
    the fresh standard bucket on the scanner's everyday entry, and the
    camera rows were silently no longer built."""
    d = _open(qapp, tmp_path, True)
    try:
        _pick(qapp, d, camera)
        _to_standard(qapp, d)
        assert d._lit_scenario() == camera
        assert d._camera_rows_shown()
        assert d._camera_group.isVisibleTo(d)
        if camera == sc.SCENARIO_CAMERA_INSTRUMENT:
            assert d._ptype.currentData() == \
                sc.SETUP_INSTRUMENT["ptype"]
        _to_chart(qapp, d)                        # the chart bucket is its own
        assert d._lit_scenario() == camera
    finally:
        _close(d)


def test_the_reverse_a_camera_entry_in_the_standard_bucket_carries_back(
        qapp, tmp_path):
    d = _open(qapp, tmp_path, True)
    try:
        _to_standard(qapp, d)
        _pick(qapp, d, sc.SCENARIO_CAMERA_EVERYDAY)
        _to_chart(qapp, d)
        assert d._lit_scenario() == sc.SCENARIO_CAMERA_EVERYDAY
    finally:
        _close(d)


def test_the_camera_printer_entry_becomes_the_camera_everyday_one(
        qapp, tmp_path):
    d = _open(qapp, tmp_path, True)
    try:
        _pick(qapp, d, sc.SCENARIO_CAMERA_PRINTER)
        _to_standard(qapp, d)
        assert d._lit_scenario() == sc.SCENARIO_CAMERA_EVERYDAY
        assert not d._printer_mode()
    finally:
        _close(d)


def test_a_bucket_with_its_own_choice_keeps_it(qapp, tmp_path):
    d = _open(qapp, tmp_path, True)
    try:
        _to_standard(qapp, d)
        _pick(qapp, d, sc.SCENARIO_EVERYDAY)          # chosen there
        _to_chart(qapp, d)
        _pick(qapp, d, sc.SCENARIO_CAMERA_EVERYDAY)
        _to_standard(qapp, d)
        assert d._lit_scenario() == sc.SCENARIO_EVERYDAY
    finally:
        _close(d)


def test_a_saved_bucket_keeps_its_scenario(qapp, tmp_path):
    d = _open(qapp, tmp_path, True, scanner_colprof_configs={
        "standard": {"main": {"ptype": "s", "quality": "m"}, "adv": {},
                     "scenario": sc.SCENARIO_EVERYDAY}})
    try:
        _pick(qapp, d, sc.SCENARIO_CAMERA_EVERYDAY)
        _to_standard(qapp, d)
        assert d._lit_scenario() == sc.SCENARIO_EVERYDAY
    finally:
        _close(d)


def test_off_nothing_is_carried(qapp, tmp_path):
    d = _open(qapp, tmp_path, False)
    try:
        _pick(qapp, d, sc.SCENARIO_INSTRUMENT)
        _to_standard(qapp, d)
        assert d._lit_scenario() == sc.SCENARIO_EVERYDAY
    finally:
        _close(d)


# --------------------------- review: a camera key saved again with Beta off
@pytest.mark.parametrize("ctx,key", [
    ("chart", sc.SCENARIO_CAMERA_EVERYDAY),
    ("chart", sc.SCENARIO_CAMERA_INSTRUMENT),
    ("printer", sc.SCENARIO_CAMERA_PRINTER)])
def test_off_save_as_defaults_keeps_a_saved_camera_entry(
        qapp, tmp_path, ctx, key):
    cfg = {"main": {"ptype": "x" if ctx == "printer" else "s",
                    "quality": "m"}, "adv": {}, "scenario": key}
    d = _open(qapp, tmp_path, False, scanner_colprof_configs={ctx: cfg})
    try:
        if ctx == "printer":
            _pick(qapp, d, sc.SCENARIO_PRINTER)
            # choosing the scanner printer entry is a choice: then it is
            # the one saved
            d._save_defaults_clicked()
            saved = d._settings.get("scanner_colprof_configs")[ctx]
            assert saved["scenario"] == sc.SCENARIO_PRINTER
            return
        assert d._lit_scenario() is None            # Custom, as before
        d._save_defaults_clicked()
        _settle(qapp)
        assert d._lit_scenario() is None
        saved = d._settings.get("scanner_colprof_configs")[ctx]
        assert saved["scenario"] == key
    finally:
        _close(d)


def test_off_a_choice_replaces_the_saved_camera_entry(qapp, tmp_path):
    cfg = {"main": {"ptype": "s", "quality": "m"}, "adv": {},
           "scenario": sc.SCENARIO_CAMERA_EVERYDAY}
    d = _open(qapp, tmp_path, False, scanner_colprof_configs={"chart": cfg})
    try:
        _pick(qapp, d, sc.SCENARIO_INSTRUMENT)
        d._save_defaults_clicked()
        saved = d._settings.get("scanner_colprof_configs")["chart"]
        assert saved["scenario"] == sc.SCENARIO_INSTRUMENT
    finally:
        _close(d)


# --------------------------- review: the patch-count lines taken back
HAS_SET = "Your target has 288 patches, so ChromIQ has set"


@pytest.mark.parametrize("on", [False, True])
def test_an_entry_with_its_own_settings_takes_the_patch_count_lines_back(
        qapp, tmp_path, monkeypatch, on):
    d = _open(qapp, tmp_path, on)
    try:
        monkeypatch.setattr(d, "_known_patch_count", lambda: 288)
        _pick(qapp, d, sc.SCENARIO_INSTRUMENT)
        _pick(qapp, d, sc.SCENARIO_EVERYDAY)
        log = d._log.toPlainText()
        assert HAS_SET in log and "(-u -R)" in log
        _pick(qapp, d, sc.SCENARIO_INSTRUMENT)
        log = d._log.toPlainText()
        assert HAS_SET not in log
        assert NOTHING_LOADED not in log
        label = d._scenario_combo.itemText(
            d._scenario_combo.findData(sc.SCENARIO_INSTRUMENT))
        assert log.rstrip().splitlines()[-1].startswith(
            f"For “{label}”, ChromIQ has set Profile type")
        # the everyday entry says its own lines again, and the entry's line
        # goes (it no longer describes the settings in force)
        _pick(qapp, d, sc.SCENARIO_EVERYDAY)
        assert HAS_SET in d._log.toPlainText()
        assert "For “" not in d._log.toPlainText()
        # the printer entry: the lines are taken back, nothing is set
        _pick(qapp, d, sc.SCENARIO_PRINTER)
        assert HAS_SET not in d._log.toPlainText()
    finally:
        _close(d)


def test_the_everyday_entries_log_as_before(qapp, tmp_path, monkeypatch):
    d = _open(qapp, tmp_path, True)
    try:
        monkeypatch.setattr(d, "_known_patch_count", lambda: 288)
        _pick(qapp, d, sc.SCENARIO_CAMERA_EVERYDAY)
        assert HAS_SET in d._log.toPlainText()
        assert "ChromIQ has set Profile type" in d._log.toPlainText()
        assert "For “" not in d._log.toPlainText()
    finally:
        _close(d)
