import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import unittest

from core.remote_verification import Observation, Scenario, SCENARIOS, Verdict, simulate


class RemoteVerificationTests(unittest.TestCase):
    def test_both_directions_require_exact_focus(self):
        for start in (0, 1):
            origin = Observation(start)
            steps = simulate(Scenario('round trip', origin, Observation(start + 1), origin))
            self.assertEqual([(s.direction, s.verdict) for s in steps],
                             [('Derecha', Verdict.CONFIRMED), ('Izquierda', Verdict.CONFIRMED)])

    def test_unsafe_initial_state_skips_both_directions(self):
        for initial in (Observation(None), Observation(2), Observation(-1), Observation(False),
                        Observation(0, protected=True), Observation(0, screen='DreamActivity')):
            steps = simulate(Scenario('skip', initial, Observation(1), Observation(0)))
            self.assertEqual([s.verdict for s in steps], [Verdict.UNTESTED])

    def test_passive_compatibility_never_confirms_effect(self):
        self.assertEqual(simulate(Scenario('passive', Observation(0)))[0].verdict, Verdict.COMPATIBLE)
        case = Scenario('unknown', Observation(0), Observation(1), compatible=False)
        self.assertEqual(simulate(case)[0].verdict, Verdict.UNTESTED)

    def test_uncertain_move_never_triggers_return(self):
        for sample in (Observation(0), Observation(2), Observation(None),
                       Observation(1, screen='TV'), Observation(1, protected=True)):
            steps = simulate(Scenario('ambiguous', Observation(0), sample, Observation(0)))
            self.assertEqual([s.verdict for s in steps], [Verdict.INCONCLUSIVE])

    def test_explicit_rejection_stops_without_retry(self):
        steps = simulate(Scenario('denied', Observation(0), Observation(1, rejected=True), Observation(0)))
        self.assertEqual([s.verdict for s in steps], [Verdict.UNAVAILABLE])

    def test_return_does_not_inherit_forward_success(self):
        for sample, expected in ((None, Verdict.UNTESTED), (Observation(1), Verdict.INCONCLUSIVE),
                                 (Observation(None, rejected=True), Verdict.UNAVAILABLE),
                                 (Observation(0, screen='TV'), Verdict.INCONCLUSIVE)):
            steps = simulate(Scenario('return', Observation(0), Observation(1), sample))
            self.assertEqual([s.verdict for s in steps], [Verdict.CONFIRMED, expected])

    def test_presets_cover_all_outcomes(self):
        self.assertEqual({s.verdict for case in SCENARIOS for s in simulate(case)}, set(Verdict))

    @unittest.skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 no instalado')
    def test_ui_never_uses_transports_or_promotes_device(self):
        code = r"""
from contextlib import ExitStack
from unittest.mock import patch
from PySide6.QtCore import QTimer, QProcess
from PySide6.QtWidgets import QApplication
from core.capabilities import CapabilityStatus, DeviceCapabilities
from core.device_policy import build_device_policy
from main import RibbonTV, RemoteVerificationDialog
from ui.adb_runner import AdbRunner
from ui.fast_remote import FastKeys

app = QApplication([])
with ExitStack() as stack:
    stack.enter_context(patch.object(QTimer, 'singleShot'))
    guards = [stack.enter_context(patch.object(obj, name)) for obj, name in (
        (QProcess, 'start'), (QProcess, 'write'), (AdbRunner, 'start'), (FastKeys, 'enqueue'))]
    guards.append(stack.enter_context(patch('subprocess.Popen')))
    w = RibbonTV()
    w.poll.stop()
    w.adb = 'fake-adb'
    w.navigate('connection')
    guards.append(stack.enter_context(patch.object(w.direct, 'send')))
    guards.append(stack.enter_context(patch.object(w.direct, 'send_text')))
    w.capabilities = profile = DeviceCapabilities(remote_control=CapabilityStatus.PASSIVE_COMPATIBLE)
    w.remote_simulation_button.click()
    dialog = w.findChild(RemoteVerificationDialog)
    assert dialog.isVisible()
    for i in range(dialog.scenario.count()):
        dialog.scenario.setCurrentIndex(i)
        assert all('Sin comprobar' in label.text() for label in dialog.results)
        dialog.run_button.click()
        if i == 0:
            assert all('Verificado en simulación' in label.text() for label in dialog.results)
        if i == 1:
            assert 'Inconcluso' in dialog.results[0].text()
            assert 'No se simuló' in dialog.results[1].text()
        assert w.capabilities is profile
        assert not any(vars(build_device_policy(profile)).values())
    dialog.reject()
    for guard in guards:
        guard.assert_not_called()
"""
        result = subprocess.run([sys.executable, '-c', code], cwd=Path(__file__).resolve().parents[1],
                                env=dict(os.environ, QT_QPA_PLATFORM='offscreen'), timeout=30,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
