"""4.3.124: a patch that a table sitting confirmed (yellow, #182 K4) stays confirmed after it: the
same record as after a hand measurement, written by the same routine, for what the saved file holds.

Whole sittings through the Measure tab against the simulated table: the readings there have nothing
to do with the chart's colours, so many patches are red, and a patch read again reads the same.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image
from PyQt6.QtCore import QRect

from tests.i1io_table import reader_sim as RS
from tests.i1io_table.test_4420_refine_end_window import _ask, _to_the_end
from tests.i1io_table.test_fix10_review10 import _person
from tests.i1io_table.test_fix12_review12 import _resume_date, _target
from tests.i1io_table.test_job_reading import small_sheet
from tests.i1io_table.test_roundA_review11 import (_answer_windows, _start_on, cal_chart,
                                                   verify_chart)
from tests.i1io_table.test_window_in_the_measure_tab import beta, tab, table_run  # noqa: F401
from tests.i1io_table.window_sim import WindowSim
from workflow import confirmed_patches as cp
from workflow.i1io.table import reuse_aims as ra

pytestmark = pytest.mark.timeout(240, method="thread")

SHEET = small_sheet([4, 4, 4])
ROW = ["B1", "B2", "B3", "B4"]


@pytest.fixture(autouse=True)
def _every_sitting_aims_anew(monkeypatch):
    """No aims are handed on, and similar patches confirm nothing (only a re-read does)."""
    from workflow import patch_flags as pf
    monkeypatch.setattr(pf, "PEERS_ON", False)
    monkeypatch.setattr(RS.FakeHelperProc, "_xyz_here", _the_readers_xyz)
    ra.put(None)
    yield
    ra.put(None)


def _the_readers_xyz(proc):
    """The simulated helper's own XYZ is a rough one: here it is the spectrum's, as a real
    helper's, so the colour shown live is the colour the saved file holds."""
    from workflow.argyll_colorimetry import spectra_to_xyz_like_argyll
    x, y = proc.helper.sim.pos
    spec = [100 * v for v in RS.spectrum_at(x, y)]
    xyz = spectra_to_xyz_like_argyll([spec], range(380, 731, 10), illuminant="D50",
                                     observer="1931_2", percent=True)[0]
    return [round(float(v), 4) for v in xyz], spec


class Chart:
    """One chart of one run type, measured and refined through START."""

    def __init__(self, kind, tab, tmp_path, monkeypatch, qtbot):  # noqa: F811
        self.kind, self.tab, self.mp, self.qtbot = kind, tab, monkeypatch, qtbot
        self.seen = _answer_windows(monkeypatch)
        if kind == "calibration":
            _p, cal, _s = cal_chart(tmp_path, SHEET)
            self.ti1, self.run = cal.ti1, cal
        elif kind == "verification":
            _p, self.run, _vc, _s = verify_chart(tmp_path, SHEET)
            self.ti1 = self.run.verify_chart_ti1
        else:
            self.run, _s = table_run(tmp_path, SHEET)
            self.ti1 = self.run.artefact(".ti1")
        # where the patches lie on the preview, and the measured colours shown there
        import ui.tabs.tab_measure as T
        boxes = {f"{r}{c + 1}": QRect(40 * c, 40 * "ABC".index(r), 30, 30)
                 for r in "ABC" for c in range(4)}
        monkeypatch.setattr(T, "patch_boxes_from_sidecar", lambda *_a, **_k: [dict(boxes)])
        Image.new("RGB", (160, 120), "white").save(self.ti1.with_name(self.ti1.stem + ".tif"))
        monkeypatch.setattr(tab, "_patch_warn_limit", lambda: 5.0)

    @property
    def ti3(self) -> Path:
        if self.kind == "calibration":
            return self.run.ti3
        if self.kind == "verification":
            return self.run.verifications()[0].measurement_ti3
        return self.run.measurement_ti3

    def start(self, again=None, dead=()):
        """START (*again*: the patches to refine), on new aims."""
        ra.put(None)
        if self.kind == "verification" and again:
            _resume_date(self.tab, self.run, self.run.verifications()[0].id, self.mp)
        _ask(self.tab, self.mp, self.ti1, again)
        start = self.tab._on_start

        def with_the_measured_colours():
            for cb in (self.tab._overlay_cb, self.tab._m_overlay_cb):
                cb.setChecked(True)
            return start()
        self.mp.setattr(self.tab, "_on_start", with_the_measured_colours)
        sim = WindowSim(faults={"read_loc": dict.fromkeys(dead, "dies")}) if dead else None
        return _start_on(self.tab, self.ti1, self.mp, sim)

    def measure(self, again=None, dead=()):
        _to_the_end(self.tab, self.start(again, dead), self.qtbot)
        if self.kind == "verification":
            self.qtbot.waitUntil(lambda: bool(self.run.verifications()), timeout=5000)
            self.qtbot.wait(100)

    def confirmed(self) -> set:
        return {k for k, e in ((cp.load(self.ti3) or {}).get("patches") or {}).items()
                if e["kind"] == cp.KIND_CONFIRMED}

    def outlined(self) -> set:
        """The patches drawn yellow when the chart is loaded again."""
        self.tab._reset_flag_judge()
        if self.kind == "verification":
            _target(self.tab, self.run, self.run.verifications()[0].id)
        self.mp.setattr(self.tab, "_existing_ti3_for_chart", lambda *_a, **_k: self.ti3)
        self.tab.set_ti1_path(self.ti1)
        self.tab._overlay_painted_key = None
        self.tab._show_overlay_from_existing_ti3()
        return set(self.tab._flag_judge().confirmed)


