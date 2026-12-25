"""4.3.129, section 27 D of docs/design/i1pro2_dual_scan.md: the wrong strip question has a switch
of its own, on by default, and asks only when another strip fits CLEARLY better.

Until 4.3.128 ArgyllCMS's -S turned it off together with the unexpected colour question, and -S is
ticked by default, so nearly nobody was ever asked. The rule's limits come from 981 real prints of
RGB charts (numbers in chromiq_chartread.c, `cq_other_strip_fits`); here the helper itself is
driven on a made-up chart whose readings are placed on both sides of each limit.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent / "helpers"))
import strip_nine_fixture as nine  # noqa: E402
from replay_tools import HELPER, ReplaySession  # noqa: E402

from tests.test_measure_settings import _real_tab  # noqa: E402
from tests.test_r1_a_strip_is_filed_with_its_own_rows_direction import (  # noqa: E402
    _quit, _swipe)
from tests.test_ruler_session import _args  # noqa: E402

needs_helper = pytest.mark.skipif(not HELPER.exists(), reason="chromiq-chartread helper not built")


def _chart(tmp_path, lean, *, shuffled, accurate=False):
    """The strip-nine chart; strip 9 reads *lean* of the way from its own colours to those of
    strip 13 turned round, so the other strip's score is (1 - lean) / lean of its own."""
    base = tmp_path / "chart"
    ti2 = nine.write_chart(base)
    extra = 'RANDOM_START "7"\n' if shuffled else ""
    if accurate:
        extra += 'KEYWORD "ACCURATE_EXPECTED_VALUES"\nACCURATE_EXPECTED_VALUES "true"\n'
    s = ti2.read_text(encoding="latin-1")
    ti2.write_text(s.replace("CHART_ID", extra + "CHART_ID", 1), encoding="latin-1")
    d = nine.design()
    rows = [f"PATCHES {nine.PER}"]
    for strip in range(1, nine.STRIPS + 1):
        rows.append(f"STRIP {strip}")
        vals = d[strip]
        if strip == nine.SICK_ROW:
            vals = [nine.lab_to_xyz(tuple(a + lean * (b - a) for a, b in zip(nine.xyz_to_lab(p),
                                                                           nine.xyz_to_lab(q))))
                    for p, q in zip(d[9], reversed(d[13]))]
        rows += [f"{x:.4f} {y:.4f} {z:.4f}" for x, y, z in vals]
    replay = tmp_path / "replay.txt"
    replay.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return base, replay


def _first(s, after):
    """the question asked about this swipe, or the reading that was filed without one"""
    end = time.time() + 10
    while time.time() < end:
        with s._lock:
            for e in s.events[after:]:
                if e.get("event") in ("strip_warning", "strip_read"):
                    return e
        time.sleep(0.02)
    raise TimeoutError("neither a question nor a reading")


def _ask_about(tmp_path, args, *, lean=0.52, shuffled=True, strip="9", **swipe):
    base, replay = _chart(tmp_path, lean, shuffled=shuffled)
    with ReplaySession(base, replay, extra_args=args) as s:
        s.wait_event("strip_ready")
        i = _swipe(s, strip, **swipe)
        ev = _first(s, i)
        filed = ev
        while filed["event"] == "strip_warning":     # without -S the colour may be asked about too
            i = s.event_index()
            s.send(cmd="accept")
            filed = _first(s, i)
        _quit(s)
    return ev, filed


ON = ["-S", "--wrong-strip", "on"]


@needs_helper
@pytest.mark.parametrize("shuffled,lean,asked", [
    # 12 patches, shuffled: asked below (1 - 0.6 / sqrt(12)) = 0.827 of the own strip's score
    (True, 0.52, False), (True, 0.54, False), (True, 0.56, True), (True, 0.70, True),
    # fixed order: its strips can be nearly alike (these two are 17 apart), so never while the
    # own strip is less than 50 away; a really different one is in the next test
    (False, 0.52, False), (False, 0.60, False), (False, 0.80, False)])
def test_asked_only_when_another_strip_fits_clearly_better(tmp_path, shuffled, lean, asked):
    ev, filed = _ask_about(tmp_path, ON, lean=lean, shuffled=shuffled)
    assert (ev["event"] == "strip_warning") is asked
    if asked:
        assert (ev["kind"], ev["read"], ev["expected"]) == ("wrong_strip", "13", "9")
    # quiet or "use it anyway": strip 9 is filed as strip 9 and the way round it was read,
    # although strip 13 turned round fits better
    assert filed["strip"] == "9" and filed["reversed"] is False


