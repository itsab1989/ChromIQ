"""4.3.97: "Another program is using the table" names the program.

crismi2 (#129, 4.3.96) saw "another program is using it (?)": the job passes the names
under ``programs`` (``holders_macos``: ``[{"how": "connected", "program": "4D"}]``), the
window read ``holders`` / ``names``. The earlier test fed an EMPTY detail, so "?" was
always the expected answer. These feed the real shapes, made by the real producers.

Since fix/4397-holder (merged on release/4.3.97) a program only "connected" no longer refuses
START; the window must name the program on both ways the table can be found in use: the
refusal before the opening (an exclusive owner) and ChromIQ's own opening refused as busy.
"""
from __future__ import annotations

import pytest

from tests.i1io_table.test_window import open_window, settings  # noqa: F401
from ui.i1io_table_window import busy_holder_text
from workflow.i1io.table import usb_system as us


def test_an_owner_is_named_from_the_macos_detail():
    """Merged with fix/4397-holder: only an exclusive owner is "held"; its name is shown."""
    check = us.holders_macos(["exclusive owner: 4D (pid 12)"])
    assert check.state == "held"
    assert check.detail == {"programs": [{"how": "exclusive owner", "program": "4D"}],
                            "connected_not_blocking": []}
    assert busy_holder_text(check.detail) == "4D"


def test_several_programs_each_once_in_order():
    # the busy-open detail (job.py): the owners first, then the "connected" ones
    detail = {"programs": [{"how": "exclusive owner", "program": "4D"},
                           {"how": "connected", "program": "Some App"},
                           {"how": "connected", "program": "4D"}]}
    assert busy_holder_text(detail) == "4D, Some App"
    check = us.holders_macos(["connected: 4D (pid 12)",
                              "exclusive owner: Some App (pid 40)",
                              "exclusive owner: Some App (pid 41)",
                              "connected: this program (pid 1)"])
    assert busy_holder_text(check.detail) == "Some App"


@pytest.mark.parametrize("detail, shown", [
    ({"kernel_drivers": [], "programs": ["argyll-spot"], "complete": True}, "argyll-spot"),
    ({"holders": ["Old Key"]}, "Old Key"),
    ({"names": ["Older Key"]}, "Older Key"),
    ({"programs": []}, "?"),
    ({}, "?"),
])
def test_the_linux_shape_the_old_keys_and_nothing(detail, shown):
    assert busy_holder_text(detail) == shown


# ---- through the REAL window, from the REAL job's ending (review HOLDER_SAFETY, both SHOULDs) ---
# The job's refusal is produced by the job itself (the test harness's simulated table), handed
# to the window's own result handler (_on_refused -> _show_open_refused -> _show), and the text
# is read back from the window's own label: these fail if the window shows "(?)".

def _pf(holders):
    from tests.i1io_table import job_harness as H
    ok = H.OK_PREFLIGHT
    return us.Preflight(ok.system, ok.usb, ok.instrument, holders, ok.i1profiler)


def _window_page_for(qtbot, monkeypatch, tmp_path, settings, res):
    win, *_ = open_window(qtbot, monkeypatch, tmp_path, settings)
    win._on_refused(res)
    return win._page_id, win._title.text(), win._text.text()


def test_the_window_names_the_program_when_start_is_refused_before_the_opening(
        qtbot, monkeypatch, tmp_path, settings):  # noqa: F811
    from tests.i1io_table import job_harness as H
    from workflow.i1io.table import job as J
    held = us.holders_macos(["exclusive owner: 4D (pid 12)", "connected: Other (pid 13)"])
    opened = []
    job, sim, _t = H.make_job(preflight=_pf(held))
    job._open_transport = lambda: opened.append(1)
    res = H.Person(job, sim).drive(job.open())
    assert (res.kind, res.reason, res.step) == (J.Kind.REFUSED,
                                                "table_held_by_another_program", "open")
    assert opened == [] and sim.received == []
    page, title, text = _window_page_for(qtbot, monkeypatch, tmp_path, settings, res)
    assert page == "open_refused"
    assert title == "Another program is using the table"
    assert "(4D)" in text and "(?)" not in text


@pytest.mark.parametrize("code", [-3, -6])          # libusb ACCESS, BUSY at the claim
def test_the_window_names_the_program_when_the_opening_is_refused_as_busy(
        qtbot, monkeypatch, tmp_path, settings, code):  # noqa: F811
    import core.usb_library as ul
    from tests.i1io_table import job_harness as H
    from tests.i1io_table.test_job_usb_open import FakeDev, _patch_usb, _usb_error
    from workflow.i1io.table import job as J
    from workflow.i1io.table import session_table as tbl
    monkeypatch.setattr(ul, "table_backend", lambda s=None, dll_path=None: ul.TableBackend(
        object(), "libusb1"))
    monkeypatch.setattr(tbl, "check_usb_available", lambda: None)
    dev = FakeDev(fail_at="claim_interface", exc=_usb_error(code))
    _patch_usb(monkeypatch, [dev])
    connected = us.holders_macos(["connected: 4D (pid 12)"])
    assert connected.state == "connected_only"
    job, sim, _t = H.make_job(preflight=_pf(connected))
    job._open_transport = lambda: tbl.open_table("darwin")
    res = H.Person(job, sim).drive(job.open())
    assert (res.kind, res.reason, res.step) == (J.Kind.REFUSED,
                                                "table_held_by_another_program", "open")
    assert res.detail["opening_refused_as_busy"] is True
    assert dev.writes == [] and sim.received == []
    page, title, text = _window_page_for(qtbot, monkeypatch, tmp_path, settings, res)
    assert page == "open_refused"
    assert title == "Another program is using the table"
    assert "(4D)" in text and "(?)" not in text
