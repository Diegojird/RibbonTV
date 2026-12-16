"""Event-loop tests; require PySide6, but no TV or display."""
import sys
import unittest
from unittest.mock import patch
try:
    from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer
    from ui.adb_runner import AdbRunner
    HAS_QT = True
except ImportError:
    HAS_QT = False


@unittest.skipUnless(HAS_QT, 'PySide6 no instalado')
class RunnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def setUp(self):
        self.runner = AdbRunner()
        self.results = []
        self.runner.completed.connect(self.results.append)

    def tearDown(self):
        self.runner.cancel()
        self.wait(100)

    def wait(self, ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def until_result(self):
        if self.results:
            return
        loop = QEventLoop()
        self.runner.completed.connect(loop.quit)
        QTimer.singleShot(3000, loop.quit)
        loop.exec()
        self.runner.completed.disconnect(loop.quit)
        self.assertEqual(len(self.results), 1)

    def start_fake(self, code, timeout=1000):
        # Use Python as a fake process; production still validates ADB arguments.
        with patch('ui.adb_runner.validate_args', side_effect=list):
            return self.runner.start(sys.executable, ['-c', code], timeout)

    def test_success_and_reuse(self):
        self.start_fake('print("OK")')
        self.until_result()
        self.assertTrue(self.results[0].ok)
        self.assertEqual(self.results[0].text.strip(), 'OK')
        self.assertFalse(self.runner.busy)
        self.results.clear()
        self.start_fake('print("again")')
        self.until_result()
        self.assertEqual(self.results[0].text.strip(), 'again')

    def test_timeout_once(self):
        self.start_fake('import time; time.sleep(5)', 75)
        self.assertFalse(self.start_fake('print("unexpected")'))
        self.until_result()
        self.assertFalse(self.results[0].ok)
        self.wait(100)
        self.assertEqual(len(self.results), 1)
        self.assertFalse(self.runner.busy)

    def test_failed_start(self):
        self.runner.start('ribbontv-nonexistent-adb-binary', ['devices', '-l'])
        self.until_result()
        self.assertFalse(self.results[0].ok)
        self.assertFalse(self.runner.busy)

    def test_cancel(self):
        self.start_fake('import time; time.sleep(5)')
        self.runner.cancel()
        self.wait(150)
        self.assertEqual(self.results, [])
        self.assertFalse(self.runner.busy)
