"""Issue #224: ambient light readings in Tools > Read single patches.

Read single patches has offered "Ambient (light)" (spotread -a) since the tool
was added, but read it as a colour: the lux and colour temperature lines were
thrown away, the row showed L* far above 100 and a white swatch, Save wrote it
as a reflective .ti3, a brightness-only sensor's "Result is Y:" vanished, an
instrument without ambient ended with only "Session ended.", and the ColorMunki
windows sent the dial to the MEASURE mark. These tests pin the fix, and that
Reflective and Emissive are exactly what they were.

Every spotread line here is built from the format strings of ArgyllCMS 3.5.0
(``spectro/spotread.c`` 1427-1431, 2324-2326, 2964-3105; ``munki.c`` 494,
``i1pro3.c`` 404, ``i1d3.c`` 3743), see
``~/Desktop/ChromIQ-work/2026-12-15_ambient_224/RESEARCH_ARGYLL.md``.
"""
from __future__ import annotations

import csv
import hashlib
import os
import re
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QSettings                       # noqa: E402
from PyQt6.QtGui import QColor                           # noqa: E402
from PyQt6.QtWidgets import QApplication, QLabel         # noqa: E402

from workflow import ambient_light as AL                 # noqa: E402
from workflow.spot_read_manager import SpotReadManager, SpotReadParams  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    return QApplication.instance() or QApplication(sys.argv)


# ---------------------------------------------------------------------------
# spotread's own lines (printf formats of spotread.c, filled in)
# ---------------------------------------------------------------------------
PROMPT = ["", "Place instrument on spot to be measured,",
          "and hit [A-Z] to read white and setup FWA compensation (keyed to letter)",
          "[a-z] to read and make FWA compensated reading from keyed reference",
          "'r' to set reference, 's' to save spectrum,",
          "'f' to report cal. refresh rate, 'F' to measure refresh rate",
          "'h' to toggle high res., 'k' to do a calibration",
          "Hit ESC or Q to exit, instrument switch or any other key to take a reading: "]

SPECTRAL = [
    "",
    " Result is XYZ: 486.100000 502.300000 389.000000, D50 Lab: 181.200000 3.400000 9.900000",
    " Ambient = 502.3 Lux, CCT = 4890K (Duv 0.0021)",
    " Suggested EV @ ISO100 for 502.3 Lux incident light = 7.6",
    " Closest Planckian temperature = 4885K (DE2K 1.2)",
    " Closest Daylight temperature  = 4930K (DE2K 0.8)",
    " Color Rendering Index (Ra) = 95.1 [ R9 = 80.2 ]",
    "  R1  = 96.0  R2  = 97.1  R3  = 95.5  R4  = 94.0  R5  = 95.2  R6  = 96.3  R7  = 94.4",
    "  R8  = 92.1  R9  = 80.2  R10 = 90.0  R11 = 93.3  R12 = 88.1  R13 = 96.7  R14 = 97.9",
    " Television Lighting Consistency Index 2012 (Qa) = 90.0",
    " IES TM-30-15 Rf = 93.00 Rg = 101.00 CCT = 4890 Duv = 0.002100",
]
COLORIMETER = [
    "",
    " Result is XYZ: 210.000000 200.000000 150.000000, D50 Lab: 140.0 5.0 8.0",
    " Ambient = 200.0 Lux, CCT = 3010K (Duv -0.0012)",
    " Suggested EV @ ISO100 for 200.0 Lux incident light = 6.3",
    " Closest Planckian temperature = 3005K (DE2K 0.5)",
    " Closest Daylight temperature  = 3100K (DE2K 3.9)",
]
MONO = ["", " Result is Y: 1800.000000, L*: 250.000000",
        " Ambient = 1800.0 Lux",
        " Suggested EV @ ISO100 for 1800.0 Lux incident light = 9.5"]
BAD = ["", " Result is XYZ: 50.000000 30.000000 300.000000, D50 Lab: 61.0 80.0 -150.0",
       " Ambient = 30.0 Lux, (Bad CCT)",
       " Suggested EV @ ISO100 for 30.0 Lux incident light = 3.6",
       " (Bad Planckian temperature)", " (Bad Daylight temperature)",
       " Color Rendering Index (Ra) = 12.0 [ R9 = -80.0 ] (Caution)"]
REFUSAL = ["Requested ambient light capability,",
           "and instrument doesn't support it."]
WRONG_POS = ["", "", "Spot read failed due to the sensor being in the wrong position",
             "(Sensor should be in ambient position)"]
I1PRO3_HEAD = ["", "", "Spot read failed due to the sensor being in the wrong position",
               "(Ambient measurement adapter should be fitted)"]
I1D3_FILTER = ["", "", "Spot read failed due to the sensor being in the wrong position",
               "(Ambient filter should be used)"]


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


