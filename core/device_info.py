"""Device identification for Android TV and Google TV."""

from dataclasses import dataclass
from core.adb import run_shell


@dataclass(frozen=True)
class DeviceInfo:
    serial: str
    manufacturer: str
    model: str
    android_version: str
    api_level: str
    device_name: str


def get_device_info(adb_path: str, serial: str) -> DeviceInfo:
    """Read basic information from an authorized Android device."""

    def prop(name: str) -> str:
        return run_shell(
            adb_path,
            serial,
            f"getprop {name}"
        ).strip() or "Desconocido"

    return DeviceInfo(
        serial=serial,
        manufacturer=prop("ro.product.manufacturer"),
        model=prop("ro.product.model"),
        android_version=prop("ro.build.version.release"),
        api_level=prop("ro.build.version.sdk"),
        device_name=prop("ro.product.device"),
    )