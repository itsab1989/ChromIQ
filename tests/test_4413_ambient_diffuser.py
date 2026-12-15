"""4.3.113: an i1Pro or i1Pro 2 sold without the ambient head reads the
light through a homemade diffuser (forum 150705, owner's go 2026-12-15).

spotread refuses ``-a`` on such an instrument (the ambient capability is in
its EEPROM, i1pro_imp.c 1487-1501, no runtime override). ChromIQ then asks
once (M-SPOT-DIFFUSER-ASK), remembers a yes, and starts again in Emissive
with ``-T`` (spotread.c 1007-1009): colour temperature and Ra, approximate,
and NEVER lux. Everything else keeps its command line, its message and its
files.
"""
from __future__ import annotations

import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QSettings                       # noqa: E402
from PyQt6.QtWidgets import QApplication, QLabel         # noqa: E402

from workflow import ambient_light as AL                 # noqa: E402
from workflow import measurement_messages as M           # noqa: E402
from workflow.spot_read_manager import SpotReadManager, SpotReadParams  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    return QApplication.instance() or QApplication(sys.argv)


# ---------------------------------------------------------------------------
# spotread's lines in Emissive with -T, from its printf formats
# (ArgyllCMS 3.5.0 spectro/spotread.c 2985-2987 the Result line, 3061-3075
# the colour temperatures, 3077-3101 the colour rendering lines)
# ---------------------------------------------------------------------------
PROMPT = ["", "Place instrument on spot to be measured,",
          "and hit [A-Z] to read white and setup FWA compensation (keyed to letter)",
          "[a-z] to read and make FWA compensated reading from keyed reference",
          "'r' to set reference, 's' to save spectrum,",
          "'f' to report cal. refresh rate, 'F' to measure refresh rate",
          "'h' to toggle high res., 'k' to do a calibration",
          "Hit ESC or Q to exit, instrument switch or any other key to take a reading: "]

EMISSIVE_T = [
    "",
    " Result is XYZ: 120.500000 124.300000 98.100000, D50 Lab: 109.300000 1.200000 3.400000",
    "                           CCT = 4890K (Duv 0.0021)",
    " Closest Planckian temperature = 4885K (DE2K 1.2)",
    " Closest Daylight temperature  = 4930K (DE2K 0.8)",
    " Color Rendering Index (Ra) = 95.1 [ R9 = 80.2 ]",
    "  R1  = 96.0  R2  = 97.1  R3  = 95.5  R4  = 94.0  R5  = 95.2  R6  = 96.3  R7  = 94.4",
    "  R8  = 92.1  R9  = 80.2  R10 = 90.0  R11 = 93.3  R12 = 88.1  R13 = 96.7  R14 = 97.9",
    " Television Lighting Consistency Index 2012 (Qa) = 90.0",
    " IES TM-30-15 Rf = 93.00 Rg = 101.00 CCT = 4890 Duv = 0.002100",
]
#: "(Bad Daylight temperature)" has no newline in the emissive branch
#: (spotread.c 3071), so the Ra line follows on the same line
EMISSIVE_T_BAD = [
    "",
    " Result is XYZ: 5.000000 3.000000 30.000000, D50 Lab: 20.0 40.0 -90.0",
    "                      (Bad CCT)",
    "    (Bad Planckian temperature)",
    "     (Bad Daylight temperature) Color Rendering Index (Ra) = 12.0 [ R9 = -80.0 ] (Caution)",
    "  R1  = 10.0  R2  = 11.1  R3  = 12.5  R4  = 14.0  R5  = 15.2  R6  = 16.3  R7  = 14.4",
    "  R8  = 12.1  R9  = -80.0  R10 = 10.0  R11 = 13.3  R12 = 18.1  R13 = 16.7  R14 = 17.9",
    " Television Lighting Consistency Index 2012 (Qa) = 10.0 (Caution)",
    " IES TM-30-15 Rf = 13.00 Rg = 61.00 CCT = 0 Duv = 0.100000 (Caution)",
]
REFUSAL = ["Requested ambient light capability,",
           "and instrument doesn't support it."]


