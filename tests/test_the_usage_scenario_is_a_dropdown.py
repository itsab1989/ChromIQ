"""The usage scenario is ONE DROPDOWN, for everyone (4.3.107).

Basti, 2026-12-13: *"actually i want the combobox even without the beta
active"* (the three radios of "Usage scenario: what is this profile for?" in
Tools > Build profile with scanner or camera became one QComboBox, whatever
any Beta is set to).

What the radios guaranteed, and what this file keeps:

* the same three labels (the same `tr()` keys), in the same order, each
  carrying its scenario key, so the per-scenario settings stores and every
  saved choice are untouched: a choice saved by 4.3.106 opens on its entry;
* choosing an entry does what clicking a radio did (settings applied once,
  the printer tick and its box, the profile type / quality / white point);
* "no radio lit" (a bucket saved before scenarios existed) is "nothing
  chosen", and the printer scenario for a bought target is a greyed entry
  that the keyboard cannot reach;
* no text under the control, a label buddy, the wheel does nothing unless the
  box has focus (the column scrolls, and a scenario applies settings);
* at the 1079-px cap (window 934 px) no two controls of the left column
  overlap in any scenario, in English, German and Italian (the longest labels).
"""
from __future__ import annotations

import inspect
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QPoint, QPointF, Qt                   # noqa: E402
from PyQt6.QtGui import QWheelEvent                             # noqa: E402
from PyQt6.QtWidgets import (QApplication, QComboBox, QLabel,   # noqa: E402
                             QRadioButton)

from core.i18n import tr                                        # noqa: E402
from core.settings import DEFAULTS                              # noqa: E402
from ui.dialogs import scanner_colprof as sc                    # noqa: E402

REPO = Path(__file__).resolve().parent.parent
PROBE = REPO / "tests" / "scenario_dropdown_probe.py"

LABELS = {
    sc.SCENARIO_EVERYDAY:
        "A profile for my scanner or camera, for everyday scanning",
    sc.SCENARIO_INSTRUMENT:
        "A profile for my scanner, so it can stand in for a measuring "
        "instrument",
    sc.SCENARIO_PRINTER: "A profile for my printer, measured with this scanner",
}


class _FakeSettings:
    def __init__(self, **overrides):
        self._store = {**DEFAULTS, **overrides}
        if not self._store.get("custom_output_path"):
            self._store["custom_output_path"] = tempfile.mkdtemp(
                prefix="chromiq-sd-")

    def get(self, key, default=None):
        return self._store.get(key, default)

    def set(self, key, value):
        self._store[key] = value


@pytest.fixture(scope="module")
def _app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def dlg(_app):
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    d = ScannerProfileDialog(object(), _FakeSettings())
    yield d
    d.deleteLater()


def _open(settings):
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    return ScannerProfileDialog(object(), settings)


def _three(d):
    return (d._ptype.currentData(), d._pq.currentData(),
            str(d._adv_vals.get("wp_mode", sc.WP_MODE_DEFAULT)))


# ------------------------------------------------------------ the control
def test_it_is_one_dropdown_with_the_same_three_entries_in_order(dlg):
    combo = dlg._scenario_combo
    assert isinstance(combo, QComboBox)
    assert dlg._scenario_keys() == list(sc.SCENARIOS)
    assert [combo.itemText(i) for i in range(combo.count())] == \
        [tr(LABELS[k]) for k in sc.SCENARIOS]
    # …and no radio carries a scenario label any more
    texts = {tr(v) for v in LABELS.values()}
    assert not [rb for rb in dlg.findChildren(QRadioButton)
                if rb.text() in texts]


def test_the_labels_are_the_same_tr_keys_as_before():
    """No new text: every label is a key the catalogues already translate."""
    de = json.loads((REPO / "data" / "i18n" / "de.json").read_text(
        encoding="utf-8"))
    for label in LABELS.values():
        assert label in de, label


def test_the_label_is_its_buddy_and_names_it(dlg):
    assert dlg._scenario_label.buddy() is dlg._scenario_combo
    assert dlg._scenario_combo.accessibleName() == dlg._scenario_label.text()
    assert dlg._scenario_combo.focusPolicy() == Qt.FocusPolicy.StrongFocus


