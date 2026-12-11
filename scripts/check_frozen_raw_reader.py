#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Run the BUILT app's raw reading process (DCP camera profiles Beta, #223).

The window reads a raw photo by starting ChromIQ again with CHROMIQ_RAW_READ
set (workflow/raw_read_job.py). In a frozen build that is the app's own
executable, so this is checked on the build itself: the LibRaw that ships
with it reads ChromIQ's test photo (data/raw/libraw_check.dng) in that
process and the answer comes back. With ``--user-library`` a LibRaw from
elsewhere (on Windows: libraw.dll from libraw.org's Win64 zip) is checked and
used the way a user's choice in Preferences is.

    python scripts/check_frozen_raw_reader.py --exe dist/ChromIQ/ChromIQ.exe
    python scripts/check_frozen_raw_reader.py --exe .../MacOS/ChromIQ --arch x86_64

Prints ``chromiq-raw-reader ok ...`` per check; exits 1 on any failure.
Uses nothing but the standard library (it runs before the app's own Python).
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PHOTO = ROOT / "data" / "raw" / "libraw_check.dng"


def read_once(exe: str, arch: str, user_library: str, work: Path) -> dict:
    job = {"photo": str(PHOTO), "dest_dir": str(work / "out"),
           "fallback_dirs": [], "user_library": user_library, "converter": "",
           "route": "", "skip": {"dng-converter": "not wanted in this check"},
           "result": str(work / "result.json"), "stop": str(work / "stop")}
    (work / "job.json").write_text(json.dumps(job), encoding="utf-8")
    cmd = (["arch", f"-{arch}"] if arch else []) + [exe]
    env = {**os.environ, "CHROMIQ_RAW_READ": str(work / "job.json")}
    res = subprocess.run(cmd, env=env, capture_output=True, text=True,
                         encoding="utf-8", errors="replace", timeout=300)
    print(f"exit={res.returncode}")
    print(res.stdout.strip())
    print(res.stderr.strip()[-3000:])
    result = work / "result.json"
    if not result.is_file():
        return {"ok": False, "code": "no-answer", "detail": f"exit {res.returncode}"}
    return json.loads(result.read_text(encoding="utf-8"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", required=True)
    ap.add_argument("--arch", default="")
    ap.add_argument("--user-library", default="")
    a = ap.parse_args()
    bad = 0
    checks = [("built-in", "", "libraw")]
    if a.user_library:
        checks.append(("user", a.user_library, "user-libraw"))
    for name, lib, want in checks:
        with tempfile.TemporaryDirectory(prefix="chromiq-rawcheck-") as w:
            out = read_once(a.exe, a.arch, lib, Path(w))
            tiff = Path(out.get("tiff", ""))
            good = (out.get("ok") and out.get("via") == want
                    and not out.get("user_library_problem")
                    and out.get("size") == [124, 84] and tiff.is_file())
            line = (f"{name} LibRaw{(' ' + a.arch) if a.arch else ''}: "
                    f"via={out.get('via')} version={out.get('libraw_version')} "
                    f"size={out.get('size')} camera={out.get('camera')!r}")
            if good:
                print(f"chromiq-raw-reader ok {line}")
            else:
                bad += 1
                print(f"chromiq-raw-reader FAILED {line} answer={json.dumps(out)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