class _StubRunner:
    def __init__(self) -> None:
        self.writes: list[str] = []
        self.run_args = None

    def write_stdin(self, text: str) -> None:
        self.writes.append(text)

    def run(self, tool, args, cwd, **kw) -> None:
        self.run_args = [tool, args]

    def abort(self) -> None:
        pass

    def forget_run_callbacks(self) -> None:
        pass

    @property
    def is_running(self) -> bool:
        return False


NAMES = ("reading_ready", "ambient_ready", "ambient_refused", "ready_to_read")


def _manager(**params):
    mgr = SpotReadManager(_StubRunner())
    got: list = []
    for n in NAMES:
        getattr(mgr, n).connect(lambda *a, n=n: got.append((n, a)))
    mgr.start(SpotReadParams(**params), lambda _l: None)
    return mgr, got


def _feed(mgr, lines) -> None:
    for line in lines:
        mgr._handle_line(line, lambda _l: None)


def _readings(got):
    return [a[0] for n, a in got if n == "ambient_ready"]


# ---------------------------------------------------------------------------
# 1. the parser, on what spotread really prints
# ---------------------------------------------------------------------------
def test_a_diffuser_reading_gives_colour_temperature_and_ra_and_no_lux():
    mgr, got = _manager(mode="ambient", diffuser=True)
    _feed(mgr, EMISSIVE_T + PROMPT)
    (r,) = _readings(got)
    assert r.diffuser and r.lux is None
    assert (r.cct, r.duv) == (4890.0, 0.0021)
    assert (r.planckian, r.planckian_de) == (4885.0, 1.2)
    assert (r.daylight, r.daylight_de) == (4930.0, 0.8)
    assert (r.ra, r.r9, r.ra_caution) == (95.1, 80.2, False)
    assert r.ev is None
    # an emissive Result line is never a colour reading here
    assert not [g for g in got if g[0] == "reading_ready"]


def test_the_bad_lines_and_the_ra_on_the_daylight_line_are_read():
    mgr, got = _manager(mode="ambient", diffuser=True)
    _feed(mgr, EMISSIVE_T_BAD + PROMPT)
    (r,) = _readings(got)
    assert r.lux is None and r.cct is None and r.planckian is None
    assert r.daylight is None
    assert (r.ra, r.r9, r.ra_caution) == (12.0, -80.0, True)


def test_two_diffuser_readings_in_a_row():
    mgr, got = _manager(mode="ambient", diffuser=True)
    _feed(mgr, EMISSIVE_T + PROMPT + EMISSIVE_T_BAD + PROMPT)
    assert [r.cct for r in _readings(got)] == [4890.0, None]


def test_an_ambient_session_still_gives_lux():
    """The -a readings are untouched by the diffuser branch."""
    mgr, got = _manager(mode="ambient")
    _feed(mgr, ["", " Result is XYZ: 486.1 502.3 389.0, D50 Lab: 1 2 3",
                " Ambient = 502.3 Lux, CCT = 4890K (Duv 0.0021)"] + PROMPT)
    (r,) = _readings(got)
    assert not r.diffuser and r.lux == pytest.approx(502.3)


# ---------------------------------------------------------------------------
# 2. command lines: only the diffuser session changes
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("mode,want", [
    ("reflective", ["-v", "-c", "1", "-s"]),
    ("emissive", ["-v", "-c", "1", "-e"]),
    ("ambient", ["-v", "-c", "1", "-a"]),
])
@pytest.mark.parametrize("diffuser", [False, True])
def test_every_other_command_line_is_byte_identical(mode, want, diffuser):
    args = SpotReadManager(_StubRunner())._build_args(
        SpotReadParams(mode=mode, diffuser=diffuser and mode != "ambient"))
    assert args == want


@pytest.mark.parametrize("extra", [dict(), dict(high_res=True),
                                   dict(disable_initial_cal=True),
                                   dict(extra_args="-x")])
