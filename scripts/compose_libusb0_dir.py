#!/usr/bin/env python3
"""Compose the libusb-win32 folder wdi-simple embeds: 1.2.7.3 on x86/x64, 1.4.0.2 on ARM64.

Used by the Windows build (`.github/workflows/build-windows.yml`, step "Fetch libwdi and its
driver packages") and by nothing else. Issue 226 (2026-12-20): an i1Pro 2's strip reads timed
out about one strip in three on two Windows PCs with the libusb-win32 1.4.0.0 driver ChromIQ
installed, and stopped when the tester switched the device to ArgyllCMS's own driver package.
ArgyllCMS 3.5.0 ships libusb0.sys 1.2.7.3 for x86 and x64 and 1.4.0.0 only for ARM64, where
1.2.7.3 has no build (`usb/bin/*/libusb0.sys` of Argyll_V3.5.0_win64_exe.zip, read
2026-12-20). libusb-win32 rewrote its transfer code in 1.3/1.4 and fixed a hang in it (a bulk
read that ends on a packet boundary waits until its timeout, mcuee/libusb-win32 issue 77) in
1.4.0.1, released as 1.4.0.2. So, Basti's decision of 2026-12-20: on x86 and x64 exactly the
files ArgyllCMS ships (1.2.7.3), on ARM64 1.4.0.2.

What libwdi takes from this folder (libwdi `libwdi/embedder_files.h` at the pinned commit, with
OPT_M32, OPT_M64 and OPT_ARM all defined in its `msvc/config.h`), and nothing else:

    bin/x86/install-filter.exe  bin/x86/libusb0_x86.dll  bin/x86/libusb0.sys
    bin/amd64/libusb0.dll  bin/amd64/libusb0.sys  bin/amd64/install-filter.exe
    bin/arm64/libusb0.dll  bin/arm64/libusb0.sys  bin/arm64/install-filter.exe
    installer_license.txt

Each architecture's `libusb0.sys` and `libusb0.dll` come from ONE package, so the kernel
driver and the user library the i1iO table opens (`core.usb_library`, System32\\libusb0.dll)
always match. `installer_license.txt` is byte-identical in both packages.

KNOWN LIMIT, from libwdi's own code: the INF it writes takes `DriverVer` from the FIRST
embedded file named libusb0.sys (`get_version_info` in libwdi.c), which is the x86 one. So the
INF says 1.2.7.3 on every architecture, also on ARM64 where the file is 1.4.0.2 (ArgyllCMS's
own INF says 1.2.6.0 for all of its files). The app log names the FILE version of the driver
Windows loaded (`core.usb_driver_report`), which is the number that matters.

Every input is checked: the two zips against their pinned sha256 before anything is read,
then every file taken against its own pinned sha256. Output goes into a NEW folder; an
existing one is refused. Usage:

    python scripts/compose_libusb0_dir.py <libusb-win32-bin-1.2.7.3.zip> \\
        <libusb-win32-bin-1.4.0.2.zip> <new output folder>
"""
from __future__ import annotations

import hashlib
import sys
import zipfile
from pathlib import Path

#: The two official release assets (github.com/mcuee/libusb-win32), sha256 of the zip.
PACKAGES = {
    "1.2.7.3": {
        "url": "https://github.com/mcuee/libusb-win32/releases/download/snapshot_1.2.7.3/"
               "libusb-win32-bin-1.2.7.3.zip",
        "zip": "libusb-win32-bin-1.2.7.3.zip",
        "sha256": "c62450696dd06dc8b4914e06cfc74a327415173ef81c0c922dc69de807460fb4",
        "source": "https://github.com/mcuee/libusb-win32/releases/tag/snapshot_1.2.7.3",
    },
    "1.4.0.2": {
        "url": "https://github.com/mcuee/libusb-win32/releases/download/release_1.4.0.2/"
               "libusb-win32-bin-1.4.0.2.zip",
        "zip": "libusb-win32-bin-1.4.0.2.zip",
        "sha256": "00004c92cdb99be36e17fb2377165eb97e63b48ba895bfc04a642ea9c3e26d94",
        "source": "https://github.com/mcuee/libusb-win32/releases/tag/release_1.4.0.2",
    },
}

