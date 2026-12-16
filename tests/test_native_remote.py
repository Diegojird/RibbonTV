import asyncio
import unittest
from pathlib import Path
from core.native_remote import NativeSession, native_host, normalize_code


class InvalidAuth(Exception):
    pass


class FakeRemote:
    def __init__(self, name, cert, key, host, generated=False, unauthorized=False):
        self.name, self.host = name, host
        self.generated, self.unauthorized = generated, unauthorized
        self.keys = []
        self.closed = False
        self.paired = []
        self.callback = None
        self.monitor_count = 0
        self.monitoring = False

    async def async_generate_cert_if_missing(self):
        return self.generated

    async def async_start_pairing(self):
        self.paired.append("start")

    async def async_finish_pairing(self, code):
        self.paired.append(code)
        self.unauthorized = False

    async def async_connect(self):
        if self.unauthorized:
            raise InvalidAuth()

    def add_is_available_updated_callback(self, callback):
        self.callback = callback

    def keep_reconnecting(self):
        self.monitor_count += 1
        self.monitoring = True

    def observed_availability(self, available):
        # Mirrors the library: the callback is useful only while its connection
        # supervisor is active, not merely after registration.
        if self.monitoring and self.callback:
            self.callback(available)

    def send_key_command(self, key):
        if self.closed:
            raise RuntimeError("closed")
        self.keys.append(key)

    def disconnect(self):
        self.monitoring = False
        self.closed = True


class NativeTargetTests(unittest.TestCase):
    def test_only_local_ip_adb_serials(self):
        self.assertEqual(native_host("192.168.0.137:5555"), "192.168.0.137")
        self.assertEqual(native_host("10.0.1.2:12345"), "10.0.1.2")
        for serial in ("USB-123", "8.8.8.8:5555", "", None, "192.168.0.1:-1", "192.168.0.1:65536"):
            self.assertIsNone(native_host(serial))

    def test_pairing_code(self):
        self.assertEqual(normalize_code("  a123bc "), "A123BC")
        for code in ("12345", "1234567", "ZZZZZZ"):
            with self.assertRaises(ValueError):
                normalize_code(code)


class NativeSessionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.remotes, self.states, self.feedback = [], [], []
        self.generated = self.unauthorized = False
        def factory(*args):
            r = FakeRemote(*args, generated=self.generated, unauthorized=self.unauthorized)
            self.remotes.append(r)
            return r
        self.session = NativeSession(lambda *a: self.states.append(a), lambda *a: self.feedback.append(a),
                                     backend=lambda: (factory, InvalidAuth),
                                     credentials=lambda host: (Path("client.pem"), Path("private.pem")))

    async def wait_state(self, expected):
        for _ in range(100):
            if self.session.state == expected:
                return
            await asyncio.sleep(0.001)
        self.fail(f"Expected {expected}, got {self.states}")

    async def asyncTearDown(self):
        self.session.close()
        await asyncio.sleep(0)

    async def test_persistent_direct_burst_without_adb(self):
        self.session.select("192.168.0.137")
        await self.wait_state("ready")
        for _ in range(15):
            self.assertTrue(self.session.send("right", "Right"))
        self.assertEqual(self.remotes[0].keys, ["KEYCODE_DPAD_RIGHT"] * 15)
        self.assertEqual(len(self.remotes), 1)
        self.assertFalse(self.session.send("unknown", "Unknown"))

    async def test_library_supervisor_starts_and_observes_connection(self):
        self.session.select("192.168.0.137")
        await self.wait_state("ready")
        remote = self.remotes[0]
        self.assertEqual(remote.monitor_count, 1)
        remote.observed_availability(False)
        self.assertEqual(self.session.state, "error")
        self.assertFalse(self.session.send("down", "Down"))
        remote.observed_availability(True)
        self.assertEqual(self.session.state, "ready")
        self.assertEqual(remote.keys, [])
        self.session.close()
        self.assertFalse(remote.monitoring)

    async def test_pairing_reuses_credentials_and_requires_code(self):
        self.generated = True
        self.session.select("192.168.0.137")
        await self.wait_state("unpaired")
        self.assertFalse(self.session.send("up", "UP"))
        self.generated = False
        self.session.start(pair=True)
        await self.wait_state("pairing")
        self.session.submit_pin("bad")
        self.assertEqual(self.session.state, "pairing")
        self.session.submit_pin("a1b2c3")
        await self.wait_state("ready")
        self.assertEqual(self.remotes[-1].paired, ["start", "A1B2C3"])
        self.assertTrue(self.session.send("vol_up", "Vol +"))

    async def test_unauthorized_cert_requires_new_pairing(self):
        self.unauthorized = True
        self.session.select("192.168.0.137")
        await self.wait_state("unpaired")
        self.assertTrue(self.remotes[0].closed)
        self.assertFalse(self.session.send("ok", "OK"))

    async def test_target_change_discards_old_session(self):
        self.session.select("192.168.0.137")
        await self.wait_state("ready")
        original = self.remotes[0]
        self.session.select("192.168.0.138")
        await self.wait_state("ready")
        original.callback(False)
        self.assertEqual(self.session.state, "ready")
        self.assertTrue(original.closed)
        self.assertTrue(self.session.send("left", "Left"))
        self.assertEqual(original.keys, [])
        self.assertEqual(self.remotes[-1].keys, ["KEYCODE_DPAD_LEFT"])

    async def test_disconnect_no_key_replay(self):
        self.session.select("192.168.0.137")
        await self.wait_state("ready")
        self.session.send("up", "Up")
        self.remotes[0].callback(False)
        self.assertFalse(self.session.send("down", "Down"))
        self.session.start()
        await self.wait_state("ready")
        self.assertEqual(self.remotes[-1].keys, [])
        self.assertTrue(self.remotes[0].closed)

    async def test_missing_dependency(self):
        def missing():
            raise ImportError()
        self.session.backend = missing
        self.session.select("192.168.0.137")
        await self.wait_state("missing")
        self.assertFalse(self.session.send("up", "Up"))

    async def test_cancel_pin_and_switch(self):
        self.session.select("192.168.0.137")
        await self.wait_state("ready")
        self.session.start(pair=True)
        await self.wait_state("pairing")
        self.session.select("192.168.0.138")
        await self.wait_state("ready")
        self.session.submit_pin("AABBCC")
        self.assertEqual(self.remotes[-1].paired, [])
        self.assertTrue(self.remotes[-2].closed)


if __name__ == "__main__":
    unittest.main()