NAMES = ("reading_ready", "ready_to_read", "sensor_wrong_position",
         "ambient_ready", "ambient_refused", "ambient_position_wrong",
         "calibration_prompt", "calibration_finished", "misread")


def _manager(mode: str):
    mgr = SpotReadManager(_StubRunner())
    got: list = []
    for n in NAMES:
        getattr(mgr, n).connect(lambda *a, n=n: got.append((n, a)))
    mgr.start(SpotReadParams(mode=mode), lambda _l: None)
    return mgr, got


def _feed(mgr, lines) -> None:
    for line in lines:
        mgr._handle_line(line, lambda _l: None)


# ---------------------------------------------------------------------------
# 1. the parser
# ---------------------------------------------------------------------------
def test_a_spectral_reading_is_held_until_its_block_is_complete():
    mgr, got = _manager("ambient")
    _feed(mgr, SPECTRAL)
    assert not [g for g in got if g[0] == "ambient_ready"], (
        "the reading must wait for the end of its block")
    _feed(mgr, PROMPT)
    amb = [a[0] for n, a in got if n == "ambient_ready"]
    assert len(amb) == 1
    r = amb[0]
    assert r.lux == pytest.approx(502.3) and r.xyz[1] == pytest.approx(502.3)
    assert (r.cct, r.duv) == (4890.0, 0.0021)
    assert (r.planckian, r.planckian_de) == (4885.0, 1.2)
    assert (r.daylight, r.daylight_de) == (4930.0, 0.8)
    assert (r.ra, r.r9, r.ra_caution) == (95.1, 80.2, False)
    assert r.ev == 7.6 and not r.mono
    names = [n for n, _a in got]
    assert names.index("ambient_ready") < names.index("ready_to_read")
    assert "reading_ready" not in names, "light is never a colour reading"


def test_a_colorimeter_gives_lux_and_colour_temperature_without_ra():
    mgr, got = _manager("ambient")
    _feed(mgr, COLORIMETER + PROMPT)
    r = [a[0] for n, a in got if n == "ambient_ready"][0]
    assert (r.lux, r.cct, r.duv, r.ra) == (200.0, 3010.0, -0.0012, None)


def test_a_brightness_only_sensor_is_read_and_not_lost():
    """Huey, Spyder 3/4/5, SpyderX: "Result is Y:" (inst2_ambient_mono)."""
    mgr, got = _manager("ambient")
    _feed(mgr, MONO + PROMPT)
    r = [a[0] for n, a in got if n == "ambient_ready"][0]
    assert r.mono and r.lux == 1800.0 and r.xyz is None and r.cct is None
    assert r.ev == 9.5


def test_bad_cct_and_caution_are_tolerated():
    mgr, got = _manager("ambient")
    _feed(mgr, BAD + PROMPT)
    r = [a[0] for n, a in got if n == "ambient_ready"][0]
    assert r.lux == 30.0 and r.cct is None and r.planckian is None
    assert r.daylight is None and r.ra == 12.0 and r.ra_caution


def test_a_block_cut_short_by_the_end_of_spotread_is_still_given():
    mgr, got = _manager("ambient")
    _feed(mgr, COLORIMETER[:3])
    mgr._on_finish(0)
    assert [n for n, _a in got if n == "ambient_ready"] == ["ambient_ready"]


def test_two_readings_in_a_row_are_two_readings():
    mgr, got = _manager("ambient")
    _feed(mgr, SPECTRAL + PROMPT + COLORIMETER + PROMPT)
    lux = [a[0].lux for n, a in got if n == "ambient_ready"]
    assert lux == [502.3, 200.0]


def test_a_misread_between_readings_does_not_make_a_reading():
    mgr, got = _manager("ambient")
    _feed(mgr, PROMPT + ["", "", "Spot read failed due to misread (Too much light)",
                         "Hit Esc or Q to give up, any other key to retry:"] + PROMPT)
    assert not [g for g in got if g[0] == "ambient_ready"]
    assert [g for g in got if g[0] == "misread"]


def test_the_refusal_is_recognised():
    mgr, got = _manager("ambient")
    _feed(mgr, REFUSAL)
    assert [n for n, _a in got] == ["ambient_refused"]


@pytest.mark.parametrize("lines,reason,kind", [
    (WRONG_POS, "Sensor should be in ambient position", "dial"),
    (I1PRO3_HEAD, "Ambient measurement adapter should be fitted", "i1pro3"),
    (I1D3_FILTER, "Ambient filter should be used", "filter"),
])
def test_a_wrong_position_carries_its_reason(lines, reason, kind):
    mgr, got = _manager("ambient")
    _feed(mgr, lines + PROMPT)
    pos = [a for n, a in got if n == "ambient_position_wrong"]
    assert pos == [(reason,)]
    assert not [g for g in got if g[0] == "sensor_wrong_position"]
    assert AL.position_reason_kind(reason) == kind


