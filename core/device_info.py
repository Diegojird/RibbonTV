"""Device identification for Android TV and Google TV."""

from dataclasses import dataclass
from core.adb import run_shell


def detect_device_type(characteristics: str) -> str:
    """Classify the device using Android build characteristics."""
    features = {
        feature.strip().lower()
        for feature in characteristics.split(",")
    }

    if "tv" in features:
        return "TV"

    return "Desconocido"


@dataclass(frozen=True)
class DeviceInfo:
    serial: str
    manufacturer: str
    model: str
    android_version: str
    api_level: str
    device_name: str
    device_type: str


def get_device_info(adb_path: str, serial: str) -> DeviceInfo:
    """Read basic information from an authorized Android device."""

    def prop(name: str) -> str:
        return run_shell(
            adb_path,
            serial,
            f"getprop {name}"
        ).strip() or "Desconocido"

    characteristics = prop("ro.build.characteristics")

    return DeviceInfo(
        serial=serial,
        manufacturer=prop("ro.product.manufacturer"),
        model=prop("ro.product.model"),
        android_version=prop("ro.build.version.release"),
        api_level=prop("ro.build.version.sdk"),
        device_name=prop("ro.product.device"),
        device_type=detect_device_type(characteristics),
    )