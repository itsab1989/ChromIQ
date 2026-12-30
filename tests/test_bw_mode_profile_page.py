"""Build Profile for a chart of the printer's black and white mode: the page,
its questions, the window after it, and what the result is for every other
part of ChromIQ (never the run's colour profile, never lost).

Every reading here is invented.
"""
from __future__ import annotations

import math
import os
import shutil

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QSettings                        # noqa: E402
from PyQt6.QtWidgets import (QAbstractButton, QComboBox,  # noqa: E402
                             QLineEdit, QMessageBox, QWidget)

from tests.test_bw_mode_charts import FIRST, _build       # noqa: E402
from ui import bw_profile                                 # noqa: E402
from workflow import measurement_messages as MM           # noqa: E402
from workflow.bw_mode import profile, support             # noqa: E402
from workflow.bw_mode.correction import l_to_y            # noqa: E402
from workflow.printer_calibration import read_table       # noqa: E402


@pytest.fixture(autouse=True)
def beta():
    before = support._latched
    support.set_enabled_for_this_process(True)
    yield
    support._latched = before


def _measure(ti2, dirt=None, lose=()):
    """The measurement of *ti2* on an invented printer, beside it."""
    fields, rows, _kw = read_table(ti2)
    out = []
    for n, r in enumerate(rows.values(), 1):
        loc = str(r["SAMPLE_LOC"]).strip('"')
        if loc in lose:
            continue
        g = float(r["RGB_R"]) / 100
        y = 100 * float(l_to_y(14 + 81 * g ** 1.3 + .05 * math.sin(n)))
        y *= (dirt or {}).get(loc, 1)
        out.append(f'{n} "{loc}" ' + " ".join(
            str(r[k]) for k in ("RGB_R", "RGB_G", "RGB_B"))
            + f" {y * .9642:.6f} {y:.6f} {y * .8249:.6f}")
    ti3 = ti2.with_suffix(".ti3")
    ti3.write_text(
        'CTI3\n\nDESCRIPTOR "x"\nDEVICE_CLASS "OUTPUT"\nCOLOR_REP "RGB_XYZ"\n'
        "NUMBER_OF_FIELDS 8\nBEGIN_DATA_FORMAT\nSAMPLE_ID SAMPLE_LOC RGB_R "
        "RGB_G RGB_B XYZ_X XYZ_Y XYZ_Z\nEND_DATA_FORMAT\n\n"
        f"NUMBER_OF_SETS {len(out)}\nBEGIN_DATA\n" + "\n".join(out)
        + "\nEND_DATA\n", encoding="utf-8")
    return ti3


@pytest.fixture
def run(tmp_path):
    from core.file_manager import Project
    p = Project.create(tmp_path / "Paper", "Paper")
    r = p.current_run()
    r.ensure_dir()
    _build(FIRST, r.dir / r.stem)
    _measure(r.chart_ti2)
    r.project_for_test = p
    return r


@pytest.fixture
def tab(qapp, tmp_path):
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.tabs.tab_profile import TabProfile
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "p.ini"), QSettings.Format.IniFormat)
    t = TabProfile(ArgyllRunner(s), s)
    yield t
    t.close()
    t.deleteLater()


@pytest.fixture
def shown(monkeypatch):
    """Every window of a build, answered: the list holds (kind, text) and
    ``answers`` what to press in the question about single patches."""
    seen = []

    class Answers(list):
        windows = seen
    answers = Answers()

    def box(b):
        seen.append(("box", b.text(), b.informativeText()))
        want = answers.pop(0) if answers else None
        for q in b.buttons():
            if q.text().replace("&", "") == want:
                assert q.isEnabled(), want
                q.click()
                return 0
        b.escapeButton().click()
        return 0
    monkeypatch.setattr(QMessageBox, "exec", box)
    monkeypatch.setattr(bw_profile.BuiltDialog, "exec",
                        lambda d: seen.append(("built", d)) or 1)

    class Info:
        def __init__(self, title, body, *a, **k):
            seen.append(("info", title, body))

        def exec(self):
            return 0
    monkeypatch.setattr(bw_profile, "InfoDialog", Info)
    return answers


def _load(tab, run):
    tab.set_ti3_path(run.measurement_ti3, propagate=False)
    return tab._bw_page


