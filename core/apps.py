"""Conservative Android user-0 package inventory and action authorization."""
import re
from dataclasses import dataclass
from core.adb import validate_args

PACKAGE = re.compile(r'[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*\Z')
COMPONENT = re.compile(r'([A-Za-z_][A-Za-z0-9_.]*)/\.?[A-Za-z_$][A-Za-z0-9_.$]*\Z')
PROTECTED = frozenset({
    'android', 'com.spocky.projengmenu', 'com.google.android.tvlauncher',
    'com.limelight', 'com.google.android.gms', 'com.google.android.gsf',
    'com.google.android.tv.remote.service', 'com.google.android.tv.settings',
    'com.google.android.katniss', 'com.google.android.webview',
    'com.google.android.apps.mediashell', 'com.google.android.ext.services',
    'com.google.android.ext.shared', 'com.google.android.apps.tv.launcherx',
    'com.google.android.inputmethod.latin', 'com.google.android.tungsten.setupwraith',
})
# Only these exact, recognized media packages receive limited system permissions.
SYSTEM_MEDIA = frozenset({
    'com.netflix.ninja', 'com.google.android.youtube.tv',
    'com.amazon.amazonvideo.livingroom',
})
MEDIA_ACTIONS = frozenset({'stop', 'disable', 'enable'})
USER_ACTIONS = MEDIA_ACTIONS | {'uninstall'}

# Android 11's query-activities supports --query-flags. MATCH_DISABLED_COMPONENTS
# (512) also protects launchers whose HOME activity is currently disabled.
INVENTORY = (
    'echo @@USER@@; pm list packages -3 --user 0 && '
    'echo @@SYSTEM@@ && pm list packages -s --user 0 && '
    'echo @@DISABLED@@ && pm list packages -d --user 0 && '
    'echo @@HOME@@ && cmd package query-activities --brief --query-flags 512 --user 0 '
    '-a android.intent.action.MAIN -c android.intent.category.HOME'
)


@dataclass(frozen=True)
class Package:
    name: str
    system: bool
    disabled: bool
    protected: bool

    @property
    def scope(self):
        # Fail closed for launcher/components even when an inventory caller
        # supplies a mismatched protected flag. Platform and TCL package
        # namespaces are always kept read-only.
        if (not PACKAGE.fullmatch(self.name) or self.protected or self.name in PROTECTED
                or self.name.startswith(('com.android.', 'com.tcl.'))):
            return 'protected'
        if self.system:
            return 'media' if self.name in SYSTEM_MEDIA else 'protected'
        return 'user'

    @property
    def permissions(self):
        return {'protected': frozenset(), 'media': MEDIA_ACTIONS, 'user': USER_ACTIONS}[self.scope]

    @property
    def editable(self):
        return bool(self.permissions)

    def can_apply(self, action):
        if action not in self.permissions:
            return False
        if action == 'enable':
            return self.disabled
        if action in ('stop', 'disable'):
            return not self.disabled
        return action == 'uninstall'


def parse_inventory(output):
    sections = {}
    current = None
    markers = ('@@USER@@', '@@SYSTEM@@', '@@DISABLED@@', '@@HOME@@')
    for line in output.splitlines():
        line = line.strip()
        if line in markers:
            if len(sections) >= len(markers) or line != markers[len(sections)]:
                raise ValueError('Inventario inesperado o duplicado.')
            current = line
            sections[current] = []
        elif current:
            sections[current].append(line)
        elif line:
            raise ValueError('Respuesta de inventario inesperada.')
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
    if not system or user & system or not disabled <= user | system:
        raise ValueError('Inventario de paquetes incompleto o contradictorio.')
    home = set()
    for line in sections['@@HOME@@']:
        match = COMPONENT.fullmatch(line)
        if match:
            home.add(match.group(1))
        elif re.search(r'(?i)^(?:error|exception|failure|unknown|securityexception)', line):
            raise ValueError('No se pudieron verificar las actividades HOME.')
    if not home:
        raise ValueError('No se pudieron verificar los launchers; inventario bloqueado por seguridad.')
    return [Package(name, name in system, name in disabled, name in (home | PROTECTED))
            for name in sorted(user | system, key=str.casefold)]


def action_args(serial, package, action):
    commands = {
        'stop': ['am', 'force-stop', '--user', '0'],
        'disable': ['pm', 'disable-user', '--user', '0'],
        'enable': ['pm', 'enable', '--user', '0'],
        'uninstall': ['pm', 'uninstall', '--user', '0'],
    }
    if action not in commands:
        raise ValueError('Acción desconocida.')
    if not package.can_apply(action):
        raise ValueError('Acción no permitida para este paquete o estado.')
    return validate_args(['-s', serial, 'shell'] + commands[action] + [package.name])


def confirmed_args(serial, baseline, current, action):
    """The fresh inventory must still agree with the confirmed package."""
    present = next((p for p in current if p.name == baseline.name), None)
    if present != baseline:
        raise ValueError('Cambió el estado o la protección del paquete. Revisa el inventario antes de confirmar de nuevo.')
    return action_args(serial, present, action)


def policy_confirmed_args(serial, baseline, current, action, policy):
    """Require device policy approval before modifying applications."""

    if (not policy.identity or not policy.allow_package_changes or not policy.permits(action)
            or baseline.name in policy.protected):
        raise ValueError(
            "La administración de aplicaciones no está autorizada "
            "para este dispositivo."
        )

    return confirmed_args(serial, baseline, current, action)


def verification_read(package, action):
    if action != 'stop':
        return INVENTORY
    if not package.can_apply('stop'):
        raise ValueError('Paquete no autorizado.')
    return (INVENTORY + ' && echo @@STOP@@ && dumpsys package ' + package.name
            + " | grep 'User 0: ' && echo @@PROCESSES@@ && ps -A -o NAME")


def stop_verified(output, name):
    details, marker, processes = output.partition('@@PROCESSES@@')
    rows = [line for line in details.splitlines() if 'User 0: ' in line
            and 'installed=true' in line and 'ceDataInode=0 ' not in line]
    names = processes.split()
    return bool(marker and len(rows) == 1 and 'stopped=true' in rows[0].split()
                and names and names[0] == 'NAME' and 'system_server' in names
                and not any(proc == name or proc.startswith(name + ':') for proc in names))


def action_result(packages, name, action, evidence=''):
    """Verify the changes that package inventory actually observes."""
    present = next((p for p in packages if p.name == name), None)
    if action == 'stop':
        if present and stop_verified(evidence, name):
            return 'Detención verificada para el usuario 0. Sin procesos visibles de la aplicación.', True
        return 'Android no confirmó la detención de la aplicación.', False
    expected = (present is None if action == 'uninstall' else
                present is not None and present.disabled == (action == 'disable'))
    if not expected:
        return 'ADB respondió, pero el inventario no confirmó el cambio solicitado. Revisa el estado de la aplicación.', False
    label = {'enable': 'habilitada', 'disable': 'desactivada', 'uninstall': 'desinstalada para el usuario 0'}[action]
    return f'Aplicación {label}. Estado verificado en la TV.', True