def test_nothing_is_written_under_the_control(dlg):
    """Basti's rule: no explanatory text under controls; the ⓘ has it."""
    dlg.show()
    QApplication.processEvents()
    content = dlg._scroll.widget()

    def top(w):
        return w.mapTo(content, w.rect().topLeft()).y()

    # 4.3.109: "Create profile using:" is ABOVE the scenario list now, so
    # the space under the list runs down to the next input field. In it may
    # stand only that field's own row label (ending in ":"); the notes that
    # say what ChromIQ changed are hidden on a fresh window.
    from PyQt6.QtWidgets import QLineEdit
    below = top(dlg._scenario_combo) + dlg._scenario_combo.height()
    assert top(dlg._mode_chromiq) < top(dlg._scenario_combo)
    fields = [top(e) for e in content.findChildren(QLineEdit)
              if e.isVisible() and top(e) > below]
    assert fields, "no input field below the scenario list"
    above = min(fields)
    between = [lab.text() for lab in content.findChildren(QLabel)
               if lab.isVisible() and below <= top(lab) < above
               and lab.text().strip()
               and not lab.text().strip().endswith(":")]
    assert between == [], between
    assert dlg._scenario_glosses == []
    body = dlg._scenario_help()
    for label in LABELS.values():
        assert tr(label) in body


def test_the_signal_goes_to_a_bound_method(dlg):
    """CLAUDE.md: never a lambda capturing self on a child's signal."""
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    import ast
    import textwrap
    raw = textwrap.dedent(inspect.getsource(
        ScannerProfileDialog._build_scenario_selector))
    assert "currentIndexChanged.connect(self._on_scenario_toggled)" in \
        "".join(raw.split())
    assert not [n for n in ast.walk(ast.parse(raw))
                if isinstance(n, ast.Lambda)]


@pytest.mark.parametrize("focused", [False, True])
def test_the_wheel_never_changes_the_scenario(dlg, focused):
    """Not even with focus: after a pick the box keeps focus, and scrolling
    the column with the pointer over it would apply scenario after scenario
    (independent review, 4.3.107). A wheel over the radios did nothing."""
    dlg.show()
    dlg._select_scenario(sc.SCENARIO_EVERYDAY)
    combo = dlg._scenario_combo
    if focused:
        combo.setFocus()
        QApplication.processEvents()
    else:
        combo.clearFocus()
    for dy in (-120, 120, -120):
        ev = QWheelEvent(QPointF(5, 5), QPointF(5, 5), QPoint(0, 0),
                         QPoint(0, dy), Qt.MouseButton.NoButton,
                         Qt.KeyboardModifier.NoModifier,
                         Qt.ScrollPhase.NoScrollPhase, False)
        QApplication.sendEvent(combo, ev)
    assert dlg._lit_scenario() == sc.SCENARIO_EVERYDAY


def test_an_unknown_scenario_key_is_an_error_not_nothing_chosen(dlg):
    with pytest.raises(KeyError):
        dlg._select_scenario("no-such-scenario")


# ------------------------------------------------- what a choice still does
def test_choosing_the_measuring_scenario_sets_all_three(dlg):
    dlg._select_scenario(sc.SCENARIO_EVERYDAY)
    dlg._select_scenario(sc.SCENARIO_INSTRUMENT)
    want = sc.scenario_setup(sc.SCENARIO_INSTRUMENT, None)
    assert _three(dlg) == (want["ptype"], want["quality"], want["wp_mode"])
    assert not dlg._printer_mode()
    assert dlg._is_measuring_scenario()


def test_choosing_the_printer_scenario_is_printer_mode_and_its_box(dlg):
    dlg.show()
    dlg._select_scenario(sc.SCENARIO_PRINTER)
    QApplication.processEvents()
    assert dlg._printer_mode()
    assert dlg._printer_box.isVisible()
    dlg._select_scenario(sc.SCENARIO_EVERYDAY)
    QApplication.processEvents()
    assert not dlg._printer_mode()
    assert not dlg._printer_box.isVisible()
    dlg._select_scenario("printer")
    assert dlg._lit_scenario() == sc.SCENARIO_PRINTER


