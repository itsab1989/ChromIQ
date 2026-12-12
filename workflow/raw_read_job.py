# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""Read a raw photo in a process of its own (DCP camera profiles Beta, #223).

The coordinator's round 3, 2026-12-11: *"Never block the window and never let
a user's LibRaw crash ChromIQ"*. So the scanner and camera window never loads
LibRaw, never decodes and never waits for Adobe DNG Converter itself. It
writes a small job file and starts ChromIQ again with ``CHROMIQ_RAW_READ`` set
to it (``main.py`` hands over to `run_job_if_asked` before anything else).
That process:

* prints ``chromiq-raw-stage <route>`` before each route ("user-libraw",
  "libraw", "dng-converter") loads or reads anything, so that if the process
  dies the window knows which route was at work, leaves it out and starts
  again with the next one (ui/raw_read_process.py);
* writes its answer, a RawRead or a RawError, as JSON into the result file
  named in the job, and only then exits;
* stops DNG Converter and itself when the job's stop file appears (the
  window's Stop) or when ChromIQ itself has gone.

Nothing here imports Qt.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

#: The variable that turns a ChromIQ process into a raw reading process.
JOB_ENV = "CHROMIQ_RAW_READ"
#: The line that names the route at work.
STAGE_PREFIX = "chromiq-raw-stage "
#: The routes, in the words the stage lines use.
ROUTES = ("user-libraw", "libraw", "dng-converter")


def write_job(job_path, *, photo, dest_dir, fallback_dirs=(), user_library="",
              converter="", route="", skip=None, result, stop) -> None:
    job = {"photo": str(photo), "dest_dir": str(dest_dir),
           "fallback_dirs": [str(d) for d in fallback_dirs],
           "user_library": user_library, "converter": converter,
           "route": route, "skip": dict(skip or {}),
           "result": str(result), "stop": str(stop)}
    Path(job_path).write_text(json.dumps(job), encoding="utf-8")


def result_to_json(rr=None, error=None) -> dict:
    if rr is not None:
        return {"ok": True, "tiff": str(rr.tiff), "camera": rr.camera,
                "camera_from": rr.camera_from, "size": list(rr.size),
                "via": rr.via, "libraw_version": rr.libraw_version,
                "user_library_problem": rr.user_library_problem,
                "as_shot": list(rr.as_shot)}
    return {"ok": False, "code": error.code, "detail": error.detail,
            "version": error.version,
            "user_library_problem": error.user_library_problem}


def result_from_json(data: dict):
    """A RawRead, or a RawError (returned, not raised)."""
    from workflow.raw_photo import RawError, RawRead
    if data.get("ok"):
        return RawRead(tiff=Path(data["tiff"]), camera=data.get("camera", ""),
                       camera_from=data.get("camera_from", ""),
                       size=tuple(data.get("size") or (0, 0)),
                       via=data.get("via", ""),
                       libraw_version=data.get("libraw_version", ""),
                       user_library_problem=data.get("user_library_problem", ""),
                       as_shot=tuple(float(v) for v in (data.get("as_shot") or ())))
    return RawError(data.get("code", "failed"), data.get("detail", ""),
                    version=data.get("version", ""),
                    user_library_problem=data.get("user_library_problem", ""))


def run_job(job_path) -> int:
    """Do the job; 0 when an answer (good or bad) was written."""
    from workflow import raw_photo
    job = json.loads(Path(job_path).read_text(encoding="utf-8"))
    stop = Path(job["stop"])
    parent = os.getppid()

    def keep_going() -> bool:
        if stop.exists():
            return False
        # ChromIQ gone: on macOS and Linux the process is handed to another
        # parent. (Windows keeps the number; there the window's Stop and its
        # end both write the stop file first.)
        return sys.platform == "win32" or os.getppid() == parent

    def on_stage(route: str) -> None:
        print(STAGE_PREFIX + route, flush=True)

    try:
        rr = raw_photo.read_linear(
            job["photo"], job["dest_dir"], fallback_dirs=job["fallback_dirs"],
            user_library=job["user_library"], converter=job["converter"],
            route=job["route"] or raw_photo.ROUTE_DEFAULT, skip=job["skip"],
            on_stage=on_stage, keep_going=keep_going)
        out = result_to_json(rr)
    except raw_photo.RawError as exc:
        out = result_to_json(error=exc)
    except Exception as exc:  # noqa: BLE001 — an answer, never a traceback only
        out = result_to_json(error=raw_photo.RawError(
            "failed", f"{type(exc).__name__}: {exc}"))
    if stop.exists():
        out = {"ok": False, "code": "stopped", "detail": "stopped",
               "version": "", "user_library_problem": ""}
    result = Path(job["result"])
    tmp = result.with_name(result.name + ".part")
    tmp.write_text(json.dumps(out), encoding="utf-8")
    tmp.replace(result)
    return 0


def run_job_if_asked() -> None:
    """Called first thing in main.py, like the LibRaw check."""
    job = os.environ.get(JOB_ENV, "").strip()
    if not job:
        return
    if hasattr(os, "setpgrp"):
        # A process group of its own (macOS, Linux): the window's Stop, a time
        # limit and closing the window end it together with anything it
        # started (DNG Converter, the LibRaw check), so nothing is orphaned.
        try:
            os.setpgrp()
        except OSError:
            pass
    import logging
    logging.basicConfig(level=logging.INFO, stream=sys.stderr,
                        format="%(levelname)s %(name)s: %(message)s")
    sys.exit(run_job(job))


def command() -> "tuple[str, list[str]]":
    """The program and arguments that start a reading process (the job file
    goes in through `JOB_ENV`)."""
    if getattr(sys, "frozen", False):
        return sys.executable, []
    root = str(Path(__file__).resolve().parent.parent)
    return sys.executable, [
        # sys.path[0] is the working folder under -c: REPLACED by ChromIQ's
        # own folder, never put in front of it. A file there named like a
        # module (a scratch numbers.py, 4.4.05 walkthrough) was imported in
        # its place and the read failed with that file's TypeError.
        "-c", "import sys; sys.path[0] = sys.argv[1]; "
              "from workflow.raw_read_job import run_job_if_asked; "
              "run_job_if_asked()", root]
