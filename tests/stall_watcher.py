"""A STALLED WORKER LEAVES ITS NATIVE STACK BEHIND (2026-12-14).

Runs as a separate process beside one pytest worker, started by
tests/failed_test_watchdog.py. Python's faulthandler can only show Python
frames, and the end-of-gate stalls (4.3.70, 4.3.79, 4.3.107, the speed-up
branch) all showed the GUI thread inside pytest-qt's processEvents with
nothing Python below it, and no other Python thread alive. This process needs
nothing from the worker (no GIL, no Qt), so it still works when the worker is
wedged in C++.

Protocol on stdin, one line each:
    ARM <seconds> <label>     capture if not disarmed within <seconds>
    DISARM                    the item ended in time
EOF (the worker ended, by any means) ends this process.

On a capture it writes into <evidence>/<stamp>-<worker>-pid<pid>/:
    info.txt        the label, load, the worker's threads (ps -M), its children
    sample.txt      /usr/bin/sample of the worker (every thread, native frames)
    child-<pid>-sample.txt   the same for each child process still alive
    lsof.txt        the worker's open files and pipes
    tmp/            the newest entries of the worker's pytest basetemp (the
                    stalled test's tmp_path, its session.log etc.), so the
                    evidence survives the run temp folder's sweep

stdlib only, and it never touches anything but the evidence folder.
Usage: stall_watcher.py <worker pid> <evidence dir> <basetemp> <worker id> <sample s>
"""
import os
import select
import shutil
import subprocess
import sys
import time
from pathlib import Path

NEWEST_TMP_ENTRIES = 6
MAX_COPY_BYTES = 300_000_000


def _run(cmd, timeout):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout)
        return r.stdout + r.stderr
    except Exception as e:                                  # noqa: BLE001
        return f"{cmd[0]} failed: {e!r}\n"


def _tree_size(p: Path) -> int:
    total = 0
    for root, _dirs, files in os.walk(p):
        for f in files:
            try:
                total += os.lstat(os.path.join(root, f)).st_size
            except OSError:
                pass
    return total


def _copy_tmp(basetemp: Path, dest: Path, notes: list) -> None:
    try:
        entries = sorted(basetemp.iterdir(), key=lambda e: e.lstat().st_mtime,
                         reverse=True)[:NEWEST_TMP_ENTRIES]
    except OSError as e:
        notes.append(f"basetemp {basetemp} not readable: {e!r}")
        return
    dest.mkdir(parents=True, exist_ok=True)
    for e in entries:
        try:
            size = _tree_size(e) if e.is_dir() else e.lstat().st_size
            if size > MAX_COPY_BYTES:
                notes.append(f"not copied (too big, {size} bytes): {e}")
                continue
            if e.is_dir():
                shutil.copytree(e, dest / e.name, symlinks=True,
                                ignore_dangling_symlinks=True)
            else:
                shutil.copy2(e, dest / e.name, follow_symlinks=False)
            notes.append(f"copied {e} ({size} bytes)")
        except Exception as ex:                             # noqa: BLE001
            notes.append(f"copy of {e} failed: {ex!r}")


def capture(pid: int, evidence: Path, basetemp: Path, worker: str,
            sample_s: int, label: str) -> Path:
    stamp = time.strftime("%Y-%m-%d_%H%M%S")
    out = evidence / f"{stamp}-{worker}-pid{pid}"
    out.mkdir(parents=True, exist_ok=True)
    # the stack first: it is the evidence that matters and the worker may be
    # ended by its own watchdog soon after
    sample = _run(["/usr/bin/sample", str(pid), str(sample_s), "-file",
                   str(out / "sample.txt")], timeout=sample_s + 120)
    children = _run(["/usr/bin/pgrep", "-P", str(pid)], timeout=30).split()
    for c in children:
        if c.isdigit():
            _run(["/usr/bin/sample", c, "1", "-file",
                  str(out / f"child-{c}-sample.txt")], timeout=120)
    info = [f"label: {label}", f"worker: {worker} pid {pid}",
            f"captured: {time.strftime('%Y-%m-%d %H:%M:%S')}",
            f"loadavg: {os.getloadavg()}", "", "sample: " + sample.strip(), "",
            "threads (ps -M):", _run(["/bin/ps", "-M", "-p", str(pid)], 30), "",
            "children:",
            _run(["/bin/ps", "-o", "pid,ppid,stat,etime,time,command", "-p",
                  ",".join(children)], 30) if children else "(none)", ""]
    (out / "lsof.txt").write_text(
        _run(["/usr/sbin/lsof", "-n", "-P", "-p", str(pid)], 60), encoding="utf-8")
    notes: list = []
    _copy_tmp(basetemp, out / "tmp", notes)
    info += ["tmp copy:"] + notes
    (out / "info.txt").write_text("\n".join(info) + "\n", encoding="utf-8")
    return out


def main(argv) -> int:
    pid, evidence, basetemp, worker, sample_s = (
        int(argv[1]), Path(argv[2]), Path(argv[3]), argv[4], int(argv[5]))
    fd = sys.stdin.fileno()
    buf = b""
    deadline = None
    label = ""
    while True:
        wait = None if deadline is None else max(0.0, deadline - time.monotonic())
        ready, _, _ = select.select([fd], [], [], wait)
        if not ready:
            capture(pid, evidence, basetemp, worker, sample_s, label)
            deadline = None
            continue
        chunk = os.read(fd, 65536)
        if not chunk:
            return 0                                   # the worker is gone
        buf += chunk
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            parts = line.decode("utf-8", "replace").split(" ", 2)
            if parts[0] == "ARM" and len(parts) >= 2:
                deadline = time.monotonic() + float(parts[1])
                label = parts[2] if len(parts) > 2 else ""
            elif parts[0] == "DISARM":
                deadline = None


if __name__ == "__main__":
    sys.exit(main(sys.argv))
