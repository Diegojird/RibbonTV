import copy
import os
import tempfile
import unittest
from unittest.mock import patch
from core.backups import snapshot, encode, decode, restore_animations
from core.optimizer import KEYS, READ, write_command, load_backup
from core.launchers import INVENTORY_COMMANDS
from test_launchers import FakeTV


class TV(FakeTV):
    def __init__(self):
        super().__init__()
        self.values = dict.fromkeys(KEYS, '0.5')
        self.fail_write = False
        self.drop_identity = False
    def __call__(self, cmd):
        if cmd == READ:
            text = super().__call__(cmd)
            for k, v in self.values.items():
                text = text.replace(k + '=0.5', k + '=' + v)
            return text
        if cmd.startswith('settings put global '):
            self.writes.append(cmd)
            for part in cmd.split(' && '):
                _, _, _, key, value = part.split()
                self.values[key] = value
                if self.fail_write:
                    self.fail_write = False
                    if self.drop_identity:
                        self.id = 'abcdef1234567890'
                    raise RuntimeError('simulated partial write')
            return ''
        return super().__call__(cmd)

    def backup(self):
        return snapshot(''.join(f'@@RIBBON_{i}@@\n{self(cmd)}\n' for i, cmd in enumerate(INVENTORY_COMMANDS)) + '@@RIBBON_END@@\n')


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {'LOCALAPPDATA': self.temp.name})
        self.env.start()
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(self.env.stop)
        self.tv = TV()
        self.saved = self.tv.backup()

    def test_roundtrip_and_inventory(self):
        self.assertEqual(decode(encode(self.saved)), self.saved)
        self.assertEqual(len(self.saved['inventory']['installed']), 2)
        self.assertFalse(self.tv.writes)
        self.assertNotIn(self.tv.id, encode(self.saved).decode())

    def test_unsafe_values_rejected(self):
        self.saved['animations'][KEYS[0]] = '0; reboot'
        with self.assertRaises(ValueError):
            encode(self.saved)
        with self.assertRaises(ValueError):
            restore_animations(self.tv, self.saved)
        self.assertFalse(self.tv.writes)

    def test_invalid_json(self):
        for raw in (b'{"a":1,"a":2}', b'[]', b'x' * (512*1024+1)):
            with self.assertRaises(ValueError):
                decode(raw)

    def test_identity_mismatch(self):
        self.tv.id = 'abcdef1234567890'
        with self.assertRaisesRegex(RuntimeError, 'no corresponde'):
            restore_animations(self.tv, self.saved)
        self.assertFalse(self.tv.writes)

    def test_restore_and_undo_point(self):
        self.tv.values = dict.fromkeys(KEYS, '0.0')
        old = self.tv.values.copy()
        restore_animations(self.tv, self.saved)
        self.assertEqual(self.tv.values, self.saved['animations'])
        self.assertEqual(load_backup(self.saved['identity']), old)
        changed = copy.deepcopy(self.saved)
        changed['animations'] = old
        with self.assertRaisesRegex(RuntimeError, 'pendiente'):
            restore_animations(self.tv, changed)
        self.assertEqual(len(self.tv.writes), 1)

    def test_noop(self):
        self.assertIn('ya coinciden', restore_animations(self.tv, self.saved))
        self.assertFalse(self.tv.writes)
        self.assertIsNone(load_backup(self.saved['identity']))

    def test_partial_write_rollback(self):
        self.tv.values = dict.fromkeys(KEYS, '0.0')
        old = self.tv.values.copy()
        self.tv.fail_write = True
        with self.assertRaisesRegex(RuntimeError, 'recuperaron'):
            restore_animations(self.tv, self.saved)
        self.assertEqual(self.tv.values, old)
        self.assertIsNone(load_backup(self.saved['identity']))

    def test_partial_write_disconnected_preserves_backup(self):
        self.tv.values = dict.fromkeys(KEYS, '0.0')
        old = self.tv.values.copy()
        self.tv.fail_write = self.tv.drop_identity = True
        with self.assertRaisesRegex(RuntimeError, 'no verificada'):
            restore_animations(self.tv, self.saved)
        self.assertEqual(len(self.tv.writes), 1)
        self.assertEqual(load_backup(self.saved['identity']), old)