# ---------------------------------------------------------------------------
# 2. Reflective and Emissive: nothing changed
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("mode", ["reflective", "emissive"])
def test_other_modes_never_see_the_ambient_branch(mode):
    mgr, got = _manager(mode)
    _feed(mgr, SPECTRAL + PROMPT + WRONG_POS + REFUSAL)
    names = [n for n, _a in got]
    assert "ambient_ready" not in names and "ambient_refused" not in names
    assert "ambient_position_wrong" not in names
    assert names.count("reading_ready") == 1
    assert "sensor_wrong_position" in names


@pytest.mark.parametrize("mode,flag", [("reflective", None), ("emissive", "-e"),
                                       ("ambient", "-a")])
def test_the_command_lines_are_the_ones_they_were(mode, flag):
    mgr = SpotReadManager(_StubRunner())
    args = mgr._build_args(SpotReadParams(mode=mode))
    want = ["-v", "-c", "1"] + ([flag] if flag else [])
    if mode == "reflective":
        want.append("-s")
    assert args == want
    assert "-T" not in args, "-T would hide the colour temperature in ambient"


def test_a_reflective_reading_is_saved_exactly_as_before(tmp_path):
    from workflow.spot_read_io import SpotReading, write_csv, write_ti3_files
    r = SpotReading(name="Patch 1", xyz=(41.0, 42.5, 35.1), lab=(71.2, 1.1, 2.2))
    write_csv(tmp_path / "a.csv", [r])
    assert (tmp_path / "a.csv").read_text(encoding="utf-8").splitlines() == [
        "name,L,a,b,X,Y,Z,sRGB_hex",
        "Patch 1,71.2000,1.1000,2.2000,41.0000,42.5000,35.1000," + r.hex]
    paths = write_ti3_files(tmp_path / "a", [r])
    assert [p.name for p in paths] == ["a.ti3"]


# ---------------------------------------------------------------------------
# 3. saving and the ISO 3664 line
# ---------------------------------------------------------------------------
def _readings():
    out = []
    for lines in (SPECTRAL, MONO):
        mgr, got = _manager("ambient")
        _feed(mgr, lines + PROMPT)
        out.append([a[0] for n, a in got if n == "ambient_ready"][0])
    out[0].name, out[1].name = "Light 1", "Light 2"
    return out


def test_light_is_saved_as_its_own_csv(tmp_path):
    p = AL.write_ambient_csv(tmp_path / "l.csv", _readings())
    rows = list(csv.reader(p.open(encoding="utf-8")))
    assert rows[0] == AL.CSV_HEAD
    head = rows[0]
    first = dict(zip(head, rows[1]))
    assert first["lux"] == "502.3" and first["CCT_K"] == "4890"
    assert first["Duv"] == "0.0021" and first["daylight_K"] == "4930"
    assert first["planckian_K"] == "4885" and first["Ra"] == "95.1"
    assert first["Y"] == "502.3000"
    second = dict(zip(head, rows[2]))
    assert second["lux"] == "1800.0" and second["CCT_K"] == "" and second["X"] == ""
    assert not list(tmp_path.glob("*.ti3"))


@pytest.mark.parametrize("lux,band", [(100, "dark"), (375, "p2"), (500, "p2"),
                                      (625, "p2"), (626, "between"),
                                      (1500, "p1"), (2500, "p1"),
                                      (2501, "bright")])
def test_the_iso_3664_bands(lux, band):
    assert AL.lux_band(lux) == band


def test_the_line_names_iso_3664_and_the_colour_temperature():
    spectral, mono = _readings()
    text = AL.viewing_note(spectral)
    assert "ISO 3664" in text and "500 lux" in text and "4890 K" in text
    assert "5000 K" in text
    assert "colour temperature" in AL.viewing_note(mono)
    assert "—" not in text


@pytest.mark.parametrize("model,kind", [
    ("ColorMunki", "dial"), ("i1Pro", "i1pro"), ("i1Pro2", "i1pro"),
    ("i1Pro3", "i1pro3"), ("i1Pro3 Plus", "i1pro3"),
    ("i1 DisplayPro, ColorMunki Display", None), ("Spyder5", None), ("", None)])
def test_which_instrument_gets_which_words(model, kind):
    assert AL.ambient_kind(model) == kind


