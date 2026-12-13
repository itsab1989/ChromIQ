"""A driven ChromIQ never installs a profile into the person's real folders.

2026-12-13: the agent that made the 4.3.105 how-to pictures found that in a
sandboxed drive (``CHROMIQ_SETTINGS_FILE`` set, ``scripts/userdrive.Drive``)
the ICC "Install profile" target was still the real
``~/Library/ColorSync/Profiles``: the Preferences step meant to redirect it did
not take. Nothing was written, but one press of "Install ICC profile" would
have written into Basti's real ColorSync folder. The DCP install already had
its sandbox (``CHROMIQ_DCP_INSTALL_DIR``).

Now, by construction:

* ``capture_screens.build_app`` points EVERY install (ICC and DCP) at a
  sandbox folder, unless the driver names its own;
* a driven or sandboxed process refuses, logs and records any install into
  the real ColorSync / Camera Raw folders (or the Windows and Linux ones),
  whatever folder it resolved to (``core.platform_paths.refuse_real_install``);
* without the driver environment nothing changes.

Every probe runs in a subprocess with a FAKE HOME, so a broken guard writes
into the test's own folder and never into the real one.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

_ENV_TO_CLEAR = ("CHROMIQ_ICC_INSTALL_DIR", "CHROMIQ_DCP_INSTALL_DIR",
                 "CHROMIQ_DRIVEN", "CHROMIQ_DRIVER_ALLOW_REAL_INSTALL",
                 "CHROMIQ_SETTINGS_FILE")


def _run(code: str, tmp_path: Path, **extra) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k not in _ENV_TO_CLEAR}
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    env.update(HOME=str(home), QT_QPA_PLATFORM="offscreen", **extra)
    env.pop("CHROMIQ_DRIVER_ALLOW_EXTERNAL_APPS", None)
    return subprocess.run([sys.executable, "-c", code], capture_output=True,
                          text=True, encoding="utf-8", timeout=240,
                          cwd=str(ROOT), env=env)


_DRIVEN_PROBE = r"""
import os, sys
from pathlib import Path
sys.path.insert(0, {scripts!r}); sys.path.insert(0, {root!r})
import capture_screens as cs
app = cs.build_app()
import core.platform_paths as pp
from workflow import profile_builder as pb
home = Path.home()
real_icc = home / "Library" / "ColorSync" / "Profiles"
real_dcp = home / "Library" / "Application Support" / "Adobe" / "CameraRaw" / "CameraProfiles"
assert str(home) == {home!r}, home

# 1. every install folder resolves into the driver's sandbox
icc = pp.icc_install_dir(); dcp = pp.dcp_install_dir()
assert "chromiq-driver-icc-install-" in str(icc), icc
assert "chromiq-driver-dcp-install-" in str(dcp), dcp
assert not pp.is_real_install_target(icc) and not pp.is_real_install_target(dcp)
src = Path({tmp!r}) / "probe-unique-4405.icc"
src.write_bytes(b"x" * 2000)
got = pb.install_profile_file(src)
assert got.parent == icc and got.is_file(), got

# 2. a Preferences folder (as a driver types it) does not beat the sandbox
pp.set_icc_install_override(str(real_icc))
assert pp.icc_install_dir() == icc

# 3. a driver that clears the sandbox still cannot reach the real folders
os.environ[pp.ICC_INSTALL_ENV] = ""
assert pp.icc_install_dir() == real_icc
try:
    pb.install_profile_file(src)
except PermissionError as exc:
    assert "real profile folder" in str(exc)
else:
    raise AssertionError("installed into the real ColorSync folder")
assert not (real_icc / src.name).exists() and not real_icc.exists()
for p in (real_dcp / "x.dcp", Path("/Library/ColorSync/Profiles/x.icc"),
          Path("/Library/Application Support/Adobe/CameraRaw/CameraProfiles/x.dcp"),
          home / "Library" / "ColorSync" / "Profiles" / "Sub" / "x.icm"):
    try:
        pp.refuse_real_install(p)
    except PermissionError:
        pass
    else:
        raise AssertionError(f"not refused: {{p}}")
assert len(pp.REFUSED_INSTALLS) == 5, pp.REFUSED_INSTALLS
pp.refuse_real_install(icc / "fine.icc")       # the sandbox is allowed

