"""Validate wallpaper cache and widget transparency; GUI tests run with PySide6."""
import importlib.util
import os
from pathlib import Path
import struct
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


class BackdropAssetTests(unittest.TestCase):
    def test_original_ribbon_is_transparent_and_wide(self):
        file = ROOT / 'assets' / 'obsidian-ribbon.png'
        with file.open('rb') as stream:
            data = stream.read(33)
        self.assertEqual(data[:8], b'\x89PNG\r\n\x1a\n')
        width, height, depth, color = struct.unpack('>IIBB', data[16:26])
        self.assertGreaterEqual(width / height, 2.5)
        self.assertEqual(color, 6)  # RGBA, retained original artwork.
        self.assertEqual(depth, 8)


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 no instalado')
class BackdropQtTests(unittest.TestCase):
    def test_cached_full_window_background_and_rounded_meter(self):
        code = r'''
from pathlib import Path
from unittest.mock import patch
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from ui.obsidian import ObsidianBackdrop, GlassFrame, SatinMeter
from main import RibbonTV
app = QApplication([])
app.setStyleSheet(Path('theme.qss').read_text(encoding='utf-8'))
with patch.object(QTimer, 'singleShot'):
    w = RibbonTV()
    w.poll.stop()
    w.resize(1360, 820)
    w.show()
    app.processEvents()
    assert isinstance(w.backdrop, ObsidianBackdrop)
    assert w.backdrop.source.hasAlphaChannel()
    assert not w.backdrop.cache.isNull()
    assert not w.backdrop.frosted.isNull()
    assert w.backdrop.ribbon.cacheKey() == w.backdrop.source.cacheKey()
    frozen_id = w.backdrop.frosted.cacheKey()
    key = w.backdrop.cache_key
    original_id = w.backdrop.cache.cacheKey()
    w.repaint()
    app.processEvents()
    assert w.backdrop.cache.cacheKey() == original_id
    assert w.backdrop.cache_key == key
    assert w.backdrop.frosted.cacheKey() == frozen_id
    w.resize(1450, 860)
    w.repaint()
    app.processEvents()
    assert w.backdrop.cache_key[:2] == (w.width(), w.height())
    assert w.backdrop.cache.cacheKey() != original_id
    assert w.backdrop.frosted.cacheKey() != frozen_id
    assert len(w.findChildren(GlassFrame)) >= 8
    assert all(frame.property("liquidGlass") for frame in w.findChildren(GlassFrame))
    assert not w.remote_card.grab().isNull()
    assert w.stack.objectName() == 'dashboardStack'
    assert w.home_page.objectName() == 'homePage'
    assert '\n' in w.nav['backups'].text()
    assert isinstance(w.cpu.bar, SatinMeter)
    w.cpu.update_metric(42.3, 'Uso reciente')
    assert w.cpu.bar.value() == 42
    assert not w.cpu.bar.grab().isNull()
    assert not w.grab().isNull()
    assert w.close()
'''
        run = subprocess.run([sys.executable, '-c', code], cwd=ROOT,
            env=dict(os.environ, QT_QPA_PLATFORM='offscreen'), capture_output=True, text=True, timeout=30)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