# ---------------------------------------------------------------------------
# 4. the dial
# ---------------------------------------------------------------------------
#: sha256 of the raw ARGB pixels of dial(), ink #202020, accent #0f7a5a,
#: device pixel ratio 1. RE-PINNED DELIBERATELY on 2026-12-15: the owner chose
#: variant D of four shown to him on screen (one size for every mark, one gap
#: to the ring, the projector mark at three o'clock, the sun inside a slightly
#: taller body and drawn in every picture). The 4.3.109 calibrate/measure
#: pixels and the 4.3.110 sun above the body are gone on purpose; a change to
#: these hashes needs the owner's eye on the new picture first.
#: RE-PINNED AGAIN the same day, deliberately: the review's clearance fix
#: (marks a little smaller and further out, the bar's round end inside the
#: ring) so that at 150 px on a 100 % screen nothing runs into anything.
APPROVED = {
    ("ambient", 150): "3b840b4f0b0c2891356eb9055dca21637cf4647a0ead04c3a53d636171be6e59",
    ("ambient", 260): "bee574dbec8d7ecf385c5e2eb9fb4c4c1f1465a541edea9af15fdae078803c5c",
    ("calibrate", 150): "8a63c27dd031782660803ae3c77d1e5f8c387ace47d14c2f4a0a871561cb501b",
    ("calibrate", 260): "9d0cb485d3b2ef7106947e891dabae1d42030943aed2848bca1b4a48b5d38730",
    ("measure", 150): "447893af7cf2f1463f2287d794284959e769f794efe37c448114f339fd62b434",
    ("measure", 260): "25cfb12c2b4dae3fd5ae5b327cc810a44d3b3dd125d66228544852f6c6a9d839",
}


class _Dpr1:
    def devicePixelRatioF(self) -> float:
        return 1.0


def _hash(pix) -> str:
    img = pix.toImage()
    return hashlib.sha256(bytes(img.constBits().asarray(img.sizeInBytes()))).hexdigest()


@pytest.mark.skipif(sys.platform != "darwin",
                    reason="the approved pixels were drawn by Qt on macOS")
@pytest.mark.parametrize("position,size", sorted(APPROVED))
def test_the_approved_pictures_are_pixel_identical(monkeypatch, position, size):
    from ui import dial_pictogram as DP
    monkeypatch.setattr(DP, "_ink", lambda w: QColor("#202020"))
    monkeypatch.setattr(DP, "_accent", lambda w: QColor("#0f7a5a"))
    assert _hash(DP.dial(position, _Dpr1(), size)) == APPROVED[(position, size)]


def test_the_ambient_picture_points_at_twelve_and_wears_the_accent_there():
    from ui.dial_pictogram import dial
    amb = dial("ambient", None, 240).toImage()
    assert amb != dial("measure", None, 240).toImage()
    assert amb != dial("calibrate", None, 240).toImage()
    rows = []
    for y in range(0, amb.height(), 2):
        for x in range(0, amb.width(), 2):
            c = amb.pixelColor(x, y)
            if c.alpha() > 200 and c.saturation() > 120 and c.value() > 90:
                rows.append(y)
                break
    assert rows and max(rows) < amb.height() * 0.40, (
        "the accent (bar and sun) must all sit in the top part of the face")


@pytest.mark.parametrize("size", [520, 1040])
def test_the_sun_sits_inside_the_body_between_edge_and_ring(size):
    """The owner's choice of 2026-12-15: the sun is printed on the face, as on
    his i1Studio, between the body's top edge and the ring, touching neither.
    Down the dial's centre line of the CALIBRATE picture (where the sun is ink
    and the bar is elsewhere), from the top: background, the top outline, a
    gap, the sun (ray, gap, disc, gap, ray), a gap, the ring.

    Measured where every gap is several pixels wide (520 and 1040), so the
    answer does not hang on how one rasterizer shades a one-pixel gap; the
    smallest size is held by the 150 px, 100 % clearance test in
    tests/test_colormunki_dial_pictogram.py."""
    from ui.dial_pictogram import dial
    img = dial("calibrate", None, size).toImage()
    w = img.width()
    x = round(w * 0.48)                                  # the dial's centre line

    def kind(y):
        c = img.pixelColor(x, y)
        return "." if c.alpha() < 40 else "i"
    column = "".join(kind(y) for y in range(0, round(w * 0.35)))
    m = re.match(r"(\.+)(i+)(\.+)(i+\.+i+\.+i+)(\.+)(i+)", column)
    assert m, column
    assert len(m.group(4)) >= w * 0.06, "the sun is too small to read"
    top = len(m.group(1)) + len(m.group(2)) // 2
    edge = [img.pixelColor(xx, top).alpha() for xx in range(round(w * 0.22), x + 1)]
    assert min(edge) > 200, "the top edge of the body is broken above the sun"
    # and in the ambient picture that same sun wears the accent
    amb = dial("ambient", None, size).toImage()
    mid = len(m.group(1)) + len(m.group(2)) + len(m.group(3)) + len(m.group(4)) // 2
    assert amb.pixelColor(x, mid).saturation() > 120, "the sun is not accented"


