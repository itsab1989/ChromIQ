"""4.3.131: re-calibrating a Print RGB printer again and again is safe.

printcal 3.5.0 writes the expected response of a Re-calibrate or Imitation
target file for Print RGB in the opposite order to the one it reads. The next
Re-calibrate from it finished with exit 0 and swapped black and white (ΔE 48
and more in print). ChromIQ hands printcal a corrected copy of such a file,
refuses one it cannot tell, and looks at every new calibration before it is
used (`workflow/cal_direction.py`).

The first half drives the real, headless printcal on made-up printers; it is
skipped without ArgyllCMS.
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from tests.argyll_env import suite_bin
from workflow import cal_direction as CD
from workflow import printcal_runner as PC
from workflow.printcal_runner import PrintcalParams, PrintcalRunner

WHITE = np.array([.9642, 1, .8249]) * .88
#: What each full ink leaves of the light.
INKS = {"C": (.12, .2, .65), "M": (.3, .15, .2), "Y": (.68, .72, .08),
        "K": (.03, .03, .03), "R": (.12, .2, .65), "G": (.3, .15, .2),
        "B": (.68, .72, .08), "c": (.5, .6, .8), "m": (.65, .55, .6)}


def _tool(name: str) -> str:
    p = suite_bin() / name
    return str(p) if p.is_file() else (shutil.which(name) or "")


needs_printcal = pytest.mark.skipif(not _tool("printcal"),
                                    reason="ArgyllCMS missing")


class _Real:
    is_running = False

    def run(self, tool, args, cwd, on_line, on_finish):
        p = subprocess.run([_tool(tool), *args], cwd=cwd, text=True, encoding="utf-8",
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           timeout=300)
        for ln in p.stdout.splitlines():
            on_line(ln)
        on_finish(p.returncode)


def _table(cal: Path, n: int) -> np.ndarray:
    return np.array(CD._tables(cal.read_text(encoding="utf-8"))[1][n].rows, float)


class _Printer:
    """A made-up printer: single-ink ramps, read without any noise."""

    def __init__(self, folder: Path, rep: str):
        self.folder, self.rep = folder, rep
        self.inks = [c for c in rep if c in INKS]
        self.additive = rep == "iRGB"
        n = len(self.inks)
        rows = [np.zeros(n)] * 3
        for j in range(n):
            for v in np.linspace(0, 1, 41)[1:]:
                rows.append(np.eye(n)[j] * v)
        ink = np.array(rows)
        self.asked = 1 - ink if self.additive else ink

    def measure(self, name: str, gain: float, cal: "Path | None" = None):
        """Print the ramps (through *cal*) and measure them."""
        dev = self.asked
        if cal is not None:
            t = _table(cal, 0)
            t = t[np.argsort(t[:, 0])]
            dev = np.stack([np.interp(dev[:, j], t[:, 0], t[:, j + 1])
                            for j in range(dev.shape[1])], 1)
        ink = np.clip(1 - dev if self.additive else dev, 0, 1) ** gain
        xyz = np.tile(WHITE, (len(ink), 1))
        for j, c in enumerate(self.inks):
            xyz = xyz * (1 - ink[:, j:j + 1] * (1 - np.array(INKS[c])))
        bare = self.rep.lstrip("i")
        fields = ["SAMPLE_ID", *[f"{bare}_{c}" for c in self.inks],
                  "XYZ_X", "XYZ_Y", "XYZ_Z"]
        lines = ["CTI3", "", 'DESCRIPTOR "made up"', 'KEYWORD "DEVICE_CLASS"',
                 'DEVICE_CLASS "OUTPUT"', 'KEYWORD "COLOR_REP"',
                 f'COLOR_REP "{self.rep}_XYZ"',
                 f"NUMBER_OF_FIELDS {len(fields)}", "BEGIN_DATA_FORMAT",
                 " ".join(fields), "END_DATA_FORMAT",
                 f"NUMBER_OF_SETS {len(ink)}", "BEGIN_DATA"]
        for i, (d, x) in enumerate(zip(self.asked, xyz), 1):
            lines.append(" ".join([str(i), *[f"{100*v:.6f}" for v in d],
                                   *[f"{100*v:.6f}" for v in x]]))
        path = self.folder / f"{name}.ti3"
        path.write_text("\n".join([*lines, "END_DATA", ""]), encoding="utf-8")
        f = xyz / np.array([.9642, 1, .8249])
        f = np.where(f > .008856, np.cbrt(f), 7.787 * f + 16 / 116)
        lab = np.stack([116 * f[:, 1] - 16, 500 * (f[:, 0] - f[:, 1]),
                        200 * (f[:, 1] - f[:, 2])], 1)
        return path, lab


def _run(ti3: Path, mode: str, prev: "Path | str" = "", runner=None, **kw):
    r = PrintcalRunner(runner or _Real(), None)
    got, said = [], []
    r.run(PrintcalParams(ti3_path=ti3, mode=mode, prev_cal=str(prev), **kw),
          said.append, got.append)
    assert len(got) == 1
    r.said = "\n".join(said)
    return r, got[0]


@pytest.fixture(params=["iRGB", "CMYK", "CMY", "CMYKcm"])
def printer(request, tmp_path):
    return _Printer(tmp_path, request.param)


# --- real printcal ---------------------------------------------------------

@needs_printcal
@pytest.mark.parametrize("first", ["initial", "imitation"])
def test_recalibrating_again_and_again_keeps_the_first_state(printer, first):
    """In ONE file under ONE name, as a project has it: each run reads the
    file the run before it made."""
    ti3, plain = printer.measure("Paper-cal", .6)
    r, cal = _run(ti3, first)
    goal = plain if first == "imitation" else printer.measure("x", .6, cal)[1]
    for gain in (.75, .5, .68, .8):                  # the printer drifts
        printer.measure("Paper-cal", gain)
        before = cal.read_bytes()
        r, got = _run(ti3, "recalibrate", cal)
        assert r.outcome == PC.RECALIBRATED and got == cal
        assert r.kept_cal.read_bytes() == before     # never altered
        sheet, lab = printer.measure("print", gain, cal)
        error = np.linalg.norm(lab - goal, axis=1)
        assert error.mean() < 1.0 and error.max() < 2.5
        r, got = _run(sheet, "verify", cal)
        # (its own smoothing alone gives up to 2.9, in every ink set)
        worst = [float(x) for x in re.findall(r"DE avg.*max ([\d.]+)", r.said)]
        assert len(worst) == len(printer.inks) and max(worst) < 4, r.said


@needs_printcal
def test_the_fault_is_still_there_without_the_cure(tmp_path, monkeypatch):
    """What the cure is for. If a later printcal is mended, this says so."""
    printer = _Printer(tmp_path, "iRGB")
    monkeypatch.setattr(CD, "prev_state", lambda _p: CD.PREV_FINE)
    ti3, _ = printer.measure("Paper-cal", .6)
    _r, cal = _run(ti3, "initial")
    _r, cal = _run(ti3, "recalibrate", cal)
    good = cal.read_bytes()
    r, got = _run(ti3, "recalibrate", cal)
    # …and even then the result is not handed on, and the old file is back
    assert got is None and r.outcome is None
    assert r.primary_failure()[0] == "result_spoiled"
    assert cal.read_bytes() == good


@needs_printcal
def test_the_copy_is_the_first_calibrations_own_response(tmp_path):
    printer = _Printer(tmp_path, "iRGB")
    ti3, _ = printer.measure("first", .6)
    _r, first = _run(ti3, "initial")
    ti3, _ = printer.measure("second", .75)
    _r, second = _run(ti3, "recalibrate", first)
    assert CD.prev_state(first) == CD.PREV_FINE
    assert CD.prev_state(second) == CD.PREV_TURN
    CD.write_turned_copy(second, tmp_path / "turned.cal")
    assert (_table(tmp_path / "turned.cal", 2) == _table(first, 2)).all()
    # the same new calibration, digit for digit, from either file
    third, _ = printer.measure("third", .5)
    _r, a = _run(third, "recalibrate", first)
    a = _table(a, 0)
    r, b = _run(third, "recalibrate", second)
    assert (_table(b, 0) == a).all()
    assert "corrected copy" in r.said


@needs_printcal
def test_a_file_an_older_chromiq_spoiled_makes_a_good_one(tmp_path, monkeypatch):
    printer = _Printer(tmp_path, "iRGB")
    ti3, _ = printer.measure("Paper-cal", .6)
    _r, cal = _run(ti3, "initial")
    goal = printer.measure("x", .6, cal)[1]
    _r, cal = _run(ti3, "recalibrate", cal)
    with monkeypatch.context() as m:               # as 4.3.130 did it
        m.setattr(CD, "prev_state", lambda _p: CD.PREV_FINE)
        m.setattr(CD, "curves_are_spoiled", lambda _p: False)
        _r, cal = _run(ti3, "recalibrate", cal)
    assert CD.curves_run_backwards(cal)
    r, got = _run(ti3, "recalibrate", cal)
    assert r.outcome == PC.RECALIBRATED and not CD.curves_run_backwards(got)
    lab = printer.measure("print", .6, got)[1]
    assert np.linalg.norm(lab - goal, axis=1).max() < 2.5


# --- without ArgyllCMS -----------------------------------------------------

def _cal(rep="iRGB", curves=((0, 0, 0), (1, 1, 1)),
         response=((90, 80, 70), (0, 0, 0)), tables=3) -> str:
    bare = rep.lstrip("i")
    ch = [c for c in bare]

    def table(fields, rows):
        return ("CAL\n\nDEVICE_CLASS \"OUTPUT\"\nCOLOR_REP \"" + rep + "\"\n"
                "BEGIN_DATA_FORMAT\n" + " ".join(fields) +
                "\nEND_DATA_FORMAT\nBEGIN_DATA\n" +
                "\n".join(" ".join(map(str, r)) for r in rows) + "\nEND_DATA\n")

    def ramp(rows):
        return [(i / (len(rows) - 1), *r) for i, r in enumerate(rows)]
    return "".join([
        table([f"{bare}_I", *[f"{bare}_{c}" for c in ch]], ramp(curves)),
        table(["PARAMTYPE", f"{bare}_I", *[f"{bare}_{c}" for c in ch]], []),
        table([f"{bare}_I_DE", *[f"{bare}_{c}_DE" for c in ch]],
              ramp(response))][:tables])


@pytest.mark.parametrize("text,want", [
    (_cal(), CD.PREV_FINE),
    (_cal(response=((0, 0, 0), (90, 80, 70))), CD.PREV_TURN),
    (_cal("RGB", response=((0, 0, 0), (90, 80, 70))), CD.PREV_TURN),
    (_cal("CMY", response=((0, 0, 0), (90, 80, 70))), CD.PREV_FINE),
    # nothing says what these mean
    (_cal("CMY"), CD.PREV_UNCLEAR),
    (_cal(response=((90, 0, 70), (0, 80, 0))), CD.PREV_UNCLEAR),
    (_cal(response=((0, 0, 0), (0, 0, 0))), CD.PREV_UNCLEAR),
    (_cal(response=((90, "nan", 70), (0, 0, 0))), CD.PREV_UNCLEAR),
    # one dead ink does not hide what the others say
    (_cal(response=((0, 0, 0), (90, 0, 70))), CD.PREV_TURN),
    (_cal(tables=1), CD.PREV_NO_RESPONSE),
    (_cal(tables=2), CD.PREV_NO_RESPONSE),
    ("", CD.PREV_NO_RESPONSE),
])
def test_the_direction_is_read_from_the_file(tmp_path, text, want):
    p = tmp_path / "x.cal"
    for body in (text, text.replace("\n", "\r\n")):
        p.write_bytes(body.encode())
        assert CD.prev_state(p) == want


def test_the_copy_changes_the_order_and_nothing_else(tmp_path):
    src = tmp_path / "a.cal"
    src.write_text(_cal(response=((0, 0, 0), (40, 50, 60), (90, 80, 70))), encoding="utf-8")
    raw = src.read_bytes()
    CD.write_turned_copy(src, tmp_path / "b.cal")
    assert src.read_bytes() == raw
    a, b = src.read_text(encoding="utf-8").split(), (tmp_path / "b.cal").read_text(encoding="utf-8").split()
    assert sorted(a) == sorted(b)
    assert (_table(tmp_path / "b.cal", 2)
            == [[0, 90, 80, 70], [.5, 40, 50, 60], [1, 0, 0, 0]]).all()


class _Fake:
    is_running = False

    def __init__(self, write=None, code=0):
        self.write, self.code, self.args = write, code, None

    def run(self, tool, args, cwd, on_line, on_finish):
        self.args = args
        if self.write is not None:
            (Path(cwd) / (args[-1] + ".cal")).write_text(self.write, encoding="utf-8")
        on_finish(self.code)


@pytest.fixture
def ti3(tmp_path):
    p = tmp_path / "cal" / "Paper-cal.ti3"
    p.parent.mkdir()
    p.write_text("CTI3\n", encoding="utf-8")
    return p


@pytest.mark.parametrize("curves", [
    ((1, 1, 1), (0, 0, 0)),            # light and dark swapped
    ((0, 1, 0), (1, 0, 1)),            # one ink only
    ((.9, .9, .9), (.9, .9, .9)),      # everything alike
])
@pytest.mark.parametrize("mode", ["initial", "imitation", "recalibrate"])
@pytest.mark.parametrize("old", [True, False])
def test_a_spoiled_result_is_never_handed_on(ti3, tmp_path, curves, mode, old):
    prev = tmp_path / "prev.cal"
    prev.write_text(_cal(), encoding="utf-8")
    cal = ti3.with_suffix(".cal")
    if old:
        cal.write_text(_cal(), encoding="utf-8")
    r, got = _run(ti3, mode, prev, _Fake(_cal(curves=curves)))
    assert got is None and r.outcome is None and r.kept_cal is None
    key, text = r.primary_failure()
    assert key == "result_spoiled" and "—" not in text
    assert ("still there" in text) is old
    assert cal.exists() is old
    if old:
        assert cal.read_text(encoding="utf-8") == _cal()


@pytest.mark.parametrize("mode", ["recalibrate", "verify"])
@pytest.mark.parametrize("prev", ["", _cal(tables=1), _cal("CMY")])
def test_an_empty_or_unusable_previous_file_starts_nothing(
        ti3, tmp_path, mode, prev):
    fake, path = _Fake(), ""
    if prev:
        path = tmp_path / "prev.cal"
        path.write_text(prev, encoding="utf-8")
    r, got = _run(ti3, mode, path, fake)
    assert fake.args is None and got is None and r.outcome is None
    text = r.primary_failure()[1]
    assert "What to do now" in text and "Initial" in text and "—" not in text


def test_the_corrected_copy_is_gone_after_the_run(ti3, tmp_path):
    prev = tmp_path / "prev.cal"
    prev.write_text(_cal(response=((0, 0, 0), (90, 80, 70))), encoding="utf-8")
    raw, fake = prev.read_bytes(), _Fake(_cal())
    r, got = _run(ti3, "recalibrate", prev, fake)
    used = Path(fake.args[-2])
    assert got is not None and used.parent != tmp_path
    assert not used.parent.exists() and prev.read_bytes() == raw


def test_a_copy_that_cannot_be_written_starts_nothing(ti3, tmp_path,
                                                      monkeypatch):
    prev = tmp_path / "prev.cal"
    prev.write_text(_cal(response=((0, 0, 0), (90, 80, 70))), encoding="utf-8")

    def full(*_a):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(CD, "write_turned_copy", full)
    fake = _Fake(_cal())
    r, got = _run(ti3, "recalibrate", prev, fake)
    assert got is None and fake.args is None
    assert "No space left" in r.primary_failure()[1]


# --- in the tabs -----------------------------------------------------------

def test_the_profile_tab_says_what_to_choose(ti3, tmp_path, qtbot):
    from tests.test_the_new_profile_engine_is_one_switch import _tab
    tab = _tab(tmp_path, profile_engine_beta=False)
    qtbot.addWidget(tab)
    seen: list = []
    tab._show_tool_failure_dialog = lambda *a: seen.append(a)
    tab._confirm_build_from_incomplete = lambda *a, **k: pytest.fail("asked")
    tab._cal_ti3_path = ti3
    tab._pc_prev_edit.clear()
    tab._pc_run_btn.setEnabled(True)
    for mode in ("recalibrate", "verify"):
        tab._pc_mode_combo.setCurrentIndex(tab._pc_mode_combo.findData(mode))
        tab._on_printcal_run()
        assert "Previous .cal file" in seen.pop()[1] and not seen
        assert tab._pc_log.toPlainText().startswith("[ERROR]")
        assert tab._pc_run_btn.isEnabled()


def test_a_backwards_cal_is_not_put_into_a_profile(tmp_path, qtbot):
    from tests.test_the_new_profile_engine_is_one_switch import _tab
    tab = _tab(tmp_path, profile_engine_beta=False)
    qtbot.addWidget(tab)
    cal, icc = tmp_path / "bad.cal", tmp_path / "p.icc"
    cal.write_text(_cal(curves=((1, 1, 1), (0, 0, 0))), encoding="utf-8")
    icc.write_bytes(b"x")
    seen: list = []
    tab._show_tool_failure_dialog = lambda *a: seen.append(a)
    tab._applycal_runner.run = lambda **k: pytest.fail("it ran")
    tab._ac_mode_combo.setCurrentIndex(tab._ac_mode_combo.findData("apply"))
    tab._ac_cal_edit.setText(str(cal))
    tab._ac_in_edit.setText(str(icc))
    tab._on_applycal_run()
    assert str(cal) in seen[0][1]


@pytest.fixture
def chart_tab(cal_home, qapp):
    from core.argyll_runner import ArgyllRunner
    from core.file_manager import FileManager
    from tests.conftest_calibration import CalSettings
    from ui.tabs.tab_chart import TabChart

    def make(**over):
        s = CalSettings(cal_home, calibration_mode=True, **over)
        fm = FileManager(s)
        fm.set_target_name("Test-Printer")
        tab = TabChart(ArgyllRunner(s), fm, s)
        tab._switch_mode("manual") if hasattr(tab, "_switch_mode") else None
        return tab
    return make


def test_a_new_calibration_is_offered_and_not_switched_on(chart_tab, tmp_path):
    tab = chart_tab(use_chromiq_layout_engine=False)
    k, i = tab._manual_cal_k_pw, tab._manual_cal_i_pw
    tab.set_cal_file_paths(tmp_path / "a.cal")
    for pw in (k, i):
        assert pw.get_raw_value() == str(tmp_path / "a.cal")
        assert not pw.is_enabled_by_user
    assert "a.cal" not in " ".join(map(str, tab._manual_cal_k_pw.to_args()
                                       if hasattr(k, "to_args") else []))
    # what the user switched on stays on, with the new file
    k._enable_check.setChecked(True)
    tab.set_cal_file_paths(tmp_path / "b.cal")
    assert k.is_enabled_by_user and not i.is_enabled_by_user
    assert k.get_raw_value() == str(tmp_path / "b.cal")


def test_the_layout_engines_field_is_offered_it_too(chart_tab, tmp_path):
    tab = chart_tab(use_chromiq_layout_engine=True)
    panel = tab._manual_layout_panel
    tab.set_cal_file_paths(tmp_path / "a.cal")
    assert panel.cal_path_edit.text() == str(tmp_path / "a.cal")
    assert panel.cal_mode.currentData() == "off"
    assert panel.cal_settings() == (None, False)
    # a mode already chosen with no file is not switched on by an offer
    panel.cal_path_edit.clear()
    panel.cal_mode.setCurrentIndex(panel.cal_mode.findData("apply"))
    tab.set_cal_file_paths(tmp_path / "b.cal")
    assert panel.cal_settings()[0] is None


def test_no_chart_through_a_backwards_calibration(chart_tab, tmp_path,
                                                  monkeypatch):
    tab = chart_tab(use_chromiq_layout_engine=True)
    cal, seen = tmp_path / "bad.cal", []
    monkeypatch.setattr("ui.tabs.tab_chart.InfoDialog",
                        lambda title, body, *_a, **_k: type("D", (), {
                            "exec": lambda s: seen.append(body)})())
    for curves, refused in (((1, 1, 1), (0, 0, 0)), True), \
            (((0, 0, 0), (1, 1, 1)), False):
        cal.write_text(_cal(curves=curves), encoding="utf-8")
        monkeypatch.setattr(tab, "_printer_cal_for_build", lambda: cal)
        assert tab._refuse_backwards_calibration() is refused
    assert len(seen) == 1 and str(cal) in seen[0]


@pytest.mark.parametrize("engine", [True, False])
def test_a_run_without_settings_is_offered_the_calibration(chart_tab, engine):
    tab = chart_tab(use_chromiq_layout_engine=engine)
    cal = tab._file_mgr.project().calibration
    cal.ensure_dir()
    cal.cal_path.write_text(_cal(), encoding="utf-8")

    class _Ctl:
        class target:
            is_calibration = staticmethod(lambda: True)
    tab._target_ctl = _Ctl
    tab._offer_the_projects_calibration()          # never on its own chart
    assert not tab._manual_cal_k_pw.get_raw_value()
    _Ctl.target.is_calibration = staticmethod(lambda: False)
    tab._offer_the_projects_calibration()
    for pw in (tab._manual_cal_k_pw, tab._manual_cal_i_pw):
        assert pw.get_raw_value() == str(cal.cal_path)
        assert not pw.is_enabled_by_user
    panel = tab._manual_layout_panel
    assert panel.cal_settings() == (None, False)
    assert bool(panel.cal_path_edit.text()) is engine


@pytest.mark.parametrize("where", ["no record", "New run", "held New run"])
def test_opening_a_run_offers_the_calibration(chart_tab, tmp_path,
                                              monkeypatch, where):
    """The same offer through the method that really opens a run."""
    import json
    import types

    from workflow.per_target_settings import snapshot
    tab = chart_tab(use_chromiq_layout_engine=False)
    cal = tab._file_mgr.project().calibration
    cal.ensure_dir()
    cal.cal_path.write_text(_cal(), encoding="utf-8")
    tab._target_ctl = types.SimpleNamespace(target=types.SimpleNamespace(
        is_calibration=lambda: False, is_new_run=lambda: where != "no record",
        is_verification=lambda: False))
    meta = types.SimpleNamespace(create_chart_settings={}, create_chart_ui={})
    store = types.SimpleNamespace(load_meta=lambda: meta)
    monkeypatch.setattr(tab, "_target_settings_store",
                        lambda: store if where == "no record" else None)
    seed = tmp_path / "seed.json"
    if where == "held New run":
        seed.write_text(json.dumps(snapshot(tab)), encoding="utf-8")
    monkeypatch.setattr(tab, "_new_run_seed_path", lambda: seed)
    assert not tab._manual_cal_k_pw.get_raw_value()
    tab.load_target_settings()
    for pw in (tab._manual_cal_k_pw, tab._manual_cal_i_pw):
        assert pw.get_raw_value() == str(cal.cal_path)
        assert not pw.is_enabled_by_user


def test_generate_refuses_a_backwards_calibration(chart_tab, tmp_path,
                                                  monkeypatch):
    """The same refusal through the button's own method."""
    tab = chart_tab(use_chromiq_layout_engine=False)
    seen, built = [], []
    monkeypatch.setattr("ui.tabs.tab_chart.InfoDialog",
                        lambda title, body, *_a, **_k: type("D", (), {
                            "exec": lambda s: seen.append(body)})())

    class Stop(Exception):
        pass

    def build(*_a):
        built.append(1)
        raise Stop
    monkeypatch.setattr(tab, "_log_chart_build", build)
    cal = tmp_path / "a.cal"
    tab.set_cal_file_paths(cal)
    tab._manual_cal_k_pw._enable_check.click()
    cal.write_text(_cal(curves=((1, 1, 1), (0, 0, 0))), encoding="utf-8")
    tab._on_generate()
    assert len(seen) == 1 and str(cal) in seen[0] and not built
    cal.write_text(_cal(curves=((0, 0, 0), (1, 1, 1))), encoding="utf-8")
    with pytest.raises(Stop):
        tab._on_generate()
    assert len(seen) == 1 and built
