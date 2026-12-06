"""4.3.97: "Another program is using the table" names the program.

crismi2 (#129, 4.3.96) saw "another program is using it (?)": the job passes the names
under ``programs`` (``holders_macos``: ``[{"how": "connected", "program": "4D"}]``), the
window read ``holders`` / ``names``. The earlier test fed an EMPTY detail, so "?" was
always the expected answer. These feed the real shapes, made by the real producers.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from tests.i1io_table.test_window import open_window, settings  # noqa: F401
from ui.i1io_table_window import busy_holder_text
from workflow.i1io.table import usb_system as us


def test_the_testers_macos_detail_names_4d():
    check = us.holders_macos(["connected: 4D (pid 12)"])
    assert check.state == "held"
    assert check.detail == {"programs": [{"how": "connected", "program": "4D"}]}
    assert busy_holder_text(check.detail) == "4D"


def test_several_programs_each_once_in_order():
    check = us.holders_macos(["connected: 4D (pid 12)",
                              "exclusive owner: Some App (pid 40)",
                              "connected: 4D (pid 13)",
                              "connected: this program (pid 1)"])
    assert busy_holder_text(check.detail) == "4D, Some App"


@pytest.mark.parametrize("detail, shown", [
    ({"kernel_drivers": [], "programs": ["argyll-spot"], "complete": True}, "argyll-spot"),
    ({"holders": ["Old Key"]}, "Old Key"),
    ({"names": ["Older Key"]}, "Older Key"),
    ({"programs": []}, "?"),
    ({}, "?"),
])
def test_the_linux_shape_the_old_keys_and_nothing(detail, shown):
    assert busy_holder_text(detail) == shown


def test_the_window_shows_the_program_in_the_message(
        qtbot, monkeypatch, tmp_path, settings):  # noqa: F811
    from workflow import measurement_messages as M
    win, *_ = open_window(qtbot, monkeypatch, tmp_path, settings)
    pages = []
    monkeypatch.setattr(win, "_show", lambda pid, title, text, *a, **k:
                        pages.append((pid, title, text)) or [])
    detail = us.holders_macos(["connected: 4D (pid 12)"]).detail
    win._show_open_refused(SimpleNamespace(
        detail=detail, reason="table_held_by_another_program", step="open"))
    assert pages == [("open_refused", *M.M_I1IO_DRIVE_BUSY.render(holder="4D"))]
    assert "(4D)" in pages[0][2] and "(?)" not in pages[0][2]
