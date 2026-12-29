"""2026-12-29 (docs/design/i1pro2_dual_scan.md section 31): the way out the app names for a strip
kept with M0 only: Continue Measurement with "Patch-by-patch mode (-p)", every patch of the strip
once by hand. At the end the strip has M0, M1 and M2, the same as when it is read as a strip.

* the REAL reading program with its replay instrument, built for this test with
  ``CQ_REPLAY_DUAL_SPOTS`` (a press on a patch gives its lamp and its UV reading, made-up
  spectra; the shipped program is compiled without it);
* the same chart loop through the REAL i1Pro 2 driver on a fake USB layer, for the part the
  replay replaces (the lamp and the UV request of one patch, ``cq_dd_spot``).

No instrument.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time

import numpy as np
import pytest

import tests.helpers.replay_tools as rt
from tests.test_4435_strip_not_lined_up import CR, _refused
from tests.test_i1pro2_dual_scan_engine import (_chart, _dual_args, _spectra, _strip_of,
                                                _swipe, needs_helper)
from workflow import i1pro3_conditions as C
from workflow.dual_scan import storage

pytestmark = pytest.mark.skipif(sys.platform == "win32",
                                reason="the test builds of the helper are built on macOS and Linux")
ALL = [("M0", True), ("M1", True), ("M2", True)]


def _build(factory, target):
    from tests._native_build_cache import build_target
    return build_target(CR, target, scratch=factory.mktemp(target))


@pytest.fixture(scope="module")
def spots(tmp_path_factory):
    return _build(tmp_path_factory, "chartread_replay_dual_spots")


@pytest.fixture(scope="module")
def wire(tmp_path_factory):
    return _build(tmp_path_factory, "spot_session_wire_test")


def _press(s, n, *, first=None, fault=None):
    """*n* patches by hand, one after the other, from *first* on. Their places."""
    out = []
    s.wait_event("spot_ready")
    if first:
        i = s.event_index()
        s.send(cmd="goto", patch=first)
        assert s.wait_event("spot_ready", after=i)["loc"] == first
    for _ in range(n):
        i = s.event_index()
        if fault:
            s.send(cmd="swipe", fault=fault)
        s.send(cmd="read")
        out.append(s.wait_event("patch_read", after=i)["loc"])
        s.wait_event("spot_ready", after=i)
    return out


def _stop(s):
    i = s.event_index()
    s.send(cmd="done")
    s.wait_event("done", timeout=8, after=i)
    s.finish()


def _with_b_kept_as_m0(folder, monkeypatch):
    """Strip A read, strip B refused twice and kept with M0 only, stopped."""
    monkeypatch.setenv("CHROMIQ_REPLAY_INSTRUMENT", "i1pro2")
    folder.mkdir()
    base, rp, truth, steps = _chart(folder)
    cdir = folder / "conditions"
    cdir.mkdir()
    with rt.ReplaySession(base, rp, extra_args=_dual_args(cdir)) as s:
        _swipe(s)
        _refused(s)
        s.send(cmd="retry")
        i = _refused(s)
        s.send(cmd="keep_m0")
        s.wait_event("dual_strip_m0", after=i)
        s.wait_event("strip_ready", after=i)
        _stop(s)
    main = base.with_suffix(".ti3")
    assert C.strips_of(C.m0_only_locs(main)) == ["B"]
    return base, rp, truth, steps, cdir, main


def _the_apps_record(main, strips):
    """The pass record as the app writes it for this measurement: strip A with both passes,
    strip B kept with M0 only. A patch read by hand is not in it (it has no passes)."""
    from core.file_manager import Run
    from workflow.dual_scan.record import PassRecord
    rec = PassRecord(strips)
    rec.choose("M1")
    rec.helper_strip("A", True)
    rec.helper_lamp_only("B", "uv_pass_not_lined_up")
    rec.save(Run.dual_pass_record(main))


def _three(main):
    """{condition: {place: spectrum}} of the measurement, complete or partial."""
    out = {"M0": _spectra(main)}
    for c in ("M1", "M2"):
        # the complete file first: the partial one of an earlier step stays beside it for a while
        whole = C.condition_file(main, c)
        p = whole if whole is not None else C.partial_sibling_path(main, c)
        out[c] = _spectra(p)
    return out


def _one_file_of_the_pair_is_not_enough(main):
    """Review 5, planted fault S2: strip B is due as long as one of M1 and M2 is missing."""
    for c in ("M1", "M2"):
        p = C.condition_file(main, c)
        away = p.with_suffix(".away")
        p.rename(away)
        assert storage.strips_without_second_pass(main) == ["B"], c
        assert storage.build_from_preset(main)[0] == "M0", c
        away.rename(p)
    assert storage.strips_without_second_pass(main) == []


def _files_out_of_step_are_not_taken(main):
    """Review 5, planted fault S4: M1 / M2 that belong to other readings are never used, by
    their name or by the readings they name inside."""
    def only_m0(what):
        assert [c.usable for c in C.choices_for(main)] == [True, False, False], what
        assert C.condition_file(main, "M1") is None and C.condition_file(main, "M2") is None, what
        assert storage.build_from_preset(main)[0] == "M0", what
        assert storage.strips_without_second_pass(main) == ["B"], what
    text = main.read_text(encoding="latin-1")
    pair = [C.condition_file(main, c) for c in ("M1", "M2")]
    # one value of the measurement corrected by hand: the files are those of the readings before
    head, data = text.split("BEGIN_DATA\n", 1)
    row, rest = data.split("\n", 1)
    cells = row.rstrip().split(" ")
    cells[-1] = f"{float(cells[-1]) + 1:.6f}"
    main.write_text(head + "BEGIN_DATA\n" + " ".join(cells) + " \n" + rest,
                    encoding="latin-1")
    only_m0("a corrected value")
    # ... also when somebody gives them the name the new readings ask for
    named = [C.sibling_path(main, c) for c in ("M1", "M2")]
    for old, new in zip(pair, named):
        assert old != new
        new.write_text(old.read_text(encoding="latin-1"), encoding="latin-1")
    only_m0("the right name, the readings of another file inside")
    for p in named:
        p.unlink()
    main.write_text(text, encoding="latin-1")
    assert [(c.cond, c.usable) for c in C.choices_for(main)] == ALL


@needs_helper
def test_the_strip_ends_with_all_three_as_when_it_is_read_as_a_strip(
        tmp_path, monkeypatch, spots):
    base, rp, truth, steps, cdir, main = _with_b_kept_as_m0(tmp_path / "hand", monkeypatch)
    letters = C.strips_of(sorted(truth))
    _the_apps_record(main, ["A", "B"])
    assert storage.build_from_preset(main)[0] == "M0"
    by_patch = ["-r", "-p"] + _dual_args(cdir)
    half = steps // 2
    with monkeypatch.context() as m:
        m.setattr(rt, "HELPER", spots)
        # stopped in the middle of the strip ...
        with rt.ReplaySession(base, rp, extra_args=by_patch) as s:
            assert _press(s, half, first="B1") == [f"B{k}" for k in range(1, half + 1)]
            _stop(s)
        assert not [e for e in s.events if e.get("event") == "conditions" and not e["active"]]
        assert sorted(C.m0_only_locs(main)) == sorted(f"B{k}" for k in range(half + 1, steps + 1))
        got = _three(main)
        assert set(got["M1"]) == set(got["M2"]) == {f"A{k}" for k in range(1, steps + 1)} | {
            f"B{k}" for k in range(1, half + 1)}
        assert [c.usable for c in C.choices_for(main)] == [True, False, False]
        # Build Profile still starts at M0 and names the strip
        cond, why = storage.build_from_preset(main)
        assert cond == "M0" and "strip B" in why, why
        # ... and continued
        with rt.ReplaySession(base, rp, extra_args=by_patch) as s:
            _press(s, steps - half, first=f"B{half + 1}")
            _stop(s)
    assert [(c.cond, c.usable) for c in C.choices_for(main)] == ALL
    assert not C.m0_only_locs(main)
    assert storage.read_dual_record(main).dual
    # ... and Build Profile now starts at the condition chosen in the Measure tab (found on
    # screen, 2026-12-29: it stayed at M0 and named strip B as missing)
    assert storage.build_from_preset(main) == ("M1", "")
    # the app records the measurement's own condition when a session ends; without it the two
    # files are left out before the rules below are reached
    from workflow import measurement_condition as MC
    MC.record_condition(main, "M0", MC.SOURCE_INSTRUMENT_DEFAULT)
    _one_file_of_the_pair_is_not_enough(main)
    _files_out_of_step_are_not_taken(main)
    _the_apps_record(main, ["A", "B", "C"])
    assert storage.strips_without_second_pass(main) == ["C"]      # a strip never read stays due
    assert storage.build_from_preset(main)[0] == "M0"
    got = _three(main)
    # the same strips read as strips, in a second folder
    folder = tmp_path / "strip"
    folder.mkdir()
    base2, rp2, truth2, _ = _chart(folder)
    cdir2 = folder / "conditions"
    cdir2.mkdir()
    with rt.ReplaySession(base2, rp2, extra_args=_dual_args(cdir2)) as s:
        _swipe(s)
        _swipe(s)
        _stop(s)
    want = _three(base2.with_suffix(".ti3"))
    for ix, c in enumerate(("M0", "M1", "M2")):
        assert set(got[c]) == set(want[c]) and {_strip_of(k) for k in got[c]} == set(letters[:2])
        for loc, v in got[c].items():
            np.testing.assert_allclose(v, truth[_strip_of(loc)][ix][int(loc[1:]) - 1], atol=1e-5,
                                       err_msg=f"{c} {loc}")
            np.testing.assert_allclose(v, want[c][loc], atol=1e-6, err_msg=f"{c} {loc}")


@needs_helper
def test_a_refused_patch_changes_nothing_and_is_read_again(tmp_path, monkeypatch, spots):
    base, rp, truth, steps, cdir, main = _with_b_kept_as_m0(tmp_path / "c", monkeypatch)
    monkeypatch.setattr(rt, "HELPER", spots)
    with rt.ReplaySession(base, rp, extra_args=["-r", "-p"] + _dual_args(cdir)) as s:
        _press(s, 1, first="B1")
        i = s.event_index()
        s.send(cmd="swipe", fault="misread")
        s.send(cmd="read")
        assert s.wait_event("error", after=i)["kind"] == "misread"
        i = s.event_index()
        s.send(cmd="retry")
        assert s.wait_event("spot_ready", after=i)["loc"] == "B2"
        _press(s, 1)
        _stop(s)
    assert sorted(C.m0_only_locs(main)) == sorted(f"B{k}" for k in range(3, steps + 1))


@needs_helper
def test_the_real_driver_files_a_patchs_m1_and_m2_too(tmp_path, monkeypatch, wire):
    """The chart's patch loop through the i1Pro 2 driver on the fake USB layer: the lamp
    reading, the UV reading, M1 and M2 worked out, filed, and written beside strip A's."""
    base, _rp, truth, steps, cdir, main = _with_b_kept_as_m0(tmp_path / "w", monkeypatch)
    before = _three(main)
    cache = tmp_path / "cache"
    cache.mkdir()
    env = dict(os.environ)
    env.pop("CHROMIQ_REPLAY_INSTRUMENT", None)
    p = subprocess.Popen([str(wire), str(cache), "--", "--json", "-r", "-p", *_dual_args(cdir), str(base)],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                         text=True, encoding="utf-8", cwd=base.parent, env=env)
    events = []

    def _read():
        for ln in p.stdout:
            if ln.startswith("{"):
                try:
                    events.append(json.loads(ln))
                except ValueError:
                    pass
    t = threading.Thread(target=_read, daemon=True)
    t.start()

    def send(**kw):
        p.stdin.write(json.dumps(kw) + "\n")
        p.stdin.flush()

    seen, todo, went = 0, 3, False
    end = time.monotonic() + 120
    while p.poll() is None and time.monotonic() < end:
        new = events[seen:]
        seen += len(new)
        for e in new:
            k = e.get("event")
            if k == "cal_required":
                send(cmd="ok")
            elif k == "spot_ready":
                if not went:
                    went = True
                    send(cmd="goto", patch="B1")
                elif todo:
                    assert e["loc"] == f"B{4 - todo}", e
                    todo -= 1
                    send(cmd="read")
                else:
                    send(cmd="done")
            elif k == "unread_confirm":
                send(cmd="yes")
        time.sleep(0.02)
    if p.poll() is None:
        p.kill()
        p.wait(10)
        pytest.fail(f"did not end: {events[-6:]}")
    t.join(5)
    spots_ok = [e for e in events if e.get("event") == "dual_pass_result"]
    assert len(spots_ok) == 3 and all(e["ok"] and e["what"] == "spot" for e in spots_ok), spots_ok
    assert not [e for e in events if e.get("event") == "conditions" and not e["active"]]
    after = _three(main)
    for c in ("M1", "M2"):
        assert set(after[c]) - set(before[c]) == {"B1", "B2", "B3"}, c
        for loc, v in before[c].items():
            np.testing.assert_allclose(after[c][loc], v, atol=1e-6)
    assert len(C.m0_only_locs(main)) == steps - 3


def test_the_shipped_helper_is_built_without_it():
    cm = (CR / "CMakeLists.txt").read_text(encoding="utf-8")
    assert cm.count("CQ_REPLAY_DUAL_SPOTS)") == 1
    assert "target_compile_definitions(chartread_replay_dual_spots PRIVATE CQ_REPLAY_DUAL_SPOTS)" in cm
    assert "add_executable(chartread_replay_dual_spots EXCLUDE_FROM_ALL" in cm
