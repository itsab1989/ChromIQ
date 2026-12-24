"""4.3.126: four texts that did not say what really happens, or could not be read.

1. The explanations in Profile Built and Profile Quality Assessment were a
   fixed light grey (#b0b0b0), about 2:1 on the light appearance.
2. "Quit without saving" stood beside Esc / q in the Calibration Complete
   windows, in the log, and "without saving" behind Give Up in four windows.
   The keys and Give Up lead to "Keep what you have measured so far?" with
   both readers (the original chartread since Basti's ruling of 24 Dec 2026).
3. "The next and final step" stood in front of Build Profile, which is
   followed by the check.
4. The CMYK+N help began the engine at six inks. It is needed from five.
"""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


# ---- 1. the ink of the explanations ------------------------------------------

def _lum(colour: str) -> float:
    def lin(v):
        v /= 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (int(colour[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def _contrast(a: str, b: str) -> float:
    hi, lo = sorted((_lum(a), _lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


@pytest.mark.parametrize("mode", ["light", "dark", "neutral"])
def test_the_explanations_can_be_read_on_every_ground(mode):
    from ui import light_styles as lm
    from ui import neutral_styles as nm
    from ui import styles as dk
    from ui.theme import note_ink
    grounds = {"light": (lm.LM_BG_WINDOW, lm.LM_BG_PANEL, lm.LM_BG_SURFACE),
               "dark": (dk.BG_DARK, dk.BG_PANEL),
               "neutral": (nm.NM_BG_WINDOW, nm.NM_BG_PANEL)}[mode]
    for ground in grounds:
        assert _contrast(note_ink(mode), ground) >= 4.5, (mode, ground)


def test_a_note_on_dark_is_as_light_as_it_was():
    """4.3.125's fixed #b0b0b0 read 8.2:1 there; the labels' grey only 5.1:1."""
    from ui import styles as dk
    from ui.theme import note_ink
    assert _contrast(note_ink("dark"), dk.BG_DARK) >= 8.0


def test_no_note_is_written_in_a_fixed_grey():
    src = (ROOT / "ui/tabs/tab_profile.py").read_text(encoding="utf-8")
    assert "color:#606060" not in src
    assert "-K and -I are mutually exclusive: enable only one" in src


def test_the_fixed_light_grey_is_gone_from_the_windows():
    found = [str(p.relative_to(ROOT)) for p in (ROOT / "ui").rglob("*.py")
             if re.search(r"color: ?#b0b0b0", p.read_text(encoding="utf-8"))]
    assert not found, found


# ---- 2. what Esc, q and Give Up do -------------------------------------------

@pytest.fixture
def mtab(qapp):
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.tabs.tab_measure import TabMeasure
    st = AppSettings()
    t = TabMeasure(ArgyllRunner(st), st)
    yield t
    t.deleteLater()


def _texts(dlg):
    from PyQt6.QtWidgets import QLabel
    return " | ".join(lb.text() for lb in dlg.findChildren(QLabel))


@pytest.mark.parametrize("spot", [False, True])
@pytest.mark.parametrize("engine", [True, False])
def test_the_key_list_names_the_one_ending(mtab, monkeypatch, engine, spot):
    seen = []
    monkeypatch.setattr(mtab, "_exec_measurement_window", seen.append)
    mtab._manager._engine_active = engine
    mtab._spot_session = spot
    mtab._on_calibration_done()
    text = _texts(seen[0])
    assert "ChromIQ asks whether to keep what you have measured" in text
    assert "Quit without saving" not in text


def test_the_list_after_a_requested_calibration_too(mtab, monkeypatch):
    seen = []
    monkeypatch.setattr(mtab, "_exec_measurement_window", seen.append)
    mtab._manager._engine_active = True
    for mtab._spot_session in (False, True):
        mtab._show_requested_calibration_done()
        assert "Quit without saving" not in _texts(seen[-1])


@pytest.mark.parametrize("engine", [True, False])
@pytest.mark.parametrize("answer", ["save", "discard", None])
def test_give_up_asks_first_with_both_readers(mtab, monkeypatch, engine, answer):
    """What the four windows now promise: the question comes before the end."""
    asked = []
    mtab._manager._engine_active = engine
    monkeypatch.setattr(mtab, "_confirm_end_of_session",
                        lambda how: asked.append(how) or answer)
    got = mtab._resolve_give_up(mtab.GIVE_UP_PENDING)
    assert asked == [mtab.END_FAILURE_WINDOW]
    assert got == {"save": mtab.END_SAVE, "discard": "\x1b", None: "\r"}[answer]


def test_the_four_windows_say_so(mtab, monkeypatch):
    seen = []
    monkeypatch.setattr(mtab, "_exec_measurement_window", seen.append)
    monkeypatch.setattr(mtab, "_send_failure_choice", lambda key: None)
    mtab._on_strip_interrupted()
    mtab._on_xy_place_sheet(1, 2)
    src = (ROOT / "ui/tabs/tab_measure.py").read_text(encoding="utf-8")
    for dlg in seen:
        assert "ChromIQ first asks whether to keep it" in _texts(dlg)
    assert "measurement without saving" not in src
    assert "to stop without saving" not in src


def test_the_log_says_it_with_both_readers(qapp):
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from workflow.measure_manager import MeasureManager
    line = " 'd' when done, Esc or 'q' to quit without saving."
    m = MeasureManager(ArgyllRunner(AppSettings()))
    out = []
    m._engine_active = True
    m._handle_engine_line(line, out.append)
    assert out == [" 'd' when done, Esc or 'q' to stop (ChromIQ asks whether "
                   "to keep what you have measured)."]
    out.clear()
    m._engine_active = False
    m._handle_line(line, out.append)
    assert out == [" 'd' when done, Esc or 'q' to stop (ChromIQ asks whether "
                   "to keep what you have measured)."]


def test_the_reader_still_prints_the_line_the_log_replaces():
    from workflow.measure_manager import _READER_QUIT_LINE
    src = (ROOT / "native/chartread_helper/chromiq_chartread.c").read_text(
        encoding="utf-8", errors="replace")
    assert _READER_QUIT_LINE in src


# ---- 3. and 4. ---------------------------------------------------------------

def test_no_window_calls_the_profile_the_final_step():
    src = (ROOT / "ui/tabs/tab_measure.py").read_text(encoding="utf-8")
    assert not re.search(r'next (and|"\s*"and) final', src)


def test_the_cmyk_help_starts_the_engine_after_four_inks(qapp):
    from core.i18n import tr
    from ui.dialogs.welcome_dialog import _cmyk_n_body
    body = _cmyk_n_body()
    assert "With more than four inks" in body and "six inks and beyond" not in body
    # the switch is called what Preferences calls it
    assert tr("ChromIQ profile engine (beta)") in body


@pytest.mark.parametrize("rep,multi", [("CMYK", False), ("CMYKO", True),
                                       ("CMYKOG", True)])
def test_five_inks_need_the_engine(tmp_path, rep, multi):
    from types import SimpleNamespace

    from workflow.engine_builder import choose_builder
    ti3 = tmp_path / "m.ti3"
    ti3.write_text(f'CTI3\n\nCOLOR_REP "{rep}_XYZ"\n', encoding="utf-8")
    off = {"profile_engine_beta": False}
    assert choose_builder(off, SimpleNamespace(ti3_path=ti3))[0] == (
        "blocked" if multi else "colprof")
    if multi:
        on = {"profile_engine_beta": True}
        assert choose_builder(on, SimpleNamespace(ti3_path=ti3))[0] == "engine"
