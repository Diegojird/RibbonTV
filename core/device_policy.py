"""Conservative device-specific action policy for RibbonTV Beta 2."""

import re
from dataclasses import dataclass
from core.remote_capabilities import navigation_identity

from core.capabilities import CapabilityStatus, DeviceCapabilities


@dataclass(frozen=True)
class DevicePolicy:
    """Permissions derived from verified device capabilities."""

    allow_package_changes: bool = False
    allow_launcher_changes: bool = False
    allow_settings_changes: bool = False
    allow_maintenance: bool = False
    identity: str | None = None
    actions: frozenset[str] = frozenset()

    protected: frozenset[str] = frozenset()

    def permits(self, action):
        return action in self.actions

    def bound(self, identity):
        return self if identity and identity == self.identity else DevicePolicy()


def build_device_policy(capabilities: DeviceCapabilities) -> DevicePolicy:
    """Management requires verified authorization, never command discovery."""

    apps = (capabilities.app_inventory is CapabilityStatus.AVAILABLE
            and capabilities.package_management is CapabilityStatus.AVAILABLE)
    return DevicePolicy(
        allow_package_changes=apps,
        # A broad capability alone cannot authorize a specific package verb.
        allow_launcher_changes=(
            capabilities.launcher_management is CapabilityStatus.AVAILABLE
        ),
    )

# HELP only identifies implemented verbs. Require independent shell grants.
APP_GRANTS = {
    'stop': ('force-stop', 'FORCE_STOP_PACKAGES'),
    'enable': ('enable', 'CHANGE_COMPONENT_ENABLED_STATE'),
    'disable': ('disable-user', 'CHANGE_COMPONENT_ENABLED_STATE'),
    'uninstall': ('uninstall', 'DELETE_PACKAGES'),
}
PROBES = {
    'DEVICE': 'id -u; am get-current-user; getprop ro.build.fingerprint; settings --user 0 get secure android_id; getprop ro.build.version.sdk',
    'TV': "pm list features | grep -E '^feature:android.(hardware.type.television|software.leanback)$'",
    'USERS': "dumpsys user | grep -A 1 -E '^[[:space:]]*(UserInfo[{]|Effective restrictions:)'",
    'ADMIN': "dumpsys device_policy | grep -E 'Enabled Device Admins|admin=|Device Owner|Profile Owner|mUserControlDisabledPackages='",
    'GRANTS': "dumpsys package com.android.shell | grep -E '^[[:space:]]*(userId=|android.permission.[A-Z_]+: granted=)'",
    'SERVICES': '; '.join('settings --user 0 get secure ' + key for key in (
        'default_input_method', 'enabled_input_methods', 'enabled_accessibility_services', 'always_on_vpn_app')),
    'VERBS': "cmd package help | grep -E '^  (enable|disable-user|uninstall|trim-caches|set-home-activity) '; cmd activity help | grep '^  force-stop '",
    'ROLE': 'service check role',
    'OPS': 'cmd appops get com.android.shell WRITE_SETTINGS',
    'STORAGE': "cmd package resolve-activity --user 0 -a android.settings.INTERNAL_STORAGE_SETTINGS | grep -E '^  (packageName=|enabled=|permission=)'",
}
PERMISSION_READ = '; '.join(f'echo @@AUTH_{key}@@; ( {cmd} ) 2>/dev/null'
                            for key, cmd in PROBES.items()) + '; echo @@AUTH_END@@'


def policy_read(command):
    return PERMISSION_READ + '; ( ' + command + ' )'


def split_policy(output):
    data = output.replace('\r', '')
    prefix, marker, body = data.partition('@@AUTH_END@@\n')
    if not marker:
        return data, DevicePolicy()
    parts = re.split(r'^@@AUTH_([A-Z]+)@@$', prefix, flags=re.M)
    if parts[0].strip() or parts[1::2] != list(PROBES) or '@@AUTH_' in body:
        return body, DevicePolicy()
    fields = {key: [x.strip() for x in value.splitlines() if x.strip()]
              for key, value in zip(PROBES, parts[2::2])}
    return body, evaluate(fields)


