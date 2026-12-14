"""4.3.109: Tools > Build profile with scanner or camera, after Knut's forum
feedback, approved by Basti on 2026-12-14.

1. "Create profile using:" comes FIRST, the usage scenario second: the
   source decides which scenarios are possible.
2. With "A standard target I own" chosen, the printer entry stays greyed and
   its own tooltip says why; the long paragraph that said the same under the
   radios is gone (the "Which source?" (i) still explains it).
3. When ChromIQ moved the user off a printer scenario because they chose a
   bought target, going back to "A chart I made in ChromIQ" puts that
   scenario back and one short line says so; a scenario the user chose in
   between is left alone.
4. With the camera Beta on, the camera-only rows are one titled group,
   "For camera photos", shown exactly while one of its rows is; with it off there
   is no group and no new row.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QLabel  # noqa: E402

from core.settings import DEFAULTS  # noqa: E402
from ui.dialogs import scanner_colprof as sc  # noqa: E402


class _FakeSettings:
    def __init__(self, **overrides):
        import tempfile
        self._store = {**DEFAULTS, **overrides}
        if not self._store.get("custom_output_path"):
            self._store["custom_output_path"] = tempfile.mkdtemp(
                prefix="chromiq-4409-")

    def get(self, key, default=None):
        return self._store.get(key, default)

    def set(self, key, value):
        self._store[key] = value


@pytest.fixture(scope="module")
def _app():
    return QApplication.instance() or QApplication([])


def _dialog(beta: bool, tmp_path, **over):
    from workflow import camera_beta
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    camera_beta.set_enabled_for_this_process(beta)
    return ScannerProfileDialog(object(), _FakeSettings(
        custom_output_path=str(tmp_path), camera_profiles_beta=beta, **over))


@pytest.fixture
def beta_off(_app, tmp_path):
    from workflow import camera_beta
    was = camera_beta.fixed_value()
    d = _dialog(False, tmp_path)
    yield d
    d.deleteLater()
    camera_beta.set_enabled_for_this_process(was)


@pytest.fixture
def beta_on(_app, tmp_path):
    from workflow import camera_beta
    was = camera_beta.fixed_value()
    d = _dialog(True, tmp_path)
    yield d
    d.deleteLater()
    camera_beta.set_enabled_for_this_process(was)


#: The group's line, honest about the code: the rows are applied to a
#: scanner TIFF too if set, and start at values that change nothing.
_GROUP_LINE = ("Meant for photos taken with a camera. What you set here is "
               "used for scans too, so for a scanner, set them to Off and "
               "ICC profile.")


def _y(dlg, w):
    return w.mapTo(dlg, w.rect().topLeft()).y()


# ------------------------------------------------------------- 1. the order
@pytest.mark.parametrize("which", ["beta_off", "beta_on"])
def test_create_profile_using_comes_before_the_usage_scenario(which, request):
    dlg = request.getfixturevalue(which)
    dlg.resize(1240, 934)
    dlg.show()
    QApplication.processEvents()
    try:
        assert _y(dlg, dlg._mode_standard) < _y(dlg, dlg._scenario_label), (
            "the source question must be ABOVE the usage scenario")
        assert _y(dlg, dlg._mode_chromiq) < _y(dlg, dlg._scenario_combo)
        # and the note strip is still below BOTH questions, so nothing that
        # appears in it can move a control the user is aiming at
        dlg._select_scenario(sc.SCENARIO_PRINTER)
        dlg._mode_standard.setChecked(True)
        QApplication.processEvents()
        assert dlg._mode_note.isVisible()
        assert _y(dlg, dlg._mode_note) > _y(dlg, dlg._scenario_combo)
    finally:
        dlg.hide()


def test_the_build_comment_says_why_the_source_comes_first():
    import inspect
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    src = inspect.getsource(ScannerProfileDialog._build_inputs)
    assert src.index("self._build_mode_selector(form)") < \
        src.index("self._build_scenario_selector(form)")
    assert "the source decides which scenarios" in src


def test_the_help_lists_the_source_as_step_one(beta_off):
    help_ = beta_off.HELP
    one = help_.index("1. Say where the target comes from")
    two = help_.index("2. Say what the profile is for")
    assert one < two
    assert "That is the first row of the window" not in help_


# --------------------------------------- 2. the greyed entry's own tooltip
def test_the_greyed_printer_entry_says_why_in_its_tooltip(beta_off):
    dlg = beta_off
    dlg._mode_chromiq.setChecked(True)
    assert dlg._scenario_enabled(sc.SCENARIO_PRINTER)
    assert dlg._scenario_tip(sc.SCENARIO_PRINTER) == ""
    dlg._mode_standard.setChecked(True)
    assert not dlg._scenario_enabled(sc.SCENARIO_PRINTER)
    tip = dlg._scenario_tip(sc.SCENARIO_PRINTER)
    assert "printed and measured by its maker" in tip
    assert "“A chart I made in ChromIQ”" in tip
    assert ".ti2" in tip and ".cht" in tip
    assert "—" not in tip
    dlg._mode_chromiq.setChecked(True)
    assert dlg._scenario_tip(sc.SCENARIO_PRINTER) == "", (
        "the reason must go when the entry can be chosen again")


def test_the_long_paragraph_is_gone_from_the_window(beta_off):
    """Picking a bought target with no scenario to move shows no note at all:
    the reason is the entry's tooltip now."""
    dlg = beta_off
    dlg._select_scenario(sc.SCENARIO_EVERYDAY)
    dlg._mode_standard.setChecked(True)
    assert not dlg._mode_note.isVisibleTo(dlg)
    assert dlg._mode_note.text() == ""
    for lab in dlg.findChildren(QLabel):
        assert "is not available for a bought target" not in lab.text()


