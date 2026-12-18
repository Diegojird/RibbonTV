"""Device capability detection for RibbonTV Beta 2."""

from dataclasses import dataclass
from enum import Enum


class CapabilityStatus(str, Enum):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class DeviceCapabilities:
    remote_control: CapabilityStatus = CapabilityStatus.UNKNOWN
    screenshots: CapabilityStatus = CapabilityStatus.UNKNOWN
    app_inventory: CapabilityStatus = CapabilityStatus.UNKNOWN
    package_management: CapabilityStatus = CapabilityStatus.UNKNOWN
    launcher_management: CapabilityStatus = CapabilityStatus.UNKNOWN
    performance_metrics: CapabilityStatus = CapabilityStatus.UNKNOWN


def default_capabilities() -> DeviceCapabilities:
    """Start with no unverified capabilities enabled."""
    return DeviceCapabilities()
def detect_app_inventory(adb_path: str, serial: str) -> CapabilityStatus:
    """Check whether the device can list installed packages."""
    from core.adb import run_shell

    try:
        output = run_shell(adb_path, serial, "pm list packages --user 0")
    except (RuntimeError, TimeoutError, OSError):
        return CapabilityStatus.UNKNOWN

    if any(line.startswith("package:") for line in output.splitlines()):
        return CapabilityStatus.AVAILABLE

    return CapabilityStatus.UNKNOWN
def detect_capabilities(adb_path: str, serial: str) -> DeviceCapabilities:
    """Build a conservative capability profile for a connected device."""
    return DeviceCapabilities(
        app_inventory=detect_app_inventory(adb_path, serial)
    )