def test_the_diffuser_command_line(extra):
    plain = SpotReadManager(_StubRunner())._build_args(
        SpotReadParams(mode="ambient", **extra))
    diff = SpotReadManager(_StubRunner())._build_args(
        SpotReadParams(mode="ambient", diffuser=True, **extra))
    # the ambient command line, with -e -T in the place of -a
    assert diff == [a for a in plain if a != "-a"][:3] + ["-e", "-T"] + \
        [a for a in plain if a != "-a"][3:]
    assert "-a" not in diff and "-s" not in diff


def test_the_diffuser_flag_reaches_the_runner():
    mgr = SpotReadManager(_StubRunner())
    mgr.start(SpotReadParams(mode="ambient", diffuser=True), lambda _l: None)
    assert mgr._runner.run_args == ["spotread", ["-v", "-c", "1", "-e", "-T"]]


# ---------------------------------------------------------------------------
# 3. the CSV and the ISO 3664 note
# ---------------------------------------------------------------------------
def _ambient(**kw):
    base = dict(name="Light 1", lux=502.3, xyz=(486.1, 502.3, 389.0),
                cct=4890.0, duv=0.0021, ra=95.1, r9=80.2)
    base.update(kw)
    return AL.AmbientReading(**base)


def test_a_file_of_ambient_readings_is_exactly_what_it_was(tmp_path):
    AL.write_ambient_csv(tmp_path / "a.csv", [_ambient()])
    lines = (tmp_path / "a.csv").read_text(encoding="utf-8").splitlines()
    assert lines[0] == ",".join(AL.CSV_HEAD)
    assert lines[1] == ("Light 1,,502.3,4890,0.0021,,,,,95.1,no,80.2,,"
                        "486.1000,502.3000,389.0000")


def test_a_diffuser_reading_has_no_lux_and_no_xyz_and_says_so(tmp_path):
    diff = _ambient(name="Light 2", lux=None, diffuser=True)
    AL.write_ambient_csv(tmp_path / "b.csv", [_ambient(), diff])
    lines = (tmp_path / "b.csv").read_text(encoding="utf-8").splitlines()
    assert lines[0] == ",".join(AL.CSV_HEAD + ["measured_with"])
    assert lines[1].endswith("486.1000,502.3000,389.0000,ambient")
    assert lines[2] == "Light 2,,,4890,0.0021,,,,,95.1,no,80.2,,,,,diffuser"


def test_the_note_of_a_diffuser_reading_has_no_lux_verdict():
    note = AL.viewing_note(_ambient(lux=None, diffuser=True))
    assert note.startswith(M.M_SPOT_DIFFUSER_NOTE.render()[1])
    assert M.M_SPOT_DIFFUSER_CCT.render(cct="4890")[1] in note
    assert M.M_SPOT_AMBIENT_CCT.render(cct="4890")[1] not in note
    for lux in (M.M_SPOT_AMBIENT_LUX_DARK, M.M_SPOT_AMBIENT_LUX_P2,
                M.M_SPOT_AMBIENT_LUX_BETWEEN, M.M_SPOT_AMBIENT_LUX_P1,
                M.M_SPOT_AMBIENT_LUX_BRIGHT):
        assert lux.render()[1] not in note
    bad = AL.viewing_note(_ambient(lux=None, diffuser=True, cct=None))
    assert M.M_SPOT_AMBIENT_BAD_CCT.render()[1] in bad


def test_the_note_of_an_ambient_reading_is_unchanged():
    note = AL.viewing_note(_ambient())
    assert note.startswith(M.M_SPOT_AMBIENT_LUX_P2.render()[1])