# ---------------------------------------------------------------------------
# 5. the window
# ---------------------------------------------------------------------------
@pytest.fixture()
def dialog(tmp_path, monkeypatch):
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.dialogs.spot_read_dialog import SpotReadDialog
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    asked = []

    class _D(SpotReadDialog):
        def _ask(self, box):
            asked.append(box.text())
            return None

    dlg = _D(ArgyllRunner(s), s, None)
    dlg.asked = asked
    monkeypatch.setattr("PyQt6.QtWidgets.QDialog.exec", lambda self: 0)
    yield dlg
    dlg._unsaved = False
    dlg._other_list["_unsaved"] = False
    dlg.deleteLater()


def _ambient_reading(lines=SPECTRAL):
    mgr, got = _manager("ambient")
    _feed(mgr, lines + PROMPT)
    return [a[0] for n, a in got if n == "ambient_ready"][0]


def test_the_line_under_the_title_follows_the_mode(dialog):
    """In Ambient (light) the line under the title speaks of the light, not of
    L*a*b* values, and it comes back when Mode goes back to a colour mode."""
    colour = dialog._subtitle.text()
    assert "L*a*b*" in colour
    dialog._mode.setCurrentIndex(2)                      # Ambient
    light = dialog._subtitle.text()
    assert "light" in light and "colour temperature" in light
    assert "L*a*b*" not in light
    dialog._mode.setCurrentIndex(0)                      # back to Reflective
    assert dialog._subtitle.text() == colour


def _says_light(dlg) -> bool:
    return "light you look at" in dlg._subtitle.text()


def test_the_line_under_the_title_follows_the_list_with_a_cr30_by_hand(dialog):
    """Ambient, then the CR30 chosen by hand: the colour list is shown, so
    the line speaks of colours (review of the 4.4.11 branch, path 1)."""
    from ui.dialogs.spot_read_dialog import _INSTRUMENT_KEYS
    dialog._mode.setCurrentIndex(2)
    assert dialog._list_kind == "light" and _says_light(dialog)
    dialog._instrument.setCurrentIndex(_INSTRUMENT_KEYS.index("cr30"))
    assert dialog._list_kind == "colour" and not _says_light(dialog)
    dialog._instrument.setCurrentIndex(0)
    assert dialog._list_kind == "light" and _says_light(dialog)


def test_the_line_under_the_title_follows_the_list_after_a_helper_session(dialog):
    """A helper session (i1Pro 3 conditions, i1Pro 2 dual scan) leaves the
    manager on the helper; Ambient chosen then shows the light list, and the
    line must say so, before Start and after it (paths 2 and 3)."""
    dialog._manager = dialog._helper_mgr
    dialog._mode.setCurrentIndex(2)
    assert dialog._list_kind == "light" and _says_light(dialog)
    dialog._manager = dialog._spotread          # what Start does
    dialog._sync_list()
    assert dialog._list_kind == "light" and _says_light(dialog)


def test_the_line_under_the_title_follows_a_cr30_found_at_start(dialog, monkeypatch):
    """Detect automatically settles on a CR30 at Start with Mode at Ambient:
    Start shows the colour list, and the line follows it (path 4)."""
    dialog._mode.setCurrentIndex(2)
    assert _says_light(dialog)
    monkeypatch.setattr(dialog, "_chosen_reader", lambda: "cr30")
    monkeypatch.setattr(dialog, "_start_cr30_session", lambda: None)
    dialog._on_start_stop()
    assert dialog._list_kind == "colour" and not _says_light(dialog)


def test_ambient_has_its_own_view_and_the_patch_table_comes_back(dialog):
    patch = dialog._table
    split = dialog._split
    assert split.indexOf(patch) == 0
    headers = [patch.horizontalHeaderItem(i).text() for i in range(patch.columnCount())]
    dialog._on_reading((41.0, 42.5, 35.1), (71.2, 1.1, 2.2))
    dialog._mode.setCurrentIndex(2)                      # Ambient
    assert split.indexOf(dialog._amb_view) == 0 and split.indexOf(patch) == -1
    assert dialog._table is dialog._amb_table and dialog._readings == []
    assert "colour reading" in dialog._status.text()
    dialog._on_ambient_reading(_ambient_reading())
    t = dialog._amb_table
    assert [t.horizontalHeaderItem(i).text() for i in range(5)] == [
        "Name", "Time", "Lux", "Colour temperature", "Ra"]
    assert t.item(0, 2).text() == "502.3" and t.item(0, 3).text() == "4890 K"
    assert "ISO 3664" in dialog._amb_note.text()
    assert not dialog._avg_btn.isEnabled()
    dialog._mode.setCurrentIndex(0)                      # back to Reflective
    assert split.indexOf(patch) == 0 and dialog._table is patch
    assert [patch.horizontalHeaderItem(i).text()
            for i in range(patch.columnCount())] == headers
    assert patch.rowCount() == 1 and len(dialog._readings) == 1
    assert "light reading" in dialog._status.text()
    dialog._mode.setCurrentIndex(2)
    assert len(dialog._readings) == 1 and dialog._amb_table.rowCount() == 1


