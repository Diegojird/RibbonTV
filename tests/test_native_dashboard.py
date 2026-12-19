"""Qt integration: same native connection in both remote panels, no ADB per key."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import unittest


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 no instalado')
class NativeDashboardTests(unittest.TestCase):
    def test_native_remote_shared_and_independent_of_metrics(self):
        code = r'''
from unittest.mock import patch
from pathlib import Path
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from main import RibbonTV
from ui.native_remote import DirectRemote
import sys
sys.path.insert(0, 'tests')
from test_native_remote import FakeRemote, InvalidAuth
remotes = []
def fake(*args):
    r = FakeRemote(*args)
    remotes.append(r)
    return r
app = QApplication([])
with patch.object(QTimer, 'singleShot'), patch('main.DirectRemote', side_effect=lambda parent: DirectRemote(
        parent, backend=lambda: (fake, InvalidAuth), credentials=lambda host: (Path('cert'), Path('key')))):
    w = RibbonTV()
    w.poll.stop()
    w.adb = 'fake-adb'
    serial = '192.168.0.137:5555'
    w.devices.blockSignals(True)
    w.devices.addItem(serial, serial)
    w.devices.blockSignals(False)
    w.home_remote.set_target(w.adb, serial)
    assert w.direct.mode == "adb" and not remotes
    w.direct.toggle()
    w.show()
    for _ in range(50):
        w.direct.pump()
        app.processEvents()
        if w.direct.state == 'ready':
            break
    assert w.direct.state == 'ready', w.direct.message
    assert w.home_remote.key_buttons[0].isEnabled()
    with patch.object(w.runner, 'start'), patch.object(w.home_remote.keys, 'enqueue') as adb_keys:
        w.refresh()
        assert w.operation == 'snapshot'
        for _ in range(12):
            w.home_remote.send('right', 'Right')
        assert len(remotes) == 1
        assert remotes[0].keys == ['KEYCODE_DPAD_RIGHT'] * 12
        assert not adb_keys.called
        assert w.operation == 'snapshot'
        assert not w.home_remote.busy
        w.end_operation()
        w.navigate('remote')
        assert w.active_module is None and w.current_section == 'home'
        assert w.floating_remote.remote is w.home_remote
        w.floating_remote.remote.send('left', 'Left')
        assert remotes[0].keys[-1] == 'KEYCODE_DPAD_LEFT'
        assert len(remotes) == 1
        # Input alone uses a one-shot ADB command; don't change FastRemote mode.
        with patch.object(w.home_remote.runner, 'start', return_value=True) as source:
            assert w.home_remote.send('input', 'Entradas')
            assert source.call_args.args[1] == ['-s', serial, 'shell', 'input', 'keyevent', 'KEYCODE_TV_INPUT']
            from core.adb import AdbResult
            w.home_remote.on_finished(AdbResult())
            assert w.direct.mode == 'native' and not w.home_remote.busy
        w.floating_remote.close()
        w.home_remote.send('ok', 'OK')
        assert remotes[0].keys[-1] == 'KEYCODE_DPAD_CENTER'
        assert len(remotes) == 1
        w.direct.toggle()
        assert not w.home_remote.using_native
        assert remotes[0].closed
        w.direct.toggle()
        for _ in range(50):
            w.direct.pump()
            app.processEvents()
            if w.direct.state == 'ready':
                break
        assert w.home_remote.using_native
        assert w.direct.state == 'ready'
        assert len(remotes) == 2
        assert w.close()
        assert remotes[0].closed and remotes[1].closed
        assert w.direct.closed
'''
        result = subprocess.run([sys.executable, '-c', code], cwd=Path(__file__).resolve().parents[1],
                                env=dict(os.environ, QT_QPA_PLATFORM='offscreen'),
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
