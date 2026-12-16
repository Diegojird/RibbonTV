import unittest
from core.fast_remote import PressQueue, shell_args, key_line, read_ack


class FastRemoteTests(unittest.TestCase):
    def test_bounded_order_and_expiry(self):
        now = [10.0]
        q = PressQueue(limit=2, max_age=0.8, clock=lambda: now[0])
        self.assertTrue(q.put('left', 'L'))
        now[0] += 0.4
        self.assertTrue(q.put('right', 'R'))
        self.assertFalse(q.put('up', 'U'))
        now[0] += 0.5
        p, skipped = q.pop()
        self.assertEqual((p.action, skipped), ('right', 1))
        self.assertEqual(q.pop(), (None, 0))
        self.assertFalse(q.put('malicious', 'X'))

    def test_explicit_target_and_fixed_keys(self):
        self.assertEqual(shell_args('test-tv'), ['-s', 'test-tv', 'shell', '-T'])
        for serial in ('', '-d', 'tv\nother'):
            with self.assertRaises(ValueError):
                shell_args(serial)
        token = 'a' * 32
        self.assertIn(b'input keyevent KEYCODE_DPAD_UP;', key_line('up', token))
        with self.assertRaises(ValueError):
            key_line('up; id', token)
        with self.assertRaises(ValueError):
            key_line('up', 'bad; id')

    def test_ack_requires_complete_matching_line(self):
        t = 'a' * 32
        self.assertIsNone(read_ack(b'__RIBBON_' + b'a'*32 + b'__0', t))
        self.assertIsNone(read_ack(b'\n__RIBBON_' + b'b'*32 + b'__0\n', t))
        self.assertEqual(read_ack(b'noise\n__RIBBON_' + b'a'*32 + b'__0\n', t), 0)
        self.assertEqual(read_ack(b'\n__RIBBON_' + b'a'*32 + b'__1\r\n', t), 1)


try:
    from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer
    from ui.fast_remote import FastKeys
    HAS_QT = True
except ImportError:
    HAS_QT = False


@unittest.skipUnless(HAS_QT, 'PySide6 no instalado')
class FastChannelTests(unittest.TestCase):
    def test_persistent_process_and_order(self):
        from unittest.mock import patch
        import sys
        app = QCoreApplication.instance() or QCoreApplication([])
        code = '''import sys,re\nfor line in sys.stdin:\n t=re.search(r'__RIBBON_([a-f0-9]{32})__',line).group(1)\n print('\\n__RIBBON_'+t+'__0',flush=True)'''
        channel = FastKeys()
        results = []
        channel.feedback.connect(lambda msg, ok: results.append((msg, ok)))
        loop = QEventLoop()
        channel.idle.connect(loop.quit)
        try:
            with patch('ui.fast_remote.shell_args', return_value=['-u', '-c', code]):
                self.assertTrue(channel.enqueue(sys.executable, 'test-tv', 'up', 'UP'))
                p = channel.proc
                self.assertTrue(channel.enqueue(sys.executable, 'test-tv', 'down', 'DOWN'))
                QTimer.singleShot(3000, loop.quit)
                loop.exec()
                self.assertEqual(len(results), 2, results)
                self.assertTrue(all(ok for _, ok in results), results)
                self.assertTrue(results[0][0].startswith('UP'))
                self.assertTrue(results[1][0].startswith('DOWN'))
                self.assertIs(channel.proc, p)
                self.assertFalse(channel.busy)
        finally:
            channel.cancel()
            wait = QEventLoop()
            QTimer.singleShot(100, wait.quit)
            wait.exec()