# ---------------------------------------------------------------------------
# 4. the window
# ---------------------------------------------------------------------------
@pytest.fixture()
def dialog(tmp_path, monkeypatch):
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.dialogs.spot_read_dialog import SpotReadDialog
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    asked: list = []

    class _D(SpotReadDialog):
        answer = None          # the English label of the button to press

        def _ask(self, box):
            asked.append(box.text())
            for b in box.buttons():
                if b.text() == self.answer:
                    return b
            return None

    dlg = _D(ArgyllRunner(s), s, None)
    dlg.asked = asked
    starts: list = []
    monkeypatch.setattr(dlg._spotread, "start",
                        lambda params, on_line: starts.append(params))
    dlg.starts = starts
    monkeypatch.setattr("PyQt6.QtWidgets.QDialog.exec", lambda self: 0)
    dlg._mode.setCurrentIndex(2)                       # Ambient (light)
    dlg.show()            # the offer needs an open window (review, finding 1)
    yield dlg
    dlg.hide()
    dlg._unsaved = False
    dlg._other_list["_unsaved"] = False
    dlg.deleteLater()


def _refused_by(dlg, model, this_session=True):
    dlg._on_start_stop()                    # the -a start
    dlg._detected_instrument = model
    dlg._detected_this_session = this_session
    dlg._on_ambient_refused()
    dlg._on_session_ended(255)


UNSUPPORTED = "This instrument cannot measure light"
ASK = "Measure the colour of the light with a homemade diffuser?"


@pytest.mark.parametrize("model", ["i1Pro", "i1Pro2"])
def test_an_i1pro_refusal_asks_once_and_a_yes_is_remembered(dialog, model):
    dialog.answer = "Measure with a homemade diffuser"
    _refused_by(dialog, model)
    assert dialog.asked == []                  # never from inside the ending
    assert dialog._diffuser_timer.isActive()
    dialog._offer_diffuser()
    assert dialog.asked == [ASK]
    assert dialog._settings.get("spot_ambient_diffuser", False) is True
    assert [p.diffuser for p in dialog.starts] == [False, True]
    assert dialog.starts[-1].mode == "ambient"
    assert dialog._diffuser_session
    # next session: -a first (a kit with the head keeps lux), then the
    # diffuser without a question
    dialog._on_session_ended(0)
    dialog.asked.clear()
    _refused_by(dialog, model)
    dialog._offer_diffuser()
    assert dialog.asked == []
    assert [p.diffuser for p in dialog.starts] == [False, True, False, True]


def test_cancel_ends_as_before_and_is_not_remembered(dialog):
    dialog.answer = "Cancel"
    _refused_by(dialog, "i1Pro2")
    dialog._offer_diffuser()
    # the question already said why: no second window after Cancel (review)
    assert dialog.asked == [ASK]
    assert dialog._settings.get("spot_ambient_diffuser", False) is False
    assert [p.diffuser for p in dialog.starts] == [False]
    assert dialog._status.text().startswith(UNSUPPORTED)


@pytest.mark.parametrize("model,this_session", [
    ("ColorMunki", True), ("i1Pro3", True), ("Smile", True), ("", True),
    ("i1Pro2", False),        # named by an earlier session only
])
def test_every_other_refusal_is_exactly_as_before(dialog, model, this_session):
    dialog._settings.set("spot_ambient_diffuser", True)
    _refused_by(dialog, model, this_session)
    assert dialog.asked == [UNSUPPORTED]
    assert "_diffuser_timer" not in dialog.__dict__
    assert dialog._status.text().startswith(UNSUPPORTED)
    assert [p.diffuser for p in dialog.starts] == [False]


def _diffuser_session(dialog):
    dialog._settings.set("spot_ambient_diffuser", True)
    _refused_by(dialog, "i1Pro2")
    dialog._offer_diffuser()
    dialog._detected_instrument = "i1Pro2"
    dialog._detected_this_session = True


def test_the_diffuser_session_says_so_in_the_window(dialog):
    _diffuser_session(dialog)
    banner = dialog._diffuser_banner
    assert not banner.isHidden()
    assert M.M_SPOT_DIFFUSER_MODE.render()[0] in banner.text()
    dialog._on_ready()
    assert dialog._status.text() == M.M_SPOT_DIFFUSER_READY.render()[1]
    # no "fit the ambient head" for an instrument read through a diffuser
    assert dialog.asked == []