# ------------------------------------------------------------------ the page
def _everything(tab):
    """What every control of the tab shows and holds, the page's own apart."""
    out = []
    for w in tab.findChildren(QWidget):
        view = tab._bw_page.view         # the page and what it scrolls in
        if view is not None and (w is view or view.isAncestorOf(w)):
            continue
        v = (w.currentText() if isinstance(w, QComboBox) else
             w.text() if isinstance(w, QLineEdit) else
             (w.text(), w.isChecked()) if isinstance(w, QAbstractButton)
             else "")
        out.append((type(w).__name__, w.objectName(), w.isHidden(),
                    w.isEnabled(), v))
    return out


@pytest.mark.parametrize("mode", ["guided", "manual", "calibration"])
def test_an_ordinary_chart_afterwards_finds_the_tab_as_it_was(
        tab, run, tmp_path, mode):
    plain = tmp_path / "plain" / "Paper.ti3"
    plain.parent.mkdir()
    for p in (run.chart_ti2, run.measurement_ti3):
        shutil.copy(p, plain.parent)       # without the mark's side file
    if mode == "calibration":
        tab.set_calibration_mode(True)
    else:
        tab._switch_mode(mode)
    tab.set_ti3_path(plain, propagate=False)
    tab._desc_edit.setText("mine")
    tab._m_desc_edit.setText("mine")
    tab.set_ti3_path(plain, propagate=False)
    assert not tab._bw_page.active and tab._bw_page.box is None
    before = _everything(tab)
    page = _load(tab, run)
    assert page.active and not page.box.isHidden()
    for w in (tab._mode_row_widget, tab._stack, tab._install_btn,
              tab._save_defaults_btn):
        assert w.isHidden()
    assert tab._build_btn.isEnabled() and not tab._build_btn.isHidden()
    tab.set_ti3_path(plain, propagate=False)
    assert page.box.isHidden()
    assert _everything(tab) == before


def test_switching_the_calibration_options_does_not_bring_the_modes_back(
        tab, run):
    _load(tab, run)
    tab.set_calibration_mode(True)
    tab.set_calibration_mode(False)
    assert tab._mode_row_widget.isHidden()
    tab.clear_files()
    assert not tab._bw_page.active and not tab._mode_row_widget.isHidden()


def test_with_the_beta_off_the_page_never_comes(tab, run):
    support.set_enabled_for_this_process(False)
    page = _load(tab, run)
    assert not page.active and page.box is None
    assert not tab._stack.isHidden()


# ----------------------------------------------------------------- the build
def test_build_writes_the_pair_and_says_what_it_did(tab, run, shown):
    built = []
    tab.profile_built.connect(lambda *a: built.append(a))
    page = _load(tab, run)
    page.fields["paper"].setText("Rag <b>310</b>")
    page.fields["tone"].setText("Dark")
    tab._on_build()
    kind, dlg = shown.windows[-1]
    assert kind == "built" and len(shown.windows) == 1
    assert "steps</b> too dark" in dlg.how_far.text()
    now, then = (s.greys for s in dlg.strips)
    assert now[0] == then[0] and now[-1] == then[-1] == 255
    assert then[10] > now[10], "the correction makes the middle lighter"
    assert not dlg.pictures.isVisibleTo(dlg), "nobody listens yet (part C)"
    bw = profile.load(run.dir)
    assert bw.settings["paper"] == "Rag <b>310</b>" and not bw.stale
    assert built == [], "Check & Refine must not be handed this profile"
    assert tab._icc_path is None
    # again: the first pair is kept, not overwritten
    tab._on_build()
    kept = list((run.dir / "old").rglob("greyscale.*"))
    assert sorted(p.name for p in kept) == ["greyscale.icc", "greyscale.json"]


def test_other_readings_make_it_old_and_the_settings_stay(tab, run, shown):
    page = _load(tab, run)
    page.fields["paper"].setText("Rag")
    tab._on_build()
    _measure(run.chart_ti2, dirt={"A3": 1.01})
    tab.clear_files()
    page = _load(tab, run)
    assert "earlier" in page.state.text()
    assert page.fields["paper"].text() == "Rag"


def test_a_patch_that_stands_out_is_named_and_the_answer_is_followed(
        tab, run, shown):
    _measure(run.chart_ti2, dirt={"B5": 1.6})
    asked = []
    tab.measure_requested.connect(lambda: asked.append(1))
    _load(tab, run)
    tab._on_build()                                # Escape
    _kind, title, body = shown.windows[-1]
    assert title == MM.M_BW_STANDS_OUT.title_one and "B5" in body
    assert "too light" in body
    assert asked == [1] and profile.load(run.dir) is None
    shown.append(MM._BW_LEAVE_OUT_ONE)
    tab._on_build()
    assert shown.windows[-1][0] == "built"
    assert profile.load(run.dir).record["left_out"] == ["B5"]
    shown.append(MM._BW_USE_ALL)
    tab._on_build()
    assert profile.load(run.dir).record["left_out"] == []


