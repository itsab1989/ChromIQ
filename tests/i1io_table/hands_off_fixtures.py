"""Final fix round, M-1: every table test is also a walk through its questions. The job's motion
guard refuses a movement line while a hands-off confirmation is owed after an answered question
(``job.HANDS_OFF_BREACHES``); a test in which that ever happened fails here, whatever it asserted
itself. A test that plants the breach on purpose clears the list itself.

The job module is never imported here (some tests check what is imported): only looked up.

WHY THIS IS NOT ``tests/i1io_table/conftest.py`` ANY MORE (2026-11-29, item 80d's review).
pytest 9 attaches a directory conftest's fixtures to the Package node made for that directory
when it is first collected. When this directory's files are named on the command line in two
groups with another directory between them (``pytest a/x.py tests/y.py a/z.py``, which is also
what an xdist worker collects for such a list), the second group gets a new Package node, and
none of the conftest's autouse fixtures applied to it: the hands-off hold stayed at 0.6 s and
"The page is laid ..." was pressed while still held (34 of 152 tests red, 70 in a mixed list of
twelve files, 4 on the base; reproduced with ``-n 0`` and three files). Defined here and
imported by the ROOT conftest, whose Package is never collected twice, they apply to every
test of this directory however it is named on the command line; each one checks that the test
lies in this directory first, so no other test is touched."""
from __future__ import annotations

import sys

import pytest

_JOB = "workflow.i1io.table.job"
_WIN = "ui.i1io_table_window"
#: the node ids of this directory's tests (pytest's ids are relative to the rootdir, with "/")
_PREFIX = "tests/i1io_table/"


def _in_this_directory(request) -> bool:
    """A string test on the node id: no filesystem call for each of the suite's tests
    (review N-1)."""
    try:
        return str(request.node.nodeid).replace("\\", "/").startswith(_PREFIX)
    except AttributeError:
        return False


#: THE ORDER (review S-1, item 80d fix round). The ROOT conftest's autouse fixtures are set up
#: in the order of their names, so these two are named to sort LAST ("_zz_"): set up after every
#: other root fixture and torn down BEFORE any of them, as they were as directory-conftest
#: fixtures. So a move refused while another fixture cleans up (a leaked window closed, the USB
#: bus put back) still lies inside the breach check's span and is never wiped unseen by the next
#: test's clear. "1" (the hold) before "2" (the breach check), as the old names sorted.
#: `tests/i1io_table/test_the_hands_off_guards_are_on.py` pins it.


@pytest.fixture(autouse=True)
def _zz_i1io_2_no_move_without_the_hands_off_confirmation(request):
    if not _in_this_directory(request):
        yield
        return
    mod = sys.modules.get(_JOB)
    if mod is not None:
        mod.HANDS_OFF_BREACHES.clear()
    yield
    mod = sys.modules.get(_JOB)
    if mod is None:
        return
    breaches = list(mod.HANDS_OFF_BREACHES)
    mod.HANDS_OFF_BREACHES.clear()
    assert not breaches, ("a movement was refused because it followed an answered question "
                          f"without the hands-off confirmation: {breaches}")


@pytest.fixture(autouse=True)
def _zz_i1io_1_hands_off_answers_pressable_at_once(request):
    """Review 14, S-1: the window holds an answer that IS the hands-off confirmation for
    ``HANDS_OFF_READY_MS`` (0.6 s) after its page is shown. The scripted person of these walks
    presses the moment a page is there, which stands for a person who waited: the walks check
    WHICH answers lead to a move, not how fast a person clicks. A test about the hold itself
    asks for ``hands_off_hold`` and gets the shipped 0.6 s. (Looked up, never imported here.)"""
    if "hands_off_hold" in request.fixturenames or not _in_this_directory(request):
        yield
        return
    mod = sys.modules.get(_WIN)
    if mod is not None:
        if not hasattr(mod, "HANDS_OFF_READY_MS"):
            yield
            return
        old = mod.HANDS_OFF_READY_MS
        mod.HANDS_OFF_READY_MS = 0
        try:
            yield
        finally:
            mod.HANDS_OFF_READY_MS = old
        return
    # 4.3.57 part C: not imported yet. The first test of a fresh worker that opens the window
    # imports it DURING the test, so the look-up above found nothing and the shipped 0.6 s hold
    # stayed: the person pressed a held answer and failed ([manual] of
    # test_window_in_the_measure_tab, red alone and green in the gate only by file order).
    # Zero it the moment it is imported, still without importing it here.
    finder = _ZeroHoldOnImport()
    sys.meta_path.insert(0, finder)
    try:
        yield
    finally:
        try:
            sys.meta_path.remove(finder)
        except ValueError:
            pass
        mod = sys.modules.get(_WIN)
        if finder.zeroed and mod is not None:
            mod.HANDS_OFF_READY_MS = finder.shipped


class _ZeroHoldOnImport:
    """A meta path finder that only watches for the window module: it lets the normal finders
    find it, then sets ``HANDS_OFF_READY_MS`` to 0 right after the module has run."""

    def __init__(self):
        self.zeroed = False
        self.shipped = None

    def find_spec(self, fullname, path=None, target=None):
        if fullname != _WIN:
            return None
        import importlib.machinery
        spec = importlib.machinery.PathFinder.find_spec(fullname, path, target)
        if spec is None or spec.loader is None:
            return spec
        loader, watcher = spec.loader, self

        class _Loader:
            def create_module(self, spec):
                return loader.create_module(spec)

            def exec_module(self, module):
                loader.exec_module(module)
                if hasattr(module, "HANDS_OFF_READY_MS"):
                    watcher.shipped = module.HANDS_OFF_READY_MS
                    module.HANDS_OFF_READY_MS = 0
                    watcher.zeroed = True

        spec.loader = _Loader()
        return spec


@pytest.fixture
def hands_off_hold():
    """The shipped hold of the hands-off answers (review 14, S-1)."""
    import importlib
    mod = importlib.import_module(_WIN)
    assert mod.HANDS_OFF_READY_MS == 600
    return mod.HANDS_OFF_READY_MS
