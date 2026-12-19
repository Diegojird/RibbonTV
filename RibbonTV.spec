# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QIcon
from PyInstaller.utils.hooks import copy_metadata
root = Path(SPECPATH)
app = QApplication.instance() or QApplication([])
icon_file = Path(workpath) / 'RibbonTV.ico'
icon_file.parent.mkdir(parents=True, exist_ok=True)
if not QIcon(str(root / 'assets' / 'ribbon-logo.svg')).pixmap(256, 256).save(str(icon_file), 'ICO'):
    raise RuntimeError("No se pudo generar el icono de Windows")
licenses = []
for package in ('PySide6', 'PySide6_Essentials', 'shiboken6', 'androidtvremote2', 'protobuf',
                'cryptography', 'aiofiles', 'cffi', 'pycparser'):
    licenses.extend(copy_metadata(package))
a = Analysis(
    ['main.py'], pathex=[str(root)], binaries=[],
    datas=[(str(root / 'assets'), 'assets'), (str(root / 'theme.qss'), '.')] + licenses,
    hiddenimports=['androidtvremote2'], hookspath=[], hooksconfig={},
    runtime_hooks=[], excludes=['pytest'], noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='RibbonTV',
          debug=False, bootloader_ignore_signals=False, strip=False,
          upx=False, console=False, icon=str(icon_file), version=str(root / 'windows-version.txt'))
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='RibbonTV')
