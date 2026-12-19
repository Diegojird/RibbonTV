"""Device capability detection for RibbonTV Beta 2."""

from dataclasses import dataclass, replace
from enum import Enum

from core.apps import PACKAGE, parse_inventory
from core.metrics import parse_snapshot


class CapabilityStatus(str, Enum):
    AVAILABLE = "available"
    PASSIVE_COMPATIBLE = "passive_compatible"
    UNAVAILABLE = "unavailable"
    POSSIBLY_PROTECTED = "possibly_protected"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class DeviceCapabilities:
    remote_control: CapabilityStatus = CapabilityStatus.UNKNOWN
    screenshots: CapabilityStatus = CapabilityStatus.UNKNOWN
    app_inventory: CapabilityStatus = CapabilityStatus.UNKNOWN
    # AVAILABLE for management means verified permission, never presence in pm help.
    package_management: CapabilityStatus = CapabilityStatus.UNKNOWN
    launcher_management: CapabilityStatus = CapabilityStatus.UNKNOWN
    performance_metrics: CapabilityStatus = CapabilityStatus.UNKNOWN
    fast_remote: CapabilityStatus = CapabilityStatus.UNKNOWN


def default_capabilities() -> DeviceCapabilities:
    """Start with no unverified capabilities enabled."""
    return DeviceCapabilities()


def detect_app_inventory(adb_path: str, serial: str) -> CapabilityStatus:
    """Check whether the device can list installed packages."""
    from core.adb import run_shell

    try:
        output = run_shell(adb_path, serial, "pm list packages --user 0")
    except (RuntimeError, ValueError, OSError):
        return CapabilityStatus.UNKNOWN

    lines = [line.strip() for line in output.splitlines() if line.strip()]
    if lines and all(line.startswith("package:") and PACKAGE.fullmatch(line[8:]) for line in lines):
        return CapabilityStatus.AVAILABLE

    return CapabilityStatus.UNKNOWN


def detect_capabilities(adb_path: str, serial: str) -> DeviceCapabilities:
    """Build a conservative capability profile for a connected device."""
    return DeviceCapabilities(
        app_inventory=detect_app_inventory(adb_path, serial)
    )


def detect_inventory_capabilities(output: str, profile: DeviceCapabilities):
    """Reuse the asynchronous user-0 inventory without another ADB call."""
    packages = parse_inventory(output)
    return packages, replace(profile, app_inventory=CapabilityStatus.AVAILABLE)

def detect_performance_metrics(output: str):
    """Classify a completed read. Transport failures remain unknown in the caller."""
    try:
        return CapabilityStatus.AVAILABLE, parse_snapshot(output)
    except (KeyError, IndexError, ValueError, StopIteration):
        return CapabilityStatus.UNAVAILABLE, None
