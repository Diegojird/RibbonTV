"""Dashboard look and real metadata integration; requires Qt."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import unittest


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 no instalado')
class ObsidianDashboardV5Tests(unittest.TestCase):
    def test_overview_uses_real_data_and_is_cancellable(self):
        code = r'''
from unittest.mock import patch
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QToolButton
from core.adb import AdbResult
from core.dashboard_overview import OVERVIEW_READ
from main import RibbonTV
from ui.native_remote import DirectRemote
import sys
sys.path.insert(0, 'tests')
from test_dashboard_overview import FIXTURE
app = QApplication([])
def offline(): raise ImportError('simulated')
with patch.object(QTimer, 'singleShot'), patch('main.DirectRemote', side_effect=lambda parent: DirectRemote(parent, backend=offline)):
    w = RibbonTV()
    w.poll.stop()
    w.adb = 'fake-adb'
    w.devices.blockSignals(True)
    w.devices.addItem('TV', 'fake-tv')
    w.devices.blockSignals(False)
    w.home_remote.set_target(w.adb, 'fake-tv')
    w.show()
    app.processEvents()
    assert isinstance(w.remote_button, QToolButton)
    assert w.apps_chip.text() == '— apps'
    assert w.animation_card.values[0].text() == '—'
    with patch.object(w.runner, 'start') as runner:
        w.refresh_overview()
        assert w.operation == 'overview'
        assert runner.call_args.args[1][-1] == OVERVIEW_READ
        w.on_finished(AdbResult(FIXTURE.encode()))
        assert w.apps_chip.text() == '2 apps'
        assert w.disabled_chip.text() == '1 desactivadas'
        assert w.launcher_info.text() == 'Launcher: Projectivy'
        assert [x.text() for x in w.animation_card.values] == ['0.5×','0×','1×']
        assert w.footer_resolution.text() == 'Pantalla: 1280 × 720'
        w.refresh_overview()
        assert w.operation is None  # Not every three-second poll.
        w.overview_attempt = None
        w.refresh_overview()
        assert w.operation == 'overview'
        assert w.before_home_remote()
        assert w.operation is None
        # Changing device clears other-TV overview.
        w.devices.blockSignals(True)
        w.devices.addItem('TV2','fake-tv-b')
        w.devices.setCurrentIndex(1)
        w.devices.blockSignals(False)
        w.clear_metrics()
        assert w.apps_chip.text() == '— apps'
        assert w.animation_card.values[0].text() == '—'
        assert not w.grab().isNull()
    w.close()
'''
        run = subprocess.run([sys.executable, '-c', code],
            cwd=Path(__file__).resolve().parents[1], env=dict(os.environ, QT_QPA_PLATFORM='offscreen'),
            capture_output=True, text=True, timeout=30)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
