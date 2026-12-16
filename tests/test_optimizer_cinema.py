"""Optimizer's display and guardrails; all data is simulated, no TV commands."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 no instalado')
class OptimizerCinemaTests(unittest.TestCase):
    def test_dials_diagnostic_and_controls(self):
        code = r"""
from pathlib import Path
from unittest.mock import patch
from PySide6.QtWidgets import QApplication, QPushButton, QLabel, QBoxLayout
from PySide6.QtCore import QTimer
from ui.optimizer import OptimizerDialog
from core.optimizer import KEYS
app = QApplication([])
app.setStyleSheet(Path('theme.qss').read_text(encoding='utf-8'))
with patch.object(QTimer, 'singleShot'):
    dialog = OptimizerDialog('fake-adb', 'offline-tv')
    dialog.resize(1150, 720)
    dialog.show()
    app.processEvents()
    assert not dialog.apply_button.isEnabled()
    assert not dialog.restore_button.isEnabled()
    assert dialog.read_button.isEnabled()
    assert all(d.display_value() == '—' for d in dialog.dials)
    assert len(dialog.maintenance_buttons) == 3
    assert not any(b.isEnabled() for b in dialog.maintenance_buttons)
    metrics = {'MemAvailable': 420*1024, 'MemTotal': 2048*1024,
               'SwapFree': 51*1024+512, 'SwapTotal': 600*1024}
    identity = 'a'*64
    values = dict(zip(KEYS, ('0.5', '0.0', '2.0')))
    backup = dict(zip(KEYS, ('1.0', '0.5', '0.5')))
    state = (identity, values, metrics, 'android_id', None)
    dialog.display(state, backup)
    dialog.controls()
    app.processEvents()
    assert [d.display_value() for d in dialog.dials] == ['0.5×', '0×', '2×']
    assert dialog.memory.text() == '420 / 2048 MiB'
    assert dialog.swap.text() == '51.5 / 600.0 MiB'
    assert dialog.ram_bar.value() == 205 and dialog.swap_bar.value() == 86
    assert dialog.recovery.text() == 'Disponible'
    assert '1.0 / 0.5 / 0.5' in dialog.recovery_values.text()
    assert dialog.identity_label.text() == 'Android ID válido'
    assert dialog.apply_button.isEnabled() and dialog.restore_button.isEnabled()
    assert all(b.isEnabled() for b in dialog.maintenance_buttons)
    assert dialog.detail_row.row.direction() == QBoxLayout.Direction.LeftToRight
    dialog.resize(730, 820)
    app.processEvents()
    assert dialog.detail_row.row.direction() == QBoxLayout.Direction.TopToBottom
    dialog.display((None, dict.fromkeys(KEYS, 'null'),
                    dict(metrics, SwapFree=0, SwapTotal=0), 'none', None), None)
    dialog.controls()
    assert all(d.display_value() == 'Sin valor' for d in dialog.dials)
    assert dialog.swap_bar.value() == 0
    assert not dialog.apply_button.isEnabled() and not dialog.restore_button.isEnabled()
    assert dialog.identity_label.text() == 'Solo lectura'
    dialog.display(state, backup)
    dialog.controls()
    with patch.object(dialog, 'start') as start:
        dialog.refresh()
        assert start.call_args.args[0] == 'read'
    assert all(d.display_value() == '—' for d in dialog.dials)
    assert dialog.memory.text() == '—' and dialog.ram_bar.value() == 0
    dialog.fail('No se pudo consultar')
    assert not dialog.apply_button.isEnabled() and not dialog.restore_button.isEnabled()
    assert dialog.identity_label.text() == '—'
    assert not dialog.grab().isNull()
    dialog.reject()
"""
        result = subprocess.run([sys.executable, '-c', code], cwd=ROOT,
                                env=dict(os.environ, QT_QPA_PLATFORM='offscreen'),
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
