"""A measurement brighter than paper can be (4.3.131, workflow/too_bright.py).

Basti, 2026-12-26: "just make sure this cannot give false positives". So most
of this file is things that are legitimately bright, or bright for another
reason, and must stay silent. Every number here is made up.
"""
from __future__ import annotations

import math
import types
from pathlib import Path

import pytest

from workflow import too_bright as T

NM = [380 + 10 * i for i in range(36)]


def bump(w, middle, width, height):
    return height * math.exp(-0.5 * ((w - middle) / width) ** 2)


def paper(w):
    """An ordinary white photo paper, percent."""
    return 88.0 if w >= 420 else 88.0 - (420 - w) * 1.1


def write(path: Path, patches, *, fields="RGB_R RGB_G RGB_B", cls="OUTPUT",
          scale=1.0, y=True, spectra=True, extra="", start=0, nm=None) -> Path:
    """patches: [(device values, spectrum function)]"""
    names = ["SAMPLE_ID", "SAMPLE_LOC", *fields.split()]
    shown = nm or NM
    if y:
        names += ["XYZ_X", "XYZ_Y", "XYZ_Z"]
    if spectra:
        names += [f"SPEC_{w}" for w in shown]
    rows = []
    for i, (dev, f) in enumerate(patches):
        s = [f(w) * scale for w in NM]
        yy = sum(bump(w, 557, 42, 1) * v for w, v in zip(NM, s)) / sum(
            bump(w, 557, 42, 1) for w in NM)
        row = [str(i + 1), f'"A{i + 1 + start}"', *(f"{d:.4f}" for d in dev)]
        if y:
            row += [f"{yy * 0.96:.4f}", f"{yy:.4f}", f"{yy * 0.82:.4f}"]
        if spectra:
            row += [f"{v:.4f}" for w, v in zip(NM, s) if w in shown]
        rows.append(" ".join(row))
    head = f'CTI3\n\nDEVICE_CLASS "{cls}"\n' if cls else "CTI3\n\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        head + extra + f"NUMBER_OF_FIELDS {len(names)}\nBEGIN_DATA_FORMAT\n"
        + " ".join(names) + f"\nEND_DATA_FORMAT\nNUMBER_OF_SETS {len(rows)}\n"
        "BEGIN_DATA\n" + "\n".join(rows) + "\nEND_DATA\n", encoding="utf-8")
    return path


WHITE, RED, BLACK = (100, 100, 100), (100, 0, 0), (0, 0, 0)


def red_ink(w):
    return 80.0 if w > 600 else 8.0


def chart(white, n=4, ink=red_ink):
    return [(WHITE, white)] * n + [(RED, ink), (BLACK, lambda w: 1.5)]


def times(f, k):
    return lambda w: f(w) * k


# --- what must be found -----------------------------------------------------

def test_a_chart_one_and_a_half_times_too_bright_is_found(tmp_path):
    f = T.check_file(write(tmp_path / "a.ti3", chart(times(paper, 1.5))))
    assert f is not None and f.patches == 4
    assert f.lowest == pytest.approx(132.0) and f.locs[0] == "A1"
    assert T.check_file(write(tmp_path / "b.ti3", chart(paper))) is None


def test_cmyk_paper_is_the_patch_with_all_inks_at_zero(tmp_path):
    p = [((0, 0, 0, 0), times(paper, 1.5))] * 2 + [((0, 0, 0, 100), lambda w: 2)]
    assert T.check_file(write(tmp_path / "a.ti3", p,
                              fields="CMYK_C CMYK_M CMYK_Y CMYK_K"))


def test_the_limit_and_the_harmless_filters(tmp_path):
    assert T.check_file(write(tmp_path / "a.ti3", chart(lambda w: 115.1)))
    for f in ("UVCUT", "POLARIZED"):
        assert T.check_file(write(
            tmp_path / "b.ti3", chart(times(paper, 1.5)),
            extra=f'KEYWORD "INSTRUMENT_FILTER"\nINSTRUMENT_FILTER "{f}"\n'))


# --- what must stay silent --------------------------------------------------

def sparkle(k):
    """Foil: bright everywhere, but not the same in colour."""
    return lambda w: 150.0 + 60.0 * math.sin(w / 23.0 + k)