def test_calibration_complete_names_the_diffuser_not_the_head(dialog, monkeypatch):
    _diffuser_session(dialog)
    from PyQt6.QtWidgets import QDialog
    grabbed = {}
    monkeypatch.setattr(QDialog, "exec",
                        lambda self: grabbed.setdefault("d", self) and 0)
    dialog._on_calibration_finished()
    text = " ".join(w.text() for w in grabbed["d"].findChildren(QLabel))
    assert M.M_SPOT_DIFFUSER_CAL_DONE.render()[0] in text
    assert "ambient light measuring head" not in text


def test_a_diffuser_reading_in_the_list(dialog):
    _diffuser_session(dialog)
    mgr, got = _manager(mode="ambient", diffuser=True)
    _feed(mgr, EMISSIVE_T + PROMPT)
    dialog._on_ambient_reading(_readings(got)[0])
    t = dialog._amb_table
    cells = [t.item(0, c).text() for c in range(1, 5)]
    assert cells[1] == "no lux (diffuser)"
    assert cells[2] == "≈ 4890 K"
    assert cells[3] == "≈ 95.1"
    assert t.item(0, 2).toolTip() == M.M_SPOT_DIFFUSER_NO_LUX.render()[1]
    assert "lux" not in dialog._status.text().split(":")[1].replace(
        "no lux", "")
    assert dialog._amb_note.text().endswith(AL.viewing_note(dialog._readings[0]))


def test_the_remembered_answer_can_be_taken_back(dialog):
    _diffuser_session(dialog)
    assert "forget" in dialog._diffuser_banner.text()
    dialog._on_diffuser_link("forget")
    assert dialog._settings.get("spot_ambient_diffuser", False) is False
    assert M.M_SPOT_DIFFUSER_FORGOTTEN.render()[0] in \
        dialog._diffuser_banner.text()
    # the next refusal asks again
    dialog._on_session_ended(0)
    dialog.answer = "Cancel"
    _refused_by(dialog, "i1Pro2")
    dialog._offer_diffuser()
    assert ASK in dialog.asked


def test_the_answer_is_app_wide_not_per_target_or_preset():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    for rel in ("core/settings.py", "workflow/target_settings.py",
                "workflow/presets.py"):
        p = root / rel
        if p.exists():
            assert "spot_ambient_diffuser" not in p.read_text(encoding="utf-8")


def test_the_line_under_the_title_promises_no_brightness_through_a_diffuser(dialog):
    from ui.dialogs.spot_read_dialog import _subtitle_light
    assert dialog._subtitle.text() == _subtitle_light()
    assert "brightness" in _subtitle_light()
    _diffuser_session(dialog)
    line = dialog._subtitle.text()
    assert line == _subtitle_light(True)
    assert "brightness" not in line and "lux" not in line
    assert "approximate" in line and "diffuser" in line
    # a plain ambient session afterwards gets the plain line back
    dialog._on_session_ended(0)
    dialog._on_start_stop()
    assert dialog._subtitle.text() == _subtitle_light()


def test_the_forgotten_note_reads_right_with_or_without_a_session():
    body = M.M_SPOT_DIFFUSER_FORGOTTEN.render()[1]
    assert "session" not in body.lower()


# ---------------------------------------------------------------------------
# 5. the independent review of 4.3.113
# ---------------------------------------------------------------------------
def test_a_closed_window_never_starts_a_hidden_session(dialog):
    """Finding 1: the refusal's session ended, the 0 ms offer is queued, and
    the window is closed (nothing unsaved) before it fires."""
    dialog._settings.set("spot_ambient_diffuser", True)
    _refused_by(dialog, "i1Pro2")
    assert dialog._diffuser_timer.isActive()
    dialog.reject()
    assert not dialog._diffuser_timer.isActive()
    dialog._offer_diffuser()              # even if it fired anyway
    assert [p.diffuser for p in dialog.starts] == [False]


def test_a_hidden_window_is_not_offered_the_diffuser(dialog):
    dialog.answer = "Measure with a homemade diffuser"
    _refused_by(dialog, "i1Pro2")
    dialog.hide()
    dialog._offer_diffuser()
    assert dialog.asked == [] and [p.diffuser for p in dialog.starts] == [False]


