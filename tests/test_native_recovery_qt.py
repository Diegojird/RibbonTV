"""Regression tests for automatic FastRemote recovery, with no real network."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import unittest


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 no instalado')
class NativeRecoveryTests(unittest.TestCase):
    def test_recovery_does_not_replay_or_pair_and_stops_when_requested(self):
        code = r'''
import sys,time
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch
from PySide6.QtCore import QSettings,QTimer
from PySide6.QtWidgets import QApplication
from ui.native_remote import DirectRemote
from main import RibbonTV
from core.adb import AdbResult
sys.path.insert(0,'tests')
from test_native_remote import FakeRemote, InvalidAuth
app=QApplication([])
remotes=[]
network={'up':True,'auth':True,'pair_fails':False}
class ControlledRemote(FakeRemote):
    async def async_connect(self):
        if not network['up']:
            raise OSError('Simulated disconnected TV')
        if not network['auth']:
            raise InvalidAuth()
    async def async_start_pairing(self):
        if network['pair_fails']:
            raise OSError('Simulated pairing failure')
        await super().async_start_pairing()
def factory(*args):
    r=ControlledRemote(*args); remotes.append(r); return r
def wait_for(predicate,seconds=2):
    deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        app.processEvents()
        if predicate(): return
        time.sleep(.002)
    assert predicate(), 'Condition timed out'
def settle(seconds=.17):
    deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        app.processEvents(); time.sleep(.002)
    app.processEvents()
serial='192.168.0.137:5555'
other='192.168.0.138:5555'
with TemporaryDirectory() as tmp, patch.object(QTimer,'singleShot'), patch(
        'main.DirectRemote',side_effect=lambda parent:DirectRemote(
          parent,backend=lambda:(factory,InvalidAuth),credentials=lambda host:(Path('cert'),Path('key')))):
    QSettings.setPath(QSettings.Format.NativeFormat,QSettings.Scope.UserScope,tmp)
    QSettings.setPath(QSettings.Format.IniFormat,QSettings.Scope.UserScope,tmp)
    w=RibbonTV();w.poll.stop();w.adb='fake-adb';w.show()
    d=w.direct
    wait_for(lambda:not d.timer.isActive())
    assert not d.retry_timer.isActive()
    # Accelerate only the timer delays for deterministic offline testing.
    d.RETRY_DELAYS=(25,50,100,200)
    w.devices.blockSignals(True)
    w.devices.addItem(serial,serial)
    w.devices.blockSignals(False)
    w.home_remote.set_target(w.adb,serial)
    assert w.direct.mode == "adb" and not remotes
    w.direct.toggle()
    wait_for(lambda:d.state=='ready')
    assert d.timer.interval()==8
    w.open_floating_remote()
    assert w.floating_remote.remote is w.home_remote
    assert w.home_remote.send('up','Up')
    original=remotes[0]
    assert original.keys==['KEYCODE_DPAD_UP']
    # Real link lost; multiple connection attempts fail while offline.
    network['up']=False
    original.callback(False)
    assert d.state=='error' and d.retry_timer.isActive()
    assert not w.home_remote.send('down','Down')
    assert not d.send_text('not sent',lambda *args:None)
    wait_for(lambda:len(remotes)>=2 and d.state=='error')
    assert original.closed
    assert d.retry_index>=2
    network['up']=True
    wait_for(lambda:d.state=='ready')
    assert not d.retry_timer.isActive() and d.retry_index==0
    assert w.home_remote.direction_pad.keys['ok'].isEnabled()
    assert w.home_remote.connection_indicator.accessibleDescription()=='Conectado'
    assert all(r.host=='192.168.0.137' and not r.paired for r in remotes)
    assert all(not r.keys for r in remotes[1:])
    old_count=len(remotes)
    original.callback(False)   # a stale disconnected session cannot alter the new one
    assert d.state=='ready'
    assert w.home_remote.send('ok','OK')
    assert remotes[-1].keys==['KEYCODE_DPAD_CENTER']
    # Backend may regain its own availability before automatic reconnect.
    last=remotes[-1]
    text_feedback=[]
    with patch.object(d,'pump'):  # queue commands without dispatching them yet
        assert d.send('left','Left')
        assert d.send_text('never replay',lambda ok,msg:text_feedback.append(ok))
        last.callback(False)
        last.callback(True)
        assert d.state=='ready' and not d.retry_timer.isActive()
    d.pump()
    assert last.keys==['KEYCODE_DPAD_CENTER']
    assert text_feedback==[False]
    settle()
    assert len(remotes)==old_count
    # Switching to the explicit ADB fallback stops native auto attempts.
    last.callback(False)
    d.toggle()
    assert d.mode=='adb' and not d.retry_timer.isActive()
    settle(.3)
    assert len(remotes)==old_count
    d.toggle()
    wait_for(lambda:d.state=='ready')
    assert len(remotes)==old_count+1
    # A new target cancels the old target's retry.
    remotes[-1].callback(False)
    d.select(other)
    d.toggle()
    wait_for(lambda:d.state=='ready')
    assert remotes[-1].host=='192.168.0.138'
    count=len(remotes)
    settle(.3); assert len(remotes)==count
    # Revoked credentials must not trigger repeated pairing prompts.
    network['auth']=False
    remotes[-1].callback(False)
    wait_for(lambda:d.state=='unpaired')
    assert not d.retry_timer.isActive()
    count=len(remotes)
    settle(.3); assert len(remotes)==count
    # A failed manual pairing attempt is not restarted automatically.
    network['pair_fails']=True
    d.reconnect(pair=True)
    wait_for(lambda:d.state=='error')
    assert not d.retry_timer.isActive()
    count=len(remotes)
    settle(.3); assert len(remotes)==count
    # Intentional disconnect/empty target cancels all retries and idle ticks.
    network.update(up=True,auth=True,pair_fails=False)
    d.reconnect();wait_for(lambda:d.state=='ready')
    remotes[-1].callback(False)
    w.home_remote.set_target(w.adb,None)
    wait_for(lambda:not d.timer.isActive())
    assert d.state=='none' and not d.retry_timer.isActive()
    count=len(remotes)
    settle(.3); assert len(remotes)==count
    assert w.close()
    assert d.closed and not d.timer.isActive() and not d.retry_timer.isActive()
'''
        result=subprocess.run([sys.executable,'-c',code],
            cwd=Path(__file__).resolve().parents[1],
            env=dict(os.environ,QT_QPA_PLATFORM='offscreen'),capture_output=True,text=True,timeout=30)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
