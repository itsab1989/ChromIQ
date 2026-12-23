"""The table's windows show one pop-up after the other, and the suite's modal sweep
(tests/conftest.py) ends any that is up for 4 s. A test here takes about 0.3 s, but late in a full
gate (12 workers) one sitting stood still three times for about 3 s each (23 Dec 2026, by its
files' times: 9.7 s), and its last pop-up was ended before the test could answer it. Twice that
time here; a pop-up nobody answers is still ended and named."""
from __future__ import annotations

import pytest

TABLE_MODAL_GRACE_MS = 20000


@pytest.fixture(autouse=True)
def _a_table_pop_up_may_wait_for_a_loaded_machine(_no_modal_may_hang_the_suite):
    _no_modal_may_hang_the_suite.grace_ms = TABLE_MODAL_GRACE_MS
    yield