def test_the_diffuser_choice_never_leaks_into_the_next_start(dialog, monkeypatch):
    """Finding 2: a Start that returns early (a restart still pending) must
    not hand the diffuser to the user's next plain Start, which tries -a."""
    monkeypatch.setattr(dialog._spotread, "restart_pending", lambda: True)
    monkeypatch.setattr(dialog._spotread, "cancel_restart", lambda: None)
    dialog._start_diffuser_session()
    assert "_diffuser_next" not in dialog.__dict__
    monkeypatch.setattr(dialog._spotread, "restart_pending", lambda: False)
    dialog._on_start_stop()
    assert [p.diffuser for p in dialog.starts] == [False]
    assert not dialog._diffuser_session


def test_an_unrelated_remainder_after_a_bad_line_is_not_swallowed():
    """Finding 3."""
    b = AL.AmbientBlock()
    b.diffuser = True
    assert b.start(" Result is XYZ: 1 2 3, D50 Lab: 1 2 3")
    assert b.feed("     (Bad Daylight temperature)Place instrument on spot") \
        is False
    assert b.feed("     (Bad Daylight temperature)") is True


def test_the_question_says_only_the_diffuser_is_remembered():
    body = M.M_SPOT_DIFFUSER_ASK.render()[1]
    last = body.split("\n\n")[-1]
    assert "If you choose the homemade diffuser, ChromIQ remembers it" in last
    assert "If you cancel, nothing is remembered" in last
    assert "ChromIQ remembers your answer" not in body


def test_the_diffuser_note_stays_after_stop_and_ends_with_the_choice(dialog):
    """Finding 5: the note and the title line stay while Instrument and Mode
    stay (so the take-back link is reachable with no session running), and
    go when either changes."""
    from ui.dialogs.spot_read_dialog import _subtitle_light
    _diffuser_session(dialog)
    dialog._on_session_ended(0)
    assert not dialog._diffuser_banner.isHidden()
    assert "forget" in dialog._diffuser_banner.text()
    assert dialog._subtitle.text() == _subtitle_light(True)
    dialog._mode.setCurrentIndex(0)
    dialog._mode.setCurrentIndex(2)
    assert dialog._diffuser_banner.isHidden()
    assert dialog._subtitle.text() == _subtitle_light()
    _diffuser_session(dialog)
    dialog._on_session_ended(0)
    other = (dialog._instrument.currentIndex() + 1) % dialog._instrument.count()
    dialog._instrument.setCurrentIndex(other)
    assert dialog._diffuser_banner.isHidden()


def test_spotreads_own_lines_lead_to_the_diffuser(dialog, monkeypatch):
    """Integration: the real line sequence of an i1Pro 2 without the head
    (spotread.c 1231 init with -v, 1427-1431 the refusal, then the process
    ends) goes through SpotReadManager into the window, and the remembered
    yes starts spotread again with -e -T."""
    import core.instrument_port as IP
    monkeypatch.setattr(IP, "refused_port", lambda *a, **k: None)
    monkeypatch.delattr(dialog._spotread, "start")      # the real start
    runs: list = []
    monkeypatch.setattr(dialog._spotread._runner, "run",
                        lambda tool, args, cwd, **kw: runs.append(list(args)))
    dialog.answer = "Measure with a homemade diffuser"
    mgr = dialog._spotread
    dialog._on_start_stop()
    assert runs == [["-v", "-c", "1", "-a"]]
    for line in ["Instrument Type:   i1Pro2", "Serial Number:     1234567",
                 "Requested ambient light capability,",
                 "and instrument doesn't support it."]:
        mgr._handle_line(line, lambda _l: None)
    mgr._on_finish(255)
    assert dialog.asked == []                 # not from inside the ending
    assert dialog._diffuser_timer.isActive()
    dialog._offer_diffuser()
    assert dialog.asked == [ASK]
    assert runs[-1] == ["-v", "-c", "1", "-e", "-T"]
    assert dialog._diffuser_session
