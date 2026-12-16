import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import unittest


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 no instalado')
class AppActionsQtTests(unittest.TestCase):
    def test_media_action_requires_confirmation_preflight_and_verification(self):
        code = r'''
from unittest.mock import patch
from PySide6.QtCore import QTimer, QProcess
from PySide6.QtWidgets import QApplication
from ui.chrome import QMessageBox
from core.apps import parse_inventory
from ui.apps import AppsDialog
import sys
sys.path.insert(0, 'tests')
from test_apps import inventory
app = QApplication([])
with patch.object(QTimer,'singleShot'):
    dialog=AppsDialog('fake-adb','tv')
    dialog.packages=parse_inventory(inventory())
    dialog.render()
    dialog.show()
    dialog.search.setText('Netflix')
    dialog.gallery.setCurrentRow(0)
    assert dialog.buttons['disable'].isEnabled()
    assert not dialog.buttons['uninstall'].isEnabled()
    with patch.object(dialog.process,'start') as start, patch.object(QMessageBox,'question', return_value=QMessageBox.StandardButton.No) as confirm:
        dialog.buttons['disable'].click()
        assert confirm.called and not start.called
    with patch.object(dialog.process,'start') as start, patch.object(QMessageBox,'question', return_value=QMessageBox.StandardButton.Yes):
        dialog.buttons['disable'].click()
        assert dialog.operation=='preflight' and not dialog.buttons['disable'].isEnabled()
        assert 'pm list packages' in start.call_args.args[1][-1]
        def finished(out):
            with patch.object(dialog.process,'readAllStandardOutput',return_value=out.encode()), patch.object(dialog.process,'readAllStandardError',return_value=b''):
                dialog.on_finished(0,QProcess.ExitStatus.NormalExit)
        finished(inventory())
        assert dialog.operation=='disable' and start.call_args.args[1][-4:]==['disable-user','--user','0','com.netflix.ninja']
        finished('Package com.netflix.ninja new state: disabled-user')
        assert dialog.operation=='verify'
        finished(inventory(True))
        assert dialog.operation is None and dialog.buttons['enable'].isEnabled()
        assert 'verificado' in dialog.status.text()
        assert not dialog.buttons['disable'].isEnabled()
        dialog.buttons['enable'].click()
        assert dialog.operation=='preflight'
        finished(inventory())
        assert dialog.operation is None
        assert 'Cambió' in dialog.status.text()
        assert 'pm list packages' in start.call_args.args[1][-1]
    dialog.close()
'''
        result=subprocess.run([sys.executable,'-c',code],cwd=Path(__file__).resolve().parents[1],
                              env=dict(os.environ,QT_QPA_PLATFORM='offscreen'),capture_output=True,text=True,timeout=30)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
