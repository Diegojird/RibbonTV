import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import unittest

from core.capabilities import CapabilityStatus as Status, DeviceCapabilities
from core.device_policy import build_device_policy
from core.remote_capabilities import REMOTE_READ, parse_remote_evidence, ADB_26_RECORD, NAVIGATION_RECORD, verified_adb_keys


SAMPLE = """@@UID@@
2000
@@SERVICE@@
Service input: found
@@COMMAND@@
/system/bin/input
@@USAGE@@
text <string>
keyevent [--longpress] <key code>
@@DISPATCH@@
DispatchEnabled: true
DispatchFrozen: false
@@SHELL@@
userId=2000
android.permission.INJECT_EVENTS: granted=true
userId=2000
android.permission.INJECT_EVENTS: granted=true
@@NATIVE@@
package:com.google.android.tv.remote.service
versionName=7.1.1035172387
RemoteService
@@IDENTITY@@
0
example/build:test
0123456789abcdef
@@END@@
"""


class RemoteEvidenceTests(unittest.TestCase):
    def test_passive_evidence_cannot_authorize_changes(self):
        result = parse_remote_evidence(SAMPLE.replace('\n', '\r\r\n'))
        self.assertIs(result.status, Status.PASSIVE_COMPATIBLE)
        self.assertTrue(result.text_advertised and result.native_enabled)
        profile = DeviceCapabilities(remote_control=result.status)
        self.assertFalse(any(vars(build_device_policy(profile)).values()))

    def test_record_only_confirms_two_adb_directions(self):
        evidence = parse_remote_evidence(SAMPLE)
        self.assertEqual(verified_adb_keys(evidence, NAVIGATION_RECORD), {'left', 'right'})
        for record in ('', 'simulation', 'native', True):
            self.assertFalse(verified_adb_keys(evidence, record))
        for invalid in (SAMPLE.replace('granted=true', 'granted=false'),
                        SAMPLE.replace('0123456789abcdef', 'null'),
                        SAMPLE.replace('0123456789abcdef', '0000000000000000'),
                        SAMPLE.replace('@@IDENTITY@@\n0', '@@IDENTITY@@\n10')):
            self.assertFalse(verified_adb_keys(parse_remote_evidence(invalid), NAVIGATION_RECORD))

    def test_full_record_covers_only_the_observed_keys(self):
        from core.remote import KEYS
        from core.remote_capabilities import ADB_KEY_CONTEXT
        evidence = parse_remote_evidence(SAMPLE)
        keys = verified_adb_keys(evidence, ADB_26_RECORD)
        self.assertEqual(len(keys), 26)
        self.assertEqual(keys, set(KEYS))
        for key in ('forward', 'rewind'):
            self.assertIn('vista previa de YouTube', ADB_KEY_CONTEXT[key])
        self.assertIn('sin cambiar de fuente', ADB_KEY_CONTEXT['input'])
        self.assertNotIn('text', keys)
        self.assertFalse(verified_adb_keys(evidence, 'native'))
        for bad in ('', SAMPLE.replace('granted=true', 'granted=false'),
                    SAMPLE.replace('0123456789abcdef', 'null')):
            self.assertFalse(verified_adb_keys(parse_remote_evidence(bad), ADB_26_RECORD))

    def test_record_does_not_follow_an_address_or_model(self):
        identity = parse_remote_evidence(SAMPLE).identity
        self.assertIsNotNone(identity)
        for changed in (SAMPLE.replace('0123456789abcdef', 'fedcba9876543210'),
                        SAMPLE.replace('example/build:test', 'example/build:update')):
            self.assertNotEqual(parse_remote_evidence(changed).identity, identity)

    def test_native_evidence_is_independent_of_adb_permissions(self):
        e = parse_remote_evidence(SAMPLE.replace('granted=true', 'granted=false'))
        self.assertTrue(e.native_enabled and e.native_running)
        self.assertEqual(e.native_version, '7.1.1035172387')
        self.assertIs(e.status, Status.UNAVAILABLE)
        self.assertFalse(parse_remote_evidence(SAMPLE.replace('RemoteService', 'DiscoveryService')).native_running)
        disabled = parse_remote_evidence(SAMPLE.replace('package:', 'disabled:'))
        self.assertTrue(disabled.native_disabled and not disabled.native_enabled)
        self.assertIn("sed '/^Hidden system packages:/,$d'", REMOTE_READ)

    def test_explicit_blocks(self):
        for original, replacement in [('granted=true', 'granted=false'),
                                      ('DispatchFrozen: false', 'DispatchFrozen: true'),
                                      ('DispatchEnabled: true', 'DispatchEnabled: false'),
                                      ('input: found', 'input: not found')]:
            self.assertIs(parse_remote_evidence(SAMPLE.replace(original, replacement)).status,
                          Status.UNAVAILABLE)

    def test_missing_evidence_cannot_confirm_input(self):
        for data in ('', '/system/bin/input', SAMPLE.replace('@@END@@', ''),
                     SAMPLE.replace('userId=2000', 'userId=1000'),
                     SAMPLE.replace(': granted=true', ''), SAMPLE.replace('keyevent', 'tap'),
                     SAMPLE.replace('@@COMMAND@@', '@@UID@@')):
            self.assertIs(parse_remote_evidence(data).status, Status.UNKNOWN)

    def test_probe_uses_only_passive_commands(self):
        commands = [part.strip().split()[0] for part in REMOTE_READ.split(';')]
        self.assertEqual(commands, ['echo', 'id', 'echo', 'service', 'echo', 'command',
                                    'echo', 'input', 'echo', 'dumpsys', 'echo', 'dumpsys',
                                    'echo', 'pm', 'pm', 'dumpsys', 'dumpsys', 'echo', 'am', 'getprop', 'settings', 'echo'])
        self.assertIn('am get-current-user; getprop ro.build.fingerprint; settings --user 0 get secure android_id;', REMOTE_READ)
        self.assertIn('; input 2>&1 | grep ', REMOTE_READ)
        self.assertIn('; pm list packages -e --user 0 ', REMOTE_READ)
        self.assertNotRegex(REMOTE_READ, r'input\s+(keyevent|text|tap|swipe)|\bam start\b')

    @unittest.skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 no instalado')
    def test_authentication_ui_without_native_connection(self):
        code = r"""
import sys
from unittest.mock import patch
from PySide6.QtCore import QTimer, QProcess
from PySide6.QtWidgets import QApplication
from core.adb import AdbResult
from core.remote_capabilities import parse_remote_evidence
from core.device_policy import build_device_policy
from main import RibbonTV
app = QApplication([])
sample = sys.stdin.buffer.read()
identity = parse_remote_evidence(sample.decode()).identity
with patch.object(QTimer, 'singleShot'), patch.object(QProcess, 'start') as start:
    w = RibbonTV()
    w.poll.stop()
    w.adb = 'fake-adb'
    tv = '192.168.1.21:5555'
    w.devices.blockSignals(True)
    w.devices.addItem('First', tv)
    with patch.object(w.direct.session, 'start') as connect, patch.object(w.direct, 'send') as send, patch.object(w.home_remote.keys, 'enqueue') as keys, patch.object(w.registry_settings, 'setValue') as write:
        w.home_remote.set_target(w.adb, tv)
        def probe(ref, physical=False):
            w.check_remote_capabilities()
            with patch('main.authentication_reference', return_value=ref), patch.object(w.registry_settings, 'value', side_effect=lambda k,d: 'match' if k == 'fastremoteAuth/' + identity or (physical and k == 'fastremoteKeys25v1/' + identity) else d):
                w.remote_probe._complete(w.remote_probe._process, AdbResult(sample))
        probe('match')
        assert 'prueba anterior' in w.fastremote_auth.text()
        assert w.fastremote_auth.text() in w.home_remote.connection_indicator.toolTip()
        assert 'Pulsaciones sin verificar' in w.fastremote_auth.text()
        assert w.direct.mode == 'adb' and w.direct.session.remote is None
        assert not any(vars(build_device_policy(w.capabilities)).values())
        with patch.object(type(w.home_remote), 'using_native', True):
            w.home_remote.update_key_hints()
            assert all('Sin verificar en FastRemote' in b.toolTip() for b in w.home_remote.key_buttons)
        probe('match', physical=True)
        assert '25 de 26' in w.fastremote_auth.text()
        with patch.object(type(w.home_remote), 'using_native', True):
            w.home_remote.update_key_hints()
            for b in w.home_remote.key_buttons:
                assert ('Verificada por FastRemote' in b.toolTip()) == (b.remote_action != 'input')
        probe('different', physical=True)
        assert not w.home_remote.native_keys_observed
        assert 'Autenticación sin verificar' in w.fastremote_auth.text()
        probe('match')
        w.reset_capabilities()
        assert 'prueba anterior' not in w.fastremote_auth.text()
        for guard in (connect, send, keys, write):
            guard.assert_not_called()
        from core.remote_capabilities import REMOTE_READ
        assert start.call_count == 4
        assert all(c.args[1] == ['-s',tv,'shell',REMOTE_READ] for c in start.call_args_list)
"""
        self.run_qt(code)

    @unittest.skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 no instalado')
    def test_dashboard_probe_and_stale_reply(self):
        code = r"""
from unittest.mock import patch
from PySide6.QtCore import QTimer, QProcess
from PySide6.QtWidgets import QApplication
from core.adb import AdbResult
from core.capabilities import CapabilityStatus as Status
from core.remote_capabilities import REMOTE_READ, parse_remote_evidence, ADB_26_RECORD, NAVIGATION_RECORD
from main import RibbonTV
import sys
sample = sys.stdin.buffer.read()
app = QApplication([])
with patch.object(QTimer, 'singleShot'), patch.object(QProcess, 'start') as start:
    w = RibbonTV()
    w.poll.stop()
    w.adb = 'fake-adb'
    w.devices.blockSignals(True)
    w.devices.clear()
    w.devices.addItem('First', 'first')
    w.devices.addItem('Other', 'other')
    w.check_remote_capabilities()
    start.assert_called_once_with('fake-adb', ['-s','first','shell',REMOTE_READ])
    def finish(result):
        w.remote_probe._complete(w.remote_probe._process, result)
    finish(AdbResult(sample))
    assert w.capabilities.remote_control is Status.PASSIVE_COMPATIBLE
    assert 'Pulsaciones sin verificar' in w.remote_diagnostic.text()
    assert '7.1.1035172387 activo' in w.fastremote_diagnostic.text()
    assert not w.fastremote_previously_authenticated
    assert w.remote_diagnostic.text() in w.home_remote.connection_indicator.toolTip()
    from core.device_policy import build_device_policy
    identity = parse_remote_evidence(sample.decode()).identity
    remote = w.home_remote
    with patch.object(w.registry_settings, 'value', side_effect=lambda key, default: NAVIGATION_RECORD if key == 'navigation/' + identity else default):
        w.display_remote_evidence(parse_remote_evidence(sample.decode()))
        assert 'Derecha e izquierda verificadas' in w.remote_diagnostic.text()
        assert remote.verified_adb_keys == {'left','right'}
        assert w.capabilities.remote_control is Status.PASSIVE_COMPATIBLE
        assert not any(vars(build_device_policy(w.capabilities)).values())
        with patch.object(type(remote), 'using_native', False):
            remote.update_key_hints()
            assert {b.remote_action for b in remote.key_buttons if 'Verificada' in b.toolTip()} == {'left','right'}
            assert all('Sin verificar' in b.toolTip() for b in remote.key_buttons if b.remote_action not in ('left','right'))
        with patch.object(type(remote), 'using_native', True):
            remote.update_key_hints()
            assert all('Sin verificar' in b.toolTip() for b in remote.key_buttons)
        w.display_remote_evidence(parse_remote_evidence(sample.decode().replace('0123456789abcdef', 'fedcba9876543210')))
        assert not remote.verified_adb_keys
        assert 'Pulsaciones sin verificar' in w.remote_diagnostic.text()
    from ui.remote_input import NumberPad, TextKeyboard
    from core.remote import KEYS
    remote.adb, remote.serial = 'fake-adb', 'first'
    with patch.object(w.registry_settings, 'value', side_effect=lambda key, default: ADB_26_RECORD if key == 'navigation/' + identity else default), patch.object(remote, 'send') as send, patch.object(remote.keys, 'enqueue') as enqueue, patch.object(w.direct, 'send') as native:
        with patch.object(type(remote), 'using_native', False):
            pad = remote.open_aux(NumberPad)
            keyboard = remote.open_aux(TextKeyboard)
            buttons = remote.key_buttons + pad.command_buttons
            enabled = [b.isEnabled() for b in buttons]
            w.display_remote_evidence(parse_remote_evidence(sample.decode()))
            assert '26 de 26' in w.remote_diagnostic.text() and 'FastRemote' not in w.remote_diagnostic.text()
            assert {b.remote_action for b in buttons} == set(KEYS)
            assert all('Verificada por ADB' in b.toolTip() for b in buttons)
            assert all('Verificada por ADB' in b.toolTip() for b in (keyboard.enter_button, keyboard.delete_button))
            assert 'sin verificar' in keyboard.send_button.toolTip()
            assert [b.isEnabled() for b in buttons] == enabled
            assert w.capabilities.remote_control is Status.PASSIVE_COMPATIBLE
            assert not any(vars(build_device_policy(w.capabilities)).values())
        with patch.object(type(remote), 'using_native', True):
            remote.update_key_hints()
            assert all('Sin verificar en FastRemote' in b.toolTip() for b in buttons + [keyboard.enter_button, keyboard.delete_button])
        with patch.object(type(remote), 'using_native', False):
            w.display_remote_evidence(parse_remote_evidence(sample.decode().replace('0123456789abcdef','fedcba9876543210')))
            assert not remote.verified_adb_keys
            assert all('Sin verificar' in b.toolTip() for b in buttons)
            remote.close_aux()
        send.assert_not_called()
        enqueue.assert_not_called()
        native.assert_not_called()
    w.check_remote_capabilities()
    w.devices.setCurrentIndex(1)
    finish(AdbResult(sample))
    assert w.capabilities.remote_control is Status.UNKNOWN
    w.check_remote_capabilities()
    finish(AdbResult(sample.replace(b'granted=true', b'granted=false')))
    assert w.capabilities.remote_control is Status.UNAVAILABLE
    w.check_remote_capabilities()
    finish(AdbResult(sample, error='offline'))
    assert w.capabilities.remote_control is Status.UNKNOWN
    w.reset_capabilities()
    assert not w.remote_diagnostic.text() and not w.fastremote_diagnostic.text()
    assert w.capabilities.fast_remote is Status.UNKNOWN
    assert start.call_count == 4
    assert all(c.args[1][2:] == ['shell', REMOTE_READ] for c in start.call_args_list)
"""
        self.run_qt(code)

    def run_qt(self, code):
        result = subprocess.run([sys.executable, '-c', code], input=SAMPLE, text=True,
                                cwd=Path(__file__).resolve().parents[1], timeout=25,
                                env=dict(os.environ, QT_QPA_PLATFORM='offscreen'), capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
