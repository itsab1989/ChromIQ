# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec file for ChromIQ — Linux (x86_64 / aarch64).

Build command (run from the repo root with venv active):
    pyinstaller ChromIQLinux.spec

Result: dist/ChromIQ/ChromIQ  (one-dir bundle)

Notes:
- No ``BUNDLE()`` — that construct is macOS-only.
- ``pyobjc`` is excluded via requirements.txt's ``sys_platform == "darwin"``
  marker, so we do not even attempt to collect it here.
- ``pycups`` is the standard Linux CUPS binding; keep it as a hidden import.
- The runtime ``QIcon`` loads ``assets/app_icon.png``; PyInstaller's Linux
  EXE does not embed an icon (Linux desktop integration uses ``.desktop``
  files separately), so we pass no ``icon=`` to ``EXE``.
"""

import os
import sys
import certifi
from PyInstaller.utils.hooks import collect_all, collect_dynamic_libs

certifi_where = certifi.where()


def _find_system_lib(name):
    """Locate a system shared library on the build host.

    Returns the absolute path of the first match found in the standard
    multi-arch / lib64 / lib search dirs, or ``None`` if not present.
    """
    for d in (
        '/usr/lib/x86_64-linux-gnu',
        '/usr/lib/aarch64-linux-gnu',
        '/lib/x86_64-linux-gnu',
        '/lib/aarch64-linux-gnu',
        '/usr/lib64',
        '/lib64',
        '/usr/lib',
        '/lib',
    ):
        p = os.path.join(d, name)
        if os.path.exists(p):
            # Return the SONAME-style path (libxcb-cursor.so.0) — NOT the
            # realpath — because PyInstaller uses the basename of the source
            # path when bundling, and the Qt xcb plugin is linked against
            # the SONAME, not the full version triple.
            return p
    return None


# Qt 6.5+ requires libxcb-cursor.so.0 (and a handful of other xcb-* libs)
# at runtime to load the xcb platform plugin.  PyInstaller's Qt hook ships
# the plugin .so itself but never bundles these system deps, so on minimal
# distros (or distros that just don't have libxcb-cursor0 installed) the
# binary aborts with "qt.qpa.plugin: From 6.5.0, xcb-cursor0 or
# libxcb-cursor0 is needed to load the Qt xcb platform plugin".
# Bundle them from the build host so the tarball is self-contained.
_xcb_runtime_libs = [
    'libxcb-cursor.so.0',
    'libxcb-icccm.so.4',
    'libxcb-image.so.0',
    'libxcb-keysyms.so.1',
    'libxcb-randr.so.0',
    'libxcb-render-util.so.0',
    'libxcb-shape.so.0',
    'libxcb-xkb.so.1',
    'libxkbcommon-x11.so.0',
]
_xcb_binaries = []
for _lib in _xcb_runtime_libs:
    _path = _find_system_lib(_lib)
    if _path:
        # Land the lib in the bundle root next to the binary; PyInstaller's
        # default RUNPATH ($ORIGIN) makes it discoverable to the Qt plugin
        # that needs it.
        _xcb_binaries.append((_path, '.'))
        print(f"[ChromIQLinux.spec] Bundling {_lib} from {_path}", file=sys.stderr)
    else:
        print(
            f"[ChromIQLinux.spec] WARNING: {_lib} not found on build host — "
            "runtime may fail on distros without it pre-installed.",
            file=sys.stderr,
        )

# imagecodecs's LZW/JPEG codecs live in compiled C extensions PyInstaller
# can't find via static analysis alone — collect everything explicitly.
_ic_datas, _ic_binaries, _ic_hiddenimports = collect_all('imagecodecs')

# PyQt6-WebEngine ships extra runtime data (locales, resources) that the
# default hook on Linux sometimes misses.
_we_datas, _we_binaries, _we_hiddenimports = collect_all('PyQt6-WebEngine')

# numpy 2.4+ links against a SciPy-built OpenBLAS that auditwheel places at
# ``numpy.libs/`` (a sibling of the numpy package).  Bundle every .so we
# find so ``import numpy`` doesn't fail at runtime.
import numpy as _np_pkg
_np_binaries = list(collect_dynamic_libs('numpy'))
_np_dir = os.path.dirname(_np_pkg.__file__)
for _root, _dirs, _files in os.walk(_np_dir):
    for _f in _files:
        if _f.endswith('.so'):
            _np_binaries.append((os.path.join(_root, _f), '.'))
_np_libs_sibling = os.path.join(os.path.dirname(_np_dir), 'numpy.libs')
if os.path.isdir(_np_libs_sibling):
    for _f in os.listdir(_np_libs_sibling):
        if _f.endswith('.so') or '.so.' in _f:
            _np_binaries.append((os.path.join(_np_libs_sibling, _f), '.'))
for _candidate_pkg in ('scipy_openblas64', 'scipy_openblas32'):
    try:
        _np_binaries.extend(collect_dynamic_libs(_candidate_pkg))
    except Exception:
        pass
print(
    f"[ChromIQLinux.spec] Bundling {len(_np_binaries)} numpy/openblas entries: "
    f"{sorted({os.path.basename(p) for p, _ in _np_binaries})}",
    file=sys.stderr,
)

# Bit-exact gamut-mapping helper (native/chromiq-gammap). Built by the CI CMake
# step before PyInstaller; bundled under native/ so resource_path() finds it at
# runtime. Absent in a plain local run (the app then falls back to the fast
# Python mapper), so include it only when present.
_gm_path = os.path.join('native', 'chromiq-gammap')
_gammap_datas = [(_gm_path, 'native')] if os.path.exists(_gm_path) else []
if not _gammap_datas:
    print(f"[ChromIQLinux.spec] {_gm_path} not built — bit-exact gamut helper "
          f"unavailable in this bundle (fast mapper still works).")

# Chart-reading engine (native/chromiq-chartread, #126). Bundled when CI built
# it; otherwise the app falls back to stock chartread.
_cr_path = os.path.join('native', 'chromiq-chartread')
_engine_datas = [(_cr_path, 'native')] if os.path.exists(_cr_path) else []
if not _engine_datas:
    print(f"[ChromIQLinux.spec] {_cr_path} not built — chart-reading engine "
          f"unavailable in this bundle (stock chartread still works).")

# THE LICENCES THAT HAVE TO TRAVEL WITH THIS BUILD, AS IN ChromIQ.spec.
# Until 4.3.5-beta.8 only the macOS spec bundled them, so the Windows and Linux
# Licences page logged "licence file THIRD-PARTY-NOTICES.md could not be read"
# and showed nothing, although the Fogra reference data in data/reference_sets
# ships on condition that Fogra is named as its source, and the two
# Argyll-derived helpers above are AGPLv3, which must convey its licence.
# `tests/test_a_credit_nobody_can_read_is_not_a_credit.py` checks every spec.
_licence_files = [
    ('native/argyll/LICENSE', 'native/argyll'),
    ('native/instlib/License.txt', 'native/instlib'),
    ('native/instlib/License2.txt', 'native/instlib'),
]
_native_licences = [(src, dest) for src, dest in _licence_files
                    if os.path.exists(src)]
_missing_licences = [src for src, _d in _licence_files if not os.path.exists(src)]
if _missing_licences:
    print("[ChromIQLinux.spec] MISSING LICENCE FILE(S) for the Argyll-derived "
          f"helpers: {_missing_licences}")

# THE i1iO TABLE DRIVE'S USB LIBRARY (core/usb_library.py; part of the i1iO Beta).
# pyusb, and libusb-1.0 as the prebuilt library inside the libusb-package wheel,
# kept in its package folder so that libusb_package.get_library_path() finds it
# in the frozen app as in a checkout. The start-up self-test (core/selftest.py)
# proves it LOADS in the built app (`usb=pyusb-.../libusb-...`), touching no
# device. Windows on ARM64 has no libusb-package wheel: nothing to bundle there,
# and the app says the drive is not available on that system. The licences
# travel under licenses/usb (vendor/usb/README.md, THIRD-PARTY-NOTICES.md).
try:
    _usb_binaries = list(collect_dynamic_libs('libusb_package'))
except Exception:
    _usb_binaries = []
if not _usb_binaries:
    print("[ChromIQLinux.spec] libusb-package not installed: the i1iO table drive will "
          "have no USB library in this bundle.")
# DCP camera profiles Beta (#223): the LibRaw shared library of the rawpy
# wheel and the libraries it loads, read through LibRaw's C interface
# (workflow/libraw_capi.py). rawpy's own module is never imported, so nothing
# would collect it by itself. Licences under licenses/rawpy (vendor/rawpy).
def _rawpy_binaries():
    import glob as _g
    try:
        import importlib.util as _iu
        _d = os.path.dirname(_iu.find_spec('rawpy').origin)
    except Exception:
        print("[spec] rawpy not installed: the DCP Beta has no raw reader in this bundle.")
        return []
    _out = []
    # Each in the folder it has in the wheel: LibRaw finds the libraries it
    # loads beside itself (@loader_path/.dylibs, $ORIGIN/../rawpy.libs).
    # Linux: the wheel holds libraw_r.so three times, as libraw_r.so, .so.25
    # and .so.25.0.0 (a wheel cannot hold links); only libraw_r.so is loaded.
    for _pat, _dest in (('libraw_r*.dylib', 'rawpy'), ('.dylibs/*.dylib', 'rawpy/.dylibs'),
                        ('libraw_r.so', 'rawpy'), ('*.dll', 'rawpy'),
                        (os.path.join('..', 'rawpy.libs', '*.so*'), 'rawpy.libs')):
        for _f in sorted(_g.glob(os.path.join(_d, _pat))):
            _out.append((_f, _dest))
    return _out
_rawpy_binaries = _rawpy_binaries()
_rawpy_licences = [(os.path.join('vendor', 'rawpy', _n), 'licenses/rawpy')
                   for _n in ('README.md', 'rawpy-LICENSE', 'LibRaw-COPYRIGHT',
                              'LibRaw-LICENSE.LGPL', 'LibRaw-LICENSE.CDDL',
                              'jasper-LICENSE.txt', 'libjpeg-turbo-LICENSE.md',
                              'lcms2-LICENSE')]
_usb_licences = [(os.path.join('vendor', 'usb', _n), 'licenses/usb')
                 for _n in ('README.md', 'pyusb-LICENSE', 'libusb-package-LICENSE',
                            'libusb-COPYING', 'libusb-AUTHORS',
                            'importlib_resources-LICENSE')]
# The i1iO table drive (build step 9): imported lazily by START on an i1iO 2 chart, so
# PyInstaller cannot see it (tests/i1io_table/test_window_packaging.py).
_I1IO_TABLE_HIDDENIMPORTS = ['ui.i1io_table_window', 'workflow.i1io.table_settle', 'workflow.i1io.table', 'workflow.i1io.table.arm_place', 'workflow.i1io.table.calstd', 'workflow.i1io.table.caps', 'workflow.i1io.table.diagnostics', 'workflow.i1io.table.dual_rows', 'workflow.i1io.table.geometry', 'workflow.i1io.table.hex_place', 'workflow.i1io.table.identity', 'workflow.i1io.table.instrument', 'workflow.i1io.table.job', 'workflow.i1io.table.lines', 'workflow.i1io.table.measurement', 'workflow.i1io.table.page_blend', 'workflow.i1io.table.placement', 'workflow.i1io.table.reach', 'workflow.i1io.table.reader', 'workflow.i1io.table.refusals', 'workflow.i1io.table.reuse_aims', 'workflow.i1io.table.row_report', 'workflow.i1io.table.row_start', 'workflow.i1io.table.scan', 'workflow.i1io.table.session_end', 'workflow.i1io.table.session_table', 'workflow.i1io.table.spot', 'workflow.i1io.table.strip', 'workflow.i1io.table.usb_system']
_USB_HIDDENIMPORTS = ['core.usb_library', 'usb', 'usb.core', 'usb.util',
                      'usb.backend', 'usb.backend.libusb1', 'libusb_package',
                      'importlib_resources']

a = Analysis(
    ['main.py'],
    pathex=['.', os.path.join(os.path.dirname(os.path.abspath(SPEC)), 'vendor', 'fd9-independent', 'src')],
    binaries=[*_ic_binaries, *_we_binaries, *_np_binaries, *_xcb_binaries,
              *_usb_binaries, *_rawpy_binaries],
    datas=[
        *_usb_licences,
        *_rawpy_licences,
        ('data/raw', 'data/raw'),   # DCP Beta: the LibRaw check photo
        ('data/lensfun', 'data/lensfun'),   # lens distortion: Lensfun database (CC BY-SA 3.0)
        ('LICENSE',              '.'),
        ('NOTICE',               '.'),
        ('THIRD-PARTY-NOTICES.md', '.'),
        *_native_licences,
        ('vendor/fd9-independent/LICENSE', 'licenses/fd9-independent'),
        ('vendor/fd9-independent/docs/PROVENANCE.md', 'licenses/fd9-independent'),
        ('assets',               'assets'),
        # THE THREE SPECS MUST BUNDLE THE SAME DATA, AND FOR A LONG TIME THEY
        # DID NOT. macOS shipped `data/i18n` and `data/scanner_targets`;
        # Windows shipped only the first and Linux neither, so a Linux build
        # offered ENGLISH ONLY -- `core.i18n.available_languages` lists what it
        # finds in `data/i18n`, and it found nothing -- and neither Windows nor
        # Linux carried the bundled scanner targets that
        # `workflow/standard_targets.py` reads through `resource_path`.
        # `tests/test_the_three_specs_bundle_the_same_data.py` keeps them level.
        ('data/parameters.yaml', 'data'),
        ('data/preset_defaults.json', 'data'),
        ('data/preset_certificates.json', 'data'),   # beta 12, Knut 6045500910 Q5
        ('data/printer_paper_profiles.json', 'data'),  # beta 15, paper-profile tables
        ('data/i18n',            'data/i18n'),
        ('data/scanner_targets', 'data/scanner_targets'),
        ('data/compliance_sets', 'data/compliance_sets'),
        ('data/reference_sets', 'data/reference_sets'),
        (certifi_where,          'certifi'),
        *_gammap_datas,
        *_engine_datas,
        *_ic_datas,
        *_we_datas,
    ],
    hiddenimports=[
        'workflow.fd9.pages', 'workflow.fd9.sheet_check', 'workflow.fd9.furniture',
        'fd9_independent.conversion_profile', 'fd9_independent.motion',
        'fd9_independent.geometry', 'fd9_independent.operator_controls',
        'fd9_independent.native', 'fd9_independent.native_motion',
        'fd9_independent.instrument_model', 'fd9_independent.factory_motion',
        'fd9_independent.factory', 'fd9_independent.sensor_data', 'fd9_independent.sensor_status',
        'PyQt6.sip',
        'PyQt6.QtCore',
        'PyQt6.QtGui',
        'PyQt6.QtWidgets',
        'PyQt6.QtPrintSupport',
        'PyQt6.QtMultimedia',   # measurement sounds (#131) — imported lazily in core.sound
        'PyQt6.QtWebEngineWidgets',
        'PyQt6.QtWebEngineCore',
        'PyQt6.QtWebChannel',
        'PIL.Image',
        'PIL.ImageFile',
        'PIL.ImageCms',
        'PIL.TiffImagePlugin',
        'yaml',
        *_USB_HIDDENIMPORTS,
        *_I1IO_TABLE_HIDDENIMPORTS,
        'cups',
        'tifffile',
        'numpy',
        *_ic_hiddenimports,
        *_we_hiddenimports,
    ],
    hookspath=['hooks'],
    hooksconfig={},
    runtime_hooks=['hooks/rth_blas_threads.py'],  # OpenBLAS on one thread before numpy loads (core/blas_threads.py)
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='ChromIQ',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='ChromIQ',
)