SILENT = {
    "strong brightener": chart(lambda w: paper(w) + bump(w, 440, 22, 65)),
    # the ideal surface no real one can beat: all ultraviolet turned into
    # evenly spread light, under D50, with a glossy coat
    "the physical ceiling": chart(lambda w: 109.1),
    "neon yellow paper": chart(
        lambda w: (12.0 if w < 490 else 90.0) + bump(w, 525, 18, 90)),
    "neon orange paper": chart(
        lambda w: (10.0 if w < 560 else 92.0) + bump(w, 605, 18, 130)),
    "neon pink paper with brightener": chart(
        lambda w: 85.0 + bump(w, 440, 22, 45) - bump(w, 540, 30, 70)
        + bump(w, 600, 20, 110)),
    "neon inks far above the paper": chart(
        paper, ink=lambda w: 160.0 if w > 500 else 5.0),
    "even an ink that is bright everywhere": chart(
        paper, ink=lambda w: 170.0),
    "metallic paper": chart(lambda w: 40.0),
    "bright pearl paper": chart(lambda w: 104.0),
    "foil that sparkles in colour": [(WHITE, sparkle(k)) for k in range(4)],
    "foil that sparkles from place to place": [
        (WHITE, times(paper, k)) for k in (1.35, 1.5, 1.8, 2.1)],
    "noise at both ends": chart(
        lambda w: paper(w) + (90.0 if w < 410 or w > 705 else 0.0)),
    "one damaged patch": [(WHITE, times(paper, 1.6))] + [(WHITE, paper)] * 3,
    "a fold through half of them": (
        [(WHITE, times(paper, 1.6))] * 2 + [(WHITE, paper)] * 2),
    "just under the limit": chart(lambda w: 114.9),
    # a yellowish stock: only the blue end stays below the limit
    "bright from 500 nm up only": chart(lambda w: 113.0 if w < 500 else 130.0),
    "bright but rising by a third to the red": chart(
        lambda w: 120.0 + max(0, w - 500) * 0.2),
    "a band above two hundred": chart(
        lambda w: 130.0 + bump(w, 450, 12, 90)),
    "a single bare patch": chart(times(paper, 1.5), n=1),
    "no bare patch at all": [(RED, times(paper, 1.5))] * 5,
}


@pytest.mark.parametrize("name", SILENT)
def test_legitimately_bright_things_stay_silent(tmp_path, name):
    assert T.check_file(write(tmp_path / "a.ti3", SILENT[name])) is None


@pytest.mark.parametrize("kw", [
    dict(cls="DISPLAY"), dict(cls="INPUT"), dict(cls=""),
    dict(extra='KEYWORD "INSTRUMENT_FILTER"\nINSTRUMENT_FILTER "D65"\n'),
    dict(nm=NM[2::3]), dict(nm=NM[:28]), dict(nm=NM[7:]),
    dict(spectra=False), dict(scale=0.01), dict(scale=2.55),
    dict(extra='KEYWORD "SPECTRAL_NORM"\nSPECTRAL_NORM "1.000000"\n'),
    dict(extra='KEYWORD "CHROMIQ_BARBIERI_MODE"\n'
               'CHROMIQ_BARBIERI_MODE "transmission"\n'),
    dict(fields="GRAY_A GRAY_B GRAY_C"),
], ids=str)
def test_where_a_hundred_percent_means_something_else(tmp_path, kw):
    bad = chart(times(paper, 1.5))
    assert T.check_file(write(tmp_path / "ok.ti3", bad)) is not None
    assert T.check_file(write(tmp_path / "a.ti3", bad, **kw)) is None


def test_a_file_whose_own_y_says_otherwise_is_not_believed(tmp_path):
    p = write(tmp_path / "a.ti3", chart(times(paper, 1.5)))
    f = p.read_text(encoding="utf-8").splitlines()
    names = next(x for x in f if x.startswith("SAMPLE_ID")).split()
    i = names.index("XYZ_Y")
    out = []
    for x in f:
        r = x.split()
        if len(r) == len(names) and r[0].isdigit():
            r[i] = "88.0"
            x = " ".join(r)
        out.append(x)
    p.write_text("\n".join(out), encoding="utf-8")
    assert T.check_file(p) is None


def test_nothing_breaks_it(tmp_path):
    for t in ("", "CTI3\n", "BEGIN_DATA_FORMAT\nEND_DATA_FORMAT\n", "\0" * 50):
        p = tmp_path / "x.ti3"
        p.write_text(t, encoding="utf-8")
        assert T.check_file(p) is None
    assert T.check_file(None) is None
    assert T.check_file(tmp_path / "missing.ti3") is None


