# -*- mode: python ; coding: utf-8 -*-
"""The small driver program for Windows 11 on ARM, without ChromIQ (main.py beside this file).

    python -m PyInstaller usb_driver_app/usb_driver_app.spec        -> dist/USB-driver-for-instruments

One folder and not one file: a one-file program unpacks itself into the user's temporary folder at
every start, which is slower, looks like malware to virus scanners, and would run code from there
as administrator. The driver files are those of ChromIQ, checked against their SHA-256 here.
"""
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(SPEC)))
sys.path.insert(0, ROOT)
from core import usb_signed_driver as signed
from core.version import APP_VERSION

NAME = 'USB-driver-for-instruments'
package = signed.APPROVED_PACKAGES[0]
folder = os.path.join(ROOT, *signed.PACKAGES_FOLDER.split('/'), package.version)
problem = signed.package_problem(folder, package)
if problem:
    raise SystemExit(f"[usb_driver_app.spec] the signed USB driver: {problem}")
drivers = [(os.path.join(folder, *rel.split('/')),
            '/'.join([signed.PACKAGES_FOLDER, package.version, *rel.split('/')[:-1]]))
           for rel in package.files]
licences = [(os.path.join(ROOT, 'vendor', 'usb-driver-installer', n), 'licenses')
            for n in ('libusb-win32-installer_license.txt', 'libusb-win32-COPYING_GPL.txt',
                      'libusb-win32-COPYING_LGPL.txt', 'libusb-win32-AUTHORS.txt')]
licences += [(os.path.join(ROOT, 'LICENSE'), 'licenses'),
             (os.path.join(ROOT, 'usb_driver_app', 'NOTICE.txt'), 'licenses')]
# Python's own licence file, with those of the libraries in it (libffi among them)
python = next((p for p in (os.path.join(sys.base_prefix, n) for n in ('LICENSE.txt', 'LICENSE'))
               if os.path.isfile(p)), None)
if python is None or 'libffi' not in open(python, encoding='utf-8', errors='replace').read():
    raise SystemExit(f"[usb_driver_app.spec] no licence file of Python with libffi's: {python}")
work = os.path.join(ROOT, 'build')
os.makedirs(work, exist_ok=True)
shutil.copyfile(python, os.path.join(work, 'Python-LICENSE.txt'))
licences.append((os.path.join(work, 'Python-LICENSE.txt'), 'licenses'))

# What Windows shows as the program's properties; virus scanners distrust a program without them.
numbers = tuple(int(n) for n in (APP_VERSION.split('-')[0].split('.') + ['0'] * 4)[:4])
strings = {'CompanyName': 'Sebastian Reiprich', 'FileDescription': 'USB driver for measuring instruments',
           'FileVersion': APP_VERSION, 'InternalName': NAME, 'OriginalFilename': NAME + '.exe',
           'LegalCopyright': 'Copyright (c) Sebastian Reiprich; AGPLv3',
           'ProductName': 'USB driver for measuring instruments', 'ProductVersion': APP_VERSION}
table = ', '.join(f'StringStruct({k!r}, {v!r})' for k, v in strings.items())
version = os.path.join(work, 'usb_driver_app_version.txt')
with open(version, 'w', encoding='utf-8') as f:
    f.write(f'''VSVersionInfo(
  ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}, mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('040904B0', [{table}])]),
        VarFileInfo([VarStruct('Translation', [1033, 1200])])])''')

a = Analysis([os.path.join(ROOT, 'usb_driver_app', 'main.py')], pathex=[ROOT],
             datas=drivers + licences,
             excludes=['PyQt6', 'numpy', 'PIL', 'tkinter', 'usb', 'libusb_package', 'yaml',
                       'core.settings', 'unittest', 'pydoc', 'sqlite3', 'xml',
                       # no network, so no OpenSSL: hashlib has its own SHA-256 without it
                       'ssl', '_ssl', '_hashlib', 'certifi', 'bz2', '_bz2', 'lzma', '_lzma'])
left = [n for n, *_ in a.binaries if 'crypto' in n.lower() or 'ssl' in n.lower()]
if left:
    raise SystemExit(f'[usb_driver_app.spec] OpenSSL is in the bundle, without its licence: {left}')
exe = EXE(PYZ(a.pure), a.scripts, [], exclude_binaries=True, name=NAME, console=False, upx=False,
          icon=os.path.join(ROOT, 'assets', 'app_icon.ico'),      # made from app_icon.png by the workflow
          version=version,
          # sharp at every scaling (DPI awareness), and the control library the window needs
          manifest=os.path.join(ROOT, 'usb_driver_app', 'app.manifest'))
COLLECT(exe, a.binaries, a.datas, name=NAME, upx=False)
