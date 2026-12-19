import unittest
import os
import tempfile
from unittest.mock import patch
from core.launchers import GOOGLE_READ, ROLE_READ, DISABLE_GOOGLE, can_restore
from core.launchers import (GOOGLE, PROJECTIVY, ORIGINAL, ALTERNATIVE, HOME, QUERY,
                            RESOLVE, canonical, components, inspect, switch, INVENTORY_COMMANDS, parse_inventory)
from core.optimizer import READ


class FakeTV:
    def __init__(self):
        self.disabled = {GOOGLE}
        self.current = ALTERNATIVE
        self.id = 'abc123456789abc'
        self.refuse_home = False
        self.bad_launch = False
        self.writes = []

    def __call__(self, cmd):
        if cmd == 'am get-current-user':
            return '0\n'
        if cmd == READ:
            return ('fingerprint=test/fingerprint\nandroid_id=' + self.id + '\nserial=\nboot_serial=\n'
                    'window_animation_scale=0.5\ntransition_animation_scale=0.5\nanimator_duration_scale=0.5\n'
                    '@@MEM@@\nMemTotal: 2097152 kB\nMemAvailable: 500000 kB\nSwapTotal: 600000 kB\nSwapFree: 50000 kB\n')
        if cmd == 'pm list packages --user 0':
            return f'package:{GOOGLE}\npackage:{PROJECTIVY}\n'
        if cmd == 'pm list packages -d --user 0':
            return ''.join(f'package:{p}\n' for p in self.disabled)
        if cmd == QUERY:
            return '\n'.join(x for x in (ORIGINAL, ALTERNATIVE) if x.split('/')[0] not in self.disabled)
        if cmd == RESOLVE:
            return self.current + '\n'
        self.writes.append(cmd)
        if cmd.startswith('pm enable'):
            self.disabled.discard(GOOGLE)
            self.current = ORIGINAL
        elif cmd.startswith('pm disable-user'):
            self.disabled.add(GOOGLE)
            self.current = ALTERNATIVE
            raise AssertionError("Nunca desactivar HOME")
        elif cmd.startswith('am start'):
            return 'Status: timeout' if self.bad_launch else 'Status: ok\n'
        elif cmd.startswith('cmd package set-home-activity'):
            if not self.refuse_home:
                self.current = cmd.split()[-1]
            return 'Success\n'
        else:
            raise AssertionError(cmd)
        return ''


class PriorityTV(FakeTV):
    role = PROJECTIVY

    def __call__(self, cmd):
        if cmd == GOOGLE_READ:
            mode = 3 if GOOGLE in self.disabled else 1
            return f'User 0: ceDataInode=11 installed=true enabled={mode}'
        if cmd == ROLE_READ:
            return 'name=android.app.role.HOME\n holders=' + self.role
        if cmd == DISABLE_GOOGLE:
            self.writes.append(cmd)
            self.disabled.add(GOOGLE)
            self.current = ALTERNATIVE
            return 'disabled-user'
        if cmd.startswith('cmd package set-home-activity'):
            self.writes.append(cmd)
            if not self.refuse_home:
                self.role = cmd.split()[-1].split('/')[0]
            return 'Success'
        return super().__call__(cmd)


class TestLaunchers(unittest.TestCase):
    def test_priority_restoration(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, LOCALAPPDATA=root):
            tv = PriorityTV()
            with self.assertRaises(ValueError):
                switch(tv, inspect(tv), ALTERNATIVE, backed=True, restore=True)
            self.assertFalse(tv.writes)
            google, _ = switch(tv, inspect(tv), ORIGINAL, backed=True)
            self.assertTrue(can_restore(google.identity))
            self.assertFalse(can_restore('a'*64))
            tv.refuse_home = True
            with self.assertRaises(RuntimeError):
                switch(tv, google, ALTERNATIVE, backed=True, restore=True)
            self.assertNotIn(DISABLE_GOOGLE, tv.writes)
            tv.refuse_home = False
            result, _ = switch(tv, google, ALTERNATIVE, backed=True, restore=True)
            self.assertEqual(result.current, canonical(ALTERNATIVE))
            self.assertEqual(result.disabled, {GOOGLE})
            self.assertFalse(can_restore(result.identity))

    def test_resume_interrupted_restore(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, LOCALAPPDATA=root):
            tv = PriorityTV()
            switch(tv, inspect(tv), ORIGINAL, backed=True)
            tv.current, tv.role = ALTERNATIVE, PROJECTIVY
            final, _ = switch(tv, inspect(tv), ALTERNATIVE, backed=True, restore=True)
            self.assertIn(GOOGLE, final.disabled)
            self.assertFalse(can_restore(final.identity))

    def test_real_indented_home_output(self):
        text = ('4 activities found:\n  Activity #0:\n    priority=2\n'
                '    ' + ORIGINAL + '\r\n  Activity #1:\n    ' + ALTERNATIVE + '\n')
        self.assertEqual(components(text), (canonical(ORIGINAL), canonical(ALTERNATIVE)))

    def test_batched_inventory(self):
        tv = FakeTV()
        text = ''.join(f'@@RIBBON_{i}@@\n{tv(cmd)}\n' for i, cmd in enumerate(INVENTORY_COMMANDS)) + '@@RIBBON_END@@\n'
        self.assertEqual(parse_inventory(text), inspect(tv))
        self.assertFalse(tv.writes)
        with self.assertRaises(ValueError):
            parse_inventory(text.replace('@@RIBBON_END@@', ''))
        with self.assertRaises(ValueError):
            parse_inventory(text.replace('@@RIBBON_4@@', '@@RIBBON_4@@\nError: test'))

    def test_inventory_and_switch_both_ways(self):
        tv = FakeTV()
        state = inspect(tv)
        self.assertEqual(state.current, canonical(ALTERNATIVE))
        self.assertFalse(tv.writes)
        state, _ = switch(tv, state, ORIGINAL)
        self.assertEqual(state.current, canonical(ORIGINAL))
        state, _ = switch(tv, state, ALTERNATIVE)
        self.assertEqual(state.current, canonical(ALTERNATIVE))
        self.assertFalse(tv.disabled)

    def test_identity_changed_no_writes(self):
        tv = FakeTV()
        state = inspect(tv)
        tv.id = 'abcdef1234567890'
        with self.assertRaises(RuntimeError):
            switch(tv, state, ORIGINAL)
        self.assertFalse(tv.writes)

    def test_failed_launch_never_disables_google(self):
        tv = FakeTV()
        state, _ = switch(tv, inspect(tv), ORIGINAL)
        tv.bad_launch = True
        with self.assertRaises(RuntimeError):
            switch(tv, state, ALTERNATIVE)
        self.assertFalse(tv.disabled)

    def test_unchanged_home_does_not_disable_google(self):
        tv = FakeTV()
        state, _ = switch(tv, inspect(tv), ORIGINAL)
        tv.refuse_home = True
        with self.assertRaisesRegex(RuntimeError, 'No se pudo verificar'):
            switch(tv, state, ALTERNATIVE)
        self.assertEqual(tv.current, ORIGINAL)
        self.assertFalse(tv.disabled)

    def test_no_arbitrary_target(self):
        tv = FakeTV()
        with self.assertRaises(ValueError):
            switch(tv, inspect(tv), 'other/.Home')
        self.assertFalse(tv.writes)

if __name__ == '__main__':
    unittest.main()
