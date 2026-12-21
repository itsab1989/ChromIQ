"""Issue 226 (4.3.118): the release walkthrough of 2026-12-21 on the i1Pro 2
dual scan's texts.

1. M-DUAL-RESTART-DROPPED is the LAST thing the ending writes to the Measure
   log, after "[INFO] ... partial readings saved" and the report line, so the
   true outcome stays in view.
2. The Calibration Complete window of the guided restart's start says where
   the reader goes (M-DUAL-RESTART-CAL-DONE), never "press f / b until the
   strip shows" as the Manual Re-measurement window does.
3. No em dash in the strip-failed window's choice lines, its "Good news"
   paragraph or the failed-strip pace line, in English or any language.
4. French: the button is "Continuer la mesure" everywhere; "pastille" is
   feminine.
(5. The dark theme's monospace buttons are its design since v2.0.5, every
   window's: nothing changed, nothing tested here.)
"""
from __future__ import annotations

import inspect
import json
import os
import re
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication, QFrame, QLabel  # noqa: E402

from workflow import measurement_messages as M  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
I18N = ROOT / "data" / "i18n"


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def _tab():
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.tabs.tab_measure import TabMeasure
    s = AppSettings()
    return TabMeasure(ArgyllRunner(s), s)


def _drain(ms=60):
    from PyQt6.QtCore import QCoreApplication, QElapsedTimer
    t = QElapsedTimer()
    t.start()
    while t.elapsed() < ms:
        QCoreApplication.processEvents()


# ------------------------------------------------------------------ 1. order

def test_the_dropped_line_comes_after_the_endings_own_lines(qapp, monkeypatch):
    tab = _tab()
    try:
        monkeypatch.setattr(type(tab._runner), "is_running", property(lambda self: False))
        tab._dual_restart_drop("B", "the save did not write the measurement")
        # what the ending writes after the decision, in the same call
        tab._log.appendPlainText("[INFO] Measurement was interrupted, partial readings saved.")
        tab._log.appendPlainText("[Report] Measurement report saved: report_x.json")
        _drain()
        text = tab._log.toPlainText()
        title = M.M_DUAL_RESTART_DROPPED.render()[0]
        assert text.count(f"[{title}]") == 1
        assert text.rindex(f"[{title}]") > text.rindex("[Report] Measurement report saved")
        assert text.rstrip().endswith(M.M_DUAL_RESTART_DROPPED.render()[1].split("\n")[-1])
    finally:
        tab.deleteLater()


def test_the_dropped_line_waits_for_an_open_window(qapp, monkeypatch):
    tab = _tab()
    try:
        monkeypatch.setattr(type(tab._runner), "is_running", property(lambda self: False))
        monkeypatch.setattr(type(tab), "DUAL_RESTART_POLL_MS", 1)
        modal = {"on": True}
        monkeypatch.setattr(QApplication, "activeModalWidget",
                            staticmethod(lambda: object() if modal["on"] else None))
        tab._dual_restart_drop("B", "x")
        _drain(40)
        title = M.M_DUAL_RESTART_DROPPED.render()[0]
        assert f"[{title}]" not in tab._log.toPlainText()
        tab._log.appendPlainText("[INFO] written by a window of the ending")
        modal["on"] = False
        _drain(60)
        text = tab._log.toPlainText()
        assert text.rindex(f"[{title}]") > text.rindex("[INFO] written by a window")
    finally:
        tab.deleteLater()


# ------------------------------------------------- 2. the restart's window

def _cal_window(monkeypatch, *, restart: str):
    tab = _tab()
    tab._spot_session = False
    tab._guided_refinement_active = False
    tab._strip_list = []
    tab._resume_active = True
    tab._detected_instrument = "X-Rite i1 Pro 2"
    tab._dual_restart_strip_now = restart
    seen = {}

    def grab(dlg):
        seen["title"] = dlg.windowTitle()
        seen["labels"] = [lb.text() for lb in dlg.findChildren(QLabel)]
        seen["frames"] = {f.objectName() for f in dlg.findChildren(QFrame)}
        return 0
    monkeypatch.setattr(tab, "_exec_measurement_window", grab)
    tab._on_calibration_done()
    seen["after"] = tab._dual_restart_strip_now
    tab.deleteLater()
    return seen


def test_the_restarts_window_names_the_strip_and_not_f_b_to_find_it(qapp, monkeypatch):
    w = _cal_window(monkeypatch, restart="C")
    assert w["title"] == "Calibration Complete: Continue at Strip C"
    text = " ".join(w["labels"])
    assert "normally strip <b>C</b>" in text and "until chartread shows the strip you want" not in text
    assert "calibration_steps" in w["frames"] and "calibration_key_list" in w["frames"]
    assert "These instructions are always visible in the output log below." in w["labels"]
    assert w["after"] == ""            # once: the next window is an ordinary one
    assert "—" not in w["title"]


