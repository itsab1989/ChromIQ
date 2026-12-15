"""The scanner and camera window with the "Printer profile measured with a
camera" Beta (4.3.107): off, the window is the one 4.3.106 had (with the
usage-scenario dropdown, Basti's own ruling for everyone); on, the three old
scenarios are unchanged and two camera entries follow them.

DESIGN: ~/Desktop/ChromIQ-work/2026-12-13_camera_printer_design/DESIGN.md
§4a and §4b. No Argyll here: the simulated builds are
``tests/test_camera_printer_sim_e2e.py``.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QSettings                       # noqa: E402

from core.settings import AppSettings                    # noqa: E402
from ui.dialogs import scanner_colprof as sc             # noqa: E402
from workflow.camera_frame import support as frame       # noqa: E402
from workflow.camera_printer import support              # noqa: E402

OLD = [sc.SCENARIO_EVERYDAY, sc.SCENARIO_INSTRUMENT, sc.SCENARIO_PRINTER]
CAMERA = [sc.SCENARIO_CAMERA_INSTRUMENT, sc.SCENARIO_CAMERA_PRINTER]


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


@pytest.fixture
def beta(request):
    on = getattr(request, "param", True)
    support.set_enabled_for_this_process(on)
    yield on
    support.set_enabled_for_this_process(None)


@pytest.fixture
def dlg(qapp, tmp_path, beta):
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    d = ScannerProfileDialog(_Runner(), _settings(tmp_path))
    yield d
    d.close()
    d.deleteLater()


def _state(d) -> dict:
    """What a user sees of the window's controls, in a scenario."""
    out = {"run": d._run_btn.text(), "title": d.windowTitle(),
           "printer": d._printer_mode(),
           "prof_label": d._printer_prof_label.text(),
           "placeholder": d._printer_prof_field.placeholderText(),
           "ptype": d._ptype.currentData(), "q": d._pq.currentData(),
           "wp": str(d._adv_vals.get("wp_mode", "")),
           "enabled": (d._ptype.isEnabled(), d._pq.isEnabled(),
                       d._prof_name.isEnabled()),
           "note": (d._scenario_note.isVisibleTo(d),
                    d._scenario_note.text())}
    for name in ("_fall_off_box", "_lens_box", "_light_box", "_camera_note"):
        w = getattr(d, name, None)
        out[name] = None if w is None else w.isVisibleTo(d)
    return out


@pytest.mark.parametrize("beta", [False], indirect=True)
def test_off_the_window_has_three_scenarios_and_nothing_new(dlg):
    assert dlg._scenario_keys() == OLD
    assert dlg._light_box is None and dlg._camera_note is None
    assert dlg._go_build_btn is None
    assert dlg._fall_off_box is None and dlg._lens_box is None
    assert "measured with this camera" not in dlg._scenario_help()
    from workflow import dcp_profile
    assert dlg._raw_reading_on() == dcp_profile.dcp_beta_on(dlg._settings)
    for key in OLD:
        dlg._select_scenario(key)
        assert dlg._camera_scenario() is None


def test_on_the_two_camera_entries_follow_the_three(dlg):
    # 4.3.112: the camera's everyday entry opens the camera block
    # (tests/test_4412_scanner_and_camera_entries_apart.py)
    assert dlg._scenario_keys() == OLD + [sc.SCENARIO_CAMERA_EVERYDAY] + CAMERA
    from ui.dialogs import camera_printer_help as H
    c = dlg._scenario_combo
    assert c.itemText(3) == H.camera_everyday_label()
    assert c.itemText(4) == H.camera_reference_label()
    assert c.itemText(5) == H.camera_printer_label()
    assert dlg._lit_scenario() != sc.SCENARIO_CAMERA_PRINTER
    assert H.camera_printer_label() in dlg._scenario_help()


def _states(qapp, tmp_path, on: bool) -> dict:
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    support.set_enabled_for_this_process(on)
    try:
        d = ScannerProfileDialog(_Runner(), _settings(tmp_path / str(on)))
        try:
            got = {}
            for key in OLD + [sc.SCENARIO_EVERYDAY]:
                d._select_scenario(key)
                qapp.processEvents()
                st = _state(d)
                for k in ("_fall_off_box", "_lens_box", "_light_box",
                          "_camera_note"):
                    st[k] = bool(st[k])
                got[len(got)] = (key, st)
            return got
        finally:
            d.close()
            d.deleteLater()
    finally:
        support.set_enabled_for_this_process(None)


def test_on_the_old_scenarios_get_nothing_of_the_camera_entries(
        qapp, tmp_path):
    """4.3.108: the camera Betas are ONE switch, so "only this Beta on" no
    longer exists, and with the switch on the three old entries show the
    frame part's rows (fall-off, lens), as with the frame Beta in 4.3.107.
    Since 4.3.112 they show no camera row at all (the camera entries have
    them). What the two camera entries add (the light row, the camera note) stays
    inside them; the words and settings of the old entries are the same as
    with the switch off."""
    (tmp_path / "True").mkdir()
    (tmp_path / "False").mkdir()
    on, off = _states(qapp, tmp_path, True), _states(qapp, tmp_path, False)
    camera_rows = ("_fall_off_box", "_lens_box", "_light_box", "_camera_note")
    for i, (key, st) in on.items():
        assert not st["_light_box"] and not st["_camera_note"], key
        assert not st["_fall_off_box"] and not st["_lens_box"], key
        assert off[i][0] == key
        assert {k: v for k, v in st.items() if k not in camera_rows} == \
            {k: v for k, v in off[i][1].items() if k not in camera_rows}, key


