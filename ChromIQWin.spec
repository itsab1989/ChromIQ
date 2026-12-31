# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec file for ChromIQ — Windows x64.

Build command (run from the repo root with venv active):
    pyinstaller ChromIQWin.spec

Result: dist/ChromIQ/ChromIQ.exe  (one-dir bundle)
"""

import os
import platform
import sys

import certifi
from PyInstaller.utils.hooks import collect_all, collect_dynamic_libs

certifi_where = certifi.where()

# Read APP_VERSION from core/version.py (same approach as the macOS spec) and
# emit a Windows VERSIONINFO resource. An unsigned PyInstaller EXE with no
# version/publisher metadata reads as throwaway malware to Defender/SmartScreen
# heuristics; populating it sharply lowers the false-positive score.
_version_ns = {}
with open(os.path.join(os.path.dirname(os.path.abspath(SPEC)), 'core', 'version.py'),
          'r', encoding='utf-8') as _vf:
    exec(_vf.read(), _version_ns)
_APP_VERSION = _version_ns['APP_VERSION']

_nums = _APP_VERSION.split('-')[0].split('.')
_vtuple = tuple(int(n) for n in (_nums + ['0', '0', '0', '0'])[:4])

_version_txt = f"""VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={_vtuple},
    prodvers={_vtuple},
    mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)
  ),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'Sebastian Reiprich'),
      StringStruct('FileDescription', 'ChromIQ - RGB printer ICC profiling'),
      StringStruct('FileVersion', '{_APP_VERSION}'),
      StringStruct('InternalName', 'ChromIQ'),
      StringStruct('LegalCopyright', 'Copyright (c) Sebastian Reiprich; portions Copyright (c) Graeme W. Gill (ArgyllCMS); AGPLv3'),
      StringStruct('OriginalFilename', 'ChromIQ.exe'),
      StringStruct('ProductName', 'ChromIQ'),
      StringStruct('ProductVersion', '{_APP_VERSION}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""
_version_path = os.path.join(os.path.dirname(os.path.abspath(SPEC)), 'build', 'win_version_info.txt')
os.makedirs(os.path.dirname(_version_path), exist_ok=True)
with open(_version_path, 'w', encoding='utf-8') as _f:
    _f.write(_version_txt)

_ic_datas, _ic_binaries, _ic_hiddenimports = collect_all('imagecodecs')
_winpty_datas, _winpty_binaries, _winpty_hiddenimports = collect_all('winpty')

_we_datas, _we_binaries, _we_hiddenimports = collect_all('PyQt6-WebEngine')

# Bit-exact gamut-mapping helper (native/chromiq-gammap.exe). Built by the CI
# CMake+mingw step before PyInstaller; bundled under native/ so resource_path()
# finds it at runtime. Absent in a plain local run or on Windows-arm64 (where
# the app falls back to the fast Python mapper), so include it only when present.
_gm_path = os.path.join('native', 'chromiq-gammap.exe')
_gammap_datas = [(_gm_path, 'native')] if os.path.exists(_gm_path) else []
if not _gammap_datas:
    print(f"[ChromIQWin.spec] {_gm_path} not built — bit-exact gamut helper "
          f"unavailable in this bundle (fast mapper still works).")

# Chart-reading engine (native/chromiq-chartread.exe, #126). Bundled when CI
# built it; otherwise the app falls back to stock chartread.
_cr_path = os.path.join('native', 'chromiq-chartread.exe')
_engine_datas = [(_cr_path, 'native')] if os.path.exists(_cr_path) else []
if not _engine_datas:
    print(f"[ChromIQWin.spec] {_cr_path} not built — chart-reading engine "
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
    print("[ChromIQWin.spec] MISSING LICENCE FILE(S) for the Argyll-derived "
          f"helpers: {_missing_licences}")

# Vector-PDF export (#72) needs libfreetype for glyph outlining. On Windows x64
# freetype-py's own PyInstaller hook (collect_dynamic_libs) bundles the wheel's
# libfreetype.dll automatically. On Windows/ARM there is no wheel with a native
# lib, so bundle our vendored ARM64 FreeType; core.freetype_bootstrap adds it to
# the DLL search path at startup so the export works there too. Without this,
# PDF export is silently unavailable on arm64 (it's imported lazily).
_ft_vendor_datas = []
if platform.machine().upper() in ('ARM64', 'AARCH64'):
    _ft_vp = os.path.join('vendor', 'freetype', 'win-arm64', 'freetype.dll')
    if os.path.exists(_ft_vp):
        _ft_vendor_datas = [(_ft_vp, 'vendor/freetype/win-arm64')]
    else:
        print(f"[ChromIQWin.spec] {_ft_vp} missing — vector-PDF export will be "
              f"unavailable in this Windows/ARM bundle.")

# THE i1iO TABLE DRIVE'S USB LIBRARY (core/usb_library.py; part of the i1iO Beta).
# pyusb, and libusb-1.0 as the prebuilt library inside the libusb-package wheel,
# kept in its package folder so that libusb_package.get_library_path() finds it
# in the frozen app as in a checkout. The start-up self-test (core/selftest.py)
# proves it LOADS in the built app (`usb=pyusb-.../libusb-...`), touching no
# device. Windows on ARM64 has no libusb-package wheel: nothing to bundle there,
# and nothing is needed: on Windows the table is listed through cfgmgr32 and
# opened through libusb-win32's libusb0.dll, which the driver package installs
# into System32 (the self-test prints `libusb0=<version>|absent`). On every
# Windows build the bundled libusb-1.0 has no job left for the table. The licences
# travel under licenses/usb (vendor/usb/README.md, THIRD-PARTY-NOTICES.md).
try:
    _usb_binaries = list(collect_dynamic_libs('libusb_package'))
except Exception:
    _usb_binaries = []
if not _usb_binaries:
    print("[ChromIQWin.spec] libusb-package not installed: the i1iO table drive will "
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
                      'importlib_resources',
                      # Windows reaches the table through libusb-win32 (owner's ruling,
                      # build step 6): pyusb's libusb0 backend on the driver's own DLL
                      'usb.backend.libusb0']
# The driver installer's licences (wdi-simple / libwdi, libusb-win32, libusbK, Zadig):
# vendor/usb-driver-installer/README.md, THIRD-PARTY-NOTICES.md.
_driver_installer_licences = [
    (os.path.join('vendor', 'usb-driver-installer', _n), 'licenses/usb-driver-installer')
    for _n in ('README.md', 'libwdi-COPYING-LGPL', 'libwdi-COPYING', 'libwdi-AUTHORS',
               'libusb-win32-installer_license.txt', 'libusb-win32-COPYING_GPL.txt',
               'libusb-win32-COPYING_LGPL.txt', 'libusb-win32-AUTHORS.txt',
               'libusbK-LICENSE-bsd.txt', 'libusbK-AUTHORS.txt')]
# Windows on ARM: the libusb-win32 package signed by Microsoft, unchanged, which
# core/usb_signed_driver.py assigns to an instrument. In BOTH Windows builds: an x64
# ChromIQ runs on an ARM computer too. Exactly the files of that module's table, each
# checked against its SHA-256, so a build with a damaged file never comes out.
sys.path.insert(0, os.path.dirname(os.path.abspath(SPEC)))
from core import usb_signed_driver as _signed
_signed_package = _signed.APPROVED_PACKAGES[0]
_signed_dir = os.path.join(os.path.dirname(os.path.abspath(SPEC)),
                           *_signed.PACKAGES_FOLDER.split('/'), _signed_package.version)
_signed_problem = _signed.package_problem(_signed_dir, _signed_package)
if _signed_problem:
    raise SystemExit(f"[ChromIQWin.spec] the signed USB driver: {_signed_problem}")
_signed_driver_datas = [
    (os.path.join(_signed_dir, *_rel.split('/')),
     '/'.join([_signed.PACKAGES_FOLDER, _signed_package.version, *_rel.split('/')[:-1]]))
    for _rel in _signed_package.files]

a = Analysis(
    ['main.py'],
    pathex=['.', os.path.join(os.path.dirname(os.path.abspath(SPEC)), 'vendor', 'fd9-independent', 'src')],
    binaries=[*_ic_binaries, *_winpty_binaries, *_we_binaries, *_usb_binaries, *_rawpy_binaries],
    datas=[
        *_usb_licences,
        *_rawpy_licences,
        ('data/raw', 'data/raw'),   # DCP Beta: the LibRaw check photo
        ('data/lensfun', 'data/lensfun'),   # lens distortion: Lensfun database (CC BY-SA 3.0)
        *_driver_installer_licences,
        *_signed_driver_datas,
        ('LICENSE',              '.'),
        ('NOTICE',               '.'),
        ('THIRD-PARTY-NOTICES.md', '.'),
        *_native_licences,
        ('vendor/fd9-independent/LICENSE', 'licenses/fd9-independent'),
        ('vendor/fd9-independent/docs/PROVENANCE.md', 'licenses/fd9-independent'),
        ('assets',               'assets'),
        ('data/parameters.yaml', 'data'),
        ('data/preset_defaults.json', 'data'),
        ('data/preset_certificates.json', 'data'),   # beta 12, Knut 6045500910 Q5
        ('data/printer_paper_profiles.json', 'data'),  # beta 15, paper-profile tables
        # THE THREE SPECS MUST BUNDLE THE SAME DATA, AND FOR A LONG TIME THEY
        # DID NOT. macOS shipped `data/i18n` and `data/scanner_targets`;
        # Windows shipped only the first and Linux neither, so a Linux build
        # offered ENGLISH ONLY -- `core.i18n.available_languages` lists what it
        # finds in `data/i18n`, and it found nothing -- and neither Windows nor
        # Linux carried the bundled scanner targets that
        # `workflow/standard_targets.py` reads through `resource_path`.
        # `tests/test_the_three_specs_bundle_the_same_data.py` keeps them level.
        ('data/i18n',            'data/i18n'),
        ('data/scanner_targets', 'data/scanner_targets'),
        ('data/compliance_sets', 'data/compliance_sets'),
        ('data/reference_sets', 'data/reference_sets'),
        (certifi_where,          'certifi'),
        *_gammap_datas,
        *_engine_datas,
        *_ft_vendor_datas,
        *_ic_datas,
        *_winpty_datas,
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
        'PIL.Image',
        'PIL.ImageFile',
        'PIL.ImageCms',
        'PIL.TiffImagePlugin',
        'yaml',
        *_USB_HIDDENIMPORTS,
        *_I1IO_TABLE_HIDDENIMPORTS,
        'openpyxl',  # lazily imported in workflow/i18n_roundtrip.py — PyInstaller misses it
        'tifffile',
        'numpy',
        *_ic_hiddenimports,
        *_winpty_hiddenimports,
        *_we_hiddenimports,
    ],
    hookspath=['hooks'],
    hooksconfig={},
    runtime_hooks=['hooks/rth_blas_threads.py'],  # OpenBLAS on one thread before numpy loads (core/blas_threads.py)
    excludes=['cups'],          # pycups is macOS/Linux-only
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
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon='assets/app_icon.ico',  # generated by CI from app_icon.png
    version=_version_path,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='ChromIQ',
)
