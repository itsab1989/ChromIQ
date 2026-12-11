# Raw photo reader of the DCP camera profiles Beta: what ships and on what terms

ChromIQ's DCP camera profiles Beta (#223) reads a camera's raw photo itself with **LibRaw**, through
LibRaw's plain C interface (`workflow/libraw_capi.py`, `ctypes`). The LibRaw library file is taken
from the **rawpy** wheel pinned in `requirements.txt`, where it is a separate shared library; the
three PyInstaller specs copy that library and the libraries it needs into the app (folder `rawpy`),
and this folder's licence texts under `licenses/rawpy/` (`THIRD-PARTY-NOTICES.md`, "Raw photo
reader"). rawpy's own Python module is not imported and not bundled.

| what ships | from | terms | licence text here |
|---|---|---|---|
| LibRaw 0.22 (rawpy 0.28) or 0.21 (rawpy 0.25.1, the universal macOS build): `libraw_r.dylib` / `libraw_r.so` / `raw_r.dll` | built by the rawpy project from LibRaw's unmodified source, without the GPL demosaic packs (`rawpy.flags`: `DEMOSAIC_PACK_GPL2` and `GPL3` False) | LGPL 2.1 or CDDL 1.0, at the user's choice; (c) LibRaw LLC; contains code from dcraw (c) Dave Coffin, DCB and FBDD (c) Jacek Gozdz under a BSD-like licence | `LibRaw-COPYRIGHT`, `LibRaw-LICENSE.LGPL` (the wheel's own `LICENSE.LibRaw`), `LibRaw-LICENSE.CDDL` |
| rawpy (only its packaging of the files above) | PyPI `rawpy` | MIT, (c) 2014 Maik Riechert | `rawpy-LICENSE` (the wheel's own) |
| JasPer, libjpeg-turbo, Little CMS 2 (libraries LibRaw loads, in the same wheel) | built by the rawpy project | JasPer licence (MIT-style), IJG + modified BSD + zlib, MIT | `jasper-LICENSE.txt`, `libjpeg-turbo-LICENSE.md`, `lcms2-LICENSE` (the projects' own texts, as installed by Homebrew) |

On Linux the wheel also carries the GCC OpenMP runtime (`libgomp`, GPL 3 with the GCC Runtime
Library Exception), and on Windows Microsoft's OpenMP runtime (`vcomp140.dll`, redistributable).

**LGPL 2.1 for LibRaw.** ChromIQ does not change LibRaw and loads it only at run time from a separate
file, so it can be replaced: Preferences > Paths > "RAW library (LibRaw)" takes any other LibRaw build
(a newer release, a development build, one built by the user), and ChromIQ checks it in a separate
process before using it. LibRaw's complete source: https://www.libraw.org/download and
https://github.com/LibRaw/LibRaw ; rawpy's build scripts: https://github.com/letmaik/rawpy .

The small test photo ChromIQ asks a LibRaw to read (`data/raw/libraw_check.dng`) is ChromIQ's own,
made by `scripts/make_libraw_check_dng.py`.
