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
          scale=1.0, y=True, spectra=True, extra="", start=0) -> Path:
    """patches: [(device values, spectrum function)]"""
    names = ["SAMPLE_ID", "SAMPLE_LOC", *fields.split()]
    if y:
        names += ["XYZ_X", "XYZ_Y", "XYZ_Z"]
    if spectra:
        names += [f"SPEC_{w}" for w in NM]
    rows = []
    for i, (dev, f) in enumerate(patches):
        s = [f(w) * scale for w in NM]
        yy = sum(bump(w, 557, 42, 1) * v for w, v in zip(NM, s)) / sum(
            bump(w, 557, 42, 1) for w in NM)
        row = [str(i + 1), f'"A{i + 1 + start}"', *(f"{d:.4f}" for d in dev)]
        if y:
            row += [f"{yy * 0.96:.4f}", f"{yy:.4f}", f"{yy * 0.82:.4f}"]
        if spectra:
            row += [f"{v:.4f}" for v in s]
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
    "a single bare patch": chart(times(paper, 1.5), n=1),
    "no bare patch at all": [(RED, times(paper, 1.5))] * 5,
}


@pytest.mark.parametrize("name", SILENT)
def test_legitimately_bright_things_stay_silent(tmp_path, name):
    assert T.check_file(write(tmp_path / "a.ti3", SILENT[name])) is None


@pytest.mark.parametrize("kw", [
    dict(cls="DISPLAY"), dict(cls="INPUT"), dict(cls=""),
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


def test_an_average_of_kept_reads_is_kept(tmp_path):
    s = Settings()
    r1 = write(tmp_path / "reads" / "read1.ti3", chart(times(paper, 1.50)))
    avg = write(tmp_path / "x.ti3", chart(times(paper, 1.52)))
    assert T.question(avg, s) is not None
    T.remember(s, T.check_file(r1), kept=True)
    assert T.question(avg, s) is None


def test_the_conditions_of_one_reading_share_its_mark():
    m0 = {w: paper(w) for w in NM}
    m1 = {w: paper(w) + bump(w, 440, 20, 20) * (w < 560) for w in NM}
    assert T.mark_of("A1", m0) == T.mark_of("A1", m1)
    assert T.mark_of("A1", m0) != T.mark_of("A2", m0)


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
              "_say_verification_too_bright"):
        setattr(t, n, types.MethodType(getattr(TabMeasure, n), t))
    t._a_question_is_open = lambda: False
    t._too_bright_window = lambda f: (t.asked.append(f), t.answer)[1]
    t._on_stop = lambda: t.stopped.append(1)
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


def test_the_completion_window_comes_after_it(tab, tmp_path):
    """The last strip shows it: "All Strips Read" waits, and is not raised
    at all when the answer is Stop measuring."""
    p = write(tmp_path / "a.ti3", chart(times(paper, 1.5), n=2))

    def window(f):
        assert tab._pace_prompt_open
        tab._all_done_deferred = True
        return tab.answer
    tab._too_bright_window = window
    read(tab, p)
    assert tab.done == [1] and not tab._pace_prompt_open
    tab._too_bright_calibrated()
    tab.answer = "stop"
    read(tab, p)
    assert tab.done == [1] and tab.stopped == [1]


def test_a_verification_says_it_once_and_not_after_the_question(tab, tmp_path):
    p = write(tmp_path / "a.ti3", chart(times(paper, 1.5)))
    tab._say_verification_too_bright(p)
    tab._say_verification_too_bright(p)
    assert len(tab.said) == 1 and "132 %" in tab.said[0][1]
    q = write(tmp_path / "b.ti3", chart(times(paper, 1.4), n=2))
    read(tab, q)
    tab._say_verification_too_bright(q)
    assert len(tab.asked) == 1 and len(tab.said) == 1


# --- before a build ---------------------------------------------------------

@pytest.mark.parametrize("cal", [False, True])
def test_build_asks_once_and_builds_nothing_by_default(qapp, tmp_path, cal,
                                                       monkeypatch):
    from PyQt6.QtWidgets import QMessageBox, QWidget
    from ui.tabs.tab_profile import TabProfile
    p = write(tmp_path / "a.ti3", chart(times(paper, 1.5)))

    class Host(QWidget):
        ask = TabProfile._confirm_build_from_too_bright
    w = Host()
    w._settings, went = Settings(), []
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
    assert "{" not in seen[0]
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
