"""Regression: detachable remote is a single widget and a single native session."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import unittest


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 no instalado')
class FloatingRemoteTests(unittest.TestCase):
    def test_detach_minimize_reconnect_and_reattach(self):
        code = r'''
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from PySide6.QtCore import QTimer, QSettings, Qt
from PySide6.QtWidgets import QApplication
from main import RibbonTV
from ui.native_remote import DirectRemote
sys.path.insert(0, 'tests')
from test_native_remote import FakeRemote, InvalidAuth

remotes = []
def factory(*args):
    remote = FakeRemote(*args)
    remotes.append(remote)
    return remote
app = QApplication([])
with TemporaryDirectory() as tmp, patch.object(QTimer, 'singleShot'), patch(
    'main.DirectRemote', side_effect=lambda parent: DirectRemote(
        parent, backend=lambda: (factory, InvalidAuth), credentials=lambda host: (Path('cert'), Path('key')))), patch(
    'ui.floating_remote.QSettings', side_effect=lambda *a: QSettings(str(Path(tmp) / 'floating.ini'), QSettings.Format.IniFormat)):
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
    assert w.direct.state == 'ready'
    remote = w.home_remote
    assert remote.isVisible() and not remote.isWindow()
    remote.detach_button.click()
    app.processEvents()
    floating = w.floating_remote
    assert floating is not None
    assert floating.isWindow() and floating.parent() is None
    assert floating.windowFlags() & Qt.WindowType.FramelessWindowHint
    assert floating.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    assert not remote.title.isVisible() and not remote.detach_button.isVisible()
    assert remote.connection_indicator.isVisible()
    assert not remote.mode_button.isVisible() and not remote.device.isVisible()
    assert not remote.transport_status.isVisible()
    assert all(not b.icon().isNull() and b.text() == '' for b in remote.key_buttons if b.accessibleName() in (
        'Atrás','Inicio','Entradas','Retroceder','Reproducir / pausar','Avanzar'))
    assert remote.edit_button.text() == '' and not remote.edit_button.icon().isNull()
    assert not remote.status.isVisible() and not remote.toast.isVisible()
    assert 'Siempre visible' in [a.text() for a in floating.menu.actions()]
    assert 'Volver al panel' in [a.text() for a in floating.menu.actions()]
    remote.key_feedback('Prueba de aviso', False)
    assert remote.toast.isVisible() and remote.toast_timer.isActive()
    assert remote.toast_timer.isSingleShot()
    remote.toast_timer.stop()
    remote.toast_timer.timeout.emit()
    assert not remote.toast.isVisible()
    assert floating.remote is remote
    assert remote.window() is floating and not remote.isWindow()
    assert w.floating_placeholder.isVisible()
    assert len(remotes) == 1
    assert floating.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
    floating.pin_button.setChecked(False)
    app.processEvents()
    assert not (floating.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
    assert floating.remote is remote
    w.showMinimized()
    app.processEvents()
    assert floating.isVisible() and not floating.isMinimized()
    remote.send('right', 'Right')
    remote.send('vol_up', 'Vol +')
    assert remotes[0].keys[-2:] == ['KEYCODE_DPAD_RIGHT', 'KEYCODE_VOLUME_UP']
    assert len(remotes) == 1
    w.showNormal()
    app.processEvents()
    w.navigate('remote')
    assert w.floating_remote is floating and w.active_module is None
    floating.resize(380, 520)
    floating.close()
    app.processEvents()
    assert w.floating_remote is None
    assert remote.parentWidget() is w.remote_card
    assert remote.isVisible() and not remote.isWindow()
    assert remote.detach_button.isVisible() and remote.title.isVisible()
    assert not remote.mode_button.isVisible()
    w.navigate('connection')
    assert w.remote_mode_button.isVisible()
    w.remote_mode_button.click()
    assert not remote.using_native
    assert remotes[0].closed and not remotes[0].monitoring
    w.remote_mode_button.click()
    assert remote.using_native
    for _ in range(50):
        w.direct.pump()
        app.processEvents()
        if w.direct.state == 'ready':
            break
    assert w.direct.state == 'ready'
    w.navigate('home')
    assert not w.floating_placeholder.isVisible()
    assert remote.send('ok', 'OK')
    assert remotes[1].keys[-1] == 'KEYCODE_DPAD_CENTER'
    assert len(remotes) == 2
    w.open_floating_remote()
    second = w.floating_remote
    assert second is not floating
    assert not second.pin_button.isChecked()
    assert second.remote is remote
    second.reattach_button.trigger()
    app.processEvents()
    assert w.floating_remote is None
    # Sidebar opens the exact same detached panel, without replacing the page.
    w.navigate('connection')
    w.navigate('remote')
    assert w.active_module is None and w.current_section == 'connection'
    assert w.floating_remote.remote is remote
    assert len(remotes) == 2
    assert w.close()
    assert w.floating_remote is None
    assert w.direct.closed and all(r.closed for r in remotes)
'''
        result = subprocess.run([sys.executable, '-c', code],
            cwd=Path(__file__).resolve().parents[1], env=dict(os.environ, QT_QPA_PLATFORM='offscreen'),
            capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