# --- what is remembered -----------------------------------------------------

class Settings(dict):
    def set(self, k, v):
        self[k] = v


def test_kept_is_never_asked_again_also_after_more_strips(tmp_path):
    s = Settings()
    bad = times(paper, 1.5)
    f = T.question(write(tmp_path / "a.ti3", chart(bad)), s)
    T.remember(s, f, kept=False)
    assert T.question(tmp_path / "a.ti3", s) is not None      # only seen
    assert T.was_seen(s, f)
    T.remember(s, f, kept=True)
    assert T.question(tmp_path / "a.ti3", s) is None
    more = write(tmp_path / "b.ti3", chart(bad) + [(WHITE, times(paper, 1.45))])
    assert T.question(more, s) is None
    T.remember(s, f, kept=False)                              # stays kept
    assert T.question(tmp_path / "a.ti3", s) is None


def test_seen_readings_are_found_beside_good_ones(tmp_path):
    """Save and stop, a new calibration, then the rest of the chart: the rule
    alone cannot tell any more, the marks can."""
    s = Settings()
    f = T.question(write(tmp_path / "a.ti3", chart(times(paper, 1.5), n=2)), s)
    mixed = write(tmp_path / "b.ti3",
                  [(WHITE, times(paper, 1.5))] * 2 + [(WHITE, paper)] * 2)
    assert T.question(mixed, s) is None
    T.remember(s, f, kept=False)
    got = T.question(mixed, s)
    assert got is not None and got.patches == 2


def test_an_average_of_kept_reads_is_kept_but_a_new_measurement_is_not(tmp_path):
    s = Settings()
    r1 = write(tmp_path / "reads" / "read1.ti3", chart(times(paper, 1.50)))
    write(tmp_path / "reads" / "read2.ti3", chart(times(paper, 1.52)))
    avg = write(tmp_path / "x.ti3", chart(times(paper, 1.51)))
    assert T.question(avg, s) is not None
    T.remember(s, T.check_file(r1), kept=True)
    assert T.question(avg, s) is None
    new = write(tmp_path / "x.ti3", chart(times(paper, 1.60)))
    assert T.question(new, s) is not None        # beside the old kept reads
    more = write(tmp_path / "x.ti3", chart(times(paper, 1.51), n=5))
    assert T.question(more, s) is not None       # not the average of these


def test_kept_readings_do_not_silence_another_measurement(tmp_path):
    s = Settings()
    T.remember(s, T.check_file(write(tmp_path / "a.ti3",
                                     chart(times(paper, 1.5)))), kept=True)
    assert T.question(write(tmp_path / "b.ti3", chart(times(paper, 1.6))), s)


def test_the_conditions_of_one_reading_share_its_mark():
    m0 = {w: paper(w) for w in NM}
    m1 = {w: paper(w) + bump(w, 440, 20, 20) * (w < 560) for w in NM}
    assert T.mark_of("A1", m0) == T.mark_of("A1", m1)
    assert T.mark_of("A1", m0) != T.mark_of("A2", m0)


SKIP = "Untick “Skip initial calibration (-N)”, so that"

# --- the Measure tab --------------------------------------------------------

@pytest.fixture
def tab(qapp, monkeypatch):
    from ui.tabs.tab_measure import TabMeasure
    from PyQt6.QtCore import QObject

    class Tab(QObject):          # an event filter has to be a QObject
        pass
    t = Tab()
    t.__dict__.update(_settings=Settings(), asked=[], stopped=[],
                      answer=None, _session_live=True, said=[], done=[],
                      later=[])
    t._on_all_stripes_done = lambda: t.done.append(1)
    for n in ("_reset_too_bright", "_too_bright_calibrated", "_too_bright_strip",
              "_too_bright_patch", "_look_for_too_bright", "_ask_too_bright",
              "_say_verification_too_bright", "_after_too_bright",
              "_show_all_stripes_done_while_held",
              "_show_patches_left_pending"):
        setattr(t, n, types.MethodType(getattr(TabMeasure, n), t))
    t._a_question_is_open = lambda: False
    t._too_bright_window = lambda f: (t.asked.append(f), t.answer)[1]
    t._on_stop = lambda: t.stopped.append(1)
    t.skips_first_calibration = lambda: False
    t._say_on_screen = lambda title, body: t.said.append((title, body))
    monkeypatch.setattr("ui.tabs.tab_measure.QTimer.singleShot",
                        lambda ms, f: t.later.append(f) if ms else f())
    t._reset_too_bright()
    return t


