# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
root = Path(SPECPATH)
a = Analysis(
    ['main.py'], pathex=[str(root)], binaries=[],
    datas=[(str(root / 'assets'), 'assets'), (str(root / 'theme.qss'), '.')],
    hiddenimports=['androidtvremote2'], hookspath=[], hooksconfig={},
    runtime_hooks=[], excludes=['pytest'], noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='RibbonTV',
          debug=False, bootloader_ignore_signals=False, strip=False,
          upx=False, console=False)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='RibbonTV')