def test_a_measurement_that_cannot_be_right_changes_nothing(tab, run, shown):
    _load(tab, run)
    tab._on_build()
    first = run.greyscale_files[0].read_bytes()
    _f, rows, _k = read_table(run.chart_ti2)
    white = {str(r["SAMPLE_LOC"]).strip('"'): .4 for r in rows.values()
             if float(r["RGB_R"]) > 99.9}
    _measure(run.chart_ti2, dirt=white)
    tab.set_ti3_path(run.measurement_ti3, propagate=False)
    tab._on_build()
    kind, title, body = shown.windows[-1]
    assert (kind, title) == ("info", MM.M_BW_NOT_BUILT.title)
    assert body.startswith(MM._BW_WHY_WHITE)
    assert run.greyscale_files[0].read_bytes() == first
    assert not (run.dir / "old").exists()


def test_a_full_disk_gives_the_earlier_profile_back(
        tab, run, shown, monkeypatch):
    _load(tab, run)
    tab._on_build()
    first = [p.read_bytes() for p in run.greyscale_files]

    real = os.replace

    def full(a, b):
        if str(a).endswith("greyscale.json.part"):
            raise OSError(28, "No space left on device")
        real(a, b)
    monkeypatch.setattr(profile.os, "replace", full)
    tab._on_build()
    assert shown.windows[-1][1] == MM.M_BW_NOT_SAVED.title
    assert [p.read_bytes() for p in run.greyscale_files] == first
    # and without an earlier one, no half of a pair stays behind
    for p in run.greyscale_files:
        p.unlink()
    tab._on_build()
    assert not any(p.exists() for p in run.greyscale_files)


@pytest.mark.parametrize("worst,has", [(-6.6, "7 steps</b> too dark"),
                                       (3.2, "3 steps</b> too light"),
                                       (.4, "already")])
def test_how_far_off_is_said_the_right_way_round(worst, has):
    assert has in bw_profile.BuiltDialog.how_far_off(worst)


def test_what_is_left_is_the_scatter_of_the_readings(tab, run, shown):
    _load(tab, run)
    tab._on_build()
    assert "about 1 step or less" in shown.windows[-1][1].how_far.text()
    assert "about 3 steps or less" in bw_profile.BuiltDialog.how_far_off(-9, 2.7)


def _with_each_grey_once(run, instrument):
    """*run* with a chart that holds each grey once: (the run, the place of
    the white patch, of black, and of the grey beside each)."""
    from ui.tabs import tab_chart as T
    preset = next(p for p in T.BW_PRESETS
                  if p.instrument == instrument and p.white == 1)
    for p in run.dir.glob(run.stem + "*"):
        p.unlink()
    _build(preset, run.dir / run.stem)
    _measure(run.chart_ti2)
    _f, rows, _k = read_table(run.chart_ti2)
    order = [str(r["SAMPLE_LOC"]).strip('"') for r in sorted(
        rows.values(), key=lambda r: float(r["RGB_R"]))]
    return run, order[-1], order[0], (order[50 - 1], order[1])


@pytest.fixture
def once(run):
    return _with_each_grey_once(run, "CR30")


@pytest.mark.parametrize("dirt", [1, .953])       # clean, and 1.9 L* too dark
def test_a_white_read_once_is_said_and_nothing_is_promised(
        tab, once, shown, dirt):
    run, white, _black, _near = once
    _measure(run.chart_ti2, dirt={white: dirt})
    _load(tab, run)
    tab._on_build()
    (kind, dlg), = shown.windows
    texts = [w.text() for w in dlg.findChildren(bw_profile.QLabel)]
    assert kind == "built"
    assert not [t for t in texts if "should be left" in t]
    said, = [t for t in texts if "only one patch for the paper white" in t]
    assert f"({white})" in said and "read it again" in said