def test_an_ordinary_resume_keeps_the_manual_re_measurement_window(qapp, monkeypatch):
    w = _cal_window(monkeypatch, restart="")
    assert "Manual Re-measurement" in w["title"]
    assert any("until chartread shows the strip you want" in t for t in w["labels"])


def test_the_restart_marks_its_start_and_an_ending_clears_it():
    from ui.tabs.tab_measure import TabMeasure
    cont = inspect.getsource(TabMeasure._dual_restart_continue)
    assert cont.index("self._dual_restart_strip_now = strip") < cont.index("self._on_start()")
    done = inspect.getsource(TabMeasure._on_measure_done)
    assert done.index('self._dual_restart_strip_now = ""') < done.index("self._dual_restart_after_end()")


def test_the_restarts_window_text_is_proposed_and_translated():
    m = M.CATALOGUE["M-DUAL-RESTART-CAL-DONE"]
    assert m.approved is False
    for p in sorted(I18N.glob("*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        for en in (M._DUAL_RESTART_CAL_TITLE, M._DUAL_RESTART_CAL_READY,
                   M._DUAL_RESTART_CAL_WHICH, M._DUAL_RESTART_CAL_FINISH):
            v = d.get(en)
            assert v, (p.stem, en[:40])
            assert "—" not in v
            assert set(re.findall(r"\{\w+\}", v)) == set(re.findall(r"\{\w+\}", en)), p.stem


# ---------------------------------------------------------- 3. no em dash

def test_the_strip_failed_choices_and_the_pace_line_carry_no_em_dash():
    from ui.tabs.tab_measure import TabMeasure
    src = inspect.getsource(TabMeasure)
    a = src.index('        _spot = bool(getattr(self, "_spot_session", False))\n        if last_one and _spot:')
    b = src.index("        # 4.3.36: which USB step failed", a)
    assert "—" not in src[a:b]
    assert '"saved on disk — the engine' not in src
    assert 'tr("That strip took {secs} s, about {ms} ms per patch. "' in src
    keys = [k for k in json.loads((I18N / "de.json").read_text(encoding="utf-8"))
            if k.startswith("&nbsp;&nbsp;<b>{retry}</b>") or k.startswith("&nbsp;&nbsp;<b>{save_partial}</b>")
            or k.startswith("<b>Good news:</b> everything you have read so far")
            or k.startswith("That strip took {secs} s")]
    assert len(keys) == 9, keys
    for p in sorted(I18N.glob("*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        for k in keys:
            assert "—" not in k and "—" not in d[k], (p.stem, k[:50])


# ---------------------------------------------------------------- 4. French

def test_french_names_the_button_as_it_is_and_the_tile_is_feminine():
    d = json.loads((I18N / "fr.json").read_text(encoding="utf-8"))
    button = d["Continue Measurement"]
    assert button == "Continuer la mesure"
    vals = [v for v in d.values() if isinstance(v, str)]
    assert not [v for v in vals if "Poursuivre la mesure" in v]
    bad = re.compile(r"(\b[Ll]e|\bdu|\bson|\bce|\bun|\bau) pastille|pastille blanc\b")
    assert not [v for v in vals if bad.search(v)]
    assert not [v for v in vals if re.search(r"pastille blanche (a|a aussi) été lu\b", v)]


# ------------------------------- the panel line under the preview, as shown

LANGS = sorted(p.stem for p in I18N.glob("*.json")) + ["en"]


@pytest.mark.parametrize("kind", ["too_fast", "too_slow", "other"])
@pytest.mark.parametrize("lang", LANGS)
def test_the_failed_strip_panel_line_as_shown_has_no_em_dash(qapp, monkeypatch, lang, kind):
    """The line under the preview after a failed strip is put together from
    pieces (headline, the pace note in the log), so the em dash test over tr()
    literals cannot see it: the RENDERED strings are checked, in every language."""
    import time

    import core.i18n as i18n
    import core.measure_pace as mp
    before = i18n.current_language()
    tab = _tab()
    shown: list = []
    try:
        i18n.set_language(lang)
        monkeypatch.setattr(mp, "paced_failure_kind", lambda *a, **k: kind)
        monkeypatch.setattr(mp, "failure_kind", lambda r: kind)
        monkeypatch.setattr(type(tab), "_refresh_pace_panel",
                            lambda self, headline, colour: shown.append(headline))
        tab._spot_session = False
        tab._dual_failed_ev = None
        tab._last_strip_patches = 21
        tab._scan_started_at = time.monotonic() - 2.5
        tab._report_failed_strip_pace("Not enough patches")
        assert shown, "no panel line"
        assert "—" not in shown[0], (lang, shown[0])
        # ... and the note the same failure puts in the log, pieces joined
        log_text = tab._log.toPlainText().strip()
        assert log_text, "no pace note in the log"
        assert "—" not in log_text.splitlines()[-1], (lang, log_text.splitlines()[-1])
    finally:
        i18n.set_language(before)
        tab.deleteLater()
