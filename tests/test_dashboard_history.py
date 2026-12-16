"""GUI integration: only actual ADB snapshots populate the rendered chart."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import unittest


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 no instalado')
class DashboardHistoryTests(unittest.TestCase):
    def test_history_updates_and_keeps_device_boundaries(self):
        code = r'''
from unittest.mock import patch
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from core.adb import AdbResult
from main import RibbonTV
from ui.native_remote import DirectRemote
app = QApplication([])
def missing(): raise ImportError('simulated')
with patch.object(QTimer, 'singleShot'), patch('main.DirectRemote', side_effect=lambda parent: DirectRemote(parent, backend=missing)):
    w = RibbonTV()
    w.poll.stop()
    w.adb = 'fake-adb'
    w.devices.blockSignals(True)
    w.devices.addItem('TV A', 'fake-tv-a')
    w.devices.addItem('TV B', 'fake-tv-b')
    w.devices.blockSignals(False)
    w.show()
    payload = lambda cpu: ('@@MODEL@@\nTV\n@@BRAND@@\nTest\n@@ANDROID@@\n11\n@@CPU@@\n' + cpu + '\n@@RAM@@\nMemTotal: 2048000 kB\nMemAvailable: 512000 kB\n@@DISK@@\n/data 10485760 4194304 6291456 40% /data\n').encode()
    with patch.object(w.runner, 'start'):
        w.refresh()
        w.on_finished(AdbResult(payload('cpu 100 0 50 800 0 0 0 0')))
        assert len(w.history.samples) == 1
        assert w.history.samples[-1].cpu is None
        assert w.history.samples[-1].ram == 75
        assert w.history.samples[-1].disk == 40
        w.refresh()
        w.on_finished(AdbResult(payload('cpu 130 0 60 860 0 0 0 0')))
        assert len(w.history.samples) == 2
        assert round(w.history.samples[-1].cpu, 2) == 40
        w.history_card.range.setCurrentIndex(1)
        assert w.history_card.graph.duration == 300
        app.processEvents()
        assert not w.history_card.graph.grab().isNull()
        w.refresh()
        w.on_finished(AdbResult(error='Simulated read error'))
        assert w.history.samples[-1].cpu is None
        assert len(w.history.samples) == 3
        w.devices.setCurrentIndex(1)
        assert len(w.history.samples) == 0
        assert w.history_target == 'fake-tv-b'
        w.end_operation()
        w.close()
'''
        result = subprocess.run([sys.executable, '-c', code],
            cwd=Path(__file__).resolve().parents[1], env=dict(os.environ, QT_QPA_PLATFORM='offscreen'),
            capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
