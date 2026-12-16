import unittest
from core.dashboard_overview import OVERVIEW_READ, parse_overview


FIXTURE = """@@RESOLUTION@@
Physical size: 1920x1080
Override size: 1280x720
@@LAUNCHER@@
priority=0 preferredOrder=0
com.spocky.projengmenu/.ui.home.MainActivity
@@APPS@@
package:com.android.a
package:com.spocky.projengmenu
package:com.android.a
@@DISABLED@@
package:com.android.a
@@ANIMATIONS@@
window_animation_scale=0.50
transition_animation_scale=0
animator_duration_scale=1.0
@@END_OVERVIEW@@
"""


class DashboardOverviewTests(unittest.TestCase):
    def test_actual_overview_and_distinct_apps(self):
        overview = parse_overview(FIXTURE)
        self.assertEqual(overview.resolution, '1280 × 720')
        self.assertEqual(overview.launcher, 'Projectivy')
        self.assertEqual(overview.installed, 2)
        self.assertEqual(overview.disabled, 1)
        self.assertEqual(overview.animations, ('0.5×', '0×', '1×'))

    def test_empty_disabled_is_real_zero_only_with_valid_inventory(self):
        text = FIXTURE.replace('@@DISABLED@@\npackage:com.android.a','@@DISABLED@@')
        self.assertEqual(parse_overview(text).disabled, 0)
        text = text.replace('package:com.android.a\npackage:com.spocky.projengmenu\npackage:com.android.a\n','')
        self.assertIsNone(parse_overview(text).disabled)
        self.assertIsNone(parse_overview(text).installed)

    def test_nonstandard_launcher_displayed_without_assumptions(self):
        text = FIXTURE.replace('com.spocky.projengmenu/.ui.home.MainActivity','com.example.home/.Home')
        self.assertEqual(parse_overview(text).launcher, 'com.example.home')
        text = text.replace('com.example.home/.Home', 'No activity found')
        self.assertIsNone(parse_overview(text).launcher)

    def test_unknown_or_null_scales_not_guessed(self):
        text = FIXTURE.replace('window_animation_scale=0.50','window_animation_scale=null').replace(
            'transition_animation_scale=0','transition_animation_scale=garbage')
        self.assertEqual(parse_overview(text).animations, (None, None, '1×'))

    def test_inconsistent_inventory_rejected(self):
        text = FIXTURE.replace('@@DISABLED@@\npackage:com.android.a','@@DISABLED@@\npackage:com.missing')
        self.assertIsNone(parse_overview(text).disabled)

    def test_truncated_or_duplicate_sections(self):
        for text in (FIXTURE.replace('@@END_OVERVIEW@@',''), FIXTURE.replace('@@LAUNCHER@@','@@RESOLUTION@@')):
            with self.assertRaises(ValueError):
                parse_overview(text)

    def test_command_read_only(self):
        for bad in ('settings put', 'settings delete', 'pm disable', 'pm enable', 'am start'):
            self.assertNotIn(bad, OVERVIEW_READ)
        self.assertIn('pm list packages -d --user 0', OVERVIEW_READ)
