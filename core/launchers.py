"""Conservative launcher management for Android TV user 0, via ADB."""
import re
from dataclasses import dataclass
from core.optimizer import READ, parse_state
from core.adb import run_shell

GOOGLE = 'com.google.android.tvlauncher'
PROJECTIVY = 'com.spocky.projengmenu'
ORIGINAL = GOOGLE + '/.MainActivity'
ALTERNATIVE = PROJECTIVY + '/.ui.home.MainActivity'
HOME = '-a android.intent.action.MAIN -c android.intent.category.HOME'
RESOLVE = 'cmd package resolve-activity --brief --user 0 ' + HOME
QUERY = 'cmd package query-activities --brief --user 0 ' + HOME
COMPONENT = re.compile(r'^[ \t]*([\w.]+/[\w.$]+)[ \t]*$', re.M)


def canonical(component):
    if not component:
        return None
    pkg, cls = component.split('/', 1)
    return pkg + '/' + (pkg + cls if cls.startswith('.') else cls)


def components(text):
    return tuple(dict.fromkeys(canonical(m) for m in COMPONENT.findall(text.replace('\r', ''))))


def packages(text):
    return set(re.findall(r'^package:([\w.]+)\s*$', text, re.M))


@dataclass(frozen=True)
class Inventory:
    identity: str | None
    current: str | None
    homes: tuple
    installed: frozenset
    disabled: frozenset
    user: str
    all_homes: tuple = ()

    @property
    def supported(self):
        return self.user == '0' and bool(self.identity) and self.current in (canonical(ORIGINAL), canonical(ALTERNATIVE))


def identity_read(run):
    user = run('am get-current-user').strip()
    identity, _, _, method, _ = parse_state(run(READ))
    return user, identity if method == 'android_id' else None


def inspect(run):
    user, identity = identity_read(run)
    # Inventory includes disabled packages, but only enabled HOME activities.
    installed = packages(run('pm list packages --user 0'))
    disabled = packages(run('pm list packages -d --user 0'))
    homes = components(run(QUERY))
    resolved = components(run(RESOLVE))
    current = resolved[0] if len(resolved) == 1 else None
    return Inventory(identity, current, homes, frozenset(installed), frozenset(disabled), user)


# Read-only inventory in one ADB process, with explicit section boundaries.
INVENTORY_COMMANDS = ('am get-current-user', READ, 'pm list packages --user 0',
                      'pm list packages -d --user 0', QUERY, RESOLVE)
INVENTORY_READ = ' && '.join(
    f'echo @@RIBBON_{i}@@ && ( {cmd} )' for i, cmd in enumerate(INVENTORY_COMMANDS)
) + ' && echo @@RIBBON_END@@'


def parse_inventory(text):
    text = text.replace('\r', '')
    markers = re.split(r'^@@RIBBON_(\d+|END)@@[ \t]*$', text, flags=re.M)
    expected = [str(i) for i in range(len(INVENTORY_COMMANDS))] + ['END']
    if markers[1::2] != expected or markers[0].strip() or markers[-1].strip():
        raise ValueError('Respuesta de inventario incompleta o inesperada.')
    values = dict(zip(INVENTORY_COMMANDS, markers[2:-1:2]))
    for value in values.values():
        if re.search(r'(?im)^\s*(Error:|Exception occurred|SecurityException|Failure\b|adb: error:)', value):
            raise ValueError('Android devolvió un error al consultar el inventario.')
    return inspect(values.__getitem__)


ROLE_READ = 'dumpsys role | grep -A 1 "name=android.app.role.HOME"'
GOOGLE_READ = 'dumpsys package ' + GOOGLE + ' | grep "User 0: ce"'
DISABLE_GOOGLE = 'pm disable-user --user 0 ' + GOOGLE


def projectivy_role(run):
    return run(ROLE_READ).strip().split() == ['name=android.app.role.HOME', 'holders=' + PROJECTIVY]


def google_mode(run):
    rows = [x for x in run(GOOGLE_READ).splitlines() if 'ceDataInode=0 ' not in x and 'installed=true' in x]
    modes = re.findall(r'\benabled=(\d+)\b', rows[0]) if len(rows) == 1 else []
    return modes[0] if len(modes) == 1 else None


def recovery_path(identity):
    from core.optimizer import backup_path
    return backup_path(identity).parent.parent / 'launchers' / (identity + '.txt')


def can_restore(identity):
    if not identity:
        return False
    try:
        return recovery_path(identity).read_bytes() == (identity + '\n' + ALTERNATIVE + '\n3').encode()
    except (OSError, ValueError):
        return False


def save_home(run, state):
    if not (state.current == canonical(ALTERNATIVE) and GOOGLE in state.disabled
            and state.current in state.homes and projectivy_role(run) and google_mode(run) == '3'):
        raise RuntimeError('No se confirmó el estado original de Google y Projectivy.')
    path = recovery_path(state.identity)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        with path.open('xb') as stream:
            stream.write((state.identity + '\n' + ALTERNATIVE + '\n3').encode())
    if not can_restore(state.identity):
        raise RuntimeError('No se pudo validar el respaldo del inicio.')


