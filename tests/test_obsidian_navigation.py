"""Exercise the embedded pages in an isolated Qt application, without a TV."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import unittest


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 no instalado')
class NavigationTests(unittest.TestCase):
    def test_embedded_modules_and_guarded_navigation(self):
        # A separate process avoids conflict with the QCoreApplication runner tests.
        code = r'''
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer
from main import RibbonTV
app = QApplication([])
with patch.object(QTimer, 'singleShot'):
    w = RibbonTV()
    w.poll.stop()
    w.adb = 'fake-adb'
    w.devices.blockSignals(True)
    w.devices.addItem('test-device', 'test-device')
    w.devices.blockSignals(False)
    w.show()
    app.processEvents()
    with patch.object(w, 'refresh'):
        for key in ('apps','optimizer','launchers','screenshots','backups'):
            w.navigate(key)
            app.processEvents()
            assert w.active_module is not None, key
            assert not w.active_module.isWindow(), key
            assert w.stack.currentWidget() is w.module_scroll, key
            assert not w.poll.isActive(), key
            assert w.current_section == key, key
            w.active_module.reject()
            assert w.active_module is None, key
            assert w.current_section == 'home', key
        w.navigate('optimizer')
        w.active_module.operation = 'verify'
        w.navigate('connection')
        assert w.current_section == 'optimizer'
        assert w.active_module is not None
        assert not w.close()
        w.active_module.operation = None
        w.navigate('connection')
        assert w.active_module is None
        assert w.stack.currentWidget() is w.connection_page
        w.navigate('home')
        assert w.stack.currentWidget() is w.home_page
        assert w.close()
'''
        env = dict(os.environ, QT_QPA_PLATFORM='offscreen')
        run = subprocess.run([sys.executable, '-c', code], cwd=Path(__file__).resolve().parents[1],
                             env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
