import unittest
from core.device_policy import split_policy, require_permission, PERMISSION_READ


def probe(build='Sony/BRAVIA/simulated', sdk=31):
    return f"""@@AUTH_DEVICE@@
2000
0
{build}
abcdef1234567890
{sdk}
@@AUTH_TV@@
feature:android.software.leanback
@@AUTH_USERS@@
UserInfo{{0:owner}}
Effective restrictions:
none
@@AUTH_ADMIN@@
Enabled Device Admins (User 0, provisioningState: 0):
mUserControlDisabledPackages=[]
@@AUTH_GRANTS@@
userId=2000
android.permission.FORCE_STOP_PACKAGES: granted=true
android.permission.CHANGE_COMPONENT_ENABLED_STATE: granted=true
android.permission.DELETE_PACKAGES: granted=true
android.permission.WRITE_SECURE_SETTINGS: granted=true
android.permission.WRITE_SETTINGS: granted=true
android.permission.SET_ANIMATION_SCALE: granted=true
android.permission.MANAGE_ROLE_HOLDERS: granted=true
android.permission.SET_PREFERRED_APPLICATIONS: granted=true
android.permission.CLEAR_APP_CACHE: granted=true
android.permission.DELETE_CACHE_FILES: granted=true
@@AUTH_SERVICES@@
org.keyboard/.IME
org.keyboard/.IME;42:org.other/.IME
org.reader/.Read
org.vpn
@@AUTH_VERBS@@
enable
disable-user
uninstall
force-stop
set-home-activity
trim-caches
@@AUTH_ROLE@@
Service role: found
@@AUTH_OPS@@
No operations.
Default mode: default
@@AUTH_STORAGE@@
packageName=com.android.tv.settings
enabled=true exported=true
@@AUTH_END@@
"""


class ManagementTests(unittest.TestCase):
    def test_synthetic_models(self):
        full = split_policy(probe())[1]
        self.assertEqual(full.actions, {'stop','enable','disable','uninstall','profile','cache','storage','launcher'})
        partial = probe('Xiaomi/MiBox/simulated', 30).replace('DELETE_PACKAGES: granted=true','DELETE_PACKAGES: granted=false').replace('Service role: found','').replace('Default mode: default','WRITE_SETTINGS: ignore')
        policy = split_policy(partial)[1]
        self.assertEqual(policy.actions, {'enable','disable','stop','cache','storage'})
        self.assertNotEqual(full.identity, policy.identity)
        self.assertFalse(split_policy(probe('NVIDIA/SHIELD/simulated', 28))[1].actions)

    def test_fail_closed(self):
        for key in ('@@AUTH_END@@', '2000','UserInfo{0:', 'none', 'userId=', 'feature:', 'abcdef', 'mUserControlDisabledPackages=[]'):
            with self.subTest(key=key):
                self.assertFalse(split_policy(probe().replace(key, 'unknown'))[1].actions)
        self.assertFalse(split_policy(probe().replace('granted=true','granted=false'))[1].allow_package_changes)

    def test_recheck(self):
        identity = split_policy(probe())[1].identity
        for output in (probe('another/device'), probe().replace('WRITE_SECURE_SETTINGS','MISSING'), ''):
            calls = []
            with self.assertRaises(RuntimeError):
                require_permission(lambda cmd: calls.append(cmd) or output, identity, 'profile')
            self.assertEqual(calls, [PERMISSION_READ])

    def test_sensitive_services(self):
        from core.apps import Package, policy_confirmed_args
        policy = split_policy(probe())[1]
        for name in ('org.keyboard', 'org.other', 'org.reader', 'org.vpn'):
            item = Package(name, False, False, False)
            with self.assertRaises(ValueError):
                policy_confirmed_args('tv', item, [item], 'uninstall', policy)
        self.assertFalse(split_policy(probe().replace('org.vpn',''))[1].allow_package_changes)

    def test_duplicate_or_contradictory_evidence(self):
        text = probe().replace('@@AUTH_VERBS@@', 'android.permission.DELETE_PACKAGES: granted=false\n@@AUTH_VERBS@@')
        self.assertFalse(split_policy(text)[1].permits('uninstall'))
        self.assertFalse(split_policy(probe()+probe())[1].actions)
        self.assertFalse(split_policy(probe().replace('none','no_control_apps'))[1].actions)

    def test_storage_requires_exported_activity(self):
        for response in ('exported=false', 'exported=true permission=vendor.SECRET'):
            self.assertFalse(split_policy(probe().replace('exported=true', response))[1].permits('storage'))

    def test_history_is_scoped_and_never_grants_permission(self):
        import os, tempfile
        from unittest.mock import patch
        from core.device_policy import record_observation, observation_hint
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, LOCALAPPDATA=root):
            policy = split_policy(probe().replace('FORCE_STOP_PACKAGES', 'MISSING'))[1]
            self.assertTrue(record_observation(policy.identity, 'stop', 'org.player'))
            self.assertIn('anteriormente', observation_hint(policy.identity, 'stop', 'org.player'))
            for args in [(policy.identity,'stop','org.other'),('a'*64,'stop','org.player'),
                         (policy.identity,'disable','org.player')]:
                self.assertNotIn('anteriormente', observation_hint(*args))
            self.assertFalse(split_policy(probe().replace('FORCE_STOP_PACKAGES', 'MISSING'))[1].permits('stop'))