def test_the_which_source_help_still_explains_it(beta_off):
    from ui.tooltip_button import TooltipButton
    body = next(t._body for t in beta_off.findChildren(TooltipButton)
                if t._title == "Which source?")
    assert body.startswith("The first question:")
    assert "manufacturer" in body and "printer" in body


# ------------------------------------------------- 3. the scenario put back
def test_back_to_a_chart_puts_the_printer_scenario_back(beta_off):
    dlg = beta_off
    dlg._mode_chromiq.setChecked(True)
    dlg._select_scenario(sc.SCENARIO_PRINTER)
    assert dlg._printer_mode()
    dlg._mode_standard.setChecked(True)
    assert not dlg._printer_mode()
    assert dlg._lit_scenario() != sc.SCENARIO_PRINTER
    assert "choose “A chart I made in ChromIQ” again" in dlg._mode_note.text()
    dlg._mode_chromiq.setChecked(True)
    assert dlg._lit_scenario() == sc.SCENARIO_PRINTER
    assert dlg._printer_mode(), "the printer mode must come back with it"
    line = dlg._mode_note.text()
    assert dlg._mode_note.isVisibleTo(dlg)
    assert line == ("ChromIQ has put the usage scenario back to “A profile "
                    "for my printer, measured with this scanner”.")
    # the line goes with the user's next choice
    dlg._select_scenario(sc.SCENARIO_EVERYDAY)
    assert not dlg._mode_note.isVisibleTo(dlg)


def test_a_choice_in_between_is_left_alone(beta_off):
    dlg = beta_off
    dlg._mode_chromiq.setChecked(True)
    dlg._select_scenario(sc.SCENARIO_PRINTER)
    dlg._mode_standard.setChecked(True)
    dlg._select_scenario(sc.SCENARIO_INSTRUMENT)     # the user's own choice
    dlg._mode_chromiq.setChecked(True)
    assert not dlg._printer_mode()
    assert dlg._lit_scenario() != sc.SCENARIO_PRINTER
    assert not dlg._mode_note.isVisibleTo(dlg)


def test_nothing_is_put_back_when_nothing_was_moved(beta_off):
    dlg = beta_off
    dlg._mode_chromiq.setChecked(True)
    dlg._select_scenario(sc.SCENARIO_INSTRUMENT)
    dlg._mode_standard.setChecked(True)
    dlg._mode_chromiq.setChecked(True)
    assert dlg._lit_scenario() == sc.SCENARIO_INSTRUMENT
    assert not dlg._printer_mode()
    assert not dlg._mode_note.isVisibleTo(dlg)


def test_put_back_once_only(beta_off):
    """Back, bought target with the printer scenario off, back again: the
    second return has nothing to put back."""
    dlg = beta_off
    dlg._mode_chromiq.setChecked(True)
    dlg._select_scenario(sc.SCENARIO_PRINTER)
    dlg._mode_standard.setChecked(True)
    dlg._mode_chromiq.setChecked(True)
    assert dlg._printer_mode()
    dlg._select_scenario(sc.SCENARIO_EVERYDAY)
    dlg._mode_standard.setChecked(True)
    dlg._mode_chromiq.setChecked(True)
    assert dlg._lit_scenario() == sc.SCENARIO_EVERYDAY
    assert not dlg._printer_mode()


