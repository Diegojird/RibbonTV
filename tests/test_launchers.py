import unittest
from core.launchers import (GOOGLE, PROJECTIVY, ORIGINAL, ALTERNATIVE, HOME, QUERY,
                            RESOLVE, canonical, components, inspect, switch, INVENTORY_COMMANDS, parse_inventory)
from core.optimizer import READ


class FakeTV:
    def __init__(self):
        self.disabled = {GOOGLE}
        self.current = ALTERNATIVE
        self.id = 'abc123456789abc'
        self.fail_after_disable = False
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
            if self.fail_after_disable:
                raise RuntimeError('simulated timeout')
        elif cmd.startswith('am start'):
            return 'Status: timeout' if self.bad_launch else 'Status: ok\n'
        elif cmd.startswith('cmd package set-home-activity'):
            self.current = ORIGINAL if GOOGLE not in self.disabled else ALTERNATIVE
            return 'Success\n'
        else:
            raise AssertionError(cmd)
        return ''


class TestLaunchers(unittest.TestCase):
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
        self.assertEqual(tv.disabled, {GOOGLE})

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

    def test_partial_failure_recovers_google(self):
        tv = FakeTV()
        state, _ = switch(tv, inspect(tv), ORIGINAL)
        tv.fail_after_disable = True
        with self.assertRaisesRegex(RuntimeError, 'recuperó'):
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
