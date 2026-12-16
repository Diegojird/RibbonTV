import subprocess
import unittest
from unittest.mock import patch
from core.adb import validate_args, result_from_output, run_shell


class AdbTests(unittest.TestCase):
    def test_explicit_target(self):
        args = ['-s', 'test-tv', 'shell', 'input', 'keyevent', 'KEYCODE_HOME']
        self.assertEqual(validate_args(args), args)

    def test_local_connect_and_disconnect(self):
        for action in ('connect', 'disconnect'):
            args = [action, '192.168.1.50:5555']
            self.assertEqual(validate_args(args), args)
        self.assertEqual(validate_args(['devices', '-l']), ['devices', '-l'])

    def test_reject_implicit_target_and_global_commands(self):
        for args in (['shell', 'reboot'], ['kill-server'], ['-s', '-d', 'shell', 'id'],
                     ['connect', '8.8.8.8:5555'], ['disconnect', '192.168.1.50'],
                     ['-s', 'a b', 'shell', 'id'], ['-s', 'a', 'shell', 'x\0']):
            with self.subTest(args=args), self.assertRaises(ValueError):
                validate_args(args)

    def test_binary_payload_preserved(self):
        raw = b'\x89PNG\xff\x00'
        result = result_from_output(raw, b'', 0)
        self.assertTrue(result.ok)
        self.assertEqual(result.stdout, raw)

    def test_failed_command(self):
        self.assertFalse(result_from_output(b'', b'device offline', 1).ok)
        self.assertFalse(result_from_output(b'Error: denied', b'', 0).ok)
        self.assertFalse(result_from_output(b'', b'', 0, False).ok)

    @patch('core.adb.subprocess.run')
    def test_worker_uses_target_and_timeout(self, run):
        run.return_value = subprocess.CompletedProcess([], 0, b'0\n', b'')
        self.assertEqual(run_shell('adb', 'test-tv', 'am get-current-user'), '0\n')
        self.assertEqual(run.call_args.args[0], ['adb', '-s', 'test-tv', 'shell', 'am get-current-user'])
        self.assertEqual(run.call_args.kwargs['timeout'], 12)

    @patch('core.adb.subprocess.run', side_effect=subprocess.TimeoutExpired('adb', 12))
    def test_worker_timeout(self, _run):
        with self.assertRaisesRegex(RuntimeError, '12 segundos'):
            run_shell('adb', 'test-tv', 'id')

    @patch('core.adb.subprocess.run')
    def test_worker_android_error(self, run):
        run.return_value = subprocess.CompletedProcess([], 0, b'SecurityException: denied', b'')
        with self.assertRaisesRegex(RuntimeError, 'SecurityException'):
            run_shell('adb', 'test-tv', 'id')
