"""Stage and verify the Windows release. Never include personal device data."""
from pathlib import Path
import hashlib
import os
import shutil
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parent
DIST = ROOT / 'dist'
APP = DIST / 'RibbonTV'
ZIP = DIST / 'RibbonTV-v0.9.0-beta.2-Windows-x64.zip'
ADB_FILES = ('adb.exe', 'AdbWinApi.dll', 'AdbWinUsbApi.dll', 'NOTICE.txt', 'source.properties')


def package():
    tools = APP / 'platform-tools'
    tools.mkdir(exist_ok=True)
    for name in ADB_FILES:
        shutil.copy2(ROOT / 'platform-tools' / name, tools / name)
    for name in ('LEEME-BETA2-WINDOWS.txt', 'LICENSE'):
        shutil.copy2(ROOT / name, APP / name)
    subprocess.run([tools / 'adb.exe', 'version'], check=True, timeout=15)
    subprocess.run([APP / 'RibbonTV.exe', '--smoke-test'], cwd=APP,
                   env=dict(os.environ, QT_QPA_PLATFORM='offscreen'), check=True, timeout=40)
    with zipfile.ZipFile(ZIP, 'w', compression=zipfile.ZIP_DEFLATED) as out:
        for file in sorted(APP.rglob('*')):
            if not file.is_file():
                continue
            if file.is_symlink() or file.suffix.lower() in {'.pem', '.key', '.bak', '.pfx', '.log', '.ini'}:
                raise ValueError(f'Archivo inesperado en el paquete: {file.name}')
            out.write(file, file.relative_to(DIST))
    with zipfile.ZipFile(ZIP) as archive:
        bad = archive.testzip()
        if bad:
            raise ValueError(bad)
    with ZIP.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    ZIP.with_suffix('.zip.sha256').write_text(f'{digest}  {ZIP.name}\n', encoding='ascii')
    print(ZIP.name, ZIP.stat().st_size, digest)


if __name__ == '__main__':
    package()
