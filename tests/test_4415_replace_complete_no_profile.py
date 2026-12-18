"""§5's finished-measurement window comes in two variants (Basti, 2026-12-18).

M-REPLACE-COMPLETE said "this run's profile was built from that measurement"
for EVERY finished measurement; on 18 Dec it was seen on screen on a run that
had no profile at all. Basti approved "Two variants": a run whose profile was
built from the measurement keeps M-REPLACE-COMPLETE word for word, and a run
without one gets M-REPLACE-COMPLETE-NO-PROFILE, the same window without the
profile sentences.

"Built from that measurement" is not a new notion: it is the run's built
profile (`chart_integrity._profile_exists`, what §4's ChartCost reports as
``has_profile``), asked of the run the measurement belongs to, and it counts
only when it was made at or after the measurement's ``CREATED`` (independent
review, 2026-12-18: after a re-measure or a refinement the profile left in the
run was built from an earlier measurement). When a date cannot be read, the
profile counts, which is the text the window showed before.
"""
from __future__ import annotations

import struct
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.cgats_date import created_stamp

from workflow import measurement_messages as M
from workflow.chart_integrity import profile_built_from_measurement
from workflow.measurement_state import Ti3State


#: When the measurement was saved, local time (what chartread writes).
MEASURED = datetime(2026, 12, 18, 10, 0, 0)


def _utc(local: datetime) -> datetime:
    return local.astimezone(timezone.utc).replace(tzinfo=None)


def _icc(path: Path, built: "datetime | None") -> Path:
    """A minimal ICC file whose header says it was made at *built* (local
    time; written in UTC as ArgyllCMS writes it). None: a header with no date."""
    b = bytearray(132)
    struct.pack_into(">I", b, 0, 132)
    b[36:40] = b"acsp"
    if built is not None:
        u = _utc(built)
        struct.pack_into(">6H", b, 24, u.year, u.month, u.day,
                         u.hour, u.minute, u.second)
    path.write_bytes(bytes(b))
    return path


def _ti3(path: Path, created: "str | None") -> Path:
    head = f'CTI3\n\nCREATED "{created}"\n' if created is not None else "CTI3\n"
    path.write_text(head + "NUMBER_OF_SETS 1\nBEGIN_DATA\n1 0 0 0\nEND_DATA\n",
                    encoding="utf-8")
    return path


def _run(tmp_path: Path, profile: "str | None", *,
         built: "datetime | None" = MEASURED + timedelta(minutes=5),
         measured: "str | None" = created_stamp(MEASURED)) -> Path:
    """A project run ``proj/runs/run1/`` with a finished measurement saved at
    *measured*, and the profile file *profile* made at *built* beside it (or
    no profile). Returns the ``.ti3``."""
    run = tmp_path / "proj" / "runs" / "run1"
    run.mkdir(parents=True)
    ti3 = _ti3(run / "proj.ti3", measured)
    if profile:
        _icc(run / profile, built)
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
    vti3 = _ti3(dated / "proj-verify.ti3", created_stamp(MEASURED))
    assert profile_built_from_measurement(vti3) is False


def test_a_calibration_is_not_a_profile(tmp_path):
    cal = tmp_path / "proj" / "cal"
    cal.mkdir(parents=True)
    (cal / "proj-cal.icc").write_bytes(b"icc")
    ti3 = _ti3(cal / "proj-cal.ti3", created_stamp(MEASURED))
    assert profile_built_from_measurement(ti3) is False


def test_a_chart_outside_a_project_looks_beside_its_measurement(tmp_path):
    ti3 = _ti3(tmp_path / "loose.ti3", created_stamp(MEASURED))
    assert profile_built_from_measurement(ti3) is False
    _icc(tmp_path / "loose.icc", MEASURED + timedelta(minutes=1))
    assert profile_built_from_measurement(ti3) is True


def test_a_vanished_folder_answers_no_and_does_not_raise(tmp_path):
    assert profile_built_from_measurement(
        tmp_path / "gone" / "runs" / "run1" / "gone.ti3") is False


# ---- built from THIS measurement, not an earlier one ------------------------
def test_a_profile_built_after_the_measurement_counts(tmp_path):
    ti3 = _run(tmp_path, "proj.icc", built=MEASURED + timedelta(minutes=5))
    assert profile_built_from_measurement(ti3) is True
    assert "this run's profile was built" in _window(ti3)[1]