@needs_helper
def test_a_wrong_strip_of_a_chart_in_fixed_order_is_asked_about(tmp_path):
    ev, _ = _ask_about(tmp_path, ON, lean=0.0, shuffled=False, strip="2", **{"as": "9"})
    assert (ev["event"], ev["read"], ev["expected"]) == ("strip_warning", "9", "2")


@needs_helper
def test_a_strip_filed_without_a_question_keeps_its_own_direction_backwards_too(tmp_path):
    _ev, filed = _ask_about(tmp_path, ON, reversed=True)
    assert filed["reversed"] is True


@needs_helper
@pytest.mark.parametrize("lean,asked", [(0.57, False), (0.61, True)])
def test_expected_values_that_are_accurate_need_no_distance(tmp_path, lean, asked):
    """A chart made from the printer's own profile: 0.7 of the own strip's score alone decides."""
    base, replay = _chart(tmp_path, lean, shuffled=False, accurate=True)
    with ReplaySession(base, replay, extra_args=ON) as s:
        s.wait_event("strip_ready")
        assert (_first(s, _swipe(s, "9"))["event"] == "strip_warning") is asked
        s.send(cmd="quit")
        s.proc.kill()


@needs_helper
@pytest.mark.parametrize("backwards", [False, True])
def test_every_planted_wrong_strip_is_caught(tmp_path, backwards):
    """With the box as it comes (-S given, the check on): each strip swiped where its neighbour
    was asked for."""
    base, replay = _chart(tmp_path, 0.0, shuffled=True)
    with ReplaySession(base, replay, extra_args=ON) as s:
        s.wait_event("strip_ready")
        for strip in range(2, nine.STRIPS + 1):
            i = _swipe(s, str(strip), **{"as": str(strip - 1), "reversed": backwards})
            ev = _first(s, i)
            assert ev["event"] == "strip_warning", (strip, ev.get("corr"), ev.get("expected_corr"))
            assert (ev["kind"], ev["read"]) == ("wrong_strip", str(strip - 1))
            i = s.event_index()
            s.send(cmd="retry")
            s.wait_event("strip_ready", after=i)
        # and a strip read where it belongs brings no question at all
        for strip in range(1, nine.STRIPS + 1):
            assert _first(s, _swipe(s, str(strip), reversed=backwards))["event"] == "strip_read"
        _quit(s)


@needs_helper
@pytest.mark.parametrize("args,asked", [
    (["-S", "--wrong-strip", "off"], False), (["--wrong-strip", "off"], False), (ON, True),
    (["--wrong-strip", "on"], True),
    (["-S"], False), ([], True)])            # the switch not given: -S decides, as before
def test_the_switch_and_minus_s_are_two_things(tmp_path, args, asked):
    ev, _ = _ask_about(tmp_path, args, lean=0.0, strip="4", **{"as": "3"})
    wrong = ev["event"] == "strip_warning" and ev["kind"] == "wrong_strip"
    assert wrong is asked


# ---- the app ---------------------------------------------------------------------------------

def _app_args(qapp, tmp_path, monkeypatch, caps, **fields):
    from workflow.measure_manager import MeasureParams
    orig = MeasureParams.__init__

    def init(self, *a, **k):
        orig(self, *a, **k)
        for name, v in fields.items():
            setattr(self, name, v)
    monkeypatch.setattr(MeasureParams, "__init__", init)
    return _args(qapp, tmp_path, monkeypatch, ruler=False, caps=caps)


@pytest.mark.parametrize("check", [True, False])
@pytest.mark.parametrize("suppress", [True, False])
def test_both_boxes_reach_the_reader(qapp, tmp_path, monkeypatch, check, suppress):
    a = _app_args(qapp, tmp_path, monkeypatch, {"wrong_strip_switch"}, wrong_strip_check=check,
                  suppress_warnings=suppress)
    assert a[a.index("--wrong-strip") + 1] == ("on" if check else "off")
    assert ("-S" in a) is suppress


def test_a_helper_that_does_not_know_the_switch_is_not_given_it(qapp, tmp_path, monkeypatch):
    assert "--wrong-strip" not in _app_args(qapp, tmp_path, monkeypatch, set())


