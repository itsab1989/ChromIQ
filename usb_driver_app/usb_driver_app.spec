# -*- mode: python ; coding: utf-8 -*-
"""The small driver program for Windows 11 on ARM, without ChromIQ (main.py beside this file).

    python -m PyInstaller usb_driver_app/usb_driver_app.spec        -> dist/USB-driver-for-instruments

One folder and not one file: a one-file program unpacks itself into the user's temporary folder at
every start, which is slower, looks like malware to virus scanners, and would run code from there
as administrator. The driver files are those of ChromIQ, checked against their SHA-256 here.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(SPEC)))
sys.path.insert(0, ROOT)
from core import usb_signed_driver as signed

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

a = Analysis([os.path.join(ROOT, 'usb_driver_app', 'main.py')], pathex=[ROOT],
             datas=drivers + licences,
             excludes=['PyQt6', 'numpy', 'PIL', 'tkinter', 'usb', 'libusb_package', 'yaml',
                       'core.settings', 'unittest', 'pydoc', 'sqlite3', 'xml'])
exe = EXE(PYZ(a.pure), a.scripts, [], exclude_binaries=True, name=NAME, console=False, upx=False,
          icon=os.path.join(ROOT, 'assets', 'icon.ico'))
COLLECT(exe, a.binaries, a.datas, name=NAME, upx=False)