@pytest.mark.parametrize("dirt", [1, .93])
def test_two_whites_are_compared_with_each_other(tab, run, shown, dirt):
    """The ColorMunki's chart ends with a second white patch."""
    run, *_x = _with_each_grey_once(run, "CM")
    _f, rows, _k = read_table(run.chart_ti2)
    whites = [str(r["SAMPLE_LOC"]).strip('"') for r in rows.values()
              if float(r["RGB_R"]) == 100]
    assert len(whites) == 2
    _measure(run.chart_ti2, dirt={whites[1]: dirt})
    _load(tab, run)
    shown.append(MM._BW_USE_ALL)
    tab._on_build()
    texts = [w.text() for w in
             shown.windows[-1][1].findChildren(bw_profile.QLabel)]
    assert not [t for t in texts if "should be left" in t]
    assert [t for t in texts if "only once" in t]        # the other greys
    differ = [t for t in texts if "do not agree" in t]
    assert bool(differ) == (dirt != 1)
    assert not differ or all(k in differ[0] for k in whites)


def test_a_white_read_three_times_needs_no_such_line(tab, run, shown):
    _load(tab, run)
    tab._on_build()
    dlg = shown.windows[-1][1]
    assert not [w for w in dlg.findChildren(bw_profile.QLabel)
                if "only once" in w.text()]


@pytest.mark.parametrize("end, dirt", [("white", .91), ("black", 1.6)])
def test_a_dirty_end_is_named_beside_the_good_neighbour(
        tab, once, shown, end, dirt):
    """The check can only name the neighbour of a dirty white or black."""
    run, white, black, near = once
    bad, good = (white, near[0]) if end == "white" else (black, near[1])
    _measure(run.chart_ti2, dirt={bad: dirt})
    _load(tab, run)
    tab._on_build()                                # Escape
    _kind, _title, body = shown.windows[-1]
    assert f"Patch {good}: about" in body
    assert f"Patch {bad} could also be the cause" in body


