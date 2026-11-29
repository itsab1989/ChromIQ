"""After "All Strips Read" the Measure tab does not ask for pass 1 again.

Nelson's 4.3.72 log (2026-11-29): strip V, the last one, read both passes;
the engine then offered strip V again (as it does on a complete chart), the
status line said "Strip V, pass 1 of 2 (lamp)" with "Read strip V as usual"
under "All Strips Read", and once more after that window was closed. Display
only: nothing sent to the instrument changes.
"""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.test_dual_refused_pass_one_asks_no_second import _live_tab  # noqa: E402


def _says(tab) -> str:
    """What the status line shows (a hidden line shows nothing)."""
    lbl = tab._status_bar_lbl
    return lbl.text() if lbl.isVisibleTo(tab) else ""


def test_the_last_strip_offered_again_is_not_a_pass_one_prompt(
        qapp, tmp_path, monkeypatch):
    tab, keys, windows = _live_tab(tmp_path, monkeypatch)
    tab._dual_pass_one("V")
    assert _says(tab) == "Strip V, pass 1 of 2 (lamp)"
    tab._on_dual_pass({"strip": "V", "pass": "uv", "of": 2, "lamp_ok": True})
    assert _says(tab) == "Strip V, pass 2 of 2 (UV light)"
    # both passes read; the engine offers V again, then says every strip is read
    tab._dual_pass_one("V")
    assert _says(tab) == "Strip V, pass 1 of 2 (lamp)"
    tab._drop_dual_pass_one_prompt()           # what _on_all_stripes_done does
    assert "pass 1 of 2" not in _says(tab)
    # the window was shown; V offered again after it closes: still no prompt
    tab._manager._completion_shown = True
    log_before = tab._log.toPlainText()
    tab._dual_pass_one("V")
    assert "pass 1 of 2" not in _says(tab)
    assert "Read strip V as usual" not in tab._log.toPlainText()[len(log_before):]
    # a strip read again after it still gets its pass 2 line as always
    tab._on_dual_pass({"strip": "V", "pass": "uv", "of": 2, "lamp_ok": True})
    assert _says(tab) == "Strip V, pass 2 of 2 (UV light)"
    assert keys.sent == [], "nothing is sent to the instrument"
    tab.close()


def test_all_stripes_done_takes_the_pass_one_line_off(qapp, tmp_path,
                                                     monkeypatch):
    tab, keys, windows = _live_tab(tmp_path, monkeypatch)
    tab._dual_pass_one("V")
    assert _says(tab) == "Strip V, pass 1 of 2 (lamp)"
    try:
        tab._on_all_stripes_done()
    except Exception:      # noqa: BLE001 - the window's own path is not this test's
        pass
    assert "pass 1 of 2" not in _says(tab)
    assert keys.sent == []
    tab.close()


def test_a_pass_two_line_is_not_taken_off(qapp, tmp_path, monkeypatch):
    tab, keys, windows = _live_tab(tmp_path, monkeypatch)
    tab._dual_pass_one("V")
    tab._on_dual_pass({"strip": "V", "pass": "uv", "of": 2, "lamp_ok": True})
    tab._drop_dual_pass_one_prompt()
    assert _says(tab) == "Strip V, pass 2 of 2 (UV light)"
    tab.close()