@pytest.fixture(params=["profile", "calibration", "verification"])
def chart(request, tab, beta, tmp_path, monkeypatch, qtbot):  # noqa: F811
    return Chart(request.param, tab, tmp_path, monkeypatch, qtbot)


@pytest.fixture
def profile(tab, beta, tmp_path, monkeypatch, qtbot):  # noqa: F811
    return Chart("profile", tab, tmp_path, monkeypatch, qtbot)


def test_a_patch_confirmed_in_a_refinement_is_kept_and_shown_again(chart):
    chart.measure()
    assert chart.confirmed() == set()
    chart.measure(again=ROW)
    kept = chart.confirmed()
    assert kept == set(ROW)
    raw = cp.read_raw(chart.ti3)
    assert raw["ti3_sha256"] == cp.ti3_sha256(chart.ti3) and raw["mode"] == cp.MODE_PATCH
    assert chart.outlined() == kept


def test_what_was_confirmed_before_stays_when_another_row_is_refined(chart):
    chart.measure()
    chart.measure(again=ROW)
    chart.measure(again=["C1"])
    assert chart.confirmed() == {*ROW, "C1"}


def test_with_the_dual_scan(profile):
    from tests.i1io_table.test_dual_table import dual_setup
    profile.mp.setattr(profile.tab, "_table_dual_setup", lambda: dual_setup("M2"))
    profile.mp.setattr(profile.tab, "_confirm_dual_patch_by_patch", lambda *_a: True)
    profile.measure()
    sim = profile.start(again=ROW)
    assert profile.tab._table_window._dual is not None
    _to_the_end(profile.tab, sim, profile.qtbot)
    assert profile.confirmed() == set(ROW) == profile.outlined()


def test_a_measurement_that_replaces_the_old_one_starts_with_nothing(chart):
    """The old readings are not what a new one agrees with: it is read for the first time."""
    chart.measure()
    chart.measure(again=ROW)
    chart.mp.setattr(chart.tab, "_confirm_replacing_measurement", lambda *_a, **_k: True)
    if chart.kind == "verification":
        chart.mp.setattr(chart.tab, "_verification_to_stage", lambda: None)
        chart.mp.setattr(chart.tab, "_read_builds_on_existing", lambda: False)
        _target(chart.tab, chart.run, "")
        before = {v.id for v in chart.run.verifications()}
        _to_the_end(chart.tab, chart.start(), chart.qtbot)
        chart.qtbot.waitUntil(lambda: len(chart.run.verifications()) > len(before), timeout=5000)
        chart.qtbot.wait(100)
        [new] = [v for v in chart.run.verifications() if v.id not in before]
        assert not ((cp.load(new.measurement_ti3) or {}).get("patches"))
        return
    chart.measure()
    assert chart.confirmed() == set()


def test_a_discarded_refinement_writes_nothing(chart):
    chart.measure()
    chart.measure(again=["C1"])
    ti3 = chart.ti3
    held = cp.confirmed_path(ti3).read_bytes()
    sim = chart.start(again=ROW)
    p = _person(chart.tab._table_window, sim, chart.qtbot)
    p.drive_until("end_of_session")
    p.press("Discard and stop")
    p.drive_until(("home_offered", "home_at_end", "done"))
    if p.page() in ("home_offered", "home_at_end"):
        p.leave_it_there()
    p.press("Close")
    chart.qtbot.waitUntil(lambda: chart.tab._table_window is None, timeout=10000)
    chart.qtbot.wait(100)
    assert cp.confirmed_path(ti3).read_bytes() == held
    assert not set(ROW) & set(chart.tab._flag_judge().confirmed)
    chart.tab.refresh_patch_flags()                  # Preferences closed after it
    assert chart.confirmed() == {"C1"} == chart.outlined()


def test_only_what_the_file_holds_is_written_after_a_row_that_failed(profile):
    profile.measure()
    profile.measure(again=ROW, dead=("B2",))       # read backwards: B4 and B3, then it fails
    assert profile.confirmed() == {"B3", "B4"} == profile.outlined()


