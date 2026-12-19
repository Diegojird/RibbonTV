"""A green but stale FastRemote must recover after a measured ADB outage."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import unittest


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 no instalado')
class NativeStaleTests(unittest.TestCase):
    def test_stale_session_and_intentional_transport_change(self):
        code=r'''
import sys,time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from PySide6.QtCore import QTimer,QSettings
from PySide6.QtWidgets import QApplication
from main import RibbonTV
from ui.native_remote import DirectRemote
from core.adb import AdbResult
sys.path.insert(0,'tests')
from test_native_remote import FakeRemote,InvalidAuth
app=QApplication([])
remotes=[]
class StaleRemote(FakeRemote):
    def __init__(self,*args):
        super().__init__(*args)
        self.stale=False
    def send_key_command(self,key):
        # Simulate the real reported symptom: locally accepted but TV gets
        # nothing, no exception and no availability callback.
        if not self.stale:
            super().send_key_command(key)
def factory(*args):
    r=StaleRemote(*args);remotes.append(r);return r
def ready(d):
    deadline=time.monotonic()+2
    while time.monotonic()<deadline:
        app.processEvents()
        if d.state=='ready': return
        time.sleep(.002)
    assert d.state=='ready',d.message
serial='192.168.0.137:5555'
payload=b'@@MODEL@@\nTV\n@@BRAND@@\nTest\n@@ANDROID@@\n11\n@@CPU@@\ncpu 100 0 50 800 0 0 0 0\n@@RAM@@\nMemTotal: 2048000 kB\nMemAvailable: 512000 kB\n@@DISK@@\n/data 10485760 4194304 6291456 40% /data\n'
with TemporaryDirectory() as tmp, patch.object(QTimer,'singleShot'), patch(
        'main.DirectRemote', side_effect=lambda parent:DirectRemote(parent,
           backend=lambda:(factory,InvalidAuth),credentials=lambda host:(Path('cert'),Path('key')))):
    QSettings.setPath(QSettings.Format.NativeFormat,QSettings.Scope.UserScope,tmp)
    QSettings.setPath(QSettings.Format.IniFormat,QSettings.Scope.UserScope,tmp)
    w=RibbonTV();w.poll.stop();w.adb='fake-adb';w.show()
    w.devices.blockSignals(True);w.devices.addItem(serial,serial);w.devices.blockSignals(False)
    w.home_remote.set_target(w.adb,serial)
    assert w.direct.mode == "adb" and not remotes
    w.direct.toggle()
    d=w.direct;ready(d)
    assert remotes[0].monitor_count==1
    assert w.home_remote.send('up','Up')
    first=remotes[0]
    first.stale=True
    assert w.home_remote.send('right','Right')
    assert first.keys==['KEYCODE_DPAD_UP'] and d.state=='ready'
    with patch.object(w.runner,'start',return_value=True):
        # Two failed readings do not force ADB or native disconnection.
        for _ in range(2):
            w.refresh()
            assert w.operation=='snapshot'
            w.on_finished(AdbResult(error='device offline'))
        assert len(remotes)==1 and d.state=='ready'
        w.refresh();w.on_finished(AdbResult(payload))
        ready(d)
        assert first.closed and not first.monitoring
        assert len(remotes)==2 and remotes[-1].monitor_count==1
        assert remotes[-1].keys==[]
        assert w.home_remote.send('ok','OK')
        assert remotes[-1].keys==['KEYCODE_DPAD_CENTER']
        # Healthy reads do not continuously reconnect.
        w.refresh();w.on_finished(AdbResult(payload))
        assert len(remotes)==2
        # If the library already detects loss and restores availability, its
        # epoch changes and ADB recovery must not open an unnecessary session.
        w.refresh();w.on_finished(AdbResult(error='device offline'))
        remotes[-1].observed_availability(False)
        assert d.state=='error'
        remotes[-1].observed_availability(True)
        assert d.state=='ready'
        w.refresh();w.on_finished(AdbResult(payload))
        assert len(remotes)==2
    # Explicit fallback always tears down even a seemingly healthy native
    # connection; returning to native always opens a new handshake.
    old=remotes[-1];old.stale=True
    w.navigate('connection')
    app.processEvents()
    assert w.remote_reconnect_button.isVisible()
    w.remote_mode_button.click()
    assert d.mode=='adb' and old.closed and not old.monitoring
    assert not d.retry_timer.isActive()
    w.remote_mode_button.click()
    ready(d)
    assert len(remotes)==3
    assert w.home_remote.send('left','Left')
    assert remotes[-1].keys==['KEYCODE_DPAD_LEFT']
    # Manual refresh is also available while green.
    assert w.remote_reconnect_button.isVisible()
    w.remote_reconnect_button.click()
    ready(d)
    assert len(remotes)==4 and remotes[-2].closed
    assert w.close()
    assert all(r.closed and not r.monitoring for r in remotes)
'''
        result=subprocess.run([sys.executable,'-c',code],
            cwd=Path(__file__).resolve().parents[1],
            env=dict(os.environ,QT_QPA_PLATFORM='offscreen'),capture_output=True,text=True,timeout=30)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
