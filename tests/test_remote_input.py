"""Regression tests for numeric events, safe text and the optional IME route."""
import unittest
from unittest.mock import Mock
from pathlib import Path
import importlib.util
import os
import sys
import subprocess

from core.remote import KEYS, key_args, validate_text, text_args, MAX_TEXT
from core.fast_remote import key_line, PressQueue
from core.adb import validate_args
from core.native_remote import NativeSession


class RemoteInputTests(unittest.TestCase):
    def test_numeric_events_whitelisted(self):
        q = PressQueue()
        for n in range(10):
            a = f'digit_{n}'
            self.assertEqual(KEYS[a], f'KEYCODE_{n}')
            self.assertEqual(key_args('tv', a)[-1], f'KEYCODE_{n}')
            self.assertIn(f'input keyevent KEYCODE_{n};'.encode(), key_line(a, 'a'*32))
            self.assertTrue(q.put(a, str(n)))
            self.assertEqual(q.pop()[0].action, a)
        self.assertEqual(KEYS['enter'], 'KEYCODE_ENTER')
        self.assertEqual(KEYS['delete'], 'KEYCODE_DEL')

    def test_adb_text_is_fixed_command_with_encoded_spaces(self):
        self.assertEqual(validate_args(text_args('tv', 'Hola mundo')), ['-s','tv','shell','input text Hola%smundo'])
        self.assertEqual(text_args('tv', 'Hola!')[-1], "input text 'Hola!'")
        for value in ('hola;reboot', '$(reboot)', '`id`', 'a|b', 'a>b', 'a&b', 'a\\b', "a'b", 'a%s', 'mañana', '%'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                text_args('tv', value)

    def test_batch_validation_preserves_normal_text(self):
        for value in ('mañana será mejor', ' a  b ', 'ñ', '3.5'):
            self.assertEqual(validate_text(value),value)
        for value in ('', None, 'a\nb', 'a\r', 'a\x00', 'a\t', 'a'*(MAX_TEXT+1)):
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_text(value)

    def test_native_text_never_logged_or_replayed(self):
        feedback = Mock()
        s = NativeSession(Mock(), feedback)
        fake = Mock()
        s.remote, s.state = fake, 'ready'
        ok, message = s.send_text('mañana')
        self.assertTrue(ok)
        fake.send_text.assert_called_once_with('mañana')
        self.assertNotIn('mañana', message)
        fake.send_text.side_effect = RuntimeError('network error')
        ok, message = s.send_text('private-text')
        self.assertFalse(ok)
        self.assertNotIn('private-text', message)
        self.assertEqual(s.state, 'error')
        self.assertFalse(s.send_text('do not replay')[0])
        self.assertEqual(fake.send_text.call_count, 2)

    def test_older_native_text_form(self):
        class OldRemote:
            def __init__(self):
                self.sent = []
            def send_key_command(self, key):
                self.sent.append(key)
        remote = OldRemote()
        s = NativeSession(Mock(), Mock())
        s.remote, s.state = remote, 'ready'
        self.assertTrue(s.send_text('hola mundo')[0])
        self.assertEqual(remote.sent, ['text:hola mundo'])


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 no instalado')
class InputQtTests(unittest.TestCase):
    def test_pads_and_one_batch_send(self):
        code = r'''
from unittest.mock import patch
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication
from ui.remote import RemoteDialog
from ui.remote_input import NumberPad, TextKeyboard
from core.adb import AdbResult
app = QApplication([])
r = RemoteDialog('fake-adb','tv')
r.show()
app.processEvents()
with patch.object(r,'send',return_value=True) as send:
    n = NumberPad(r)
    n.digit_buttons[4].click()
    assert send.call_args.args == ('digit_4','4')
    n.close()
    n.deleteLater()
    assert r.direction_pad.keys['ok'].mask().contains(QPoint(130,130))
k = TextKeyboard(r)
k.editor.setText('Hola mundo')
with patch.object(r.runner,'start',return_value=True) as start:
    k.submit()
    assert k.pending
    assert not k.send_button.isEnabled()
    assert not k.close_button.isEnabled()
    assert start.call_count == 1
    assert start.call_args.args[1][-1] == 'input text Hola%smundo'
    k.submit()
    assert start.call_count == 1
    r.on_finished(AdbResult())
    assert not k.pending
    assert k.editor.text() == ''
    k.editor.setText('hola;reboot')
    k.submit()
    assert not k.pending
    assert start.call_count == 1
    assert k.editor.text() == 'hola;reboot'
k.close()
r.close()
'''
        run = subprocess.run([sys.executable,'-c',code], cwd=Path(__file__).resolve().parents[1],
            env=dict(os.environ, QT_QPA_PLATFORM='offscreen'), capture_output=True, text=True, timeout=30)
        self.assertEqual(run.returncode,0,run.stdout+run.stderr)
