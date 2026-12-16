"""Responsive capture preview and continuous sidebar geometry."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import unittest


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 no instalado')
class Cinema72Tests(unittest.TestCase):
    def test_capture_keeps_aspect_and_sidebar_fills_window(self):
        code=r'''
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from PySide6.QtCore import QTimer, Qt, QByteArray
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QApplication
from main import RibbonTV
app=QApplication([])
app.setStyleSheet(Path('theme.qss').read_text(encoding='utf8'))
with patch.object(QTimer,'singleShot'):
    w=RibbonTV()
    w.poll.stop()
    w.adb='fake-adb'
    w.devices.blockSignals(True)
    w.devices.addItem('TV simulada','offline-tv')
    w.devices.blockSignals(False)
    w.home_remote.set_target(w.adb,'offline-tv')
    w.resize(1480,900)
    w.show()
    w.navigate('screenshots')
    for _ in range(8):
        app.processEvents()
    d=w.active_module
    data=Path('assets/launcher-night.png').read_bytes()
    image=QImage.fromData(QByteArray(data))
    thumb=QPixmap.fromImage(image).scaled(130,74,Qt.AspectRatioMode.KeepAspectRatio)
    d.recent=[(data,thumb,image.width(),image.height(),datetime.now()) for _ in range(4)]
    d.render_thumbnails()
    d.open_recent(0)
    for _ in range(8):
        app.processEvents()
    wide=d.preview.width()
    assert wide>=730,wide
    for width,height in ((1480,900),(1060,700),(1480,900)):
        w.resize(width,height)
        for _ in range(10):
            app.processEvents()
        preview=d.preview.pixmap()
        assert abs(preview.width()/preview.height()-image.width()/image.height())<.015
        assert preview.width()/preview.devicePixelRatio() >= d.preview.width()-12
        assert w.module_scroll.horizontalScrollBar().maximum()==0
        assert d.data==data and d.image.size()==image.size()
        margin=w.height()-w.sidebar.geometry().bottom()-1
        assert margin<=3,margin
        assert w.resize_grip.isVisible()
        assert w.resize_grip.geometry().right()>=w.width()-4
    assert w.close()
'''
        result=subprocess.run([sys.executable,'-c',code],cwd=Path(__file__).resolve().parents[1],
            env=dict(os.environ,QT_QPA_PLATFORM='offscreen'),capture_output=True,text=True,timeout=30)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
