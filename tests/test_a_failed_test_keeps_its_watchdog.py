"""A failed test whose teardown blocks must END the run, red and named.

The two silent gate stalls of 2026-11-22: after a failure pytest's
faulthandler plugin and pytest-timeout both cancel their timers, so a blocked
teardown waited for ever. tests/failed_test_watchdog.py re-arms one. Proved
here on a planted project (a failing test whose fixture teardown sleeps 30 s,
`timeout = 3`), run as a subprocess pytest with and without the plugin.
"""
import os
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]

PLANTED = textwrap.dedent("""
    import time, pytest

    @pytest.fixture
    def blocked_teardown():
        yield
        time.sleep(30)          # stands for a teardown that never returns

    def test_planted_failure(blocked_teardown):
        assert False, "a failure first"
""")


def _project(tmp_path):
    (tmp_path / "pytest.ini").write_text(
        "[pytest]\nfaulthandler_timeout = 60\ntimeout = 3\n"
        "timeout_method = thread\n", encoding="utf-8")
    (tmp_path / "test_planted.py").write_text(PLANTED, encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(REPO), QT_QPA_PLATFORM="offscreen")
    env.pop("PYTEST_ADDOPTS", None)
    env.pop("PYTEST_XDIST_WORKER", None)
    return env


def _cmd(*extra):
    return [sys.executable, "-m", "pytest", "-p", "no:cacheprovider",
            "-o", "addopts=", "-q", *extra, "test_planted.py"]


@pytest.mark.parametrize("xdist", [[], ["-n", "1"]], ids=["no_xdist", "xdist"])
def test_a_blocked_teardown_after_a_failure_ends_the_run(tmp_path, xdist):
    env = _project(tmp_path)
    t0 = time.monotonic()
    r = subprocess.run(_cmd("-p", "tests.failed_test_watchdog", *xdist),
                       cwd=tmp_path, env=env, capture_output=True,
                       text=True, encoding="utf-8", errors="replace",
                       timeout=25)
    wall = time.monotonic() - t0
    out = r.stdout + r.stderr
    assert r.returncode != 0, out
    assert wall < 25, f"took {wall:.0f} s, the teardown sleeps 30: {out}"
    assert "Timeout" in out and "blocked_teardown" in out, (
        "the dump does not name the blocked teardown frame:\n" + out)
    if xdist:
        assert "test_planted_failure" in out and "crashed" in out, out


def test_without_the_hook_the_same_teardown_is_unwatched(tmp_path):
    """The control: pytest's own behaviour, which is why the hook exists. If
    this ever ends early, pytest stopped cancelling and the hook can go."""
    env = _project(tmp_path)
    p = subprocess.Popen(_cmd(), cwd=tmp_path, env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        with pytest.raises(subprocess.TimeoutExpired):
            p.wait(timeout=10)      # 3 s limit + slack; the teardown takes 30
    finally:
        p.kill()
        p.communicate(timeout=10)


def test_a_failed_items_teardown_gets_five_minutes_not_the_test_timeout(monkeypatch):
    """2026-12-01 (4.3.79 gate): a worker's Qt event delivery stalled, the test failed in 15 s
    and its teardown sat in pytest-qt's processEvents for the whole 900 s `timeout`, on a gate
    already red. What is left of a FAILED item is watched for at most 300 s; a smaller
    `timeout` (the planted runs above use 3) still wins."""
    import faulthandler
    from _pytest.faulthandler import fault_handler_stderr_fd_key
    from tests import failed_test_watchdog as FW

    armed = []
    monkeypatch.setattr(faulthandler, "dump_traceback_later",
                        lambda limit, exit=False, file=None: armed.append((limit, exit)))
    monkeypatch.setattr(faulthandler, "cancel_dump_traceback_later", lambda: None)

    class Config:
        def __init__(self, timeout):
            self.stash = {fault_handler_stderr_fd_key: 2}
            self._t = timeout

        def getini(self, name):
            return self._t

    class Item(pytest.Item):
        def runtest(self):
            pass

    for ini, want in (("900", 300.0), ("", 300.0), ("3", 3.0)):
        node = Item.__new__(Item)
        node.config = Config(ini)
        FW.pytest_exception_interact(node, None, None)
        assert armed[-1] == (want, True), (ini, armed[-1])
        FW.pytest_runtest_logfinish("x", None)
    assert FW.FAILED_TEARDOWN_LIMIT_S == 300.0