# 4. the explicit opt-out
os.environ[pp.ALLOW_REAL_INSTALL_ENV] = "1"
pp.refuse_real_install(real_icc / "x.icc")
print("DRIVEN OK", flush=True)
os._exit(0)
"""


def test_a_drive_built_app_installs_into_its_sandbox_and_refuses_the_real_folders(
        tmp_path):
    """MUTATIONS: drop the ICC sandbox from build_app (step 1 sees the real
    ColorSync folder), let the Preferences folder win over the sandbox (step
    2), or make refuse_real_install do nothing (step 3 installs)."""
    code = _DRIVEN_PROBE.format(scripts=str(ROOT / "scripts"),
                                root=str(ROOT), tmp=str(tmp_path),
                                home=str(tmp_path / "home"))
    r = _run(code, tmp_path,
             CHROMIQ_SETTINGS_FILE=str(tmp_path / "settings.ini"))
    assert r.returncode == 0 and "DRIVEN OK" in r.stdout, \
        (r.stdout[-800:], r.stderr[-2000:])
    assert not (tmp_path / "home" / "Library" / "ColorSync").exists()


_SHIPPED_PROBE = r"""
import os, sys
from pathlib import Path
sys.path.insert(0, {root!r})
import core.platform_paths as pp
home = Path.home()
assert not pp.install_guard_active()
if sys.platform == "darwin":
    assert pp.icc_install_dir() == home / "Library" / "ColorSync" / "Profiles"
    assert pp.dcp_install_dir() == (home / "Library" / "Application Support"
                                    / "Adobe" / "CameraRaw" / "CameraProfiles")
# the Preferences folder still wins over the platform default
pp.set_icc_install_override(str(home / "mine"))
assert pp.icc_install_dir() == home / "mine"
pp.set_icc_install_override("")
# and the guard lets a real install through
pp.refuse_real_install(home / "Library" / "ColorSync" / "Profiles" / "x.icc")
assert pp.REFUSED_INSTALLS == []
print("SHIPPED OK", flush=True)
"""


def test_without_the_driver_environment_nothing_changes(tmp_path):
    """The shipped app has none of the variables: the platform folders, the
    Preferences folder, and no refusal."""
    r = _run(_SHIPPED_PROBE.format(root=str(ROOT)), tmp_path)
    assert r.returncode == 0 and "SHIPPED OK" in r.stdout, \
        (r.stdout[-800:], r.stderr[-2000:])


def test_a_sandboxed_settings_file_alone_turns_the_guard_on(monkeypatch):
    import core.platform_paths as pp
    for k in _ENV_TO_CLEAR:
        monkeypatch.delenv(k, raising=False)
    assert not pp.install_guard_active()
    monkeypatch.setenv("CHROMIQ_SETTINGS_FILE", "/tmp/x.ini")
    assert pp.install_guard_active()
    monkeypatch.setenv(pp.ALLOW_REAL_INSTALL_ENV, "1")
    assert not pp.install_guard_active()


@pytest.mark.parametrize("path, real", [
    ("~/Library/ColorSync/Profiles/a.icc", True),
    ("~/Library/ColorSync/Profiles", True),
    ("/Library/ColorSync/Profiles/a.icc", True),
    ("~/Library/Application Support/Adobe/CameraRaw/CameraProfiles/a.dcp", True),
    ("/Library/Application Support/Adobe/CameraRaw/CameraProfiles/a.dcp", True),
    ("~/Library/ColorSyncOther/a.icc", False),
    ("~/Desktop/ChromIQ-work/installed/a.icc", False),
])
def test_which_folders_are_real(path, real):
    import core.platform_paths as pp
    assert pp.is_real_install_target(Path(path).expanduser()) is real


def test_a_drive_sandboxes_installs_even_when_the_driver_built_its_own_app():
    """MUTATION: call sandbox_installs only inside build_app: a Drive in a
    process whose QApplication already exists skips build_app, and its
    installs then aim at the real folders."""
    src = (ROOT / "scripts" / "userdrive.py").read_text(encoding="utf-8")
    body = src[src.index("    def __init__(self, out"):]
    assert body.index("sandbox_installs()") < body.index(
        "QApplication.instance() or build_app()")
    cs = (ROOT / "scripts" / "capture_screens.py").read_text(encoding="utf-8")
    body = cs[cs.index("def build_app"):]
    body = body[:body.index("\ndef ", 10)]
    assert "sandbox_installs()" in body


def test_every_install_button_passes_the_guard_before_it_copies():
    """The three writers: the one ICC door, and the scanner window's ICC and
    DCP buttons (which copy themselves)."""
    pb = (ROOT / "workflow" / "profile_builder.py").read_text(encoding="utf-8")
    body = pb[pb.index("def install_profile_file"):]
    assert body.index("refuse_real_install(dest)") < body.index("shutil.copy2")
    sd = (ROOT / "ui" / "dialogs" / "scanin_dialog.py").read_text(
        encoding="utf-8")
    for name in ("def _install_profile", "def _install_dcp("):
        body = sd[sd.index(name):]
        body = body[:body.index("\n    def ", 10)]
        assert body.index("refuse_real_install(dest)") < body.index(
            "shutil.copy2"), name
