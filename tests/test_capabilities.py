"""Tests for RibbonTV device capability detection."""

import unittest
from unittest.mock import patch

from core.capabilities import (
    CapabilityStatus,
    default_capabilities,
    detect_app_inventory,
    detect_capabilities,
    detect_performance_metrics,
)


class CapabilityTests(unittest.TestCase):

    def test_default_capabilities_are_unknown(self):
        capabilities = default_capabilities()

        self.assertTrue(
            all(
                value == CapabilityStatus.UNKNOWN
                for value in vars(capabilities).values()
            )
        )

    @patch("core.adb.run_shell")
    def test_inventory_available(self, mock_shell):
        mock_shell.return_value = (
            "package:com.netflix.ninja\n"
            "package:com.google.android.youtube.tv\n"
        )

        result = detect_app_inventory("adb", "device123")

        self.assertEqual(result, CapabilityStatus.AVAILABLE)

    @patch("core.adb.run_shell")
    def test_inventory_unknown_on_adb_error(self, mock_shell):
        mock_shell.side_effect = RuntimeError("Device offline")

        result = detect_app_inventory("adb", "device123")

        self.assertEqual(result, CapabilityStatus.UNKNOWN)

    @patch("core.adb.run_shell")
    def test_inventory_unknown_on_empty_response(self, mock_shell):
        mock_shell.return_value = ""

        result = detect_app_inventory("adb", "device123")

        self.assertEqual(result, CapabilityStatus.UNKNOWN)

    @patch("core.adb.run_shell")
    def test_profile_does_not_enable_unverified_actions(self, mock_shell):
        mock_shell.return_value = "package:com.example.app"

        capabilities = detect_capabilities("adb", "device123")

        self.assertEqual(
            capabilities.app_inventory,
            CapabilityStatus.AVAILABLE
        )

        self.assertEqual(
            capabilities.package_management,
            CapabilityStatus.UNKNOWN
        )

        self.assertEqual(
            capabilities.launcher_management,
            CapabilityStatus.UNKNOWN
        )

    @patch("core.adb.run_shell")
    def test_command_help_and_partial_errors_are_not_inventory(self, shell):
        for output in ("pm disable-user PACKAGE", "package:", "package:com.ok\nPermission denied"):
            shell.return_value = output
            self.assertEqual(detect_capabilities("adb", "tv"), default_capabilities())
            shell.assert_called_once_with("adb", "tv", "pm list packages --user 0")
            shell.reset_mock()


    def test_metrics_require_consistent_cpu_memory_and_storage(self):
        valid = ('@@CPU@@\ncpu 10 0 30 60\n@@RAM@@\nMemTotal: 1024 kB\n'
                 'MemAvailable: 512 kB\n@@DISK@@\n/data 4096 1024 3072 25% /data')
        status, data = detect_performance_metrics(valid)
        self.assertIs(status, CapabilityStatus.AVAILABLE)
        self.assertEqual(data.cpu, (100, 60))
        for output in ('', valid.replace('512', '2048'), valid.replace('3072', '-1'),
                       valid.replace('cpu ', 'cpu0 '), valid + '\n@@CPU@@\ncpu 1 2 3 4'):
            self.assertEqual(detect_performance_metrics(output), (CapabilityStatus.UNAVAILABLE, None))


if __name__ == "__main__":
    unittest.main()