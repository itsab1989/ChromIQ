"""4.3.94 (crismi2, issue #129): the REAL helper's JSON goto takes the whole patch name.

A chart whose Strip or Patch pattern puts a space in a name (``"0 22"``) is written by ArgyllCMS
with the name quoted, and the helper's CGATS reader keeps it whole. Its goto did not: the
``incflag == 4`` branch of chromiq_chartread.c cut the target at its first space, so a goto to
``"0 22"`` looked for ``"0"``, answered patch_not_found, and the i1iO table's row stopped.

Since helper 2026-12-05a the JSON goto uses the "patch" string exactly as it arrived (the JSON
string is its quoting). The console goto (upstream's, a typed line) is unchanged. Driven through
the replay instrument; nothing reaches a device. Skipped when the helper is not built.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent / "helpers"))
from replay_tools import HELPER, ReplaySession, write_replay_script  # noqa: E402
from tests.test_engine_spot import _make_chart  # noqa: E402

pytestmark = pytest.mark.skipif(not HELPER.exists(), reason="chromiq-chartread helper not built")

SRC = Path(__file__).resolve().parent.parent / "native" / "chartread_helper" / "chromiq_chartread.c"


@pytest.fixture()
def spaced_chart(tmp_path: Path):
    """A printtarg chart (A1, A2, ...) with every location given a space: "A 1", "A 2", ..."""
    base = _make_chart(tmp_path)
    ti2 = base.with_suffix(".ti2")
    replay = tmp_path / "replay.txt"
    write_replay_script(ti2, replay, noise=0.0)       # from the chart as printtarg wrote it
    text = ti2.read_text(encoding="ascii")
    head, rest = text.split("\nBEGIN_DATA\n", 1)
    body, tail = rest.split("\nEND_DATA", 1)
    body = re.sub(r'"([A-Z]+)(\d+)"', r'"\1 \2"', body)
    ti2.write_text(head + "\nBEGIN_DATA\n" + body + "\nEND_DATA" + tail, encoding="ascii")
    return base, replay


def test_a_goto_reaches_a_name_with_a_space_and_the_reading_keeps_the_name(spaced_chart):
    base, replay = spaced_chart
    s = ReplaySession(base, replay, extra_args=["-p"])
    try:
        first = s.wait_event("spot_ready", timeout=8)
        assert first["loc"] == "A 1"                  # the helper reads the quoted name whole
        idx = s.event_index()
        s.send(cmd="goto", patch="A 7")
        ev = s.wait_event("spot_ready", after=idx, timeout=5)
        assert ev["loc"] == "A 7"
        idx = s.event_index()
        s.send(cmd="read")
        pr = s.wait_event("patch_read", after=idx, timeout=5)
        assert pr["loc"] == "A 7"
    finally:
        s.proc.kill()


def test_the_first_word_alone_is_not_a_patch(spaced_chart):
    """What the old helper looked for ("A" for "A 7"), and a name with a space nobody has."""
    base, replay = spaced_chart
    s = ReplaySession(base, replay, extra_args=["-p"])
    try:
        s.wait_event("spot_ready", timeout=8)
        for target in ("A", "A 999"):
            idx = s.event_index()
            s.send(cmd="goto", patch=target)
            ev = s.wait_event("error", after=idx, timeout=5)
            assert ev["kind"] == "patch_not_found" and ev["detail"] == target
    finally:
        s.proc.kill()


def test_only_the_json_target_changed_and_the_console_goto_is_upstreams():
    src = SRC.read_text(encoding="utf-8", errors="replace")
    i = src.index("} else if (incflag == 4) {")
    branch = src[i:src.index("incflag = 0;", i)]
    # the first-word cut still exists, for the console only
    assert "if (have_target && !cq_json) {" in branch
    assert branch.count("!isspace(*ep)") == 1
    # the match is the chart's own locations, as before; nothing is written to a device here
    assert "stricmp(scols[pix]->loc, bp)" in branch
    for word in ("->write", "icoms", "usb_", "it->"):
        assert word not in branch, word