def read(tab, path, start=0, k=1.5, n=2):
    """A strip is read and the engine saves."""
    tab._too_bright_strip({"patches": [
        {"loc": f"A{start + i + 1}", "xyz": [80 * k, 88 * k, 70 * k]}
        for i in range(n)]})
    tab._look_for_too_bright(str(path))


def test_the_question_comes_with_the_second_bare_patch(tab, tmp_path):
    p = write(tmp_path / "a.ti3", chart(times(paper, 1.5), n=2))
    read(tab, p, n=1)
    assert not tab.asked
    read(tab, p, n=2)
    assert len(tab.asked) == 1
    read(tab, p, n=2)
    assert len(tab.asked) == 1 and not tab.stopped      # once


def test_single_patches_count_like_strips(tab, tmp_path):
    p = write(tmp_path / "a.ti3", chart(times(paper, 1.5), n=2))
    for n in (1, 2):             # the engine's patch_read, then its save
        assert not tab.asked
        tab._too_bright_patch({"event": "patch_read", "id": str(n),
                               "loc": f"A{n}", "xyz": [127.0, 132.0, 108.0]})
        tab._look_for_too_bright(str(p), n)
    assert len(tab.asked) == 1


def test_an_ordinary_measurement_never_opens_the_file(tab, monkeypatch):
    monkeypatch.setattr(T, "question", lambda *a, **k: pytest.fail("opened"))
    read(tab, "/nowhere.ti3", k=1.12, n=9)              # Y 98.6


def test_stop_is_the_stop_button_and_continue_is_remembered(tab, tmp_path):
    p = write(tmp_path / "a.ti3", chart(times(paper, 1.5), n=2))
    tab.answer = "stop"
    read(tab, p)
    assert tab.stopped == [1] and T.question(p, tab._settings) is not None
    tab._too_bright_calibrated()                        # a new calibration
    tab.answer = "keep"
    read(tab, p)
    assert len(tab.asked) == 2 and T.question(p, tab._settings) is None
    tab._too_bright_calibrated()
    read(tab, p)
    assert len(tab.asked) == 2                          # kept: never again
    tab._reset_too_bright()                             # continued another day
    read(tab, p)
    assert len(tab.asked) == 2


def test_only_readings_since_the_last_calibration_count(tab, tmp_path):
    p = write(tmp_path / "a.ti3",
              [(WHITE, paper)] * 2 + [(WHITE, times(paper, 1.5))] * 2)
    read(tab, p, start=0, k=1.0)
    read(tab, p, start=2)
    assert not tab.asked                                # good ones among them
    tab._too_bright_calibrated()
    read(tab, p, start=2)
    assert tab.asked[0].locs == ("A3", "A4")


def test_it_waits_for_an_open_window_and_dies_with_the_session(tab, tmp_path):
    p = write(tmp_path / "a.ti3", chart(times(paper, 1.5), n=2))
    tab._a_question_is_open = lambda: True
    read(tab, p)
    assert not tab.asked and len(tab.later) == 1        # looks again
    tab._session_live = False
    tab.later.pop()()
    assert not tab.asked and tab._too_bright_found is None


FINISHING = ["_show_all_stripes_done_while_held", "_show_patches_left_pending"]


def finishing(tab):
    """The two windows that end a chart, and the reader let go after them."""
    windows, freed = [], []
    tab._runner = types.SimpleNamespace(is_running=True)
    tab._patches_left_n = 3
    tab._show_all_stripes_done = lambda: windows.append("done")
    tab._show_patches_left = lambda n: windows.append(n)
    tab._release_reader_after_window = lambda: freed.append(1)
    return windows, freed


@pytest.mark.parametrize("slot", FINISHING)
@pytest.mark.parametrize("answer, ends, shown", [
    ("keep", False, 1), ("stop", False, 1), ("stop", True, 0)])
