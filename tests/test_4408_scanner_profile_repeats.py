"""4.3.108: repeated patches cannot pull an ordinary scanner or camera
profile either.

Measured on screen (simulated framed chart, Usage scenario "A profile for my
scanner or camera, for everyday scanning", cLUT): colprof fitted the frame's
and the cross's 64 identical blacks as 64 points and the profile's black came
out too light. Every scanner or camera build with a table (cLUT) profile type
now averages the frame's and the cross's rows printed with the same device
values before colprof (every other row as it is), as step 1 of the camera printer entry does
(`_average_repeats_for_colprof`); the DCP still fits every row as the camera
read it. A shaper + matrix profile is built as before: its black got worse
with the repeats averaged. The printer path (Build Profile tab, and the
scanner's printer scenario) is not touched.
"""
from __future__ import annotations

import inspect

from tests.test_4408_camera_reference_repeats import _files


def _window():
    from ui.dialogs.scanin_camera_printer import CameraPrinterMixin
    from ui.dialogs.scanin_dialog import ScannerProfileDialog

    class _W(CameraPrinterMixin):
        _camera_build = None
        _as_read_ti3 = None
        ptype = "x"
        # A1 to A4 marked as the frame's by the chart's layout
        _layout = {"edge_frame": {"mode": "greys", "patches": [
            {"loc": f"A{i}"} for i in range(1, 5)]}}
        avg = ScannerProfileDialog._average_repeats_for_colprof

        def _current_main_vals(self):
            return {"ptype": self.ptype, "quality": "h"}
    return _W()


def _framed(tmp_path):
    return _files(tmp_path,
                  [("A1", 0, 0, 0), ("A2", 100, 100, 100), ("A3", 0, 0, 0),
                   ("A4", 50, 20, 10)],
                  [("A01", 1.0, 1.0, 1.0, 2.0, 2.0, 2.0),
                   ("A02", 84, 87, 71, 85, 85, 85),
                   ("A03", 2.0, 2.0, 2.0, 4.0, 4.0, 4.0),
                   ("A04", 20, 15, 10, 30, 18, 12)])


def test_an_ordinary_build_averages_and_the_dcp_gets_every_row(tmp_path):
    ti2, ti3 = _framed(tmp_path)
    before = ti3.read_bytes()
    w = _window()
    w.avg(ti3, tmp_path / "c")
    assert "NUMBER_OF_SETS 3" in ti3.read_text(encoding="utf-8")
    assert w._as_read_ti3 == before
    raw = w._unbalanced_reference_ti3(ti3)
    try:
        assert raw.read_bytes() == before
        assert raw.name == ti3.name
    finally:
        import shutil
        shutil.rmtree(raw.parent)


def test_without_repeats_nothing_changes_and_the_dcp_gets_the_file(tmp_path):
    ti2, ti3 = _files(tmp_path,
                      [("A1", 0, 0, 0), ("A2", 100, 100, 100)],
                      [("A01", 1.0, 1.0, 1.0, 2.0, 2.0, 2.0),
                       ("A02", 84, 87, 71, 85, 85, 85)])
    before = ti3.read_bytes()
    w = _window()
    w._as_read_ti3 = b"left from an earlier build"
    w.avg(ti3, tmp_path / "c")
    assert ti3.read_bytes() == before
    assert w._as_read_ti3 is None
    assert w._unbalanced_reference_ti3(ti3) is None


def test_a_standard_target_without_a_ti2_is_left_alone(tmp_path):
    _ti2, ti3 = _framed(tmp_path)
    before = ti3.read_bytes()
    w = _window()
    w.avg(ti3, tmp_path / "it8")
    assert ti3.read_bytes() == before
    assert w._as_read_ti3 is None


def test_a_camera_reference_is_left_to_its_own_step(tmp_path):
    _ti2, ti3 = _framed(tmp_path)
    before = ti3.read_bytes()
    w = _window()
    w._camera_build = {"mode": "reference"}
    w.avg(ti3, tmp_path / "c")
    assert ti3.read_bytes() == before
    assert w._as_read_ti3 is None