def test_a_profile_built_in_the_same_second_counts(tmp_path):
    ti3 = _run(tmp_path, "proj.icc", built=MEASURED)
    assert profile_built_from_measurement(ti3) is True


def test_a_re_measure_after_the_build_gets_the_text_without_a_profile(tmp_path):
    """Built, then measured again from scratch: the old .ti3 went to old/,
    the .icc stayed, and the new measurement is later than the profile."""
    ti3 = _run(tmp_path, "proj.icc", built=MEASURED)
    (ti3.parent / "old" / "2026-12-18_100000").mkdir(parents=True)
    ti3.rename(ti3.parent / "old" / "2026-12-18_100000" / ti3.name)
    _ti3(ti3, created_stamp(MEASURED + timedelta(hours=2)))
    assert profile_built_from_measurement(ti3) is False
    title, body = _window(ti3)
    assert (title, body) == M.M_REPLACE_COMPLETE_NO_PROFILE.render(
        a=224, path=str(ti3))


def test_a_refinement_after_the_build_gets_the_text_without_a_profile(tmp_path):
    """A resume or refinement after the build rewrites the .ti3, and chartread
    stamps CREATED again at that save: the profile is from the version before."""
    ti3 = _run(tmp_path, "proj.icc", built=MEASURED + timedelta(minutes=5))
    _ti3(ti3, created_stamp(MEASURED + timedelta(minutes=30)))     # refined
    assert profile_built_from_measurement(ti3) is False
    assert "profile" not in _window(ti3)[1].replace(str(ti3), "").lower()


def test_a_refined_measurement_built_again_counts_again(tmp_path):
    ti3 = _run(tmp_path, "proj.icc", built=MEASURED - timedelta(hours=1))
    assert profile_built_from_measurement(ti3) is False
    _icc(ti3.parent / "merged.icc", MEASURED + timedelta(minutes=2))
    assert profile_built_from_measurement(ti3) is True


@pytest.mark.parametrize("measured, built", [
    ("2026-12-18", MEASURED - timedelta(days=3)),  # an import dated without a time
    (None, MEASURED - timedelta(days=3)),          # no CREATED at all
    (created_stamp(MEASURED), None),               # a header with no date
])
def test_an_unreadable_date_keeps_the_text_as_it_was(tmp_path, measured, built):
    """Which mistake is smaller: wrongly saying the profile was built from it
    only adds a reminder to build again; wrongly leaving it out hides the one
    consequence the user would not think of. So the profile counts."""
    ti3 = _run(tmp_path, "proj.icc", built=built, measured=measured)
    assert profile_built_from_measurement(ti3) is True


@pytest.mark.skipif(not hasattr(time, "tzset"), reason="needs time.tzset")
@pytest.mark.parametrize("measured, built, counts", [
    # summer (CEST, UTC+2): the header is UTC, CREATED is local
    (datetime(2026, 7, 1, 14, 0, 0), datetime(2026, 7, 1, 14, 30, 0), True),
    (datetime(2026, 7, 1, 14, 0, 0), datetime(2026, 7, 1, 13, 30, 0), False),
    # winter (CET, UTC+1)
    (datetime(2026, 1, 9, 11, 0, 0), datetime(2026, 1, 9, 11, 0, 30), True),
    (datetime(2026, 1, 9, 11, 0, 0), datetime(2026, 1, 9, 10, 59, 0), False),
])
def test_the_two_clocks_are_compared_in_one_time_zone(
        monkeypatch, tmp_path, measured, built, counts):
    """The ICC header is UTC and CREATED is local: a profile built half an
    hour after the measurement is not "an hour and a half before" it."""
    monkeypatch.setenv("TZ", "Europe/Berlin")
    time.tzset()
    try:
        ti3 = _run(tmp_path, "proj.icc", built=built,
                   measured=created_stamp(measured))
        assert profile_built_from_measurement(ti3) is counts
    finally:
        monkeypatch.undo()
        time.tzset()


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
        assert "Starting a new measurement replaces this measurement." in text
        assert "“old” folder and nothing is deleted." in text
        assert "Refine / resume is left exactly as you set it" in text