@pytest.mark.parametrize("before", [False, True], ids=["red_before", "confirmed_before"])
def test_a_reading_the_table_did_not_keep_takes_back_what_it_decided(profile, before):
    """A row whose readings were refused after they were shown (it is not in its place, ...)."""
    profile.measure()
    if before:
        profile.measure(again=ROW)
    import ui.i1io_table_window as W
    real = W.TableMeasureWindow._what_the_file_holds

    def without_b3(win):
        held = real(win)
        return dict(held, read_here=held["read_here"] - {"B3"})
    profile.mp.setattr(W.TableMeasureWindow, "_what_the_file_holds", without_b3)
    profile.measure(again=ROW)
    assert ("B3" in profile.confirmed()) is before
    assert {"B1", "B2", "B4"} <= profile.confirmed()


def test_the_preview_during_the_sitting_never_writes_or_forgets(profile):
    """Preferences closed, or the measured colours switched, in the middle of a sitting."""
    profile.measure()
    sim = profile.start(again=ROW)
    p = _person(profile.tab._table_window, sim, profile.qtbot)
    p.drive_until("end_of_session")
    held = set(profile.tab._flag_judge().confirmed)
    assert held == set(ROW)
    profile.tab.refresh_patch_flags()
    profile.tab._show_overlay_from_existing_ti3()
    assert set(profile.tab._flag_judge().confirmed) == held
    assert profile.confirmed() == set()
    _to_the_end(profile.tab, sim, profile.qtbot)
    assert profile.confirmed() == held


def test_read_again_on_the_same_aims_nothing_is_kept_as_confirmed(chart):
    chart.measure()
    kind = type(chart.tab)
    real = kind._on_table_progress_event
    chart.mp.setattr(kind, "_on_table_progress_event", lambda self, ev: real(
        self, dict(ev, same_aims=True) if ev.get("event") == "patch_read" else ev))
    chart.measure(again=ROW)
    assert chart.confirmed() == set() == chart.outlined()


@pytest.fixture
def stored_white(monkeypatch):
    """The table's stored white tile values in use (the default): the file holds every reading
    scaled per band, by what a real table's log said (0.937 to 0.978)."""
    from workflow.i1io.table import job as J, spot as sp
    n = len(sp.STORED_TILE_WL)

    def stored(self, tile_read=False):
        yield from ()
        self.white_scale = tuple(0.937 + 0.041 * k / (n - 1) for k in range(n))
        return {"used": True}
    monkeypatch.setattr(J.TableJob, "_stored_white", stored)
    monkeypatch.setattr(J.TableJob, "white_asked", lambda self: "stored")


def _same_aims_events(chart):
    kind = type(chart.tab)
    real = kind._on_table_progress_event
    chart.mp.setattr(kind, "_on_table_progress_event", lambda self, ev: real(
        self, dict(ev, same_aims=True) if ev.get("event") == "patch_read" else ev))


def test_with_the_stored_white_the_red_card_keeps_its_reason_after_the_sitting(
        chart, stored_white):
    chart.measure()
    _same_aims_events(chart)
    chart.measure(again=ROW)
    chart.tab._overlay_painted_key = None
    chart.mp.setattr(chart.tab, "_existing_ti3_for_chart", lambda *_a, **_k: chart.ti3)
    chart.tab._show_overlay_from_existing_ti3()
    judge = chart.tab._flag_judge()
    assert {q for q in ROW if judge._verdicts[q].same_aims} == set(ROW)
    assert not judge._verdicts["C1"].same_aims


def test_with_the_stored_white_a_strict_tolerance_loses_no_confirmed_patch(
        chart, stored_white):
    """Preferences > Measurement, Same-reading tolerance 0.5: a row read twice in one sitting (on
    new aims) agrees with itself; only the file's scale lies between what was shown and what the
    file holds."""
    chart.tab._settings.set("patch_same_reading_de", 0.5)
    chart.measure()
    kind = type(chart.tab)
    real = kind._on_table_progress_event

    def twice(self, ev):
        real(self, ev)
        if ev.get("event") == "patch_read":
            real(self, ev)
    chart.mp.setattr(kind, "_on_table_progress_event", twice)
    chart.measure(again=ROW)
    assert chart.confirmed() == set(ROW)


def test_preferences_closed_during_a_sitting_leave_its_confirmed_patches(profile):
    """The outlines are judged again from the file when Preferences closes or the tab is shown;
    during a table sitting the file does not hold its readings yet, so that would forget them."""
    profile.measure()
    kind = type(profile.tab)
    real = kind._on_table_progress_event

    def then_preferences(self, ev):
        real(self, ev)
        if ev.get("event") == "patch_read":
            self._overlay_painted_key = None
            self.refresh_patch_flags()
    profile.mp.setattr(kind, "_on_table_progress_event", then_preferences)
    profile.mp.setattr(profile.tab, "_existing_ti3_for_chart", lambda *_a, **_k: profile.ti3)
    profile.measure(again=ROW)
    assert profile.confirmed() == set(ROW)