def test_a_dirty_patch_in_the_middle_does_not_accuse_white(tab, once, shown):
    run, white, black, _near = once
    _f, rows, _k = read_table(run.chart_ti2)
    mid = [str(r["SAMPLE_LOC"]).strip('"') for r in sorted(
        rows.values(), key=lambda r: float(r["RGB_R"]))][len(rows) // 2]
    _measure(run.chart_ti2, dirt={mid: 1.3})
    _load(tab, run)
    tab._on_build()
    body = shown.windows[-1][2]
    assert f"Patch {mid}: about" in body and "could also be" not in body


# ----------------------------------------------- what it is for the others
def test_it_is_never_the_runs_profile(tab, run, shown):
    from core.file_manager import peek_project
    from core.measurement_target import (BLOCK_NO_PROFILE, RUN_TYPE_VERIFICATION,
                                         MeasurementTarget,
                                         verification_blocked_reason)
    _load(tab, run)
    tab._on_build()
    assert not run.built_profile_icc().exists()
    peek = peek_project(run.project_for_test.root)
    assert not any(r.profile for r in peek.runs)
    p = run.project_for_test
    t = MeasurementTarget(profile_run=run.id, run_type=RUN_TYPE_VERIFICATION)
    assert verification_blocked_reason(p, t) == BLOCK_NO_PROFILE


def test_it_goes_with_a_copied_run_and_is_named_before_a_delete(
        tab, run, shown):
    from core import run_delete
    from core.measurement_target import MeasurementTarget
    _load(tab, run)
    tab._on_build()
    p = run.project_for_test
    copy = p.duplicate_run(run)
    copy = copy[0] if isinstance(copy, tuple) else copy
    if copy.measurement_ti3.exists():
        assert not profile.load(copy.dir).stale
    plan = run_delete.plan_for(p, MeasurementTarget(profile_run=run.id))
    assert plan.bw_profile == "greyscale.icc"
    assert "greyscale.icc" in run_delete.message_for(plan)


def test_a_new_chart_puts_it_aside_and_says_so_before(tab, run, shown):
    from workflow.chart_integrity import (assess_profiling_chart,
                                          profile_built_from_measurement)
    assert not assess_profiling_chart(run).has_profile
    _load(tab, run)
    tab._on_build()
    assert assess_profiling_chart(run).has_profile
    assert profile_built_from_measurement(run.measurement_ti3)
    run.reset_chart_artefacts()
    assert not any(p.exists() for p in run.greyscale_files)
    assert list((run.dir / "old").rglob("greyscale.icc")), "it was deleted"


def test_the_log_names_the_file_to_install(app_window, run, shown, monkeypatch):
    """"greyscale.icc" is only used inside ChromIQ; the log named that one."""
    from workflow.bw_mode import export
    build = app_window._tab_profile
    app_window.choose(run)
    build._on_build()
    said = build._log.toPlainText()
    assert "Black and white only.icc" in said and "greyscale.icc" not in said

    def no(*_a, **_k):
        raise OSError("full")
    monkeypatch.setattr(export, "write", no)
    build._log.clear()
    build._on_build()
    said = build._log.toPlainText()
    assert "[OK] Black and white profile saved." in said
    assert "Black and white only.icc" not in said, "a file that is not there"


def test_check_and_refine_says_there_is_nothing_to_check(qapp, run):
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.tabs.tab_check_refine import TabCheckRefine
    s = AppSettings()
    t = TabCheckRefine(ArgyllRunner(s), s)
    try:
        t.set_paths(run.measurement_ti3, None, propagate=False)
        assert not t._bw_note.isHidden()
        for way in ("Prepare black and white pictures", "Install Profile"):
            assert way in t._bw_note.text()
        t._use_icc(run.dir / "greyscale.icc")
        assert not t._run_btn.isEnabled()
        t.clear_files()
        assert t._bw_note.isHidden()
    finally:
        t.close()
        t.deleteLater()


@pytest.fixture
def app_window(qapp, run, tmp_path):
    """The whole window on a project with the grey run and a colour run."""
    import json
    import shutil
    from core.settings import AppSettings
    from ui.main_window import MainWindow
    p = run.project_for_test
    colour = p.new_run()
    colour.ensure_dir()
    for f in run.dir.iterdir():
        if f.is_file() and f.name.startswith(run.stem):
            shutil.copy(f, colour.dir / f.name)
    side = colour.chart_ti2.with_suffix(".channels.json")
    doc = json.loads(side.read_text(encoding="utf-8"))
    del doc["layout"]["recipe"][support.MARK]
    side.write_text(json.dumps(doc), encoding="utf-8")
    colour.measurement_ti3.with_suffix(".icc").write_bytes(b"not read here")
    s = AppSettings()
    for k, v in {"custom_output_path": str(tmp_path), "session_project": "",
                 "restore_last_session": False}.items():
        s.set(k, v)
    w = MainWindow(s)
    qapp.processEvents()
    w._file_mgr.set_target_name(p.root.name)
    w._target_ctl.changed.emit()

    def choose(r):
        w._target_ctl.set_profile_run(r.dir.name)
        w._tab_profile.set_ti3_path(r.measurement_ti3, propagate=False)
        qapp.processEvents()
    w.choose, w.colour = choose, colour
    yield w
    w.close()
    w.deleteLater()
    for k in ("custom_output_path", "session_project", "restore_last_session"):
        s._qs.remove(k)


def test_check_and_refine_knows_a_build_of_the_same_session(
        app_window, run, shown):
    w = app_window
    check, build = w._tab_check, w._tab_profile
    colour = []
    build.profile_built.connect(lambda *a: colour.append(a))
    w.choose(run)
    check.clear_files()                 # as after measuring
    for _ in range(2):                  # and a second build
        build._on_build()
        assert shown.windows[-1][0] == "built"
        assert not check._bw_note.isHidden() and check._run_btn.isHidden()
        assert check.ti3_path == run.measurement_ti3
        assert check.icc_path is None and not check._icc_edit.text()
    w.choose(w.colour)
    ti3 = w.colour.measurement_ti3
    build.profile_built.emit(ti3, ti3.with_suffix(".icc"))
    assert check._bw_note.isHidden() and check._run_btn.isEnabled()
    assert not check._run_btn.isHidden() and len(colour) == 1
    w.choose(run)
    build._on_build()
    assert not check._bw_note.isHidden() and check.icc_path is None
    assert len(colour) == 1, "it went out as a colour profile"


def test_with_the_beta_off_a_build_never_says_it(app_window, run, monkeypatch):
    support.set_enabled_for_this_process(False)
    w, told = app_window, []
    w._tab_profile.bw_profile_built.connect(told.append)
    w.choose(run)
    ti3 = run.measurement_ti3
    w._tab_profile.profile_built.emit(ti3, ti3.with_suffix(".icc"))
    assert told == [] and w._tab_check._bw_note is None
    assert w._tab_check._run_btn.isEnabled()


def test_a_verification_says_why_not(run, monkeypatch):
    from ui.tabs.tab_measure import TabMeasure

    class Tab:
        _is_verification_run = staticmethod(lambda: True)
        _guard_run = staticmethod(lambda: run)
    assert TabMeasure._verification_guard(Tab()) is MM.M_BW_NO_VERIFICATION
    support.set_enabled_for_this_process(False)
    assert TabMeasure._verification_guard(Tab()) is MM.M_VERIFY_NO_PROFILE