#: Which package each architecture comes from.
ARCH_VERSION = {"x86": "1.2.7.3", "amd64": "1.2.7.3", "arm64": "1.4.0.2"}

#: Every file the composed folder holds: its path there, the package, and its sha256 (read
#: 2026-12-20 from the zips above). The amd64 and x86 libusb0.sys are byte-identical to the
#: ones in ArgyllCMS 3.5.0's `usb/bin/amd64` and `usb/bin/x86`. Every libusb0.sys and
#: libusb0.dll here carries an Authenticode signature by "Microsoft Windows Hardware
#: Compatibility Publisher" whose SHA-1 and SHA-256 Authenticode digests match the file
#: (checked 2026-12-20; the chain itself is Windows' to check at install).
FILES = {
    "bin/x86/libusb0.sys": ("1.2.7.3",
                            "2e50aa8cb97e5557d3a27627bba43a297fbe34837f57a4a6376bcb30ea0740ef"),
    "bin/x86/libusb0_x86.dll": ("1.2.7.3",
                                "241f333c701b47589cd376c2caef102ed2df3fb0b36e480041953fd7959391b3"),
    "bin/x86/install-filter.exe": ("1.2.7.3",
                                   "a706653edddb4837b798b1f6f44fcd4cc4e75827a08f0336cbc713e468a4a5a4"),
    "bin/amd64/libusb0.sys": ("1.2.7.3",
                              "f5b6360ecc9cb4c3f7cfecee0a989c67a6db85866b5735e86854ba13470c792b"),
    "bin/amd64/libusb0.dll": ("1.2.7.3",
                              "4b9bd625db0c027f8b5fda8178836ca6920f144562118e9c64277e1b4591efdb"),
    "bin/amd64/install-filter.exe": ("1.2.7.3",
                                     "06566051c6c078a4de4e0e451035b8f6d346d39538ba8f8ff1b6d7e74a49bc38"),
    "bin/arm64/libusb0.sys": ("1.4.0.2",
                              "d9d279b943aa71bd4933b9791afa53c4d5751829d4e78c12b3a4632839a9e60c"),
    "bin/arm64/libusb0.dll": ("1.4.0.2",
                              "8b85274c64261d7affbc897a15ccfe78ee35b682a4595f870980e17667aac7d1"),
    "bin/arm64/install-filter.exe": ("1.4.0.2",
                                     "56dcc6d31efa89dcbcf071525689a81a22c8fbe176db9d9f83a884d32fecd9ef"),
    "installer_license.txt": ("1.2.7.3",
                              "1a590bfda657dbf1756cd3caa19accf31bf7fae5490e61417d208757fb79bac0"),
}


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compose(old_zip: Path, new_zip: Path, out: Path) -> "list[str]":
    """Write the folder; return one line per file for the build log. Raises on any mismatch."""
    zips = {"1.2.7.3": Path(old_zip), "1.4.0.2": Path(new_zip)}
    for version, path in zips.items():
        got = _sha256(path.read_bytes())
        if got != PACKAGES[version]["sha256"]:
            raise SystemExit(f"{path}: sha256 {got}, pinned {PACKAGES[version]['sha256']} "
                             f"(libusb-win32 {version})")
    if out.exists():
        raise SystemExit(f"{out} exists already: give a new folder")
    lines = []
    opened = {v: zipfile.ZipFile(p) for v, p in zips.items()}
    try:
        for rel, (version, sha) in FILES.items():
            member = f"libusb-win32-bin-{version}/{rel}"
            data = opened[version].read(member)
            got = _sha256(data)
            if got != sha:
                raise SystemExit(f"{member}: sha256 {got}, pinned {sha}")
            target = out / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            lines.append(f"{rel} <- libusb-win32 {version} ({sha[:16]})")
    finally:
        for z in opened.values():
            z.close()
    return lines


def main(argv: "list[str]") -> int:
    if len(argv) != 3:
        print(__doc__.split("Usage:", 1)[1].strip(), file=sys.stderr)
        return 2
    for line in compose(Path(argv[0]), Path(argv[1]), Path(argv[2])):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