def test_the_completion_window_comes_after_it(tab, tmp_path, answer, ends,
                                              shown, slot):
    """The last strip shows it. "All Strips Read" was already on its way and
    opened on top of the question (seen on screen, 2026-12-26). It waits, and
    does not come at all once the person has ended the measurement."""
    p = write(tmp_path / "a.ti3", chart(times(paper, 1.5), n=2))
    windows, freed = finishing(tab)

    def window(_f):
        getattr(tab, slot)()                        # its timer runs out now
        assert not windows and tab._pace_prompt_open
        return answer

    def stop():
        due, tab.later[:] = list(tab.later), []     # over the ending window
        assert due
        for show in due:
            show()
        assert not windows
        tab._ending_chosen = ends
    tab._too_bright_window, tab._on_stop = window, stop
    read(tab, p)
    while tab.later:
        tab.later.pop()()
    assert len(windows) == shown and not tab._pace_prompt_open
    assert freed == [1]                             # never left holding


@pytest.mark.parametrize("slot", FINISHING)
def test_the_completion_window_waits_while_the_question_is_queued(tab, slot):
    windows, _freed = finishing(tab)
    tab._too_bright_found = "waiting for another window"
    getattr(tab, slot)()
    assert not windows and len(tab.later) == 1
    tab._too_bright_found = None
    tab.later.pop()()
    assert len(windows) == 1


@pytest.mark.parametrize("slot", FINISHING)
def test_an_ordinary_ending_keeps_its_windows(tab, slot):
    """Nothing was too bright: exactly as in 4.3.130, ending chosen or not."""
    windows, freed = finishing(tab)
    tab._ending_chosen = True
    getattr(tab, slot)()
    assert len(windows) == 1 and not tab.later and freed == [1]


def test_a_held_back_completion_stays_away_after_an_ending(tab, tmp_path):
    p = write(tmp_path / "a.ti3", chart(times(paper, 1.5), n=2))
    tab.answer = "stop"

    def stop():
        tab._all_done_deferred = tab._ending_chosen = True
    tab._on_stop = stop
    read(tab, p)
    assert tab.asked and not tab.done and not tab._all_done_deferred


@pytest.mark.parametrize("result", ["cancelled", "failed", "unavailable"])
def test_a_calibration_that_was_not_done_asks_nobody_twice(tab, tmp_path,
                                                           result):
    p = write(tmp_path / "a.ti3", chart(times(paper, 1.5), n=2))
    read(tab, p)
    tab._too_bright_calibrated(result, result == "failed", "", True)
    assert tab._too_bright_read
    read(tab, p)
    assert len(tab.asked) == 1
    tab._too_bright_calibrated("done", False, "", True)      # Try again worked
    assert not tab._too_bright_read
    read(tab, p)
    assert len(tab.asked) == 2


def test_a_completion_that_was_held_back_comes_after_it(tab, tmp_path):
    p = write(tmp_path / "a.ti3", chart(times(paper, 1.5), n=2))

    def window(_f):
        tab._all_done_deferred = True
    tab._too_bright_window = window
    read(tab, p)
    assert tab.done == [1]


def test_a_verification_says_it_once_and_not_after_the_question(tab, tmp_path):
    p = write(tmp_path / "a.ti3", chart(times(paper, 1.5)))
    tab._say_verification_too_bright(p)
    tab._say_verification_too_bright(p)
    assert len(tab.said) == 1 and "132 %" in tab.said[0][1]
    assert SKIP not in tab.said[0][1]
    tab._settings, tab.skips_first_calibration = Settings(), lambda: True
    tab._say_verification_too_bright(p)
    assert SKIP in tab.said.pop()[1]
    q = write(tmp_path / "b.ti3", chart(times(paper, 1.4), n=2))
    read(tab, q)
    tab._say_verification_too_bright(q)
    assert len(tab.asked) == 1 and len(tab.said) == 1


# --- before a build ---------------------------------------------------------

@pytest.mark.parametrize("skip", [False, True])
@pytest.mark.parametrize("cal", [False, True])
def test_build_asks_once_and_builds_nothing_by_default(qapp, tmp_path, cal, skip,
                                                       monkeypatch):
    from PyQt6.QtWidgets import QMessageBox, QWidget
    from ui.tabs.tab_profile import TabProfile
    p = write(tmp_path / "a.ti3", chart(times(paper, 1.5)))

    class Host(QWidget):
        ask = TabProfile._confirm_build_from_too_bright
    w = Host()
    w._settings, went = Settings(), []
    w.skips_first_calibration = lambda: skip
    w.measure_requested = types.SimpleNamespace(emit=lambda: went.append(1))
    pick, seen = ["Go back and measure"], []

    def run(box):
        seen.append(box.text() + box.informativeText())
        next(b for b in box.buttons() if b.text() == pick[0]).click()
        return 0
    monkeypatch.setattr(QMessageBox, "exec", run)
    assert w.ask(p, calibration=cal) is False and went == [1]
    pick[0] = "Build anyway"
    assert w.ask(p, calibration=cal) is True
    assert w.ask(p, calibration=cal) is True and len(seen) == 2
    assert "{" not in seen[0] and "  " not in seen[0].replace("•  ", "")
    assert (SKIP in seen[0]) is skip
    assert ("printer calibration" in seen[0]) is cal
    assert p.read_text(encoding="utf-8") == write(tmp_path / "same.ti3",
                                  chart(times(paper, 1.5))).read_text(encoding="utf-8")


