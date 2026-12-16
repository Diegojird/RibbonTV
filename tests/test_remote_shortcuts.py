import unittest
from core.remote import (DEFAULT_SHORTCUTS, CATEGORIES, validate_shortcut,
    resolve_app_args, app_component, launch_app_args)
from core.devices import advertised_adb_endpoints
from core.adb import validate_args


class ShortcutTests(unittest.TestCase):
    def test_three_default_tv_packages(self):
        self.assertEqual([p for _, p in DEFAULT_SHORTCUTS], ['com.netflix.ninja',
            'com.google.android.youtube.tv', 'com.amazon.amazonvideo.livingroom'])
        for label, package in DEFAULT_SHORTCUTS:
            self.assertEqual(validate_shortcut(label, package), (label, package))

    def test_edit_validation_and_normalization(self):
        self.assertEqual(validate_shortcut('  Mi app ', ' com.example.tv '), ('Mi app', 'com.example.tv'))
        for label, package in [('', 'com.example'), ('x'*25, 'com.example'), ('X', 'com.x; id'), ('X', '$(id)'), ('X', 'a\nb'), ('X', '--user'), ('X', None)]:
            with self.subTest(package=package), self.assertRaises(ValueError):
                validate_shortcut(label, package)

    def test_resolve_and_launch_explicit_target(self):
        target = 'test-tv'
        package = 'com.netflix.ninja'
        component = package + '/.MainActivity'
        for cat in CATEGORIES:
            args = resolve_app_args(target, package, cat)
            self.assertEqual(validate_args(args), args)
            self.assertEqual(args[:3], ['-s', target, 'shell'])
            self.assertEqual(args[-2:], ['-p', package])
            self.assertEqual(app_component('priority=0\n  ' + component + '\n', package), component)
            launch = launch_app_args(target, package, component, cat)
            self.assertEqual(validate_args(launch), launch)
            self.assertEqual(launch[-2:], ['-n', component])
            self.assertIn(cat, launch)

    def test_wrong_or_missing_component_rejected(self):
        for output in ('No activity found', 'com.other/.Main', 'com.netflix.ninja/.Main; id', 'com.netflix.ninja/.Main\n; id'):
            if output.endswith('\n; id'):
                # Parser only accepts the valid component line, never the extra line.
                self.assertEqual(app_component(output, 'com.netflix.ninja'), 'com.netflix.ninja/.Main')
            else:
                self.assertIsNone(app_component(output, 'com.netflix.ninja'))
        with self.assertRaises(ValueError):
            launch_app_args('test-tv', 'com.netflix.ninja', 'com.other/.Main')

    def test_shell_safe_inner_class(self):
        component = 'com.example/.Outer$Inner'
        self.assertEqual(launch_app_args('test-tv', 'com.example', component)[-1], "'com.example/.Outer$Inner'")

    def test_local_mdns_only_connect_services(self):
        output = '''List of discovered mdns services
legacy _adb._tcp. 192.168.1.10:5555
modern _adb-tls-connect._tcp 192.168.1.11:33445
same _adb._tcp 192.168.1.10:5555
pair _adb-tls-pairing._tcp 192.168.1.12:44444
public _adb._tcp 8.8.8.8:5555
invalid _adb._tcp 192.168.1.3:99999
'''
        self.assertEqual(advertised_adb_endpoints(output), ['192.168.1.10:5555', '192.168.1.11:33445'])
        self.assertEqual(validate_args(['mdns', 'services']), ['mdns', 'services'])
