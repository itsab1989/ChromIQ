"""The libusb-win32 package wdi-simple embeds: 1.2.7.3 on x86/x64, 1.4.0.2 on ARM64 (issue 226).

Basti, 2026-12-20, "Argyll's on x64": an i1Pro 2's strip reads timed out on two Windows PCs
with the libusb-win32 1.4.0.0 driver ChromIQ installed and stopped with ArgyllCMS's own
package, whose x86 and x64 libusb0.sys are 1.2.7.3. The Windows build composes the folder
libwdi embeds from two pinned zips with `scripts/compose_libusb0_dir.py`. These tests keep the
workflow, the script and libwdi's own file list in step, and prove the script refuses what it
must refuse. The Windows build itself only runs on a tag; this is what can be checked here.
"""
from __future__ import annotations

import hashlib
import importlib.util
import io
import zipfile
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
WF = ROOT / ".github" / "workflows" / "build-windows.yml"


def _script():
    spec = importlib.util.spec_from_file_location(
        "compose_libusb0_dir", ROOT / "scripts" / "compose_libusb0_dir.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


C = _script()

#: What libwdi takes from LIBUSB0_DIR (libwdi/embedder_files.h at commit 30df0c0e, with OPT_M32,
#: OPT_M64 and OPT_ARM defined in its msvc/config.h), read 2026-12-20.
LIBWDI_TAKES = {
    "bin/x86/install-filter.exe", "bin/x86/libusb0_x86.dll", "bin/x86/libusb0.sys",
    "bin/amd64/libusb0.dll", "bin/amd64/libusb0.sys", "bin/amd64/install-filter.exe",
    "bin/arm64/libusb0.dll", "bin/arm64/libusb0.sys", "bin/arm64/install-filter.exe",
    "installer_license.txt",
}

#: ArgyllCMS 3.5.0's own usb/bin/amd64 and usb/bin/x86 libusb0.sys (Argyll_V3.5.0_win64_exe.zip,
#: read 2026-12-20): ChromIQ installs exactly these bytes on x64 and x86.
ARGYLL_350_LIBUSB0_SYS = {
    "amd64": "f5b6360ecc9cb4c3f7cfecee0a989c67a6db85866b5735e86854ba13470c792b",
    "x86": "2e50aa8cb97e5557d3a27627bba43a297fbe34837f57a4a6376bcb30ea0740ef",
}


def _wf():
    return yaml.safe_load(WF.read_text(encoding="utf-8"))


def _steps():
    return _wf()["jobs"]["build"]["steps"]


def test_the_folder_holds_exactly_what_libwdi_takes():
    assert set(C.FILES) == LIBWDI_TAKES


def test_each_architecture_comes_from_one_package():
    assert C.ARCH_VERSION == {"x86": "1.2.7.3", "amd64": "1.2.7.3", "arm64": "1.4.0.2"}
    for rel, (version, _sha) in C.FILES.items():
        if rel.startswith("bin/"):
            arch = rel.split("/")[1]
            assert version == C.ARCH_VERSION[arch], rel
    assert set(C.PACKAGES) == {"1.2.7.3", "1.4.0.2"}


def test_x64_and_x86_get_argylls_own_driver_bytes():
    for arch, sha in ARGYLL_350_LIBUSB0_SYS.items():
        assert C.FILES[f"bin/{arch}/libusb0.sys"][1] == sha, arch


def test_the_workflow_pins_the_same_zips_as_the_script():
    wf = WF.read_text(encoding="utf-8")
    env = _wf()["jobs"]["build"]["env"]
    assert env["LIBUSB0_X86_X64_SHA256"] == C.PACKAGES["1.2.7.3"]["sha256"]
    assert env["LIBUSB0_ARM64_SHA256"] == C.PACKAGES["1.4.0.2"]["sha256"]
    assert "LIBUSB0_SHA256" not in env
    fetch = next(s for s in _steps()
                 if s.get("name") == "Fetch libwdi and its driver packages (pinned, verified)")
    run = fetch["run"]
    assert (f'fetch "{C.PACKAGES["1.2.7.3"]["url"]}" libusb0-1.2.7.3.zip '
            '"$LIBUSB0_X86_X64_SHA256"') in run
    assert (f'fetch "{C.PACKAGES["1.4.0.2"]["url"]}" libusb0-1.4.0.2.zip '
            '"$LIBUSB0_ARM64_SHA256"') in run
    compose = ("python scripts/compose_libusb0_dir.py libusb0-1.2.7.3.zip "
               "libusb0-1.4.0.2.zip libwdi-src/libusb0")
    assert compose in run
    # after both downloads, and the libusbK part as it was
    assert run.index(compose) > run.index("libusb0-1.4.0.2.zip")
    assert "libusbK-3.1.0.0-bin.7z" in run and "$LIBUSBK_SHA256" in run
    assert "1.4.0.0" not in wf


def test_the_build_step_embeds_the_composed_folder_and_nothing_else():
    build = next(s for s in _steps() if s.get("name") == "Build wdi-simple from source")
    run = build["run"]
    assert "libusb0.zip" not in run and "ren libusb-win32-bin" not in run
    assert 'LIBUSB0_DIR=\\"../libusb0\\"' in run
    assert '7z x libusbk.7z -o"libwdi-src"' in run and "ren libusbK-3.1.0.0-bin libusbk" in run


# --------------------------------------------------------------------------- the script itself

def _fake_zip(version: str, files: "dict[str, bytes]") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for rel, data in files.items():
            z.writestr(f"libusb-win32-bin-{version}/{rel}", data)
    return buf.getvalue()


@pytest.fixture
def fake_packages(tmp_path, monkeypatch):
    contents = {rel: f"{ver} {rel}".encode() for rel, (ver, _) in C.FILES.items()}
    files = {rel: (ver, hashlib.sha256(contents[rel]).hexdigest())
             for rel, (ver, _) in C.FILES.items()}
    zips = {}
    for ver in C.PACKAGES:
        data = _fake_zip(ver, {r: contents[r] for r, (v, _) in C.FILES.items() if v == ver})
        p = tmp_path / f"{ver}.zip"
        p.write_bytes(data)
        zips[ver] = p
    packages = {v: dict(C.PACKAGES[v], sha256=hashlib.sha256(zips[v].read_bytes()).hexdigest())
                for v in C.PACKAGES}
    monkeypatch.setattr(C, "FILES", files)
    monkeypatch.setattr(C, "PACKAGES", packages)
    return zips, contents


def test_compose_writes_the_layout(fake_packages, tmp_path):
    zips, contents = fake_packages
    out = tmp_path / "libusb0"
    lines = C.compose(zips["1.2.7.3"], zips["1.4.0.2"], out)
    assert len(lines) == len(LIBWDI_TAKES)
    written = {p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()}
    assert written == LIBWDI_TAKES
    for rel in LIBWDI_TAKES:
        assert (out / rel).read_bytes() == contents[rel]


def test_compose_refuses_a_zip_with_another_hash(fake_packages, tmp_path):
    zips, _ = fake_packages
    with pytest.raises(SystemExit, match="sha256"):
        C.compose(zips["1.4.0.2"], zips["1.4.0.2"], tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_compose_refuses_a_file_with_another_hash(fake_packages, tmp_path, monkeypatch):
    zips, _ = fake_packages
    files = dict(C.FILES)
    files["bin/arm64/libusb0.sys"] = ("1.4.0.2", "0" * 64)
    monkeypatch.setattr(C, "FILES", files)
    with pytest.raises(SystemExit, match="bin/arm64/libusb0.sys"):
        C.compose(zips["1.2.7.3"], zips["1.4.0.2"], tmp_path / "out")


def test_compose_refuses_an_existing_folder(fake_packages, tmp_path):
    zips, _ = fake_packages
    (tmp_path / "out").mkdir()
    with pytest.raises(SystemExit, match="exists"):
        C.compose(zips["1.2.7.3"], zips["1.4.0.2"], tmp_path / "out")