def evaluate(fields):
    device = fields['DEVICE']
    if len(device) != 5 or device[0] != '2000' or not re.fullmatch(r'[0-9]{2}', device[-1]):
        return DevicePolicy()
    identity = navigation_identity(device[1:4])
    if not identity or int(device[-1]) < 29 or not set(fields['TV']).intersection({
            'feature:android.hardware.type.television', 'feature:android.software.leanback'}):
        return DevicePolicy()
    users = fields['USERS']
    admins = fields['ADMIN']
    if (not users or not users[0].startswith('UserInfo{0:')
            or sum(x.startswith('UserInfo{') for x in users) != 1
            or users.count('Effective restrictions:') != 1
            or users[users.index('Effective restrictions:')+1:][:1] != ['none']
            or not admins or not admins[0].startswith('Enabled Device Admins (User 0,')
            or admins[1:] != ['mUserControlDisabledPackages=[]']):
        return DevicePolicy()
    grants = set(fields['GRANTS'])
    if {x for x in grants if x.startswith('userId=')} != {'userId=2000'}:
        return DevicePolicy()

    def granted(permission):
        prefix = 'android.permission.' + permission + ': granted='
        return {x for x in grants if x.startswith(prefix)} == {prefix + 'true'}

    verbs = {line.split()[0] for line in fields['VERBS']}
    actions = {key for key, (verb, permission) in APP_GRANTS.items()
               if verb in verbs and granted(permission)}
    # A user-installed keyboard, accessibility service or VPN may be essential.
    protected = set()
    services = fields['SERVICES']
    if len(services) != 4:
        actions.clear()
    else:
        for index, value in enumerate(services):
            if value == 'null':
                continue
            for item in value.split(':'):
                component = item.split(';', 1)[0]
                pattern = r'([\w.]+)' if index == 3 else r'([\w.]+)/[\w.$]+'
                match = re.fullmatch(pattern, component)
                if not match:
                    actions.clear()
                else:
                    protected.add(match[1])
    apps = bool(actions)
    if ('set-home-activity' in verbs and fields['ROLE'] == ['Service role: found']
            and granted('MANAGE_ROLE_HOLDERS') and granted('SET_PREFERRED_APPLICATIONS')
            and 'enable' in actions):
        actions.add('launcher')
    ops = fields['OPS']
    if (granted('WRITE_SECURE_SETTINGS') and granted('SET_ANIMATION_SCALE')
            and granted('WRITE_SETTINGS') and (ops == ['No operations.', 'Default mode: default']
            or ops == ['WRITE_SETTINGS: allow'])):
        actions.add('profile')
    if 'trim-caches' in verbs and granted('CLEAR_APP_CACHE') and granted('DELETE_CACHE_FILES'):
        actions.add('cache')
    storage = fields['STORAGE']
    if (len(storage) == 2 and storage[0] in {'packageName=com.android.settings', 'packageName=com.android.tv.settings'}
            and storage[1].split()[:2] == ['enabled=true', 'exported=true'] and 'permission=' not in storage[1]):
        actions.add('storage')
    return DevicePolicy(
        allow_package_changes=apps,
        allow_launcher_changes='launcher' in actions,
        allow_settings_changes='profile' in actions,
        allow_maintenance=bool(actions & {'cache', 'storage'}),
        identity=identity,
        actions=frozenset(actions),
        protected=frozenset(protected),
    )


def require_permission(run, identity, action):
    _, policy = split_policy(run(PERMISSION_READ))
    if not policy.bound(identity).permits(action):
        raise RuntimeError('No se pudo confirmar la identidad o el permiso actual. Actualiza el diagnóstico.')


# Local observations are display-only. Never read them when deciding permissions.
def observation_path(identity, action, package=''):
    from core.optimizer import backup_path
    import hashlib
    key = hashlib.sha256(f'v1:{identity}:{action}:{package}'.encode()).hexdigest()
    return backup_path(identity).parent.parent / 'observations' / (key + '.txt')


def record_observation(identity, action, package=''):
    try:
        path = observation_path(identity, action, package)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'verified-v1')
    except (OSError, ValueError, TypeError):
        return False
    return True


def observation_hint(identity, action, package=''):
    if identity:
        try:
            if observation_path(identity, action, package).read_bytes() == b'verified-v1':
                return 'Resultado verificado anteriormente en esta TV y firmware.'
        except (OSError, ValueError, TypeError):
            pass
    return 'Sin verificación física previa para esta acción.'