def test_a_mono_reading_shows_lux_and_says_why_there_is_no_temperature(dialog):
    dialog._mode.setCurrentIndex(2)
    dialog._on_ambient_reading(_ambient_reading(MONO))
    t = dialog._amb_table
    assert t.item(0, 2).text() == "1800.0" and t.item(0, 3).text() == ""
    assert "brightness only" in t.item(0, 3).toolTip()


def test_saving_light_writes_a_csv_and_never_a_ti3(dialog, tmp_path, monkeypatch):
    dialog._mode.setCurrentIndex(2)
    dialog._on_ambient_reading(_ambient_reading())
    target = tmp_path / "out" / "lights.csv"
    target.parent.mkdir()
    monkeypatch.setattr("ui.widgets.save_file_dialog", lambda *a, **k: str(target))
    monkeypatch.setattr("ui.dialogs.spot_read_dialog.inform", lambda *a, **k: None)
    assert dialog._on_save()
    assert [p.name for p in target.parent.iterdir()] == ["lights.csv"]
    assert target.read_text(encoding="utf-8").startswith("name,time,lux,CCT_K")


def test_the_refusal_says_which_instruments_can(dialog):
    dialog._mode.setCurrentIndex(2)
    dialog._on_ambient_refused()
    assert dialog.asked == ["This instrument cannot measure light"]
    dialog._on_session_ended(255)
    assert dialog._status.text().startswith("This instrument cannot measure light")


def _spy_dial(monkeypatch):
    from ui import dial_pictogram
    real, seen = dial_pictogram.dial, []

    def spy(pos, widget=None, size=260):
        seen.append(pos)
        return real(pos, widget, size)
    monkeypatch.setattr(dial_pictogram, "dial", spy)
    return seen


def _window_text(monkeypatch, dialog, call):
    from PyQt6.QtWidgets import QDialog
    grabbed = {}

    def capture(self):
        grabbed["dlg"] = self
        return 0
    monkeypatch.setattr(QDialog, "exec", capture)
    call()
    return " ".join(w.text() for w in grabbed["dlg"].findChildren(QLabel))


@pytest.mark.parametrize("reported,reason,position,words", [
    ("ColorMunki", "Sensor should be in ambient position", "ambient", "ambient position"),
    ("", "Sensor should be in ambient position", "ambient", "ambient position"),
    ("i1Pro3", "Ambient measurement adapter should be fitted", None, "ambient light head"),
    ("", "Ambient filter should be used", None, "diffuser"),
    ("", "", None, "not set up for measuring light"),
])
def test_the_wrong_position_window_per_instrument(dialog, monkeypatch, reported,
                                                  reason, position, words):
    dialog._mode.setCurrentIndex(2)
    dialog._detected_instrument = reported
    seen = _spy_dial(monkeypatch)
    text = _window_text(monkeypatch, dialog,
                        lambda: dialog._on_ambient_position_wrong(reason))
    assert seen == ([position] if position else [])
    assert words in text


@pytest.mark.parametrize("reported,position,words", [
    ("ColorMunki", "ambient", "ambient position"),
    ("i1Pro2", None, "ambient light measuring head"),
    ("i1Pro3", None, "ambient light measuring head"),
    ("", None, "Follow its manual"),
])
def test_calibration_complete_in_ambient_mode(dialog, monkeypatch, reported,
                                              position, words):
    dialog._mode.setCurrentIndex(2)
    dialog._detected_instrument = reported
    seen = _spy_dial(monkeypatch)
    text = _window_text(monkeypatch, dialog, dialog._on_calibration_finished)
    assert seen == ([position] if position else [])
    assert words in text


def test_the_calibration_itself_still_points_at_the_gear_in_ambient(dialog, monkeypatch):
    """Ambient calibration is a dark calibration at the calibration position
    (munki_imp.c 1722-1727): the gear first, the sun only after it."""
    dialog._mode.setCurrentIndex(2)
    dialog._detected_instrument = "ColorMunki"
    seen = _spy_dial(monkeypatch)
    _window_text(monkeypatch, dialog, dialog._on_calibration_prompt)
    _window_text(monkeypatch, dialog, dialog._on_calibration_position_wrong)
    assert seen == ["calibrate", "calibrate"]


@pytest.mark.parametrize("reported,told", [("i1Pro", True), ("i1Pro2", True),
                                           ("i1Pro3", False), ("ColorMunki", False)])
