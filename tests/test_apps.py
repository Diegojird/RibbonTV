import unittest
from core.apps import (Package, parse_inventory, action_args, confirmed_args,
                       action_result, SYSTEM_MEDIA, INVENTORY)


def inventory(disabled=False, extra_home=''):
    return ('@@USER@@\npackage:com.example.player\n'
            '@@SYSTEM@@\npackage:android\npackage:com.netflix.ninja\n'
            'package:com.google.android.tvlauncher\npackage:com.tcl.settings\n'
            '@@DISABLED@@\n' + ('package:com.netflix.ninja\n' if disabled else '') +
            '@@HOME@@\ncom.google.android.tvlauncher/.MainActivity\n' + extra_home)


class AppPolicyTests(unittest.TestCase):
    def test_verified_stop_requires_flag_and_process_check(self):
        pkg = Package('org.player', False, False, False)
        proof = 'User 0: ceDataInode=123 installed=true stopped=true\n@@PROCESSES@@\nNAME\nsystem_server\n'
        self.assertTrue(action_result([pkg], pkg.name, 'stop', proof)[1])
        for bad in ('', proof.replace('true', 'false'), proof+'org.player:media', proof+'org.player', proof.split('@@')[0]):
            self.assertFalse(action_result([pkg], pkg.name, 'stop', bad)[1])

    def test_media_allowlist_and_state(self):
        for name in SYSTEM_MEDIA:
            active = Package(name, True, False, False)
            disabled = Package(name, True, True, False)
            self.assertEqual(active.scope, 'media')
            self.assertEqual(action_args('tv', active, 'stop')[-2:], ['0', name])
            self.assertEqual(action_args('tv', active, 'disable')[-4:], ['disable-user', '--user', '0', name])
            self.assertEqual(action_args('tv', disabled, 'enable')[-4:], ['enable', '--user', '0', name])
            for pkg, action in ((active,'uninstall'), (disabled,'uninstall'), (active,'enable'), (disabled,'disable')):
                with self.assertRaises(ValueError):
                    action_args('tv', pkg, action)

    def test_essential_unknown_and_home_are_read_only(self):
        for p in (Package('com.tcl.settings', False, False, False),
                  Package('com.android.systemui', False, False, False),
                  Package('com.google.android.tvlauncher', False, False, False),
                  Package('com.example.system', True, False, False),
                  Package('com.netflix.ninja', True, False, True),
                  Package('com.spocky.projengmenu', False, True, False)):
            self.assertFalse(p.editable)
            for action in ('stop','enable','disable','uninstall'):
                with self.assertRaises(ValueError):
                    action_args('tv',p,action)

    def test_preflight_blocks_changed_target(self):
        packages = parse_inventory(inventory())
        baseline = next(p for p in packages if p.name == 'com.netflix.ninja')
        self.assertIn('--query-flags 512', INVENTORY)
        self.assertEqual(confirmed_args('tv', baseline, packages, 'disable')[-1], baseline.name)
        for stale in (parse_inventory(inventory(True)), parse_inventory(inventory(extra_home='com.netflix.ninja/.Home\n')), []):
            with self.assertRaises(ValueError):
                confirmed_args('tv', baseline, stale, 'disable')

    def test_verification_and_user_app(self):
        current = parse_inventory(inventory())
        user = next(p for p in current if p.name == 'com.example.player')
        self.assertIn('uninstall', user.permissions)
        self.assertTrue(action_result(parse_inventory(inventory(True)), 'com.netflix.ninja', 'disable')[1])
        self.assertFalse(action_result(current, 'com.netflix.ninja', 'disable')[1])
        self.assertFalse(action_result(current, user.name, 'uninstall')[1])
        self.assertTrue(action_result([], user.name, 'uninstall')[1])

    def test_malformed_inventory_rejected(self):
        for data in ('', inventory().replace('@@HOME@@','@@USER@@'), inventory().replace('com.google.android.tvlauncher/.MainActivity','Error: unable to query')):
            with self.assertRaises(ValueError):
                parse_inventory(data)

    def test_inventory_conflicts_are_rejected(self):
        for bad in (inventory().replace('com.example.player', 'android'),
                    inventory().replace('@@DISABLED@@', '@@DISABLED@@\npackage:com.missing')):
            with self.assertRaises(ValueError):
                parse_inventory(bad)

    def test_policy_and_package_protection_are_independent(self):
        from core.apps import policy_confirmed_args
        from core.capabilities import CapabilityStatus, DeviceCapabilities
        from core.device_policy import build_device_policy

        available = CapabilityStatus.AVAILABLE
        readonly = build_device_policy(DeviceCapabilities(app_inventory=available))
        self.assertFalse(readonly.allow_launcher_changes)
        user = Package('com.example.player', False, False, False)
        with self.assertRaises(ValueError):
            policy_confirmed_args('tv', user, [user], 'stop', readonly)
        missing = build_device_policy(DeviceCapabilities(package_management=available))
        self.assertFalse(missing.allow_package_changes)
        policy = build_device_policy(DeviceCapabilities(app_inventory=available, package_management=available))
        self.assertFalse(policy.allow_launcher_changes)
        with self.assertRaises(ValueError):
            policy_confirmed_args('tv', user, [user], 'stop', policy)
        from core.device_policy import DevicePolicy
        policy = DevicePolicy(allow_package_changes=True, identity='a'*64, actions=frozenset({'stop'}))
        self.assertEqual(policy_confirmed_args('tv', user, [user], 'stop', policy)[-1], user.name)
        for critical in (Package('com.android.systemui', False, False, False),
                         Package('com.example.home', False, False, True)):
            with self.assertRaises(ValueError):
                policy_confirmed_args('tv', critical, [critical], 'stop', policy)
