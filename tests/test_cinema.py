"""Cinema layouts; run on Windows with the same PySide6 virtualenv as RibbonTV."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 no instalado')
class CinemaTests(unittest.TestCase):
    def test_page_layouts_and_protections(self):
        code = r'''
from pathlib import Path
from unittest.mock import patch
from PySide6.QtCore import QTimer, Qt, QPoint
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage
from ui.cinema import CircularPad, AnimationDial
from core.apps import Package
from core.optimizer import KEYS
from core.launchers import inspect
import sys, copy
sys.path.insert(0, 'tests')
from test_launchers import FakeTV
from test_backups import TV
from main import RibbonTV
app = QApplication([])
app.setStyleSheet(Path('theme.qss').read_text(encoding='utf-8'))
with patch.object(QTimer, 'singleShot'):
    w = RibbonTV()
    w.poll.stop()
    w.adb = 'fake-adb'
    w.devices.blockSignals(True)
    w.devices.addItem('Offline TV', 'offline-tv')
    w.devices.blockSignals(False)
    w.home_remote.set_target(w.adb, 'offline-tv')
    w.resize(1440, 850)
    w.show()
    app.processEvents()
    with patch.object(w, 'refresh'):
        h = w.home_remote
        assert isinstance(h.direction_pad, CircularPad)
        assert set(h.direction_pad.keys) == {'up','down','left','right','ok'}
        for action,key in h.direction_pad.keys.items():
            assert not key.mask().isEmpty()
            if action != 'ok':
                assert key.autoRepeat()
        assert h.direction_pad.keys['ok'].mask().contains(QPoint(77,77))
        assert not h.direction_pad.keys['up'].mask().contains(QPoint(77,77))
        with patch.object(h, 'send') as send:
            h.direction_pad.keys['up'].pressed.emit()
            assert send.call_args.args == ('up', '↑')
        for key in ('apps','optimizer','launchers','screenshots','backups'):
            w.navigate(key)
            app.processEvents()
            d = w.active_module
            assert d is not None, key
            assert d.objectName() == 'cinemaModule'
            assert w.module_scroll.objectName() == 'cinemaScroll'
            if key == 'apps':
                d.packages = [Package('com.netflix.ninja', True, False, False),
                              Package('com.example.user', False, False, False),
                              Package('com.example.disabled', False, True, False)]
                d.render()
                assert d.gallery.count() == 3
                w.navigate('remote')
                assert w.active_module is d and w.current_section == 'apps'
                assert w.floating_remote.remote is w.home_remote
                w.floating_remote.close()
                assert d.table.rowCount() == 3
                d.search.setText('Netflix')
                assert d.gallery.count() == 1
                d.gallery.setCurrentRow(0)
                assert not any(button.isEnabled() for button in d.buttons.values())
                assert not d.buttons['uninstall'].isEnabled() and not d.buttons['enable'].isEnabled()
                d.change_view()
                assert d.selected().name == 'com.netflix.ninja'
                assert not any(button.isEnabled() for button in d.buttons.values())
                assert not d.buttons['uninstall'].isEnabled() and not d.buttons['enable'].isEnabled()
                d.search.setText('com.example.disabled')
                d.table.selectRow(0)
                assert not d.buttons['enable'].isEnabled()
                assert not d.buttons['disable'].isEnabled()
                d.change_view()
                assert d.selected().name == 'com.example.disabled'
                assert not d.buttons['enable'].isEnabled()
            elif key == 'optimizer':
                assert len(d.dials)==3
                d.display(('fake', dict.fromkeys(KEYS,'0.5'), {'MemAvailable':1024,'MemTotal':2048,'SwapFree':0,'SwapTotal':0}, 'android_id', None),None)
                assert all(x.display_value()=='0.5×' for x in d.dials)
            elif key == 'launchers':
                assert len(d.launcher_cards)==2
                assert all(x.text()=='Sin verificar' for x in d.launcher_states)
                d.display(inspect(FakeTV()), 'Inventario actualizado.')
                d.controls()
                assert 'activo' in d.launcher_states[0].text()
                assert 'Actividades HOME habilitadas:' in d.inventory.toPlainText()
                assert not d.original.isEnabled() and not d.projectivy.isEnabled()
                d.start('blocked')
                assert d.worker is None
            elif key == 'screenshots':
                assert not d.save_button.isEnabled()
                assert not d.recent
            elif key == 'backups':
                assert not d.restore_button.isEnabled()
                assert not d.export_button.isEnabled()
                d.current = TV().backup()
                d.saved = copy.deepcopy(d.current)
                d.render()
                assert not d.restore_button.isEnabled()
                d.restore()
                assert d.worker is None
                assert d.comparison_table.item(0,1).text() == d.current['created_utc'].replace('T',' ')[:19]
                assert 'Paquetes ausentes' in d.preview.toPlainText()
                d.details_button.click()
                assert d.preview.isVisible()
                d.saved['identity'] = '0' * 64
                d.render()
                assert not d.restore_button.isEnabled()
                assert 'bloqueada' in d.comparison_status.text()
            assert not d.grab().isNull()
            d.reject()
            assert w.active_module is None
        w.poll.stop()
        assert w.close()
'''
        result = subprocess.run([sys.executable, '-c', code], cwd=ROOT, env=dict(os.environ, QT_QPA_PLATFORM='offscreen'), capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
