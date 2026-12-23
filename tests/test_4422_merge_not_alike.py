"""4.3.122: before readings of two instruments, or in two colour standards, are merged by hand
(Build Profile's pre-conditioning data, Tools > Merge measurements) ChromIQ asks. Nothing is
forbidden and nothing is converted."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.test_4323_review_r1 import _ti3
from tests.test_4323_review_r2a import _Log, _set_output, _tools_dialog

FIRST, SECOND = "GretagMacbeth i1 Pro", "X-Rite i1 Pro 2"


def made(path, instrument, standard=None) -> Path:
    _ti3(path, instrument=instrument or "x")
    text = path.read_text(encoding="ascii")
    if not instrument:
        text = text.replace('TARGET_INSTRUMENT "x"\n', "")
    if standard:
        text = text.replace("BEGIN_DATA_FORMAT", f'KEYWORD "DEVCALSTD"\nDEVCALSTD "{standard}"\n'
                            "BEGIN_DATA_FORMAT", 1)
    path.write_text(text, encoding="ascii")
    return path


@pytest.mark.parametrize("a,b,differ", [
    ((FIRST, "GMDI"), (SECOND, "XRGA"), True), ((FIRST, None), (SECOND, None), True),
    ((SECOND, "GMDI"), (SECOND, "XRGA"), True), ((SECOND, "XRGA"), (SECOND, "XRGA"), False),
    ((FIRST, "GMDI"), ("X-Rite i1 Pro", "GMDI"), False),        # another name of the same one
    # the same instrument in another spelling, or as i1Profiler names it (imports up to 4.3.22)
    (("Xrite i1 Pro 2", "XRGA"), (SECOND, "XRGA"), False),
    (("Xrite i1 Pro 2", None), (FIRST, None), True),
    (("i1Pro 3", None), ("X-Rite i1 Pro 3", None), False),
    (("Xrite i1 Pro 3", None), ("i1Pro 3", None), False),
    ((None, None), (None, None), False), ((None, "XRGA"), ("Xrite i1 Pro 2", "XRGA"), False),
    ((SECOND, "XRGA"), (SECOND, None), False), ((None, None), (SECOND, "XRGA"), False)])
def test_what_is_not_alike(tmp_path, a, b, differ):
    from workflow.ti3_merge import not_alike
    got = not_alike([made(tmp_path / "a.ti3", *a), made(tmp_path / "b.ti3", *b)])
    assert bool(got) is differ
    if differ:
        assert got == [("a.ti3", a[0], a[1] or ""), ("b.ti3", b[0], b[1] or "")]


def test_a_file_that_cannot_be_read_starts_no_question(tmp_path):
    from workflow.ti3_merge import not_alike
    assert not_alike([made(tmp_path / "a.ti3", FIRST, "GMDI"), tmp_path / "none.ti3"]) == []


@pytest.mark.parametrize("kind,part", [("build", "built from the new measurement only"),
                                       ("merge", "nothing is written")])
def test_the_question_names_both_and_says_that_nothing_is_converted(kind, part):
    from workflow import measurement_messages as M
    title, body, yes, no = M.merge_not_alike_ask(kind, [("a.ti3", FIRST, "GMDI"), ("b.ti3", SECOND, "")])
    assert (yes, no) == ("Merge them", "Don't merge")
    assert "a.ti3: GretagMacbeth i1 Pro, colour standard GMDI" in body
    assert "b.ti3: X-Rite i1 Pro 2, colour standard not recorded" in body
    assert "ChromIQ converts nothing" in body and part in body and "{" not in body


@pytest.mark.parametrize("answer", [True, False])
@pytest.mark.parametrize("pre,asks", [((SECOND, "XRGA"), True), ((FIRST, "GMDI"), False)])
def test_build_profile_asks_before_it_merges(tmp_path, monkeypatch, answer, pre, asks):
    import ui.tabs.tab_profile as TP
    fresh = made(tmp_path / "chart.ti3", FIRST, "GMDI")
    other = made(tmp_path / "preconditioning.ti3", *pre)
    asked, merges = [], []
    monkeypatch.setattr(TP, "merge_preconditioning", lambda *a, **k: merges.append(a) or 4)
    monkeypatch.setattr(TP, "replace", lambda p, **kw: ("merged", kw))
    tab = SimpleNamespace(
        _settings={"argyll_bin_path": ""}, _log=_Log(),
        _preconditioning_merge_plan=lambda params: (fresh, other, tmp_path / "merged.ti3"),
        _ask_merge_not_alike=lambda lines: asked.append(lines) or answer)
    params = SimpleNamespace(ti3_path=fresh)
    got = TP.TabProfile._apply_preconditioning_merge(tab, params)
    assert len(asked) == (1 if asks else 0)
    if asks and not answer:
        assert got is params and not merges
        assert any("different instruments" in ln for ln in tab._log.lines)
    else:
        assert got[0] == "merged" and len(merges) == 1


@pytest.mark.parametrize("answer", [True, False])
def test_tools_merge_asks_before_it_merges(qapp, tmp_path, monkeypatch, answer):
    import ui.dialogs.tools_dialogs as TD
    import ui.widgets as W
    dlg = _tools_dialog(qapp, TD.MergeMeasurementsDialog)
    _set_output(dlg, tmp_path, "out")
    if dlg._output.directory is None:
        pytest.skip("output folder not settable here")
    dlg._primary = made(tmp_path / "a.ti3", FIRST, "GMDI")
    dlg._additional = [made(tmp_path / "b.ti3", SECOND, "XRGA")]
    asked, merges = [], []
    monkeypatch.setattr(W, "ask_condition_question", lambda *a, **k: asked.append(a[2]) or answer)
    monkeypatch.setattr(TD, "merge_measurements", lambda *a, **k: merges.append(a) or 4)
    dlg._execute()
    assert len(asked) == 1 and "b.ti3" in asked[0]
    assert len(merges) == (1 if answer else 0)
    assert ("Nothing was merged" in dlg._log.toPlainText()) is not answer