def switch(run, baseline, target, *, backed=False, restore=False):
    """Switch only the known Google/Projectivy pair. Never disable any other package."""
    if target not in (ORIGINAL, ALTERNATIVE) or not baseline.supported:
        raise ValueError('Cambio no permitido para este dispositivo.')
    if restore and (target != ALTERNATIVE or not can_restore(baseline.identity)):
        raise ValueError('No hay respaldo válido para restaurar el inicio.')
    want = canonical(target)
    state = inspect(run)
    if not state.supported or state.identity != baseline.identity or state.current != baseline.current or state.disabled != baseline.disabled:
        raise RuntimeError('Cambió el dispositivo o el inicio activo. Actualiza el diagnóstico.')
    if restore and (GOOGLE in state.disabled or google_mode(run) != '1'):
        raise RuntimeError('El estado de Google cambió desde que se guardó el inicio.')
    if want == state.current and not restore:
        return state, 'El launcher ya es el predeterminado. No se modificó nada.'
    if not {GOOGLE, PROJECTIVY} <= state.installed:
        raise RuntimeError('Deben estar instalados ambos launchers.')
    changed = False

    def guard():
        if identity_read(run) != ('0', baseline.identity):
            raise RuntimeError('Cambió la identidad del dispositivo. Operación bloqueada.')

    def write(cmd):
        nonlocal changed
        guard()
        changed = True  # A timed-out command may have been applied.
        return run(cmd)

    try:
        if target == ORIGINAL:
            if GOOGLE in state.disabled:
                if backed:
                    save_home(run, state)
                write('pm enable --user 0 ' + GOOGLE)
        else:
            if PROJECTIVY in state.disabled or want not in state.homes:
                raise RuntimeError('Projectivy debe estar habilitado y registrado como HOME.')
        if want not in components(run(QUERY)):
            raise RuntimeError('No se encontró la actividad HOME esperada.')
        # Verify the target can be launched before changing HOME selection.
        launched = write('am start -W --user 0 -n ' + target)
        if not re.search(r'(?im)^Status:\s*ok\s*$', launched):
            raise RuntimeError('Android no confirmó el inicio de la interfaz alternativa.')
        response = write('cmd package set-home-activity --user 0 ' + target)
        if restore:
            if (target != ALTERNATIVE or not can_restore(state.identity)
                    or response.strip() != 'Success' or not projectivy_role(run)
                    or google_mode(run) != '1' or want not in components(run(QUERY))
                    or components(run(RESOLVE)) not in ((want,), (canonical(ORIGINAL),))):
                raise RuntimeError('No se confirmó un retorno seguro a Projectivy.')
            write(DISABLE_GOOGLE)
        guard()
        final = inspect(run)
        if final.identity != baseline.identity or final.user != '0' or final.current != want or want not in final.homes:
            raise RuntimeError('No se pudo verificar el nuevo launcher predeterminado.')
        if restore:
            if GOOGLE not in final.disabled or google_mode(run) != '3' or not projectivy_role(run):
                raise RuntimeError('Restauración del inicio sin confirmar.')
            recovery_path(state.identity).unlink()
        return final, 'Launcher predeterminado cambiado y verificado. Prueba el botón Home del control.'
    except Exception as exc:
        if not changed:
            raise
        # Both launchers remain installed. Do not force a second HOME change
        # when the firmware denied the request or the result is uncertain.
        raise RuntimeError(f'{exc}\nActualiza el inicio para comprobar el resultado. Comprueba el estado de Google antes de repetir.') from exc

ALL_HOME_QUERY = 'cmd package query-activities --brief --query-flags 512 --user 0 ' + HOME
LAUNCHER_READ = INVENTORY_READ + ' && echo @@ALL_HOME@@ && ( ' + ALL_HOME_QUERY + ' || true )'

def parse_launcher_inventory(text):
    """Optional disabled HOME query; fall back to the confirmed enabled list."""
    from dataclasses import replace
    base, sep, extra = text.partition('@@ALL_HOME@@')
    state = parse_inventory(base)
    additional = components(extra) if sep and not re.search(r'(?im)^\s*(Error:|Exception|SecurityException|Failure)', extra) else ()
    homes = tuple(dict.fromkeys((*state.homes, *additional)))
    return replace(state, all_homes=homes)

def discovered_launchers(state):
    """Group actual HOME activities by installed package; never infer switch rights."""
    active = state.current.split('/')[0] if state.current else None
    candidates = {c.split('/')[0] for c in (*state.homes,*state.all_homes)}
    if active in state.installed:
        candidates.add(active)
    return sorted((candidates & state.installed) - {GOOGLE, PROJECTIVY})