def test_a_failure_never_fails_the_build(tmp_path, monkeypatch):
    from workflow.camera_printer import values as V
    _ti2, ti3 = _framed(tmp_path)

    def boom(*a, **k):
        raise RuntimeError("no")
    monkeypatch.setattr(V, "average_repeated_patches", boom)
    w = _window()
    w.avg(ti3, tmp_path / "c")
    assert w._as_read_ti3 is None


def test_the_build_averages_before_colprof_and_the_printer_path_does_not():
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    src = inspect.getsource(ScannerProfileDialog._build_profile)
    i = src.index("self._balance_camera_reference(combined, base)")
    j = src.index("self._average_repeats_for_colprof(combined, base)")
    k = src.index("scanner_colprof.make_profile_params(")
    assert i < j < k
    assert "self._dcp_fit_job(raw or combined" in src
    for name in ("_build_printer_profile", "_execute_printer"):
        fn = getattr(ScannerProfileDialog, name, None)
        if fn is not None:
            assert "average_repeat" not in inspect.getsource(fn)
    from workflow import profile_builder
    assert "average_repeated_patches" not in inspect.getsource(profile_builder)


def test_a_matrix_profile_is_built_exactly_as_before(tmp_path):
    """Measured: a shaper + matrix profile's black got worse with the
    repeats averaged, so only the table types (cLUT) average."""
    _ti2, ti3 = _framed(tmp_path)
    before = ti3.read_bytes()
    for ptype in ("s", "m"):
        w = _window()
        w.ptype = ptype
        w.avg(ti3, tmp_path / "c")
        assert ti3.read_bytes() == before
        assert w._as_read_ti3 is None
    w = _window()
    w.ptype = "l"
    w.avg(ti3, tmp_path / "c")
    assert ti3.read_bytes() != before


def test_the_reading_gets_every_row_back_when_the_build_ends(tmp_path):
    """The review of 4.3.108: the .ti3 beside the profile is the measurement.
    Left averaged, another light's DCP compared with it row by row reported
    "another chart", and the user kept fewer rows than were printed."""
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    _ti2, ti3 = _framed(tmp_path)
    before = ti3.read_bytes()
    named = tmp_path / "named.ti3"
    gone = tmp_path / "removed.ti3"
    w = _window()
    w.avg(ti3, tmp_path / "c")
    named.write_bytes(ti3.read_bytes())          # `_apply_profile_name`'s copy
    w._restore_ti3[1].extend([named, gone])
    assert ti3.read_bytes() != before
    ScannerProfileDialog._put_reading_back(w)
    assert ti3.read_bytes() == before
    assert named.read_bytes() == before
    assert not gone.exists()                     # a removed file stays removed
    assert w._restore_ti3 is None
    ScannerProfileDialog._put_reading_back(w)    # twice is harmless


def test_a_camera_reference_gets_its_balanced_rows_back(tmp_path):
    from workflow.camera_printer import values as V
    _ti2, ti3 = _framed(tmp_path)
    w = _window()
    w._camera_build = {"mode": "reference"}
    w._balance_camera_reference(ti3, tmp_path / "c")
    assert w._camera_build["averaged_rows"] == 1
    data, paths = w._restore_ti3
    assert paths == [ti3]
    assert data.decode().count("\n") > ti3.read_text(encoding="utf-8").count("\n")
    assert "NUMBER_OF_SETS 4" in data.decode()
    assert V.read_ti3_columns  # the record reads the averaged file first


def test_every_ending_puts_the_reading_back_and_the_named_copy_counts():
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    fin = inspect.getsource(ScannerProfileDialog._finish)
    assert fin.index("self._put_reading_back()") < fin.index("_previous_ti3")
    src = inspect.getsource(ScannerProfileDialog._build_profile)
    assert src.index("self._restore_ti3 = None") < src.index(
        "self._balance_camera_reference(combined, base)")
    assert "held[1].append(Path(combined))" in src
    rel = inspect.getsource(ScannerProfileDialog._release_dcp_thread)
    assert "self._put_reading_back()" in rel


def test_a_failed_colprof_puts_the_reading_back_before_the_archive():
    """The archive put back on a failure is the previous profile's own
    .ti3: written after the reading, it wins (the second review)."""
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    src = inspect.getsource(ScannerProfileDialog._build_profile)
    fail = src[src.index("_remove_empty_icc(icc)"):]
    assert fail.index("self._put_reading_back()") < fail.index(
        "self._restore_archived_profile(stash)")
