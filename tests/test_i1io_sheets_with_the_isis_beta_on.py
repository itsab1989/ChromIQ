"""THE i1iO'S SHEETS AND ITS PRINT TAB WITH THE i1iSis BETA ON TOO.

The i1iSis charts in pieces share the i1iO's composer (`workflow.i1io.sheets`,
its ``record`` keyword) and its Print tab path. Every test of the i1iO's
sheets and of printing them runs here again with the i1iSis Beta switched
on as well: nothing of the i1iO's may change by it.
"""
from __future__ import annotations

import pytest

from tests.test_i1io_sheets import *          # noqa: F401,F403
from tests.test_i1io_print_pieces import *    # noqa: F401,F403


@pytest.fixture(autouse=True)
def isis_beta_on_too():
    from workflow.isis import support
    was = support._latched
    support.set_enabled_for_this_process(True)
    yield
    support._latched = was


def test_the_file_guide_lists_the_sheets_with_the_beta_only():
    """(Replaces the i1iO's own test here: with the i1iSis Beta on the sheets
    stay listed when the i1iO's is off, as the i1iSis's, once each.)"""
    from ui import file_guide as G
    from workflow.i1io import support as U

    def rows():
        return [row for _title, rs in G._rows(False) for row in rs]
    both = [r[0] for r in rows()]
    assert both.count("{name}-sheets.json") == 1
    assert both.count("{name}-sheet_01.tif, {name}-sheet_02.tif …") == 2
    U.set_enabled_for_this_process(False)
    only = [r for r in rows() if r[0].startswith("{name}-sheet")]
    assert [r[0] for r in only] == [
        "{name}-sheet_01.tif, {name}-sheet_02.tif …", "{name}-sheets.json"]
    assert "i1iSis" in only[0][2]
