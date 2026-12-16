"""The rounded capture preview must never modify the original image."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import unittest


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 no instalado')
class Cinema74Tests(unittest.TestCase):
    def test_display_corner_mask_and_original_pixels(self):
        code=r'''
from PySide6.QtGui import QImage, QColor
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from pathlib import Path
from ui.screenshots import ScreenshotsDialog
app=QApplication([])
app.setStyleSheet(Path('theme.qss').read_text(encoding='utf8'))
d=ScreenshotsDialog('fake-adb','offline-tv')
d.setObjectName('cinemaModule')
d.resize(1080,720)
d.show()
image=QImage(1920,1080,QImage.Format.Format_RGB32)
image.fill(QColor('#3682c2'))
d.image=image
d.data=b'original PNG bytes'
d.update_preview()
for width in (1080,850,1080):
    d.resize(width,720)
    for _ in range(8): app.processEvents()
    pm=d.preview.pixmap()
    displayed=pm.toImage()
    w,h=displayed.width(),displayed.height()
    assert abs(w/h-16/9)<.015
    for x,y in ((0,0),(w-1,0),(0,h-1),(w-1,h-1)):
        assert displayed.pixelColor(x,y).alpha()==0
    assert displayed.pixelColor(w//2,h//2)==QColor('#3682c2')
    assert displayed.pixelColor(w//2,0).alpha()==255
    content=d.preview.contentsRect().size()
    assert 7<=content.width()-w/pm.devicePixelRatio()<=10
    assert d.image.pixelColor(0,0)==QColor('#3682c2')
    assert d.image.size()==image.size()
    assert d.data==b'original PNG bytes'
d.copy_image()
assert app.clipboard().image().pixelColor(0,0)==QColor('#3682c2')
assert app.clipboard().image().size()==image.size()
d.preview.set_source(QImage())
assert d.preview.text()==d.preview.EMPTY
assert d.close()
'''
        for scale in ('1','1.5'):
            with self.subTest(scale=scale):
                result=subprocess.run([sys.executable,'-c',code],
                    cwd=Path(__file__).resolve().parents[1],
                    env=dict(os.environ,QT_QPA_PLATFORM='offscreen',QT_SCALE_FACTOR=scale),
                    capture_output=True,text=True,timeout=30)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
