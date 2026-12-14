"""A stalled worker leaves its NATIVE stack and its temp files behind.

The end-of-gate stalls (4.3.70, 4.3.79, 4.3.107, 2026-12-14) all dumped the GUI
thread inside pytest-qt's processEvents and nothing below it: faulthandler
shows Python frames only. tests/failed_test_watchdog.py now has a helper
process (tests/stall_watcher.py) sample the worker with /usr/bin/sample before
the watchdog ends it. Proved here on a planted project, run as a subprocess
pytest: a failed test whose teardown blocks leaves sample.txt (with the native
call graph), info.txt and a copy of its tmp_path; a green run leaves nothing.
"""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]

pytestmark = pytest.mark.skipif(not os.path.exists("/usr/bin/sample"),
                                reason="/usr/bin/sample is macOS only")

CONFTEST = textwrap.dedent("""
    import os
    from tests.failed_test_watchdog import enable_stall_capture

    def pytest_configure(config):
        enable_stall_capture(config, os.environ["PLANT_EVIDENCE"], sample_s=1)
""")

PLANTED = textwrap.dedent("""
    import time, pytest

    @pytest.fixture
    def blocked_teardown(tmp_path):
        (tmp_path / "left_by_the_stalled_test.txt").write_text("evidence")
        yield
        time.sleep(60)          # stands for a teardown that never returns

    def test_planted_failure(blocked_teardown):
        assert False, "a failure first"
""")

GREEN = textwrap.dedent("""
    def test_planted_pass():
        assert True
""")


def _run(tmp_path, body, xdist):
    (tmp_path / "pytest.ini").write_text(
        "[pytest]\nfaulthandler_timeout = 60\ntimeout = 12\n"
        "timeout_method = thread\n", encoding="utf-8")
    (tmp_path / "conftest.py").write_text(CONFTEST, encoding="utf-8")
    (tmp_path / "test_planted.py").write_text(body, encoding="utf-8")
    evidence = tmp_path / "evidence"
    env = dict(os.environ, PYTHONPATH=str(REPO), QT_QPA_PLATFORM="offscreen",
               PLANT_EVIDENCE=str(evidence))
    env.pop("PYTEST_ADDOPTS", None)
    env.pop("PYTEST_XDIST_WORKER", None)
    r = subprocess.run([sys.executable, "-m", "pytest", "-p", "no:cacheprovider",
                        "-o", "addopts=", "-q", "-p", "tests.failed_test_watchdog",
                        *xdist, "test_planted.py"],
                       cwd=tmp_path, env=env, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=120)
    return r, evidence


@pytest.mark.parametrize("xdist", [[], ["-n", "1"]], ids=["no_xdist", "xdist"])
def test_a_blocked_teardown_leaves_a_native_sample(tmp_path, xdist):
    r, evidence = _run(tmp_path, PLANTED, xdist)
    out = r.stdout + r.stderr
    assert r.returncode != 0, out
    caps = sorted(evidence.glob("*-pid*")) if evidence.is_dir() else []
    assert len(caps) == 1, f"expected one capture in {evidence}: {caps}\n{out}"
    cap = caps[0]
    sample = (cap / "sample.txt").read_text(encoding="utf-8", errors="replace")
    assert "Call graph" in sample, sample[:2000]
    info = (cap / "info.txt").read_text(encoding="utf-8")
    assert "failed test_planted.py::test_planted_failure" in info, info
    assert list(cap.glob("tmp/**/left_by_the_stalled_test.txt")), info


def test_a_green_run_leaves_nothing(tmp_path):
    r, evidence = _run(tmp_path, GREEN, [])
    assert r.returncode == 0, r.stdout + r.stderr
    assert not evidence.exists() or not any(evidence.iterdir())
