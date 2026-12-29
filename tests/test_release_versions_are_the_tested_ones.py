"""The release builds install the versions the gate ran with
(constraints-release.txt, 2026-12-29).

v4.3.135 was tested with one numpy and shipped with another, released the day
before. A version moves on purpose now: the venv, the file and the
requirements have to say the same.
"""
from __future__ import annotations

import importlib.metadata as md
import os
import re
from pathlib import Path

import pytest
from packaging.markers import default_environment
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

ROOT = Path(__file__).resolve().parent.parent
FILE = "constraints-release.txt"
MACHINES = {
    "macOS arm64": ("darwin", "arm64"), "macOS x86_64": ("darwin", "x86_64"),
    "Windows x64": ("win32", "AMD64"), "Windows ARM64": ("win32", "ARM64"),
    "Linux x86_64": ("linux", "x86_64"), "Linux aarch64": ("linux", "aarch64"),
}
#: Where requirements-build.txt and the venv differ, on purpose: that file moves
#: only after the built app was checked on screen (its own first lines). A
#: difference that is not named here is an accident.
BUILD_FILE_DIFFERS = {"pyqt6-sip", "pyinstaller-hooks-contrib"}


def _read(name: str) -> "list[Requirement]":
    lines = (ln.split(" #")[0].strip() for ln in
             (ROOT / name).read_text(encoding="utf-8").splitlines())
    return [Requirement(ln) for ln in lines if ln and not ln.startswith("#")]


def _pins(name: str, machine: str) -> "dict[str, str]":
    system, processor = MACHINES[machine]
    env = {**default_environment(), "sys_platform": system,
           "platform_machine": processor}
    out: "dict[str, str]" = {}
    for r in _read(name):
        if r.marker and not r.marker.evaluate(env):
            continue
        key, spec = canonicalize_name(r.name), list(r.specifier)
        assert len(spec) == 1 and spec[0].operator == "==", f"{name}: {r}"
        assert key not in out, f"{name}: {r.name} twice for {machine}"
        out[key] = spec[0].version
    return out


@pytest.mark.parametrize("machine", MACHINES)
def test_every_requirement_has_one_version_that_fits(machine):
    pins, build = _pins(FILE, machine), _pins("requirements-build.txt", machine)
    assert not set(pins) & set(build), "one place for each version"
    system, processor = MACHINES[machine]
    env = {**default_environment(), "sys_platform": system,
           "platform_machine": processor}
    for r in _read("requirements.txt"):
        if r.marker and not r.marker.evaluate(env):
            continue
        version = {**pins, **build}.get(canonicalize_name(r.name))
        assert version, f"{r.name} has no version for {machine}"
        assert r.specifier.contains(version), f"{r} but {version}"


def _here() -> str:
    import platform
    import sys
    return next((m for m, (s, p) in MACHINES.items()
                 if s == sys.platform and p == platform.machine()), "")


@pytest.mark.skipif(bool(os.environ.get("GITHUB_ACTIONS")),
                    reason="the gate's venv is the developer's, not CI's")
def test_the_venv_the_gate_runs_in_has_these_versions():
    here = _here()
    if not here:
        pytest.skip("not a machine ChromIQ is built for")
    differs = {}
    pins, build = _pins(FILE, here), _pins("requirements-build.txt", here)
    for name, version in {**pins, **build}.items():
        try:
            have = md.version(name)
        except md.PackageNotFoundError:
            continue                    # of another system, or not installed
        if have != version:
            differs[name] = (version, have)
    assert set(differs) <= BUILD_FILE_DIFFERS, (
        "(file, venv) differ; move both on purpose and run the gate: "
        f"{differs}")


def test_every_package_the_app_brings_along_is_pinned():
    """The packages of the requirements' own requirements, in this venv."""
    here = _here()
    if not here:
        pytest.skip("not a machine ChromIQ is built for")
    pins = {**_pins(FILE, here), **_pins("requirements-build.txt", here)}
    missing = set()
    for name in pins:
        try:
            needs = md.requires(name) or []
        except md.PackageNotFoundError:
            continue
        for r in map(Requirement, needs):
            if r.marker and not r.marker.evaluate({"extra": ""}):
                continue
            if canonicalize_name(r.name) not in pins:
                missing.add(f"{r.name} (for {name})")
    assert not missing


@pytest.mark.parametrize("workflow", ("build-release.yml", "build-linux.yml",
                                      "build-windows.yml"))
def test_no_build_step_installs_whatever_is_newest(workflow):
    text = (ROOT / ".github/workflows" / workflow).read_text(encoding="utf-8")
    steps = [ln.strip() for ln in text.splitlines()
             if re.search(r"\bpip3? install\b", ln)
             and not ln.strip().startswith("#")]
    assert steps
    for ln in steps:
        args = ln.split("install", 1)[1]
        assert (f"-c {FILE}" in args or re.search(r"[\w-]+==\d", args)
                or "/tmp/np_arm64_macos11/numpy-" in args), ln


def test_the_intel_mac_numpy_is_one_version():
    text = (ROOT / ".github/workflows/build-release.yml").read_text(
        encoding="utf-8")
    intel = _pins(FILE, "macOS x86_64")
    for name in ("numpy", "rawpy"):
        assert f"'{name}=={intel[name]}'" in text