def test_the_window_relighting_the_dropdown_applies_nothing(dlg):
    """`_sync_scenario_ui` sets the box in code; that is not a pick."""
    dlg._select_scenario(sc.SCENARIO_INSTRUMENT)
    dlg._ptype.setCurrentIndex(0)                # the user's own change
    before = _three(dlg)
    dlg._sync_scenario_ui()
    assert _three(dlg) == before


def test_the_printer_entry_is_greyed_for_a_bought_target_and_skipped(dlg):
    from PyQt6.QtTest import QTest
    assert dlg._scenario_enabled(sc.SCENARIO_PRINTER)
    dlg._mode_standard.setChecked(True)
    assert not dlg._scenario_enabled(sc.SCENARIO_PRINTER)
    dlg._select_scenario(sc.SCENARIO_INSTRUMENT)
    combo = dlg._scenario_combo
    combo.setFocus()
    QTest.keyClick(combo, Qt.Key.Key_Down)
    assert dlg._lit_scenario() != sc.SCENARIO_PRINTER
    assert not dlg._printer_mode()
    dlg._mode_chromiq.setChecked(True)
    assert dlg._scenario_enabled(sc.SCENARIO_PRINTER)


# ----------------------------------------------- a choice saved before 4.3.107
def _saved(ctx, scenario):
    cfg = {"main": {"ptype": "x", "quality": "h", "description": ""},
           "adv": {"wp_mode": "ua", sc.ADV_SCHEMA_KEY: sc.ADV_SCHEMA_VERSION}}
    if scenario is not None:
        cfg["scenario"] = scenario
    return _FakeSettings(scanner_colprof_configs={ctx: cfg})


@pytest.mark.parametrize("scenario", [sc.SCENARIO_EVERYDAY,
                                      sc.SCENARIO_INSTRUMENT])
def test_a_choice_saved_with_the_radios_opens_on_its_entry(_app, scenario):
    """4.3.106 stored the radio's scenario KEY in the bucket; the dropdown's
    entries carry the same keys, so that store selects the right entry and
    nothing is re-applied (a stored scenario is a label on saved settings)."""
    d = _open(_saved("chart", scenario))
    try:
        assert d._lit_scenario() == scenario
        assert d._scenario_combo.currentText() == tr(LABELS[scenario])
        assert _three(d) == ("x", "h", "ua")
        d._snapshot_context("chart")
        assert d._ctx_cfg["chart"]["scenario"] == scenario
    finally:
        d.deleteLater()


def test_a_saved_printer_bucket_opens_on_the_printer_entry(_app):
    d = _open(_saved("printer", sc.SCENARIO_PRINTER))
    try:
        d._select_scenario("printer")
        assert d._lit_scenario() == sc.SCENARIO_PRINTER
    finally:
        d.deleteLater()


def test_a_bucket_saved_before_scenarios_shows_nothing_chosen(_app):
    d = _open(_saved("chart", None))
    try:
        assert d._lit_scenario() is None
        assert d._scenario_combo.currentIndex() == -1
    finally:
        d.deleteLater()


# --------------------------------------------- the left column at 1079 px
def _probe(lang, out):
    done = subprocess.run(
        [sys.executable, str(PROBE), lang, str(out)], cwd=str(REPO),
        capture_output=True, text=True, encoding="utf-8", timeout=240,
        env={**os.environ, "QT_QPA_PLATFORM": "offscreen",
             "PYTHONIOENCODING": "utf-8"})
    assert done.returncode == 0, done.stderr[-2500:]
    return json.loads(done.stdout.strip().splitlines()[-1])


@pytest.mark.parametrize("lang", ["en", "de", "it"])
def test_no_control_overlaps_at_the_1079_pixel_cap(tmp_path, lang):
    """Italian has the longest labels. The radios' block was three rows; the
    dropdown is one, so the block must also be shorter than three radio rows
    plus the label."""
    res = _probe(lang, tmp_path)
    assert res["window_h"] == 934
    for key, r in res["scenarios"].items():
        assert r["chosen"], (lang, key)
        assert r["overlaps"] == [], (lang, key, r["overlaps"])
        assert r["printer_box_shown"] == (key == sc.SCENARIO_PRINTER)
        if r["printer_box_shown"]:
            assert r["printer_box_h"] >= r["printer_box_min_h"], (lang, r)
        assert r["block_h"] < 110, (lang, key, r["block_h"])
