import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import unittest


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 no instalado')
class DeviceReadingsTests(unittest.TestCase):
    def run_scenario(self, scenario):
        code = r"""
from unittest.mock import patch
from PySide6.QtCore import QTimer, QProcess, QBuffer, QIODevice
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication
from core.adb import AdbResult
from core.capabilities import CapabilityStatus as Status
from core.device_policy import build_device_policy
from main import RibbonTV
from core.screenshots import SECURE_LAYER_READ

app = QApplication([])
with patch.object(QTimer, 'singleShot'):
    w = RibbonTV()
    w.poll.stop()
    w.adb = 'fake-adb'
    w.devices.blockSignals(True)
    w.devices.clear()
    w.devices.addItem('TV', 'tv')
    w.devices.addItem('Other', 'other')
    w.devices.blockSignals(False)
    def snapshot(result):
        with patch.object(w.runner, 'start'):
            w.refresh_selected_metrics()
            assert w.operation == 'snapshot'
            w.on_finished(result)
    good = AdbResult(b'@@CPU@@\ncpu 1 2 3 4\n@@RAM@@\nMemTotal: 200\nMemAvailable: 100\n@@DISK@@\ndev 200 100 100')
    snapshot(good)
    assert w.capabilities.performance_metrics is Status.AVAILABLE
    snapshot(AdbResult(b'incomplete'))
    assert w.capabilities.performance_metrics is Status.UNAVAILABLE and w.previous_cpu is None
    snapshot(AdbResult(error='offline'))
    assert w.capabilities.performance_metrics is Status.UNKNOWN
    snapshot(good)
    w.navigate('screenshots')
    d = w.active_module
    def capture(data, layer=b"", code=0):
        with patch.object(QProcess, 'start') as start:
            d.capture()
            assert w.capabilities.screenshots is d.capture_status is Status.UNKNOWN
            assert not d.data and d.image.isNull()
            assert not any(button.isChecked() for button in d.thumb_buttons)
            assert not d.save_button.isEnabled() and not d.copy_button.isEnabled()
            start.assert_called_once_with('fake-adb', ['-s', 'tv', 'exec-out', 'screencap', '-p'])
            d.buffer.extend(data)
            d.capture_finished(0, QProcess.ExitStatus.NormalExit)
            if data:
                assert start.call_count == 1
                return
            assert start.call_count == 2 and d.layer_check.busy
            assert start.call_args.args == ('fake-adb', ['-s', 'tv', 'shell', SECURE_LAYER_READ])
            assert not d.capture_button.isEnabled()
            assert w.capabilities.screenshots is Status.UNKNOWN
            d.open_recent(0)
            assert not d.data
            d.capture()
            assert start.call_count == 2
            if layer is None:
                d.cancel_capture()
            else:
                process = d.layer_check._process
                with patch.object(process, 'readAllStandardOutput', return_value=layer):
                    process.finished.emit(code, QProcess.ExitStatus.NormalExit)
            assert d.capture_button.isEnabled() and not d.layer_check.busy
    image = QImage(20, 20, QImage.Format.Format_RGB32)
    image.fill(0)
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    assert image.save(buf, 'PNG')
    png = bytes(buf.data())
    secure = b'isSecure=true geomUsesSourceCrop=true'
""" + scenario
        result = subprocess.run([sys.executable, '-c', code], cwd=Path(__file__).resolve().parents[1],
                                env=dict(os.environ, QT_QPA_PLATFORM='offscreen'),
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_dashboard_isolates_targets_and_recovers_from_failed_capture(self):
        self.run_scenario(r"""
    capture(b'')
    assert 'vacía' in d.status.text() and 'Reintentar' in w.screenshots_button.text()
    assert w.capabilities.screenshots is Status.UNAVAILABLE
    assert not d.save_button.isEnabled() and not d.copy_button.isEnabled()
    capture(b'', secure, 1)
    assert w.capabilities.screenshots is Status.UNAVAILABLE
    capture(b'', None)
    assert w.capabilities.screenshots is Status.UNAVAILABLE
    capture(b'', secure)
    assert w.capabilities.screenshots is Status.POSSIBLY_PROTECTED
    assert 'Posible contenido protegido' in d.status.text()
    assert 'protección' in w.screenshots_button.text()
    assert not d.save_button.isEnabled() and not d.copy_button.isEnabled()
    assert not any(vars(build_device_policy(w.capabilities)).values())
    capture(png)
    assert w.capabilities.screenshots is Status.AVAILABLE and d.save_button.isEnabled()
    assert w.capabilities.performance_metrics is Status.AVAILABLE
    assert not any(vars(build_device_policy(w.capabilities)).values())
    assert 'Captura disponible' in d.status.text()
    capture(b'invalid')
    assert 'Captura no disponible' in d.status.text()
    assert not d.save_button.isEnabled() and not d.data and len(d.recent) == 1
    with patch.object(QProcess, 'start'):
        d.capture()
        d.capture_timeout()
    assert w.capabilities.screenshots is Status.UNKNOWN
    w.devices.setCurrentIndex(1)
    w.capture_status_changed('tv', Status.AVAILABLE)
    assert w.capabilities.screenshots is Status.UNKNOWN
    assert w.capabilities.performance_metrics is Status.UNKNOWN
""")

    def test_capture_rechecks_protection_on_each_attempt(self):
        self.run_scenario(r"""
    for expected in (Status.AVAILABLE, Status.POSSIBLY_PROTECTED, Status.AVAILABLE,
                     Status.POSSIBLY_PROTECTED, Status.UNAVAILABLE, Status.AVAILABLE):
        if expected is Status.AVAILABLE:
            capture(png)
            assert d.data == png and 'disponible' in w.screenshots_button.text()
        else:
            capture(b'', secure if expected is Status.POSSIBLY_PROTECTED else b'')
            assert not d.data and d.selected_index == -1
            assert 'disponible' not in w.screenshots_button.text()
        assert d.capture_status is w.capabilities.screenshots is expected
        assert d.save_button.isEnabled() == (expected is Status.AVAILABLE)
        assert d.copy_button.isEnabled() == (expected is Status.AVAILABLE)
        assert not any(vars(build_device_policy(w.capabilities)).values())
    assert len(d.recent) == 3
    with patch.object(QProcess, 'start'):
        d.capture()
        d.cancel_capture()
    assert d.capture_status is w.capabilities.screenshots is Status.UNKNOWN
    assert not d.data and not d.save_button.isEnabled()
    capture(b'', secure)
    assert w.capabilities.screenshots is Status.POSSIBLY_PROTECTED
""")
