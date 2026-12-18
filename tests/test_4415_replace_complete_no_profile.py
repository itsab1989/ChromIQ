"""§5's finished-measurement window comes in two variants (Basti, 2026-12-18).

M-REPLACE-COMPLETE said "this run's profile was built from that measurement"
for EVERY finished measurement; on 18 Dec it was seen on screen on a run that
had no profile at all. Basti approved "Two variants": a run whose profile was
built from the measurement keeps M-REPLACE-COMPLETE word for word, and a run
without one gets M-REPLACE-COMPLETE-NO-PROFILE, the same window without the
profile sentences.

"Built from that measurement" is not a new notion: it is the run's built
profile (`chart_integrity._profile_exists`, what §4's ChartCost reports as
``has_profile``), asked of the run the measurement belongs to.
"""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from workflow import measurement_messages as M
from workflow.chart_integrity import profile_built_from_measurement
from workflow.measurement_state import Ti3State


def _run(tmp_path: Path, profile: "str | None") -> Path:
    """A project run ``proj/runs/run1/`` with a finished measurement, and the
    profile file *profile* beside it (or none). Returns the ``.ti3``."""
    run = tmp_path / "proj" / "runs" / "run1"
    run.mkdir(parents=True)
    ti3 = run / "proj.ti3"
    ti3.write_text("CTI3\n", encoding="utf-8")
    if profile:
        (run / profile).write_bytes(b"icc")
    return ti3


def _complete(a: int) -> SimpleNamespace:
    return SimpleNamespace(state=Ti3State.COMPLETE, expected=a, held=a,
                           patches_read=a, claimed=None)


def _window(ti3: Path, a: int = 224) -> "tuple[str, str]":
    from ui.tabs.tab_measure import TabMeasure
    # The COMPLETE branch reads nothing from the tab, only the facts and the file.
    return TabMeasure._replace_message(None, _complete(a), ti3)


# ---- which run has a profile built from its measurement --------------------
@pytest.mark.parametrize("profile, expected", [
    (None, False),
    ("proj.icc", True),
    ("proj.icm", True),          # colprof's spelling on Windows (issue #210)
    ("merged.icc", True),        # a refinement merge is the run's profile too
])
def test_a_run_has_a_profile_when_its_built_profile_is_there(
        tmp_path, profile, expected):
    assert profile_built_from_measurement(_run(tmp_path, profile)) is expected


def test_a_dated_verification_was_never_built_into_a_profile(tmp_path):
    ti3 = _run(tmp_path, "proj.icc")
    dated = ti3.parent / "verifications" / "2026-12-18"
    dated.mkdir(parents=True)
    vti3 = dated / "proj-verify.ti3"
    vti3.write_text("CTI3\n", encoding="utf-8")
    assert profile_built_from_measurement(vti3) is False


def test_a_calibration_is_not_a_profile(tmp_path):
    cal = tmp_path / "proj" / "cal"
    cal.mkdir(parents=True)
    (cal / "proj-cal.icc").write_bytes(b"icc")
    ti3 = cal / "proj-cal.ti3"
    ti3.write_text("CTI3\n", encoding="utf-8")
    assert profile_built_from_measurement(ti3) is False


def test_a_chart_outside_a_project_looks_beside_its_measurement(tmp_path):
    ti3 = tmp_path / "loose.ti3"
    ti3.write_text("CTI3\n", encoding="utf-8")
    assert profile_built_from_measurement(ti3) is False
    (tmp_path / "loose.icc").write_bytes(b"icc")
    assert profile_built_from_measurement(ti3) is True


def test_a_vanished_folder_answers_no_and_does_not_raise(tmp_path):
    assert profile_built_from_measurement(
        tmp_path / "gone" / "runs" / "run1" / "gone.ti3") is False


# ---- the window shows the right variant --------------------------------------
def test_a_run_without_a_profile_gets_the_text_without_the_profile(tmp_path):
    ti3 = _run(tmp_path, None)
    title, body = _window(ti3)
    want = M.M_REPLACE_COMPLETE_NO_PROFILE.render(a=224, path=str(ti3))
    assert (title, body) == want
    # the path is the test's own folder, whose name may hold any word
    assert "profile" not in body.replace(str(ti3), "").lower()
    assert "All 224 patches have been read." in body
    assert str(ti3) in body


def test_a_run_with_a_profile_keeps_the_text_as_it_was(tmp_path):
    ti3 = _run(tmp_path, "proj.icc")
    title, body = _window(ti3)
    assert (title, body) == M.M_REPLACE_COMPLETE.render(a=224, path=str(ti3))
    assert "this run's profile was built from that measurement" in body


@pytest.mark.parametrize("a, opening", [
    (1, "The chart's one patch has been read.\n\n"),
    (2, "Both of the chart's patches have been read.\n\n"),
    (3, "All 3 patches have been read.\n\n"),
])
def test_one_and_two_patches_are_sentences_of_their_own(tmp_path, a, opening):
    ti3 = _run(tmp_path, None)
    _title, body = _window(ti3, a=a)
    assert body.startswith(opening)
    assert "profile" not in body.replace(str(ti3), "").lower()


def test_the_new_text_is_proposed_and_shown_and_has_no_em_dash():
    msg = M.M_REPLACE_COMPLETE_NO_PROFILE
    assert msg.id == "M-REPLACE-COMPLETE-NO-PROFILE"
    assert M.CATALOGUE[msg.id] is msg
    assert msg.approved is False          # awaiting review, and still shown
    assert msg.title == M.M_REPLACE_COMPLETE.title
    for text in (msg.title, msg.body, msg.body_one, msg.body_two):
        assert "\u2014" not in text
    # it promises the same as the window it varies: where the file goes, and
    # that Refine / resume is left alone
    for text in (msg.body, msg.body_one, msg.body_two):
        assert "“old” folder and nothing is deleted." in text
        assert "Refine / resume is left exactly as you set it" in text