def test_original_chartread_is_never_given_the_switch():
    from workflow.measure_manager import MeasureManager, MeasureParams
    p = MeasureParams(ti1_path=Path("/x/chart.ti1"), wrong_strip_check=True)
    args = MeasureManager._build_args(MeasureManager.__new__(MeasureManager), p)
    assert "-S" in args and not any("wrong" in x for x in args)


def test_the_bundled_helper_knows_it():
    from workflow.chartread_engine import helper_caps
    if not HELPER.exists():
        pytest.skip("no helper")
    assert "wrong_strip_switch" in helper_caps(HELPER)


def test_on_by_default_whatever_was_chosen_for_minus_s(qapp):
    from core.settings import DEFAULTS
    assert DEFAULTS["measure_wrong_strip_check"] is True
    tab = _real_tab(qapp)
    for chosen in (True, False):
        tab._settings.set("measure_suppress_warnings", chosen)
        tab._settings.set("manual2_chartread_suppress", chosen)
        tab._restore_defaults()
        for g in (tab._collect_guided, tab._collect_manual):
            p = g()
            assert p.wrong_strip_check is True and p.suppress_warnings is chosen


def test_guided_and_manual_follow_each_other_and_the_default_is_kept(qapp):
    tab = _real_tab(qapp)
    tab._m_wrong_strip_cb.setChecked(False)
    assert tab._wrong_strip_cb.isChecked() is False
    tab._on_save_defaults()
    tab._wrong_strip_cb.setChecked(True)
    assert tab._m_wrong_strip_cb.isChecked() is True
    tab._restore_defaults()
    assert (tab._wrong_strip_cb.isChecked(), tab._m_wrong_strip_cb.isChecked()) == (False, False)
    # the box beside it is not touched by any of this
    assert tab._suppress_cb.isChecked() is True


def test_a_preset_keeps_it_and_an_older_one_has_it_on(qapp):
    tab = _real_tab(qapp)
    tab._m_wrong_strip_cb.setChecked(False)
    data = tab._m_collect_preset_data()
    assert data["wrong_strip"] is False
    tab._m_wrong_strip_cb.setChecked(True)
    tab._m_apply_preset_data(data)
    assert tab._m_wrong_strip_cb.isChecked() is False
    del data["wrong_strip"]
    tab._m_apply_preset_data(data)
    assert tab._m_wrong_strip_cb.isChecked() is True


@pytest.mark.parametrize("default", [True, False])
def test_a_target_from_before_opens_on_the_default_not_on_the_last_targets_choice(qapp, default):
    from workflow.measure_settings import apply, snapshot
    tab = _real_tab(qapp)
    tab._settings.set("measure_wrong_strip_check", default)
    tab._wrong_strip_cb.setChecked(not default)
    old = {k: v for k, v in snapshot(tab).items() if not k.startswith("wrong_strip")}
    old["suppress_warnings"] = old["suppress_warnings_guided"] = {"enabled": True, "value": False}
    assert apply(tab, old) == []
    assert tab._wrong_strip_cb.isChecked() is default
    assert tab._m_wrong_strip_cb.isChecked() is default
    assert tab._suppress_cb.isChecked() is False
    # and a target that has its own answer keeps it
    own = dict(old, wrong_strip_check={"enabled": True, "value": not default})
    apply(tab, own)
    assert tab._wrong_strip_cb.isChecked() is (not default)


def test_it_has_no_meaning_for_a_cr30_and_is_grey_there(qapp, monkeypatch):
    tab = _real_tab(qapp)
    monkeypatch.setattr(tab, "_chart_is_cr30", lambda: True)
    tab._apply_cr30_dead_options()
    for cb in (tab._wrong_strip_cb, tab._m_wrong_strip_cb):
        assert not cb.isEnabled() and cb.isChecked() and cb.toolTip()
    monkeypatch.setattr(tab, "_chart_is_cr30", lambda: False)
    tab._apply_cr30_dead_options()
    assert tab._wrong_strip_cb.isEnabled() and not tab._wrong_strip_cb.toolTip()


def test_the_helps_say_what_each_box_does():
    from ui.tabs.tab_measure import (suppress_warnings_help, suppress_warnings_label,
                                     wrong_strip_check_help, wrong_strip_check_label)
    a, b = suppress_warnings_help(), wrong_strip_check_help()
    assert wrong_strip_check_label() in a and suppress_warnings_label() in b
    assert "switched off both" in a and "Your" not in wrong_strip_check_label()
    # the original chartread has one switch for the two, said in both
    assert "both off" in a and "both off" in b
    assert "clearly better" in b and "strip letter" in b
    assert "{" not in a + b
