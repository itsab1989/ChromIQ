# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec file for ChromIQ.

Build command:
    source .venv/bin/activate
    pyinstaller ChromIQ.spec

For a universal2 (ARM + Intel) build:
    PYINSTALLER_TARGET_ARCH=universal2 pyinstaller ChromIQ.spec

The result will be in dist/ChromIQ.app
"""

import os
import sys
import platform
import certifi
from PyInstaller.utils.hooks import collect_all, collect_dynamic_libs
certifi_where = certifi.where()
_target_arch = os.environ.get("PYINSTALLER_TARGET_ARCH") or None

# Read APP_VERSION from core/version.py so the macOS bundle's Info.plist
# stays in sync with the in-app masthead/About strings — hardcoding here
# silently shipped 3.5.0 in Finder Get Info for every release since 3.5.0.
_version_ns = {}
with open(os.path.join(os.path.dirname(os.path.abspath(SPEC)), 'core', 'version.py'),
          'r', encoding='utf-8') as _vf:
    exec(_vf.read(), _version_ns)
_APP_VERSION = _version_ns['APP_VERSION']
# CFBundleShortVersionString must be a dotted *numeric* string — a pre-release
# suffix like "-beta.1" is rejected by codesign/notarisation. Keep the numeric
# core for the bundle plist; the full string still shows in the in-app About.
_CF_VERSION = _APP_VERSION.split('-')[0]

# Collect all imagecodecs binaries/data: its LZW and other codecs live in
# compiled C extensions that PyInstaller won't find via static analysis alone.
_ic_datas, _ic_binaries, _ic_hiddenimports = collect_all('imagecodecs')

_we_datas, _we_binaries, _we_hiddenimports = collect_all('PyQt6-WebEngine')

# freetype-py ships the native libfreetype it binds to; collect_all bundles that
# dylib + the module so the vector-PDF glyph outlining works in the frozen app.
_ft_datas, _ft_binaries, _ft_hiddenimports = collect_all('freetype')

# ...except on Windows/ARM, where freetype-py has no wheel with a bundled native
# lib (collect_all finds nothing to ship). Bundle our vendored ARM64 FreeType so
# the vector-PDF export works in the frozen ARM app too; core.freetype_bootstrap
# adds this dir to the DLL search path at startup (#72).
# ---- CR30 Bluetooth (#159) ------------------------------------------------
# bleak picks its backend AT RUNTIME by platform — bluezdbus on Linux, winrt on
# Windows, corebluetooth on macOS — so a bare 'bleak' hidden import ships the
# façade and none of the machinery. collect_all pulls the backend packages; the
# per-platform requirements below are separate distributions bleak declares as
# markers, which PyInstaller never sees at all.
#
# Each is optional: a missing one must not break the build for a platform that
# does not need it, and ChromIQ still runs (and reads a CR30 over USB) with no
# Bluetooth stack present at all.
def _collect_optional(name):
    try:
        return collect_all(name)
    except Exception:
        return [], [], []

_bl_datas, _bl_binaries, _bl_hiddenimports = _collect_optional('bleak')

_btp_datas, _btp_binaries, _btp_hiddenimports = [], [], []
if sys.platform == 'win32':
    # WinRT: nine separate distributions, one per Windows namespace.
    for _pkg in ('winrt.runtime',
                 'winrt.windows.devices.bluetooth',
                 'winrt.windows.devices.bluetooth.advertisement',
                 'winrt.windows.devices.bluetooth.genericattributeprofile',
                 'winrt.windows.devices.enumeration',
                 'winrt.windows.devices.radios',
                 'winrt.windows.foundation',
                 'winrt.windows.foundation.collections',
                 'winrt.windows.storage.streams'):
        _d, _b, _h = _collect_optional(_pkg)
        _btp_datas += _d; _btp_binaries += _b; _btp_hiddenimports += _h
elif sys.platform.startswith('linux'):
    # BlueZ is reached over D-Bus; dbus-fast is a compiled extension.
    _btp_datas, _btp_binaries, _btp_hiddenimports = _collect_optional('dbus_fast')
elif sys.platform == 'darwin':
    for _pkg in ('CoreBluetooth', 'libdispatch'):
        _d, _b, _h = _collect_optional(_pkg)
        _btp_datas += _d; _btp_binaries += _b; _btp_hiddenimports += _h

_ft_vendor_datas = []
if sys.platform == 'win32' and platform.machine().upper() in ('ARM64', 'AARCH64'):
    _ft_vp = os.path.join('vendor', 'freetype', 'win-arm64', 'freetype.dll')
    if os.path.exists(_ft_vp):
        _ft_vendor_datas = [(_ft_vp, 'vendor/freetype/win-arm64')]
    else:
        print(f"[ChromIQ.spec] {_ft_vp} missing — vector-PDF export will be "
              f"unavailable in this Windows/ARM bundle.")

# numpy 2.4+ links against a SciPy-built OpenBLAS (`libscipy_openblas64_.dylib`)
# that may live in any of three places depending on platform / wheel layout:
#   (a) inside numpy at `numpy/.dylibs/` (delocate-wheel macOS layout)
#   (b) sibling `numpy.libs/` (auditwheel Linux layout — sometimes seen on macOS too)
#   (c) external package `scipy_openblas64` (numpy as runtime dep)
# Neither hook-numpy.py nor a plain collect_dynamic_libs('numpy') picks it up
# reliably on the universal2 macOS build, leaving Contents/Frameworks/ missing
# the dylib and crashing the app at `import numpy` before any GUI code runs.
# Walk all three locations and bundle every .dylib found — destdir '.' lands
# them at the bundle root where numpy/_core/_multiarray_umath.so resolves them
# via `@rpath` (rpath = `@loader_path/../..`). See issue #11.
import numpy as _np_pkg
_np_binaries = list(collect_dynamic_libs('numpy'))
_np_dir = os.path.dirname(_np_pkg.__file__)
for _root, _dirs, _files in os.walk(_np_dir):
    for _f in _files:
        if _f.endswith('.dylib'):
            _np_binaries.append((os.path.join(_root, _f), '.'))
_np_libs_sibling = os.path.join(os.path.dirname(_np_dir), 'numpy.libs')
if os.path.isdir(_np_libs_sibling):
    for _f in os.listdir(_np_libs_sibling):
        if _f.endswith('.dylib'):
            _np_binaries.append((os.path.join(_np_libs_sibling, _f), '.'))
for _candidate_pkg in ('scipy_openblas64', 'scipy_openblas32'):
    try:
        _np_binaries.extend(collect_dynamic_libs(_candidate_pkg))
    except Exception:
        pass
print(f"[ChromIQ.spec] Bundling {len(_np_binaries)} numpy/openblas binary entries: "
      f"{sorted({os.path.basename(p) for p, _ in _np_binaries})}",
      file=sys.stderr)

# PyObjC (macOS native print dialog) — lazily-imported submodules need help.
if sys.platform == 'darwin':
    _oc_datas, _oc_binaries, _oc_hiddenimports = collect_all('objc')
    _ak_datas, _ak_binaries, _ak_hiddenimports = collect_all('AppKit')
else:
    _oc_datas = _oc_binaries = _oc_hiddenimports = []
    _ak_datas = _ak_binaries = _ak_hiddenimports = []

# Bit-exact gamut-mapping helper (native/chromiq-gammap[.exe]). Built by the
# CI CMake step before PyInstaller; bundled under native/ so resource_path()
# finds it at runtime. Absent in a plain local `pyinstaller` run (the app then
# just falls back to the fast Python mapper), so include it only when present.
_gm_name = 'chromiq-gammap.exe' if sys.platform == 'win32' else 'chromiq-gammap'
_gm_path = os.path.join('native', _gm_name)
_gammap_datas = [(_gm_path, 'native')] if os.path.exists(_gm_path) else []
if not _gammap_datas:
    print(f"[ChromIQ.spec] {_gm_path} not built — bit-exact gamut helper "
          f"will be unavailable in this bundle (fast mapper still works).")

# Chart-reading engine (native/chromiq-chartread[.exe], #126). Same pattern:
# present when CI built it, otherwise the app falls back to stock chartread.
_cr_name = 'chromiq-chartread.exe' if sys.platform == 'win32' else 'chromiq-chartread'
_cr_path = os.path.join('native', _cr_name)
_engine_datas = [(_cr_path, 'native')] if os.path.exists(_cr_path) else []
if not _engine_datas:
    print(f"[ChromIQ.spec] {_cr_path} not built — chart-reading engine "
          f"will be unavailable in this bundle (stock chartread still works).")

# THE AGPL LICENCES THAT COVER THOSE TWO BINARIES, and they were not shipping.
# `chromiq-gammap` and `chromiq-chartread` are built from ArgyllCMS 3.5.0 under
# AGPLv3 (`native/argyll/PROVENANCE.md`), and AGPLv3 requires the licence to be
# conveyed with the work. The files were on disk, THIRD-PARTY-NOTICES.md said
# they "travel with the code they cover", and nothing put them in the bundle:
# an adversarial round read the spec against the sentence. They are the only
# licence files in the project that did not travel.
_licence_files = [
    ('native/argyll/LICENSE', 'native/argyll'),
    ('native/instlib/License.txt', 'native/instlib'),
    ('native/instlib/License2.txt', 'native/instlib'),
]
_native_licences = [(src, dest) for src, dest in _licence_files
                    if os.path.exists(src)]
_missing_licences = [src for src, _d in _licence_files if not os.path.exists(src)]
if _missing_licences:
    # Loud, not silent: a missing licence for a conveyed AGPL binary is the one
    # thing in this file that must never pass unnoticed.
    print("[ChromIQ.spec] MISSING LICENCE FILE(S) for the Argyll-derived "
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
    print("[ChromIQ.spec] libusb-package not installed: the i1iO table drive will "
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
    binaries=[*_ic_binaries, *_we_binaries, *_oc_binaries, *_ak_binaries,
              *_np_binaries, *_ft_binaries,
              # CR30 Bluetooth: dbus-fast (Linux) and the winrt packages
              # (Windows) are compiled extensions, so they must travel as
              # binaries, not just as importable names.
              *_bl_binaries, *_btp_binaries, *_usb_binaries, *_rawpy_binaries],
    datas=[
        *_usb_licences,
        *_rawpy_licences,
        ('data/raw', 'data/raw'),   # DCP Beta: the LibRaw check photo
        ('data/lensfun', 'data/lensfun'),   # lens distortion: Lensfun database (CC BY-SA 3.0)
        ('vendor/fd9-independent/LICENSE', 'licenses/fd9-independent'),
        ('vendor/fd9-independent/docs/PROVENANCE.md', 'licenses/fd9-independent'),
        # #182 F3: a licence page can only show what actually travelled. These
        # two were at the project root and in nobody's `datas`, so a user who
        # installed the .dmg had neither ChromIQ's own licence nor the notices
        # that record every third-party file it ships. The Fogra grant makes
        # that a condition, not a courtesy: the data is here on terms that
        # require Fogra to be named as its source.
        ('LICENSE',              '.'),
        ('NOTICE',               '.'),
        ('THIRD-PARTY-NOTICES.md', '.'),
        *_native_licences,
        ('assets',           'assets'),
        ('data/parameters.yaml', 'data'),
        ('data/preset_defaults.json', 'data'),
        # beta 12 (Knut 6045500910 answer 5): the built-in presets' metric
        # certificates, written at release by scripts/make_preset_certificates.py
        ('data/preset_certificates.json', 'data'),
        # beta 15: per printer model, the paper profile its macOS print dialog
        # writes for each medium (scripts/printer_paper_tables.py)
        ('data/printer_paper_profiles.json', 'data'),
        ('data/i18n',        'data/i18n'),
        ('data/scanner_targets', 'data/scanner_targets'),
        ('data/compliance_sets', 'data/compliance_sets'),
        ('data/reference_sets', 'data/reference_sets'),
        (certifi_where, 'certifi'),
        *_gammap_datas,
        *_engine_datas,
        *_ft_vendor_datas,
        *_ic_datas,
        *_bl_datas,
        *_btp_datas,
        *_we_datas,
        *_oc_datas,
        *_ak_datas,
        *_ft_datas,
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
        'openpyxl',
        'cups',
        'tifffile',
        'numpy',
        'freetype',
        # CR30 instrument support (#159). ChromIQ reads a CR30 itself and feeds
        # the values to chartread with -x, so these are the ONLY way the
        # packaged app can reach the instrument. They are imported lazily
        # (workflow/cr30 degrades without them), which is exactly why PyInstaller
        # cannot find them on its own — and why their absence shows up as
        # "no USB device (No module named 'serial')" rather than a build error.
        'serial',
        'serial.tools',
        'serial.tools.list_ports',
        'bleak',
        *_ic_hiddenimports,
        *_bl_hiddenimports,
        *_btp_hiddenimports,
        *_we_hiddenimports,
        *_oc_hiddenimports,
        *_ak_hiddenimports,
        *_ft_hiddenimports,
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
    target_arch=_target_arch,
    codesign_identity=None,
    # DCP Beta (#223): a LibRaw the user picks (Preferences > Paths) is loaded
    # from outside the app. The release signs ad hoc WITHOUT the hardened
    # runtime (build-release.yml), so macOS does not enforce library validation
    # and such a library loads (checked 2026-12-11 on a local build signed the
    # same way: Homebrew's LibRaw 0.22.3 passed ChromIQ's check in the app). A
    # future Developer ID build with --options runtime would need the
    # entitlement com.apple.security.cs.disable-library-validation for it.
    entitlements_file=None,
    icon='assets/app_icon.icns',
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

app = BUNDLE(
    coll,
    name='ChromIQ.app',
    icon='assets/app_icon.icns',
    bundle_identifier='com.chromiq.app',
    info_plist={
        'CFBundleName':              'ChromIQ',
        'CFBundleDisplayName':       'ChromIQ',
        'CFBundleShortVersionString': _CF_VERSION,
        'CFBundleVersion':           _CF_VERSION,
        'NSHighResolutionCapable':   True,
        'NSPrincipalClass':          'NSApplication',
        'NSRequiresAquaSystemAppearance': False,
        'LSApplicationCategoryType': 'public.app-category.graphics-design',
        # Qt 6.11's frameworks declare minos 13.0 — on macOS 12 the app
        # launched and dyld killed it instantly (icon flash, no message).
        # Declaring the TRUE minimum makes older systems show Apple's clean
        # "requires macOS 13" dialog instead (forum report, Monterey).
        'LSMinimumSystemVersion':    '13.0',
        # Bluetooth permission for the CR30 (#159). ChromIQ reads that
        # instrument itself, over USB serial or Bluetooth LE, and bleak goes
        # through CoreBluetooth. macOS REFUSES CoreBluetooth to any app that
        # does not declare this, so without it the bundled app cannot see a
        # CR30 over Bluetooth at all -- while `python main.py` works, because a
        # dev run inherits Terminal's own permission and the .app is its own
        # responsible process. The string is what the user reads in the system
        # prompt, so it says what it is for in plain language.
        'NSBluetoothAlwaysUsageDescription':
            'ChromIQ uses Bluetooth to read measurements from a CR30 '
            'colour-measuring instrument. It is only used while you are '
            'measuring a chart, and never to connect to anything else.',
    },
)