def test_camera_reference_entry_sets_the_measuring_settings(dlg, qapp):
    dlg._select_scenario(sc.SCENARIO_CAMERA_INSTRUMENT)
    qapp.processEvents()
    st = _state(dlg)
    assert (st["ptype"], st["q"], st["wp"]) == ("x", "h", "ua")
    assert st["_light_box"] and st["_fall_off_box"] and st["_lens_box"]
    assert st["_camera_note"]
    assert "Best case about 0.5" in dlg._camera_note.text()
    assert not st["printer"]
    assert dlg._raw_reading_on()


def test_camera_printer_entry_is_the_printer_bucket_with_camera_words(
        dlg, qapp):
    from ui.dialogs import camera_printer_help as H
    dlg._select_scenario(sc.SCENARIO_CAMERA_PRINTER)
    qapp.processEvents()
    st = _state(dlg)
    assert st["printer"] and dlg._camera_printer_mode()
    assert st["prof_label"] == H.camera_profile_label()
    # the scanner printer scenario's own words: it builds the printer
    # profile here too (Basti, 2026-12-13)
    assert st["run"] == "Build printer profile"
    assert st["title"] == "Build printer profile"
    assert st["enabled"] == (True, True, True)
    # no reference yet: the one refusal, said under the list
    assert dlg._camera_note.text().startswith("⚠ First, teach ChromIQ")
    assert not dlg._can_run()
    # back to scenario 3: every word is the scanner's again
    dlg._select_scenario(sc.SCENARIO_PRINTER)
    qapp.processEvents()
    st = _state(dlg)
    assert st["prof_label"] == "Scanner profile (.icc):"
    assert st["run"] == "Build printer profile"
    assert st["enabled"] == (True, True, True)
    assert not st["_light_box"] and not st["_camera_note"]


def test_the_scanner_profile_comes_back_after_the_camera_entry(
        dlg, qapp, tmp_path):
    icc = tmp_path / "scanner.icc"
    icc.write_bytes(b"x" * 2000)
    dlg._select_scenario(sc.SCENARIO_PRINTER)
    dlg._use_scanner_profile(icc)
    dlg._select_scenario(sc.SCENARIO_CAMERA_PRINTER)
    qapp.processEvents()
    assert dlg._printer_scan_profile is None
    assert dlg._printer_prof_field.text() == ""
    dlg._select_scenario(sc.SCENARIO_PRINTER)
    qapp.processEvents()
    assert dlg._printer_scan_profile == icc
    assert dlg._printer_prof_field.text() == str(icc)


def test_a_saved_camera_choice_with_the_beta_off_is_nothing_chosen(
        qapp, tmp_path):
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    support.set_enabled_for_this_process(False)
    try:
        d = ScannerProfileDialog(_Runner(), _settings(tmp_path))
        try:
            assert d._known_scenario(sc.SCENARIO_CAMERA_INSTRUMENT) is None
            assert d._known_scenario(sc.SCENARIO_INSTRUMENT) == \
                sc.SCENARIO_INSTRUMENT
            assert d._printer_bucket_scenario() == sc.SCENARIO_PRINTER
        finally:
            d.deleteLater()
    finally:
        support.set_enabled_for_this_process(None)


def test_the_runs_question_speaks_of_the_camera(dlg, monkeypatch):
    """Step 2 asks with its own words before replacing a run's measurement
    (M-CAMPRINT-RUN-HAS-MEASUREMENT), and keeping the run's is the default."""
    from PyQt6.QtWidgets import QMessageBox
    from workflow import measurement_messages as M
    seen = {}

    def exec_(box):
        seen["text"] = box.text() + "\n" + box.informativeText()
        seen["buttons"] = [b.text() for b in box.buttons()]
        seen["default"] = box.defaultButton().text()
        return 0
    monkeypatch.setattr(QMessageBox, "exec", exec_)
    took = dlg._ask_replace_run_measurement(
        run="2", project="P", have=420, new=420,
        message=M.M_CAMPRINT_RUN_HAS_MEASUREMENT,
        use_label="Use the camera's measurement")
    assert took is False
    assert "The chart in your photo" in seen["text"]
    assert "this scan" not in seen["text"]
    assert "Use the camera's measurement" in seen["buttons"]
    assert seen["default"] == "Keep the one in the run"


def test_go_to_build_profile_shows_on_the_open_window(dlg, qapp, tmp_path):
    """The button box is hidden once the window is shown (its buttons move
    into the bottom grid), so a button left on it can never appear: the
    on-screen drive of 2026-12-13 found it hidden after a step 2."""
    dlg.show()
    qapp.processEvents()
    btn = dlg._go_build_btn
    assert btn is not None and not btn.isVisible()
    dlg._show_go_to_build(tmp_path / "x.ti3")
    qapp.processEvents()
    assert btn.isVisible()
