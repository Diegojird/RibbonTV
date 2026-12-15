"""Parse read-only package inventory and construct restricted ADB operations."""
import re
from dataclasses import dataclass

PACKAGE = re.compile(r'[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*\Z')
PROTECTED = frozenset({'android', 'com.spocky.projengmenu', 'com.google.android.tvlauncher', 'com.limelight'})
INVENTORY = (
    'echo @@USER@@; pm list packages -3 --user 0 && '
    'echo @@SYSTEM@@ && pm list packages -s --user 0 && '
    'echo @@DISABLED@@ && pm list packages -d --user 0 && '
    'echo @@HOME@@ && cmd package query-activities --brief --user 0 '
    '-a android.intent.action.MAIN -c android.intent.category.HOME'
)

@dataclass(frozen=True)
class Package:
    name: str
    system: bool
    disabled: bool
    protected: bool

    @property
    def editable(self):
        return not self.system and not self.protected


def parse_inventory(output):
    sections = {}
    current = None
    for line in output.splitlines():
        line = line.strip()
        if line in ('@@USER@@', '@@SYSTEM@@', '@@DISABLED@@', '@@HOME@@'):
            current = line
            sections[current] = []
        elif current:
            sections[current].append(line)
    if len(sections) != 4:
        raise ValueError('Inventario incompleto.')
    def packages(key):
        lines = [line for line in sections[key] if line]
        if any(not line.startswith('package:') or not PACKAGE.fullmatch(line[8:]) for line in lines):
            raise ValueError('Respuesta de paquetes no válida.')
        return {line[8:] for line in lines}
    user = packages('@@USER@@')
    system = packages('@@SYSTEM@@')
    disabled = packages('@@DISABLED@@')
    home = set()
    for line in sections['@@HOME@@']:
        if '/' in line:
            name = line.split('/', 1)[0]
            if PACKAGE.fullmatch(name):
                home.add(name)
    if not home:
        raise ValueError('No se pudieron verificar los launchers; inventario bloqueado por seguridad.')
    return [Package(name, name in system, name in disabled, name in (home | PROTECTED))
            for name in sorted(user | system, key=str.casefold)]


def action_args(serial, package, action):
    if not package.editable or not PACKAGE.fullmatch(package.name):
        raise ValueError('Paquete protegido o de sistema.')
    base = ['-s', serial, 'shell']
    commands = {
        'stop': ['am', 'force-stop', '--user', '0'],
        'disable': ['pm', 'disable-user', '--user', '0'],
        'enable': ['pm', 'enable', '--user', '0'],
        'uninstall': ['pm', 'uninstall', '--user', '0'],
    }
    if action not in commands:
        raise ValueError('Acción desconocida.')
    return base + commands[action] + [package.name]
