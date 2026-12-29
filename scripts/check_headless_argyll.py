#!/usr/bin/env python3
"""Prove that a headless ArgyllCMS build (scripts/build_headless_argyll.sh)
answers exactly like the installed official one, and that it does not leak
WindowServer Mach ports. Test tooling only; ChromIQ never runs this build.

    python3 -I scripts/check_headless_argyll.py --headless BIN [--official BIN]
            [--ports N] [--json OUT] [--keep DIR]

1. IDENTITY. Inputs are made once with the OFFICIAL tools (a committed spectral
   .ti3, Argyll's own sRGB.icm and cmyk.icm, a profile colprof makes from the
   .ti3). Then the same 41 invocations (the kinds the suite runs: targen,
   printtarg, fakeread, colprof, profcheck, xicclu, icclu, collink, iccgamut,
   viewgam, iccdump, spec2cie, average, printcal, applycal, refine, cctiff,
   tiffgamut, scanin, invprofcheck) run once with each build in its own folder
   (the two processes of a step started together, because printtarg reads the
   clock), and every file, log and exit code is compared: byte for byte ("raw"), or
   with only the creation time stamps masked ("masked"). Anything else is DIFF
   and fails. The ref/ folders are compared too.
2. PORTS. WindowServer's Mach-port count before and after N launches of the
   headless targen, minus the drift of an equal idle stretch (macOS only).
   The official build adds +1 per launch.

The comparison and the invocation list are importable: the suite's
``argyll_official`` tests run a QUICK subset of them on every run.
Exit 0 when every check that ran passed, 1 otherwise.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DEFAULT_TI3 = REPO / "tests" / "data" / "engine_reference" / "S1-accurate-l.ti3"

DEV = "0 0 0\n1 1 1\n0.5 0.5 0.5\n1 0 0\n0 1 0\n0 0 1\n0.2 0.7 0.4\n"
LAB = "50 0 0\n100 0 0\n30 20 -40\n70 -30 50\n"

#: (name, tool, args, stdin, copy-before (src, dst) or None). Order matters:
#: later steps use earlier outputs. Ported from the 2026-12-12 proof run_set.sh.
STEPS: list[tuple] = [
    ("targen1", "targen", ["-v", "-d2", "-G", "-e4", "-B4", "-f400", "t1"], None, None),
    ("targen2", "targen", ["-v", "-d2", "-G", "-e4", "-B4", "-g10", "-s5", "-f800", "-c", "et.icc", "t2"], None, None),
    ("targen3", "targen", ["-v", "-d4", "-f300", "t3"], None, None),
    ("targen4", "targen", ["-v", "-d2", "-e0", "-B0", "-m6", "-f0", "t4"], None, None),
    ("targen5", "targen", ["-v", "-d2", "-e0", "-B0", "-s21", "-g21", "-f0", "cal"], None, None),
    ("printtarg1", "printtarg", ["-v", "-ii1", "-pA4", "-t300", "-R1", "-L", "-a1.0", "-m6", "t1"], None, None),
    ("printtarg2", "printtarg", ["-v", "-iCM", "-h", "-pLetter", "-R1", "-s", "t2"], None, None),
    ("printtarg3", "printtarg", ["-v", "-ii1", "-pA3", "-t300", "-R1", "-Q16", "-s", "-L", "t3"], None, None),
    ("printtarg4", "printtarg", ["-v", "-ii1", "-pA4", "-t300", "-R1", "cal"], None, None),
    ("fakeread1", "fakeread", ["-v", "et.icc", "t1"], None, None),
    ("fakeread2", "fakeread", ["-v", "et.icc", "cal"], None, None),
    ("fakeread3", "fakeread", ["-v", "cmyk.icm", "t3"], None, None),
    ("colprof1", "colprof", ["-v", "-D", "p1 desc", "-qm", "-al", "-r0.5", "p1"], None, ("et.ti3", "p1.ti3")),
    ("colprof2", "colprof", ["-v", "-ql", "-ax", "p2"], None, ("et.ti3", "p2.ti3")),
    ("colprof3", "colprof", ["-v", "-qm", "-al", "-S", "sRGB.icm", "-cmt", "-dpp", "p3"], None, ("et.ti3", "p3.ti3")),
    ("colprof4", "colprof", ["-v", "-ql", "-kr", "p4"], None, ("t3.ti3", "p4.ti3")),
    ("colprof5", "colprof", ["-v", "-qm", "-al", "-ni", "-no", "p5"], None, ("t1.ti3", "p5.ti3")),
    ("profcheck1", "profcheck", ["-v2", "-k", "et.ti3", "p1.icc"], None, None),
    ("profcheck2", "profcheck", ["-v2", "-i", "D50", "-o", "1931_2", "et.ti3", "p1.icc"], None, None),
    ("xicclu1", "xicclu", ["-ff", "-ir", "-pl", "p1.icc"], DEV, None),
    ("xicclu2", "xicclu", ["-fb", "-ir", "-pl", "p1.icc"], LAB, None),
    ("xicclu3", "xicclu", ["-fif", "-ia", "-pj", "p3.icc"], LAB, None),
    ("icclu1", "icclu", ["-ff", "-ir", "p1.icc"], DEV, None),
    ("icclu2", "icclu", ["-fb", "-ip", "p3.icc"], LAB, None),
    ("collink1", "collink", ["-v", "-qm", "sRGB.icm", "p1.icc", "link1.icc"], None, None),
    ("collink2", "collink", ["-v", "-ql", "-G", "-ip", "sRGB.icm", "p3.icc", "link2.icc"], None, None),
    ("iccgamut1", "iccgamut", ["-v", "-ir", "-pl", "p1.icc"], None, None),
    ("iccgamut2", "iccgamut", ["-v", "-ir", "-pl", "sRGB.icm"], None, None),
    ("viewgam1", "viewgam", ["-cr", "p1.gam", "-cw", "-w", "sRGB.gam", "vg.wrl"], None, None),
    ("iccdump1", "iccdump", ["-v3", "p1.icc"], None, None),
    ("spec2cie1", "spec2cie", ["-v", "-i", "D50", "-o", "1931_2", "et.ti3", "s2c.ti3"], None, None),
    ("spec2cie2", "spec2cie", ["-v", "-i", "D65", "-o", "1964_10", "et.ti3", "s2c_fwa.ti3"], None, None),
    ("average1", "average", ["-v", "t1.ti3", "et_t1_copy.ti3", "avg.ti3"], None, ("t1.ti3", "et_t1_copy.ti3")),
    ("printcal1", "printcal", ["-v1", "-i", "-s1.0", "-z256", "cal"], None, None),
    ("applycal1", "applycal", ["-v", "cal.cal", "p1.icc", "p1cal.icc"], None, None),
    ("refine1", "refine", ["-v", "-c", "t1.ti3", "p5.ti3", "p5.icc", "refine.icc"], None, None),
    ("cctiff1", "cctiff", ["-v", "-ir", "sRGB.icm", "p1.icc", "t1.tif", "cc.tif"], None, None),
    ("tiffgamut1", "tiffgamut", ["-v", "-O", "tg.gam", "-ir", "-pl", "p1.icc", "t1.tif"], None, None),
    ("scanin1", "scanin", ["-v", "-o", "t3.tif", "t3.cht"], None, None),
    ("scanin2", "scanin", ["-v", "-o", "-O", "sc2.ti3", "t3.tif", "t3.cht"], None, None),
    ("invprofcheck1", "invprofcheck", ["-v", "-l100", "p1.icc"], None, None),
]

#: A fast, representative subset for the suite (every tool family the suite
#: leans on; a few seconds per build). Steps it depends on are included.
QUICK = ("targen1", "targen3", "printtarg1", "printtarg3", "fakeread1",
         "fakeread3", "colprof1", "colprof2", "colprof4", "profcheck1", "xicclu1",
         "icclu1", "spec2cie1", "scanin1")

STEP_TIMEOUT_S = 600


# --------------------------------------------------------------- comparison
DATE_LINE = re.compile(rb'^(CREATED|%%CreationDate|%%Date).*$', re.M)
LOG_CLOCK = re.compile(rb'^.*(Execution time = |Date&Time   = |Date&Time = ).*$', re.M)
#: elapsed-time figures some tools print per step ("..., 0.1 secs")
LOG_SECS = re.compile(rb'\d+\.\d+ secs')


def _tiff_mask(d: bytes) -> bytes:
    d = bytearray(d)
    try:
        bo = '<' if d[:2] == b'II' else '>'
        off = struct.unpack(bo + 'I', d[4:8])[0]
        while off:
            n = struct.unpack(bo + 'H', d[off:off + 2])[0]
            for i in range(n):
                e = off + 2 + 12 * i
                tag, _typ, cnt, val = struct.unpack(bo + 'HHII', d[e:e + 12])
                if tag == 306 and cnt > 4:          # DateTime (ASCII)
                    d[val:val + cnt] = b'\0' * cnt
            off = struct.unpack(bo + 'I', d[off + 2 + 12 * n: off + 6 + 12 * n])[0]
    except Exception:                               # noqa: BLE001
        pass
    return bytes(d)


def mask(name: str, d: bytes, bins: list[bytes]) -> bytes:
    """Mask ONLY creation time stamps: ICC header date (24-35) and profile ID
    (84-99, an MD5 over the header with the date); CGATS ``CREATED`` and
     PostScript date lines (also inside an ICC's embedded CGATS); the TIFF
    DateTime tag; in logs, the tool's own path, its clock lines and elapsed
    "N.N secs" figures. printtarg runs with -R1 (its default seed is the clock)."""
    if d[36:40] == b'acsp':
        d = bytearray(d)
        d[24:36] = b'\0' * 12
        d[84:100] = b'\0' * 16
        return DATE_LINE.sub(b'<date>', bytes(d))
    if d[:4] in (b'II*\0', b'MM\0*'):
        return _tiff_mask(d)
    d = DATE_LINE.sub(b'<date>', d)
    if name.startswith('log_'):
        d = LOG_CLOCK.sub(b'<clock>', d)
        d = LOG_SECS.sub(b'<secs>', d)
    for b in bins:
        d = d.replace(b, b'<BIN>')
    return d


def compare_dirs(a: Path, b: Path, bins: list[str]) -> list[tuple[str, str]]:
    """[(file, 'raw'|'masked'|'DIFF'|'MISSING')] for every file in either."""
    bb = [s.encode() for s in bins if s]
    rows = []
    for n in sorted(set(os.listdir(a)) | set(os.listdir(b))):
        pa, pb = a / n, b / n
        if not (pa.is_file() and pb.is_file()):
            rows.append((n, 'MISSING'))
            continue
        da, db = pa.read_bytes(), pb.read_bytes()
        if da == db:
            rows.append((n, 'raw'))
        elif mask(n, da, bb) == mask(n, db, bb):
            rows.append((n, 'masked'))
        else:
            rows.append((n, 'DIFF'))
    return rows


# ------------------------------------------------------------------ running
def prepare_inputs(official: Path, dest: Path, ti3: Path = DEFAULT_TI3) -> Path:
    """The shared inputs, made ONCE with the official tools."""
    dest.mkdir(parents=True, exist_ok=True)
    ref = official.parent / "ref"
    shutil.copyfile(ti3, dest / "et.ti3")
    shutil.copyfile(ref / "sRGB.icm", dest / "sRGB.icm")
    shutil.copyfile(ref / "cmyk.icm", dest / "cmyk.icm")
    work = dest / "_mk"
    work.mkdir(exist_ok=True)
    shutil.copyfile(ti3, work / "et.ti3")
    subprocess.run([str(official / "colprof"), "-ql", "-al", "et"], cwd=work,
                   check=True, timeout=STEP_TIMEOUT_S, stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    shutil.copyfile(work / "et.icc", dest / "et.icc")
    shutil.rmtree(work)
    return dest


def _snapshot(d: Path) -> dict:
    return {f.name: (f.stat().st_size, f.stat().st_mtime_ns)
            for f in d.iterdir() if f.is_file()}


def _launch(bin_dir: Path, out: Path, name: str, tool: str, args, stdin):
    log = open(out / f"log_{name}.txt", "wb")
    p = subprocess.Popen([str(bin_dir / tool), *args], cwd=out,
                         stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
                         stdout=log, stderr=subprocess.STDOUT)
    return p, log


def _finish(p, log, stdin) -> object:
    try:
        p.communicate(stdin.encode() if stdin is not None else None,
                      timeout=STEP_TIMEOUT_S)
        rc = p.returncode
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait()
        rc = "TIMEOUT"
    log.close()
    return rc


#: printtarg reads the clock (the page's date stamp, and its layout search),
#: so two runs agree only when they start in the same second
CLOCK_TOOLS = {"printtarg"}
#: how often such a step is tried before its difference counts. Three were not
#: enough beside a full gate (4.3.135); a real difference stays however often.
CLOCK_TRIES = 12


def run_pair(official: Path, headless: Path, out_a: Path, out_b: Path,
             inputs: Path, only=None, bins=()) -> None:
    """Run STEPS (or the named subset, in STEPS order) with both builds, each
    in its own folder on copies of *inputs*, the two processes of a step
    started TOGETHER, so a tool that reads the clock sees the same second in
    both. A printtarg step whose outputs still differ (the pair straddled a
    second) is run again, up to CLOCK_TRIES times. Each step's stdout+stderr goes to
    ``log_<step>.txt`` and its exit code to ``rc.txt``."""
    for out in (out_a, out_b):
        if out.exists():
            shutil.rmtree(out)
        out.mkdir(parents=True)
        for f in inputs.iterdir():
            if f.is_file():
                shutil.copyfile(f, out / f.name)
    rcs = {out_a: [], out_b: []}
    for name, tool, args, stdin, pre in STEPS:
        if only is not None and name not in only:
            continue
        for attempt in range(CLOCK_TRIES):
            before = _snapshot(out_a)
            for out in (out_a, out_b):
                if pre:
                    shutil.copyfile(out / pre[0], out / pre[1])
            ra = _launch(official, out_a, name, tool, args, stdin)
            rb = _launch(headless, out_b, name, tool, args, stdin)
            rc_a, rc_b = _finish(*ra, stdin), _finish(*rb, stdin)
            if tool not in CLOCK_TOOLS:
                break
            after = _snapshot(out_a)
            touched = [n for n in after if before.get(n) != after[n]]
            same = all((out_b / n).is_file() and
                       mask(n, (out_a / n).read_bytes(), list(bins)) ==
                       mask(n, (out_b / n).read_bytes(), list(bins))
                       for n in touched)
            if same:
                break
        rcs[out_a].append(f"{name} {rc_a}\n")
        rcs[out_b].append(f"{name} {rc_b}\n")
    for out, lines in rcs.items():
        (out / "rc.txt").write_text("".join(lines), encoding="utf-8")


def identity_check(headless: Path, official: Path, work: Path, only=None) -> dict:
    inputs = prepare_inputs(official, work / "inputs")
    bins = [str(official), str(official.resolve()), str(headless)]
    run_pair(official, headless, work / "official", work / "headless",
             inputs, only, [b.encode() for b in bins])
    rows = compare_dirs(work / "official", work / "headless", bins)
    # a step that fails (or times out) in BOTH builds would compare only its
    # error output: every step must succeed in both
    failed = [ln for out in ("official", "headless")
              for ln in (work / out / "rc.txt").read_text(encoding="utf-8").splitlines()
              if not ln.endswith(" 0")]
    counts = {k: sum(1 for _, r in rows if r == k)
              for k in ("raw", "masked", "DIFF", "MISSING")}
    bad = [n for n, r in rows if r in ("DIFF", "MISSING")]
    return {"files": len(rows), **counts, "bad": bad, "failed_steps": failed,
            "passed": not bad and not failed and bool(rows)}


def ref_check(headless: Path, official: Path) -> dict:
    """ref/ beside both bins: the same files, identical apart from time stamps
    (a few .gam files are made at build time and carry its date)."""
    a, b = official.parent / "ref", headless.parent / "ref"
    if not b.is_dir():
        return {"passed": False, "why": f"{b} missing"}
    rows = compare_dirs(a, b, [])
    bad = [n for n, r in rows if r in ("DIFF", "MISSING")]
    return {"files": len(rows), "masked": sum(r == "masked" for _, r in rows),
            "bad": bad, "passed": not bad}


def windowserver_ports() -> int | None:
    try:
        pid = subprocess.run(["pgrep", "-x", "WindowServer"], capture_output=True,
                             text=True, encoding="utf-8", timeout=30).stdout.split()[0]
        out = subprocess.run(["top", "-l", "1", "-pid", pid, "-stats", "ports"],
                             capture_output=True, text=True, encoding="utf-8",
                             timeout=60).stdout
        return int(re.sub(r"\D", "", out.strip().splitlines()[-1]))
    except Exception:                               # noqa: BLE001
        return None


def _ports_once(bin_dir: Path, n: int, work: Path) -> dict:
    """Ports gained over n launches, minus what the same length of time
    without launches gains (other programs: another session's test run, a
    driver). The official build gains exactly +1 per launch."""
    time.sleep(2)
    p0 = windowserver_ports()
    t0 = time.monotonic()
    fails = 0
    for _ in range(n):
        r = subprocess.run([str(bin_dir / "targen"), "-v0", "-d2", "-f20", "t"],
                           cwd=work, stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=STEP_TIMEOUT_S)
        fails += r.returncode != 0
    time.sleep(2)
    p1 = windowserver_ports()
    time.sleep(time.monotonic() - t0)
    p2 = windowserver_ports()
    if None in (p0, p1, p2):
        return {"n": n, "passed": False,
                "why": "could not read WindowServer's port count"}
    leak = (p1 - p0) - (p2 - p1)
    return {"n": n, "ports": [p0, p1, p2], "delta": p1 - p0,
            "background": p2 - p1, "leak": leak, "failed_launches": fails,
            "passed": fails == 0 and leak < n // 4}


def ports_check(bin_dir: Path, n: int, work: Path, attempts: int = 3) -> dict:
    """Port leak over *n* launches of ``targen`` from *bin_dir*, corrected for
    the background drift; passes under n/4 (the official build leaks n).
    A failed attempt is repeated, up to *attempts* times: a build that leaks
    fails every one of them."""
    if sys.platform != "darwin":
        return {"skipped": "not macOS", "passed": True}
    work.mkdir(parents=True, exist_ok=True)
    tries = []
    for _ in range(attempts):
        tries.append(_ports_once(bin_dir, n, work))
        if tries[-1]["passed"]:
            break
    return {**tries[-1], "attempts": len(tries)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--headless", required=True, type=Path)
    ap.add_argument("--official", type=Path, default=Path("/Applications/Argyll/bin"))
    ap.add_argument("--ports", type=int, default=200,
                    help="launches for the port check (0 = skip)")
    ap.add_argument("--json", type=Path, help="write the results here")
    ap.add_argument("--keep", type=Path, help="keep the run folders here")
    ap.add_argument("--quick", action="store_true", help="only the QUICK subset")
    a = ap.parse_args(argv)
    work = a.keep or Path(tempfile.mkdtemp(prefix="chromiq-headless-check-"))
    try:
        res = {"identity": identity_check(a.headless, a.official, work,
                                          QUICK if a.quick else None),
               "ref": ref_check(a.headless, a.official)}
        if a.ports:
            res["ports"] = ports_check(a.headless, a.ports, work / "ports")
    finally:
        if not a.keep:
            shutil.rmtree(work, ignore_errors=True)
    res["passed"] = all(v.get("passed") for v in res.values() if isinstance(v, dict))
    print(json.dumps(res, indent=2))
    if a.json:
        a.json.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