def test_both_builds_ask_before_anything_is_archived():
    import inspect

    from ui.tabs.tab_profile import TabProfile
    src = inspect.getsource(TabProfile._on_build)
    assert (src.index("_confirm_build_from_incomplete(")
            < src.index("_confirm_build_from_too_bright(")
            < src.index("_confirm_rebuild_over_verifications():"))
    src = inspect.getsource(TabProfile._on_printcal_run)
    assert "_confirm_build_from_too_bright(" in src


# --- the real tab: is everything connected? ---------------------------------

@pytest.fixture
def real(qapp, tmp_path):
    from PyQt6.QtCore import QSettings

    from core.argyll_runner import ArgyllRunner
    from core.file_manager import FileManager, Project
    from core.settings import AppSettings
    from ui.measurement_target_bar import MeasurementTargetController
    from ui.tabs.tab_measure import TabMeasure
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    s.set("custom_output_path", str(tmp_path))
    fm = FileManager(s)
    run = Project.create(tmp_path / "P", "P").current_run()
    run.ensure_dir()
    fm.set_target_name("P")
    t = TabMeasure(ArgyllRunner(s), s)
    t.set_target_controller(MeasurementTargetController(fm))
    t._session_live = True
    t.asked = []
    t._ask_too_bright = lambda: t.asked.append(t._too_bright_found)
    yield t, run
    t._session_live = False
    t.deleteLater()


def strip(n0, y):
    return {"strip": "A", "patches": [
        {"loc": f"A{n0 + i}", "xyz": [y * .96, y, y * .82]} for i in (1, 2)]}


def test_the_engines_events_reach_the_check(real, tmp_path, qtbot,
                                            monkeypatch):
    from PyQt6.QtWidgets import QDialog, QMessageBox
    t, _run = real
    behind = []                  # what counts while the calibration's window is up

    def window(_dlg):
        behind.append(dict(t._too_bright_read))
        return 0
    monkeypatch.setattr(QDialog, "exec", window)
    monkeypatch.setattr(QMessageBox, "exec", window)
    p = write(tmp_path / "a.ti3",
              [(WHITE, paper)] * 2 + [(WHITE, times(paper, 1.5))] * 2)
    m = t._manager
    for signal, args in ((m.calibration_done, ()),
                         (m.calibration_request_result, ("done", False, "", False))):
        t._reset_too_bright()
        t.asked.clear()
        t._too_bright_strip(strip(0, 88.0))        # read before it
        t._too_bright_strip(strip(2, 132.0))
        t._look_for_too_bright(str(p))
        assert not t._too_bright_found             # good ones among them
        signal.emit(*args)
        assert not t._too_bright_read, signal
    assert behind and not any(behind)
    m.strip_measured.emit(strip(2, 132.0))
    m.readings_saved.emit(str(p), 4)
    assert t._too_bright_found.locs == ("A3", "A4")
    qtbot.waitUntil(lambda: bool(t.asked), timeout=5000)


def test_the_engines_own_words_for_a_calibration(real, monkeypatch):
    """The lines the reading helper prints. The first calibration, also a dual
    scan's, and the automatic retry after a failed one end in cal_done; one
    asked for with K ends in cal_result, once for every try."""
    import json

    from PyQt6.QtWidgets import QDialog, QMessageBox
    t, _run = real
    monkeypatch.setattr(QDialog, "exec", lambda _d: 0)
    monkeypatch.setattr(QMessageBox, "exec", lambda _d: 0)
    m = t._manager
    m._engine_active = True
    monkeypatch.setattr(m, "send_command", lambda *_a, **_k: None)
    monkeypatch.setattr(t, "_show_requested_calibration_failed",
                        lambda *_a: None)

    def says(**ev):
        t._too_bright_read, t._too_bright_state = {"A1": 132.0}, "asked"
        m._handle_engine_line(json.dumps(ev), lambda _s: None)
        return not t._too_bright_read and not t._too_bright_state
    assert says(event="cal_done")
    assert not says(event="error", kind="cal_failed", detail="x")
    assert says(event="cal_done")                       # the retry worked
    for result, damaged in (("cancelled", False), ("unavailable", False),
                            ("failed", True), ("cancelled", True)):
        assert not says(event="cal_result", result=result, damaged=damaged)
    assert says(event="cal_result", result="done", prompted=True)