def test_the_put_back_profile_is_the_profile_a_pick_makes(_app, tmp_path):
    """The restore runs the user's own pick: the colprof command after it is
    the one after choosing the printer scenario by hand."""
    from workflow import camera_beta
    was = camera_beta.fixed_value()
    a = _dialog(False, tmp_path)
    b = _dialog(False, tmp_path)
    try:
        for d in (a, b):
            d._mode_chromiq.setChecked(True)
            d._select_scenario(sc.SCENARIO_PRINTER)
            d._mode_standard.setChecked(True)
        a._mode_chromiq.setChecked(True)                   # restored
        b._select_scenario(sc.SCENARIO_EVERYDAY)           # by hand
        b._mode_chromiq.setChecked(True)
        b._select_scenario(sc.SCENARIO_PRINTER)
        assert a._printer_mode() and b._printer_mode()
        assert a._ptype.currentData() == b._ptype.currentData()
        assert a._pq.currentData() == b._pq.currentData()
        assert a._adv_vals == b._adv_vals
        assert a._cmd_preview.text() == b._cmd_preview.text()
    finally:
        a.deleteLater()
        b.deleteLater()
        camera_beta.set_enabled_for_this_process(was)


def test_the_camera_printer_scenario_is_put_back_too(beta_on):
    dlg = beta_on
    dlg._mode_chromiq.setChecked(True)
    dlg._select_scenario(sc.SCENARIO_CAMERA_PRINTER)
    assert dlg._camera_printer_mode()
    dlg._mode_standard.setChecked(True)
    assert "A profile for my printer, measured with this camera" in \
        dlg._mode_note.text()
    dlg._mode_chromiq.setChecked(True)
    assert dlg._lit_scenario() == sc.SCENARIO_CAMERA_PRINTER
    assert dlg._camera_printer_mode()
    assert "measured with this camera" in dlg._mode_note.text()


# ---------------------------------------------------- 4. the camera group
def test_beta_off_has_no_camera_group_and_no_new_row(beta_off):
    dlg = beta_off
    assert getattr(dlg, "_camera_group", None) is None
    texts = {lab.text() for lab in dlg.findChildren(QLabel)}
    assert "For camera photos" not in texts
    assert _GROUP_LINE not in texts
    for name in ("_dcp_box", "_fall_off_box", "_lens_box", "_light_box"):
        assert getattr(dlg, name, None) is None, name


def test_beta_on_the_camera_rows_are_one_titled_group(beta_on):
    dlg = beta_on
    grp = dlg._camera_group
    assert grp is not None
    assert dlg._camera_group_title.text() == "For camera photos"
    assert dlg._camera_group_line.text() == _GROUP_LINE
    boxes = dlg._camera_group_boxes
    for name in ("_light_box", "_lens_box", "_fall_off_box", "_dcp_box"):
        box = getattr(dlg, name)
        assert box in boxes, name
        assert box.parentWidget() is grp, name
    # the rows the brief names, all inside the group
    for w in (dlg._lens, dlg._fall_off, dlg._dcp_format, dlg._dcp_camera,
              dlg._dcp_light, dlg._dcp_second, dlg._dcp_third, dlg._dcp_table,
              dlg._light):
        assert grp.isAncestorOf(w)
    # what also applies to scanners stays outside
    for w in (dlg._ptype, dlg._pq, dlg._prof_name, dlg._sample_area,
              dlg._scan_field):
        assert not grp.isAncestorOf(w)


def test_the_group_shows_exactly_while_a_row_does(beta_on):
    dlg = beta_on
    grp = dlg._camera_group
    keys = [dlg._scenario_combo.itemData(i)
            for i in range(dlg._scenario_combo.count())]
    # the scanner's printer scenario reads through scanin -c: no camera row
    dlg._select_scenario(sc.SCENARIO_PRINTER)
    assert dlg._printer_mode()
    assert grp.isHidden()
    dlg._select_scenario(sc.SCENARIO_CAMERA_INSTRUMENT)
    assert not grp.isHidden()
    for std in (False, True):
        dlg._mode_standard.setChecked(std)
        for key in keys:
            if not dlg._scenario_enabled(key):
                continue
            dlg._select_scenario(key)
            any_row = any(not b.isHidden() for b in dlg._camera_group_boxes)
            assert (not grp.isHidden()) == any_row, (std, key)


def test_the_group_keeps_the_label_column(beta_on):
    """No margin of its own: the rows' labels stay in the one column."""
    m = beta_on._camera_group.layout().contentsMargins()
    assert m.left() == 0 and m.right() == 0


# ------------------------------- follow-up: the camera printer entry too
def test_the_camera_printer_entry_is_greyed_with_its_reason(beta_on):
    dlg = beta_on
    cam = sc.SCENARIO_CAMERA_PRINTER
    assert dlg._scenario_enabled(cam)
    assert dlg._scenario_tip(cam) == ""
    dlg._mode_standard.setChecked(True)
    assert not dlg._scenario_enabled(cam)
    tip = dlg._scenario_tip(cam)
    assert "bought target" in tip and "photo" in tip
    assert "A chart I made in ChromIQ" in tip
    assert "—" not in tip
    dlg._mode_chromiq.setChecked(True)
    assert dlg._scenario_enabled(cam)
    assert dlg._scenario_tip(cam) == ""


