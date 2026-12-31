"""A start-up self-test the release build runs on the BUILT app.

``CHROMIQ_SELFTEST=1 ChromIQ.app/Contents/MacOS/ChromIQ`` loads what a normal
start loads first (numpy with its BLAS, Qt's widgets), does one small piece of
linear algebra, loads the bundled USB library of the i1iO table drive (no device
touched), prints one line and exits, without opening a window or
touching any setting. The macOS build runs it under ``arch -x86_64`` so the
Intel half of the universal app is proved to start (review P_review2_beta1:
the Rosetta step imported numpy from the build machine's site-packages, not
from the app it ships). Unset, it does nothing.
"""
from __future__ import annotations

import os
import platform
import sys

ENV = "CHROMIQ_SELFTEST"


def run_if_asked() -> None:
    if os.environ.get(ENV, "").strip() != "1":
        return
    try:
        import numpy
        import numpy.linalg
        from PyQt6 import QtWidgets  # noqa: F401  (Qt's libraries load)
        inv = float(numpy.linalg.inv(numpy.eye(3) * 2.0)[0, 0])
        if abs(inv - 0.5) > 1e-12:
            raise RuntimeError(f"numpy.linalg.inv gave {inv}, not 0.5")
        # OpenBLAS must run on one thread, or a fork can hang the app for
        # good (core/blas_threads.py). None: no OpenBLAS (Accelerate).
        from core.blas_threads import blas_thread_count
        threads = blas_thread_count()
        if threads not in (None, 1):
            raise RuntimeError(f"OpenBLAS runs {threads} threads, not 1")
        # The USB library of the i1iO table drive (core/usb_library.py): pyusb
        # imports and the bundled libusb-1.0 LOADS and tells its version. No
        # libusb_init, no device listed or opened. Windows on ARM64 has none
        # bundled on purpose (no wheel) and says "usb=not-bundled".
        from core.usb_library import status as usb_status
        usb = usb_status()
        if not usb.ok and usb.problem != "not-bundled":
            raise RuntimeError(f"the USB library does not load: {usb.problem}")
        # Windows: the TABLE's own route, libusb-win32's libusb0.dll in System32
        # (the driver package installs it; 2026-11-18, the ARM64 build drives the
        # table through it). "absent" is normal (no driver installed, always so on
        # a build machine); "does-not-load" fails only the ARM64 build, where it
        # means a broken driver package (an x64 build on an ARM PC cannot load it,
        # which is expected). "" on macOS and Linux: their line is unchanged.
        from core.usb_library import libusb0_selftest_field, process_is_windows_arm64
        libusb0 = libusb0_selftest_field()
        if libusb0 == "libusb0=does-not-load" and process_is_windows_arm64():
            raise RuntimeError("libusb0.dll is installed and does not load in the ARM64 build")
        # Windows: the signed USB driver for Windows on ARM came through the build
        # unchanged (every file's SHA-256, core/usb_signed_driver.py).
        if sys.platform == "win32":
            from core.usb_signed_driver import package_dir, package_problem
            problem = package_problem(package_dir())
            if problem:
                raise RuntimeError(f"the signed USB driver: {problem}")
        # The DCP Beta's raw reader: the LibRaw library shipped with the app
        # loads and decodes ChromIQ's own small test DNG. Reported, never a
        # failure (a Beta must not stop a release): "libraw=none" when the
        # library is missing (an Intel half without it), "libraw=bad-<version>"
        # when it decodes wrongly.
        libraw = _libraw_field()
    except BaseException as exc:      # noqa: BLE001 — report, then fail
        print(f"chromiq-selftest FAILED on {platform.machine()}: {exc!r}",
              flush=True)
        sys.exit(1)
    print(f"chromiq-selftest ok machine={platform.machine()} "
          f"numpy={numpy.__version__} blas_threads={threads} "
          f"{usb.selftest_field()}"
          + (f" {libusb0}" if libusb0 else "") + f" {libraw}", flush=True)
    sys.exit(0)


def _libraw_field() -> str:
    try:
        from workflow.libraw_capi import builtin_library, check_in_this_process
        lib = builtin_library()
        if lib is None:
            return "libraw=none"
        out = check_in_this_process(lib)
        tag = out["version"].split("-")[0]
        return f"libraw={tag}" if out["ok"] else f"libraw=bad-{tag}"
    except Exception as exc:  # noqa: BLE001
        return f"libraw=error-{type(exc).__name__}"