def test_the_i1pro_head_is_named_before_the_first_light_reading(dialog, reported, told):
    dialog._mode.setCurrentIndex(2)
    dialog._detected_instrument = reported
    dialog._head_told = False
    dialog._on_ready()
    dialog._on_ready()
    assert dialog.asked == (["Fit the ambient light head first"] if told else [])


def test_the_ready_line_speaks_of_light_only_in_ambient(dialog):
    dialog._on_ready()
    assert "place the instrument on a colour" in dialog._status.text()
    dialog._mode.setCurrentIndex(2)
    dialog._on_ready()
    assert "facing the light" in dialog._status.text()


def test_closing_counts_and_saves_both_lists(dialog, tmp_path, monkeypatch):
    from workflow import measurement_messages as M
    dialog._on_reading((41.0, 42.5, 35.1), (71.2, 1.1, 2.2))
    dialog._mode.setCurrentIndex(2)
    dialog._on_ambient_reading(_ambient_reading())
    rendered = []
    saved = []
    monkeypatch.setattr(type(dialog), "_on_save",
                        lambda self: saved.append(self._list_kind) or True)
    from PyQt6.QtWidgets import QMessageBox

    def answer_save(self, box):
        rendered.append(box.informativeText())
        return next(b for b in box.buttons() if b.text() == "Save")
    monkeypatch.setattr(type(dialog), "_ask", answer_save)
    assert dialog._may_close()
    assert rendered == [M.M_SPOT_UNSAVED.render(n=2)[1]]
    assert saved == ["light", "colour"]
    _ = QMessageBox


# ---------------------------------------------------------------------------
# 6. the independent review (2026-12-15)
# ---------------------------------------------------------------------------
def test_a_cr30_chosen_after_ambient_shows_and_fills_the_colour_list(dialog):
    """Finding 1, route 1: Instrument = CR30 after Mode = Ambient. Mode is
    greyed and still says Ambient, but a CR30 reads colours: the patch table
    is shown, its readings land there, and the light list is kept."""
    from ui.dialogs.spot_read_dialog import _INSTRUMENT_KEYS
    dialog._mode.setCurrentIndex(2)
    dialog._on_ambient_reading(_ambient_reading())
    assert dialog._light_list()
    dialog._instrument.setCurrentIndex(_INSTRUMENT_KEYS.index("cr30"))
    assert dialog._mode.currentIndex() == 2 and not dialog._mode.isEnabled()
    assert not dialog._light_list() and dialog._table is dialog._patch_table
    dialog._on_reading((41.0, 42.5, 35.1), (71.2, 1.1, 2.2))
    assert [type(r).__name__ for r in dialog._readings] == ["SpotReading"]
    assert [type(r).__name__ for r in dialog._other_list["_readings"]] == [
        "AmbientReading"]
    dialog._instrument.setCurrentIndex(_INSTRUMENT_KEYS.index("argyll"))
    assert dialog._light_list()
    assert [type(r).__name__ for r in dialog._readings] == ["AmbientReading"]


def test_detect_automatically_settling_on_a_cr30_uses_the_colour_list(
        dialog, monkeypatch):
    """Finding 1, route 2: Detect automatically with a CR30 attached and
    Mode at Ambient."""
    started = []
    monkeypatch.setattr(type(dialog), "_chosen_reader", lambda self: "cr30")
    monkeypatch.setattr(type(dialog), "_start_cr30_session",
                        lambda self: started.append(self._list_kind))
    dialog._mode.setCurrentIndex(2)
    assert dialog._light_list()
    dialog._on_start_stop()
    assert started == ["colour"] and dialog._table is dialog._patch_table


def test_a_colour_reading_never_lands_in_the_light_list(dialog, tmp_path,
                                                         monkeypatch):
    """Whatever delivered it: the light list is kept and Save works."""
    dialog._mode.setCurrentIndex(2)
    dialog._on_ambient_reading(_ambient_reading())
    dialog._on_reading((41.0, 42.5, 35.1), (71.2, 1.1, 2.2))
    assert not dialog._light_list()
    assert all(type(r).__name__ == "SpotReading" for r in dialog._readings)
    dialog._show_selected_note()                 # must not raise
    dialog._mode.setCurrentIndex(0)
    dialog._mode.setCurrentIndex(2)
    assert dialog._light_list() and len(dialog._readings) == 1
    monkeypatch.setattr("ui.widgets.save_file_dialog",
                        lambda *a, **k: str(tmp_path / "l.csv"))
    monkeypatch.setattr("ui.dialogs.spot_read_dialog.inform",
                        lambda *a, **k: None)
    assert dialog._on_save()
    assert (tmp_path / "l.csv").exists()


