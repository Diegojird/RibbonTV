"""Tests for RibbonTV device capability detection."""

import unittest
from unittest.mock import patch

from core.capabilities import (
    CapabilityStatus,
    default_capabilities,
    detect_app_inventory,
    detect_capabilities,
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


if __name__ == "__main__":
    unittest.main()