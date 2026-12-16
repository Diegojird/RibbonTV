"""Optional, lower-frequency, read-only overview of the selected Android TV."""
from dataclasses import dataclass
from decimal import Decimal
import re
from core.optimizer import KEYS, valid_value

OVERVIEW_READ = (
    "echo @@RESOLUTION@@; wm size; "
    "echo @@LAUNCHER@@; cmd package resolve-activity --brief --user 0 -a android.intent.action.MAIN -c android.intent.category.HOME; "
    "echo @@APPS@@; pm list packages --user 0; "
    "echo @@DISABLED@@; pm list packages -d --user 0; "
    "echo @@ANIMATIONS@@; "
    + "; ".join("echo \"" + key + "=$(settings get global " + key + ")\"" for key in KEYS)
    + "; echo @@END_OVERVIEW@@"
)
OVERVIEW_INTERVAL = 60.0
_PACKAGE = re.compile(r"^package:([A-Za-z0-9_.]+)$")
_COMPONENT = re.compile(r"^([A-Za-z0-9_.]+)/[A-Za-z0-9_.$]+$")
_LAUNCHERS = {
    "com.spocky.projengmenu": "Projectivy",
    "com.google.android.tvlauncher": "Android TV Home",
    "com.google.android.apps.tv.launcherx": "Google TV",
}


@dataclass(frozen=True)
class Overview:
    resolution: str | None = None
    launcher: str | None = None
    installed: int | None = None
    disabled: int | None = None
    animations: tuple[str | None, str | None, str | None] = (None, None, None)


def parse_overview(text):
    parts = {}
    current = None
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("@@") and line.endswith("@@"):
            name = line[2:-2]
            if name in parts:
                raise ValueError("Sección de información duplicada.")
            current = name
            parts[current] = []
        elif current is not None and line:
            parts[current].append(line)
    expected = ("RESOLUTION", "LAUNCHER", "APPS", "DISABLED", "ANIMATIONS", "END_OVERVIEW")
    if tuple(parts) != expected:
        raise ValueError("Información de TV incompleta.")
    resolution = None
    for line in parts["RESOLUTION"]:
        match = re.fullmatch(r"(?:Physical|Override) size:\s*(\d{2,5})x(\d{2,5})", line)
        if match:
            resolution = f"{match[1]} × {match[2]}"
    components = [m.group(1) for line in parts["LAUNCHER"] if (m := _COMPONENT.fullmatch(line))]
    launcher = _LAUNCHERS.get(components[-1], components[-1]) if components else None
    def packages(lines):
        if any(not _PACKAGE.fullmatch(line) for line in lines):
            return None
        return {m.group(1) for line in lines if (m := _PACKAGE.fullmatch(line))}
    apps, disabled = packages(parts["APPS"]), packages(parts["DISABLED"])
    if not apps:
        apps = None
    if apps is None or (disabled is not None and not disabled <= apps):
        disabled = None
    values = {}
    for line in parts["ANIMATIONS"]:
        key, sep, value = line.partition("=")
        if sep and key in KEYS and value != "null" and valid_value(value):
            values[key] = f"{Decimal(value).normalize():f}×"
    return Overview(resolution, launcher, len(apps) if apps is not None else None,
                    len(disabled) if disabled is not None else None,
                    tuple(values.get(key) for key in KEYS))