def test_clear_takes_the_note_away_and_undo_brings_it_back(dialog,
                                                           monkeypatch):
    """Finding 3: no note about a reading that is no longer listed."""
    dialog._mode.setCurrentIndex(2)
    dialog._on_ambient_reading(_ambient_reading())
    assert dialog._amb_note.isVisibleTo(dialog)
    monkeypatch.setattr(type(dialog), "_confirm_clear", lambda self: True)
    dialog._on_clear()
    assert not dialog._amb_note.isVisibleTo(dialog)
    dialog._on_clear()                                   # undo
    assert dialog._amb_note.isVisibleTo(dialog)
    assert dialog._amb_note.text().startswith(dialog._readings[0].name)


def test_saving_both_lists_on_close_keeps_an_emissive_colour_list(
        dialog, monkeypatch):
    """Finding 4: the colour list was read as Emissive; it is saved with
    Mode at Emissive, and Mode is put back afterwards."""
    dialog._mode.setCurrentIndex(1)                      # Emissive
    dialog._on_reading((41.0, 42.5, 35.1), (71.2, 1.1, 2.2))
    dialog._mode.setCurrentIndex(2)
    dialog._on_ambient_reading(_ambient_reading())
    saved = []
    monkeypatch.setattr(type(dialog), "_on_save", lambda self: saved.append(
        (self._list_kind, self._mode.currentIndex())) or True)
    assert dialog._save_both_lists()
    assert saved == [("light", 2), ("colour", 1)]
    assert dialog._mode.currentIndex() == 2 and dialog._light_list()


def test_a_cautioned_ra_is_shown_and_saved(dialog, tmp_path):
    """Finding 2: ArgyllCMS's "(Caution)" after the Ra is not dropped: the
    Ra cell carries a mark and a tooltip, the note says it, the CSV has a
    Ra_caution column."""
    from workflow import measurement_messages as M
    caution = M.M_SPOT_AMBIENT_RA_CAUTION.render()[1]
    dialog._mode.setCurrentIndex(2)
    dialog._on_ambient_reading(_ambient_reading(BAD))
    cell = dialog._amb_table.item(0, 4)
    assert cell.text().startswith("⚠") and "12.0" in cell.text()
    assert cell.toolTip() == caution
    assert caution in dialog._amb_note.text()
    dialog._on_ambient_reading(_ambient_reading())
    assert dialog._amb_table.item(1, 4).text() == "95.1"
    assert caution not in dialog._amb_note.text()
    p = AL.write_ambient_csv(tmp_path / "c.csv", dialog._readings)
    rows = [dict(zip(AL.CSV_HEAD, r))
            for r in list(csv.reader(p.open(encoding="utf-8")))[1:]]
    assert [r["Ra_caution"] for r in rows] == ["yes", "no"]
    mono = AL.write_ambient_csv(tmp_path / "m.csv", _readings()[1:])
    assert dict(zip(AL.CSV_HEAD, list(csv.reader(
        mono.open(encoding="utf-8")))[1]))["Ra_caution"] == ""


def test_after_an_ambient_cap_calibration_the_head_is_kept_on(dialog,
                                                              monkeypatch):
    """Finding 5: spotread asked "Place ambient adapter and cap on the
    instrument," (inst_calc_man_am_dark), so the head may be on already."""
    from workflow import measurement_messages as M
    mgr = dialog._spotread
    mgr._handle_line("Place ambient adapter and cap on the instrument,",
                     lambda _l: None)
    assert mgr.asked_for_ambient_cap
    dialog._mode.setCurrentIndex(2)
    dialog._detected_instrument = "i1Pro2"
    text = _window_text(monkeypatch, dialog, dialog._on_calibration_finished)
    title = M.M_SPOT_AMBIENT_CAL_DONE_HEAD_ON.render()[0]
    assert title in text and "keep it on" in text
    assert M.M_SPOT_AMBIENT_CAL_DONE_HEAD.render()[0] not in text
    other, _got = _manager("ambient")              # a stub runner
    _feed(other, ["Place ambient adapter and cap on the instrument,"])
    assert other.asked_for_ambient_cap
    other.start(SpotReadParams(mode="ambient"), lambda _l: None)
    assert not other.asked_for_ambient_cap       # per session


def test_no_stale_kept_note_after_the_cr30_takes_the_colour_list(dialog):
    """Seen on screen: Ambient with one colour reading says the colour
    reading is kept; choosing a CR30 then shows that list, and the note must
    not stay on the status line."""
    from ui.dialogs.spot_read_dialog import _INSTRUMENT_KEYS
    dialog._on_reading((41.0, 42.5, 35.1), (71.2, 1.1, 2.2))
    dialog._mode.setCurrentIndex(2)
    assert "colour reading" in dialog._status.text()
    dialog._instrument.setCurrentIndex(_INSTRUMENT_KEYS.index("cr30"))
    assert "colour reading" not in dialog._status.text()
    assert "Start session" in dialog._status.text()
