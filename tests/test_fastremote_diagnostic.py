import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from core.capabilities import CapabilityStatus as Status
from core.fastremote_diagnostic import authentication_reference, authentication_summary, diagnose_fastremote
from core.remote_capabilities import RemoteEvidence
from core.native_remote import credential_locations


TV = '192.168.1.21:5555'
ACTIVE = RemoteEvidence(native_enabled=True, native_running=True, native_version='7.1')


class PassiveFastRemoteTests(TestCase):
    def test_missing_client_and_no_creation(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, LOCALAPPDATA=tmp), patch(
                'core.fastremote_diagnostic.find_spec', return_value=None):
            status, message = diagnose_fastremote(TV, ACTIVE)
            self.assertIs(status, Status.UNAVAILABLE)
            self.assertIn('Falta androidtvremote2', message)
            self.assertFalse(list(Path(tmp).iterdir()))

    @patch('core.fastremote_diagnostic.find_spec', return_value=object())
    def test_file_presence_is_not_authentication(self, _):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, LOCALAPPDATA=tmp):
            cert, key = credential_locations('192.168.1.21')
            cert.parent.mkdir(parents=True)
            cert.touch()
            self.assertIn('incompletas', diagnose_fastremote(TV, ACTIVE)[1])
            key.touch()
            with patch.object(Path, 'open', side_effect=AssertionError('credential read')):
                status, summary = diagnose_fastremote(TV, ACTIVE)
                self.assertIs(status, Status.PASSIVE_COMPATIBLE)
                self.assertIn('Certificado y clave presentes', summary)
                self.assertIn('Sin archivos', diagnose_fastremote('192.168.1.22:5555', ACTIVE)[1])

    @patch('core.fastremote_diagnostic.find_spec', return_value=object())
    def test_unknown_disabled_and_non_network_targets(self, _):
        self.assertIs(diagnose_fastremote(TV, RemoteEvidence())[0], Status.UNKNOWN)
        self.assertIs(diagnose_fastremote(TV, RemoteEvidence(native_enabled=True))[0], Status.UNKNOWN)
        self.assertIs(diagnose_fastremote(TV, RemoteEvidence(native_disabled=True))[0], Status.UNAVAILABLE)
        self.assertIs(diagnose_fastremote('usb', ACTIVE)[0], Status.UNAVAILABLE)

    def test_history_bound_to_device_build_and_credentials(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, LOCALAPPDATA=tmp):
            evidence = RemoteEvidence(identity='a' * 64)
            cert, key = credential_locations('192.168.1.21')
            self.assertIsNone(authentication_reference(TV, evidence))
            self.assertFalse(cert.parent.exists())
            cert.parent.mkdir(parents=True)
            cert.write_bytes(b'fixture certificate')
            key.write_bytes(b'fixture')
            with patch.object(Path, 'read_bytes', autospec=True, return_value=b'fixture certificate') as reader:
                ref = authentication_reference(TV, evidence)
                reader.assert_called_once_with(cert)
            self.assertTrue(ref)
            self.assertEqual(ref, authentication_reference(TV, evidence))
            self.assertIsNone(authentication_reference(TV, RemoteEvidence()))
            self.assertNotEqual(ref, authentication_reference(TV, RemoteEvidence(identity='b' * 64)))
            cert.write_bytes(b'replaced certificate')
            self.assertNotEqual(ref, authentication_reference(TV, evidence))
            cert.write_bytes(b'fixture certificate')
            key.write_bytes(b'replaced fixture')
            self.assertNotEqual(ref, authentication_reference(TV, evidence))
            key.unlink()
            self.assertIsNone(authentication_reference(TV, evidence))

    def test_prior_authentication_does_not_imply_live_session_or_keys(self):
        self.assertIn('prueba anterior', authentication_summary(True, 'paused'))
        self.assertIn('sin verificar', authentication_summary(False, 'paused'))
        self.assertIn('requiere vinculación', authentication_summary(True, 'unpaired'))
        for state in ('ready', 'paused', 'unpaired', 'error', 'connecting', None):
            message = authentication_summary(True, state)
            self.assertEqual('conectada' in message, state == 'ready')
            self.assertIn('Pulsaciones sin verificar', message)

    def test_native_history_is_independent_and_excludes_input(self):
        from core.remote import KEYS
        from core.remote_capabilities import NATIVE_KEY_CONTEXT
        self.assertEqual(set(NATIVE_KEY_CONTEXT), set(KEYS) - {'input'})
        self.assertEqual(len(NATIVE_KEY_CONTEXT), 25)
        self.assertIn('vista previa', NATIVE_KEY_CONTEXT['forward'])
        self.assertIn('25 de 26', authentication_summary(True, 'paused', True))
        self.assertNotIn('25 de 26', authentication_summary(False, 'ready', True))
        self.assertNotIn('25 de 26', authentication_summary(True, 'unpaired', True))