def test_single_patches_and_whole_sheets_are_connected(real):
    t, _run = real
    t._manager.patch_measured.emit({"loc": "B7", "xyz": [1, 99.5, 1]})
    t._manager.chart_measured.emit(strip(0, 99.0))
    assert t._too_bright_read == {"B7": 99.5, "A1": 99.0, "A2": 99.0}


def test_a_waiting_question_comes_when_a_window_closes(real, qtbot):
    t, _run = real
    t._release_held_strip_move()
    qtbot.wait(30)
    assert not t.asked
    t._too_bright_found = "waiting"
    t._release_held_strip_move()
    qtbot.waitUntil(lambda: t.asked == ["waiting"], timeout=5000)


def test_start_forgets_the_last_measurement(real, monkeypatch):
    """The reset stands where the session begins, before the engine runs."""
    import inspect
    import textwrap

    from ui.tabs import tab_measure
    t, _run = real

    class Reached(Exception):
        pass

    def stop():
        raise Reached
    monkeypatch.setattr(t, "_say_short_patches", stop)
    src = inspect.getsource(type(t)._on_start)
    body = src[src.index("        self._session_live = True\n"):]
    body = body[:body.index("self._say_short_patches()")] + "self._say_short_patches()\n"
    t._too_bright_state, t._too_bright_read = "kept", {"A1": 132.0}
    with pytest.raises(Reached):
        exec(textwrap.dedent(body), {**vars(tab_measure), "self": t})
    assert t._too_bright_state == "" and t._too_bright_read == {}


@pytest.mark.parametrize("mode, ticked, said", [
    ("manual", True, True), ("manual", False, False), ("guided", True, False)])
def test_the_live_question_says_how_to_get_a_calibration(
        real, monkeypatch, mode, ticked, said):
    from PyQt6.QtWidgets import QLabel
    t, _run = real
    t._switch_mode(mode)
    t._m_nocal_cb.setChecked(ticked)
    seen = []
    monkeypatch.setattr(t, "_exec_measurement_window", lambda d: seen.append(
        " ".join(x.text() for x in d.findChildren(QLabel))))
    t._too_bright_window(T.TooBright(2, 132.0, 133.0))
    assert (SKIP in seen[0]) is said
    assert ("The new measurement begins with a white tile calibration." in seen[0]) is not said


def test_a_filed_verification_calls_the_note(real, tmp_path, monkeypatch):
    t, run = real
    said = []
    monkeypatch.setattr(t, "_say_verification_too_bright", said.append)
    monkeypatch.setattr(t, "_ask_how_printed", lambda *_a: None)
    monkeypatch.setattr(t, "_say_on_screen", lambda *_a: None)
    from PyQt6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "exec", lambda _b: 0)
    v = run.dir / "verifications"
    ti3 = write(v / "P-verify.ti3", chart(times(paper, 1.5)))
    (v / "P-verify.ti2").write_text("CTI2\n", encoding="utf-8")
    t._ti1_path = v / "P-verify.ti2"
    t._finalize_verification(ti3)
    assert len(said) == 1 and Path(said[0]).is_file()


def test_the_build_tab_asks_the_measure_tab_about_skipping():
    import inspect

    from ui.main_window import MainWindow
    src = "".join(inspect.getsource(MainWindow).split())
    assert ("self._tab_profile.skips_first_calibration=("
            "self._tab_measure.skips_first_calibration)") in src


def test_an_answered_ending_is_known(real, monkeypatch):
    t, _run = real
    monkeypatch.setattr(t._manager, "send_save_partial_and_quit", lambda: None)
    t._end_session(None)
    assert not t._ending_chosen
    t._end_session("save")
    assert t._ending_chosen
    t._reset_too_bright()
    assert not t._ending_chosen