@pytest.mark.parametrize("key", list(sc.PRINTER_SCENARIOS))
def test_a_printer_pick_behind_a_bought_target_changes_nothing(beta_on, key):
    """The 4.3.108 bug: picking the camera printer entry with a bought
    target switched printer mode on behind it, and going back to a chart
    then landed in a printer scenario nobody chose."""
    dlg = beta_on
    dlg._mode_standard.setChecked(True)
    before = dlg._lit_scenario()
    dlg._select_scenario(key)
    assert dlg._lit_scenario() == before
    assert dlg._printer_on is False
    assert dlg._camera_printer_lit is False
    assert not dlg._camera_printer_mode()
    dlg._mode_chromiq.setChecked(True)
    assert not dlg._printer_mode()
    assert dlg._lit_scenario() not in sc.PRINTER_SCENARIOS
    assert not dlg._mode_note.isVisibleTo(dlg)


def test_the_camera_printer_scenario_is_moved_off_and_put_back(beta_on):
    dlg = beta_on
    dlg._select_scenario(sc.SCENARIO_CAMERA_PRINTER)
    assert dlg._camera_printer_mode()
    dlg._mode_standard.setChecked(True)
    assert not dlg._printer_mode() and not dlg._camera_printer_mode()
    assert dlg._lit_scenario() not in sc.PRINTER_SCENARIOS
    assert "measured with this camera" in dlg._mode_note.text()
    dlg._mode_chromiq.setChecked(True)
    assert dlg._lit_scenario() == sc.SCENARIO_CAMERA_PRINTER
    assert dlg._camera_printer_mode()
    assert "put the usage scenario back" in dlg._mode_note.text()


@pytest.mark.parametrize("key", list(sc.PRINTER_SCENARIOS))
@pytest.mark.parametrize("ctx", ["standard", "chart"])
def test_a_saved_printer_scenario_outside_the_printer_bucket_is_safe(
        _app, tmp_path, key, ctx):
    """Saved defaults, a preset or a reopened window that holds a printer
    scenario for a bucket that is not the printer one (never written by the
    window) load as the Custom state: nothing lit, the settings kept, no
    printer or camera behaviour."""
    from workflow import camera_beta
    was = camera_beta.fixed_value()
    cfg = {ctx: {"main": {"ptype": "x", "quality": "h"}, "adv": {},
                 "scenario": key}}
    dlg = _dialog(True, tmp_path, scanner_colprof_configs=cfg)
    try:
        if ctx == "standard":
            dlg._mode_standard.setChecked(True)
        assert dlg._active_ctx == ctx
        assert dlg._lit_scenario() is None
        assert not dlg._printer_mode()
        assert dlg._camera_scenario() is None
        assert dlg._ptype.currentData() == "x"
        assert dlg._pq.currentData() == "h"
    finally:
        dlg.deleteLater()
        camera_beta.set_enabled_for_this_process(was)


def test_the_printer_bucket_still_reopens_on_the_camera_printer(
        _app, tmp_path):
    from workflow import camera_beta
    was = camera_beta.fixed_value()
    cfg = {"printer": {"main": {"ptype": "x", "quality": "h"}, "adv": {},
                       "scenario": sc.SCENARIO_CAMERA_PRINTER}}
    dlg = _dialog(True, tmp_path, scanner_colprof_configs=cfg)
    try:
        assert dlg._camera_printer_lit
        dlg._select_scenario(sc.SCENARIO_CAMERA_PRINTER)
        assert dlg._camera_printer_mode()
    finally:
        dlg.deleteLater()
        camera_beta.set_enabled_for_this_process(was)


def test_a_printer_pick_by_code_keeps_the_scenario_to_put_back(beta_on):
    """Review finding: the guard returns before the restore flags are reset,
    so a stray pick behind the bought target must not lose the scenario the
    user is owed."""
    dlg = beta_on
    dlg._select_scenario(sc.SCENARIO_CAMERA_PRINTER)
    dlg._mode_standard.setChecked(True)
    for key in sc.PRINTER_SCENARIOS:
        dlg._select_scenario(key)
    assert not dlg._printer_on
    dlg._mode_chromiq.setChecked(True)
    assert dlg._lit_scenario() == sc.SCENARIO_CAMERA_PRINTER
    assert dlg._camera_printer_mode()
    assert "put the usage scenario back" in dlg._mode_note.text()
