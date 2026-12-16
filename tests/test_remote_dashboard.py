"""Regression tests for the integrated remote and editable shortcuts."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import unittest


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 no instalado')
class DashboardRemoteTests(unittest.TestCase):
    def test_home_remote_and_discovery_feedback(self):
        code = r'''
from unittest.mock import patch
from tempfile import TemporaryDirectory
from PySide6.QtCore import QTimer, QSettings
from PySide6.QtWidgets import QApplication
from core.adb import AdbResult
from core.remote import DEFAULT_SHORTCUTS
from ui.remote import ShortcutEditor, read_shortcuts
from main import RibbonTV
from ui.native_remote import DirectRemote
from pathlib import Path
app = QApplication([])
def offline_backend():
    raise ImportError('simulated')
with patch('main.DirectRemote', side_effect=lambda parent: DirectRemote(parent, backend=offline_backend)), TemporaryDirectory() as tmp, patch('ui.remote.QSettings', side_effect=lambda *a: QSettings(str(Path(tmp) / 'settings.ini'), QSettings.Format.IniFormat)), patch('main.QSettings', side_effect=lambda *a: QSettings(str(Path(tmp) / 'devices.ini'), QSettings.Format.IniFormat)), patch.object(QTimer, 'singleShot'):
    w = RibbonTV()
    w.poll.stop()
    w.adb = 'fake-adb'
    w.show()
    app.processEvents()
    assert w.home_remote.isVisible()
    assert not w.home_remote.isWindow()
    assert not w.home_remote.shortcut_buttons[0].isEnabled()
    grid = w.home_remote.shortcut_grid
    assert [grid.getItemPosition(grid.indexOf(b)) for b in w.home_remote.shortcut_buttons] == [(0,1,1,2),(1,0,1,2),(1,2,1,2)]
    assert [b.text() for b in w.home_remote.shortcut_buttons] == [n for n, p in DEFAULT_SHORTCUTS]
    w.navigate('connection')
    with patch.object(w.runner, 'start') as run:
        w.detect()
        assert run.call_args.args[1] == ['devices', '-l']
        w.on_finished(AdbResult(b'List of devices attached\n192.168.1.20:5555 device\n192.168.1.21:5555 unauthorized\n'))
        assert '1 autorizado(s), 1 sin autorización' in w.detect_info.text()
        assert not w.poll.isActive()
        assert w.home_remote.serial == '192.168.1.20:5555'
        w.discover()
        assert run.call_args.args[1] == ['mdns', 'services']
        with patch('ui.discovery.DiscoveryWorker.start'):
            w.on_finished(AdbResult(b'tv _adb._tcp 192.168.1.20:5555\n'))
            assert w.operation == 'lan_scan'
            w.complete_scan(['192.168.1.25:5555'], '')
            w.scan_finished()
        assert w.records['192.168.1.20:5555'] is not None
        assert w.discovery_results.findData('192.168.1.25:5555') >= 0
        assert w.discovery_results.currentData() == '192.168.1.20:5555'
        w.use_discovered_address()
        assert w.address.text() == '192.168.1.20:5555'
        w.navigate('home')
        assert w.operation == 'snapshot'
        with patch.object(w.home_remote.runner, 'start') as rr:
            w.home_remote.open_shortcut(0)
            assert w.operation is None
            assert w.home_remote.busy
            assert rr.call_args.args[1][-2:] == ['-p', 'com.netflix.ninja']
            w.refresh()
            assert w.operation is None
            w.home_remote.on_finished(AdbResult(b'No activity found\n'))
            assert 'android.intent.category.LAUNCHER' in rr.call_args.args[1]
            w.home_remote.on_finished(AdbResult(b'com.netflix.ninja/.Main\n'))
            assert rr.call_args.args[1][-2:] == ['-n', 'com.netflix.ninja/.Main']
            w.home_remote.on_finished(AdbResult(b'Status: ok\n'))
            assert not w.home_remote.busy
            assert 'Netflix' in w.home_remote.status.text()
            w.home_remote.open_shortcut(1)
            w.home_remote.on_finished(AdbResult(b'No activity found\n'))
            w.home_remote.on_finished(AdbResult(b'No activity found\n'))
            assert 'no está instalada' in w.home_remote.status.text()
            assert not w.home_remote.busy
        editor = ShortcutEditor(read_shortcuts(), w)
        editor.fields[0][0].setText('Moonlight')
        editor.fields[0][1].setText('com.limelight')
        editor.save()
        w.home_remote.reload_shortcuts()
        assert w.home_remote.shortcut_buttons[0].text() == 'Moonlight'
        w.navigate('remote')
        assert w.floating_remote.remote.shortcut_buttons[0].text() == 'Moonlight'
        w.floating_remote.close()
        w.poll.stop()
        assert w.close()
'''
        env = dict(os.environ, QT_QPA_PLATFORM='offscreen')
        result = subprocess.run([sys.executable, '-c', code], cwd=Path(__file__).resolve().parents[1],
            env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
