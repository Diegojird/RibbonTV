"""Obsidian art inventory and queued navigation regression tests."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


class AssetsTests(unittest.TestCase):
    def test_svg_assets_are_valid_xml(self):
        names = ('ribbon-logo.svg', 'ribbon-wave.svg', *(
            'icons/' + key + '.svg' for key in ('home', 'connection', 'remote',
                'apps', 'optimizer', 'launchers', 'screenshots', 'backups',
                'cpu', 'ram', 'disk')))
        for name in names:
            with self.subTest(name=name):
                root = ET.parse(ROOT / 'assets' / name).getroot()
                self.assertEqual(root.tag, '{http://www.w3.org/2000/svg}svg')
                self.assertIn('viewBox', root.attrib)


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 no instalado')
class ObsidianQtTests(unittest.TestCase):
    def test_assets_and_navigation_during_poll(self):
        code = r'''
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer, QSize
from core.adb import AdbResult
from main import RibbonTV, asset_icon
app = QApplication([])
with patch.object(QTimer, 'singleShot'):
    w = RibbonTV()
    w.poll.stop()
    w.adb = 'fake-adb'
    w.devices.blockSignals(True)
    w.devices.addItem('test-device', 'test-device')
    w.devices.blockSignals(False)
    assert not w.windowIcon().pixmap(QSize(64, 64)).isNull()
    assert not asset_icon('home').pixmap(QSize(21, 21)).isNull()
    with patch.object(w.runner, 'start'):
        w.refresh()
        assert w.operation == 'snapshot'
        assert w.remote_button.isEnabled()
        w.remote_button.click()
        assert w.pending_section is None
        assert w.active_module is None
        assert w.floating_remote is not None
        assert w.current_section == 'home'
        w.floating_remote.close()
        # Last navigation request wins, and a Home click cancels it.
        w.navigate('apps')
        assert w.pending_section == 'apps'
        w.navigate('home')
        assert w.pending_section is None
        w.navigate('remote')
        payload = b'@@MODEL@@\nTV\n@@BRAND@@\nTest\n@@ANDROID@@\n11\n@@CPU@@\ncpu 100 0 50 800 0 0 0 0\n@@RAM@@\nMemTotal: 2048000 kB\nMemAvailable: 512000 kB\n@@DISK@@\nFilesystem 1K-blocks Used Available Use% Mounted on\n/dev/test 10000 4000 6000 40% /data\n'
        w.on_finished(AdbResult(payload))
        assert w.current_section == 'home'
        assert w.active_module is None
        assert w.pending_section is None
        assert w.floating_remote is not None
        w.floating_remote.close()
        w.poll.stop()
        w.refresh()
        w.navigate('apps')
        w.on_finished(AdbResult(error='Simulated disconnection'))
        assert w.active_module is None
        assert w.pending_section is None
        assert w.current_section == 'home'
        assert w.close()
'''
        env = dict(os.environ, QT_QPA_PLATFORM='offscreen')
        result = subprocess.run([sys.executable, '-c', code], cwd=ROOT,
                                env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
