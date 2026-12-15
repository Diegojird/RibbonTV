"""Conservative launcher management for Android TV user 0, via ADB."""
import re
import subprocess
from dataclasses import dataclass
from core.optimizer import READ, parse_state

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


def run_shell(adb, serial, command):
    try:
        result = subprocess.run([adb, '-s', serial, 'shell', command], capture_output=True,
                                encoding='utf-8', errors='replace', timeout=12,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError('ADB no respondió en 12 segundos; verifica la conexión.') from exc
    if result.returncode or re.search(r'(?im)^\s*(Error:|Exception occurred|SecurityException|Failure\b|adb: error:)', result.stdout + '\n' + result.stderr):
        raise RuntimeError((result.stderr or result.stdout or 'Error de ADB.').strip())
    return result.stdout


@dataclass(frozen=True)
class Inventory:
    identity: str | None
    current: str | None
    homes: tuple
    installed: frozenset
    disabled: frozenset
    user: str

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


def switch(run, baseline, target):
    """Switch only the known Google/Projectivy pair. Never disable any other package."""
    if target not in (ORIGINAL, ALTERNATIVE) or not baseline.supported:
        raise ValueError('Cambio no permitido para este dispositivo.')
    want = canonical(target)
    state = inspect(run)
    if not state.supported or state.identity != baseline.identity or state.current != baseline.current:
        raise RuntimeError('Cambió el dispositivo o el inicio activo. Actualiza el diagnóstico.')
    if want == state.current:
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
        # Some vendor versions reject set-home-activity, or accept it without changing priority.
        try:
            write('cmd package set-home-activity --user 0 ' + target)
        except RuntimeError:
            guard()  # Never fall through if identity or connection changed.
        guard()
        if want not in components(run(QUERY)):
            raise RuntimeError('La interfaz alternativa dejó de estar disponible.')
        if components(run(RESOLVE)) != (want,) and target == ALTERNATIVE:
            # User explicitly confirms this possibility in the UI. Original must still be active.
            if components(run(RESOLVE)) != (canonical(ORIGINAL),):
                raise RuntimeError('Inicio actual inesperado; no se desactivará Google.')
            write('pm disable-user --user 0 ' + GOOGLE)
        final = inspect(run)
        if final.identity != baseline.identity or final.user != '0' or final.current != want or want not in final.homes:
            raise RuntimeError('No se pudo verificar el nuevo launcher predeterminado.')
        return final, 'Launcher predeterminado cambiado y verificado. Prueba el botón Home del control.'
    except Exception as exc:
        if not changed:
            raise
        # Restore a usable Google HOME on partial failure, not an arbitrary vendor state.
        try:
            guard()
            run('pm enable --user 0 ' + GOOGLE)
            guard()
            try:
                run('cmd package set-home-activity --user 0 ' + ORIGINAL)
            except RuntimeError:
                guard()
            recovered = inspect(run)
            if recovered.identity != baseline.identity or recovered.current != canonical(ORIGINAL):
                raise RuntimeError('No se confirmó Google como inicio.')
        except Exception as recovery:
            raise RuntimeError(f'{exc}\nNo se pudo verificar la recuperación: {recovery}. Usa el comando de emergencia tras reconectar la misma TV.') from exc
        raise RuntimeError(f'{exc}\nSe recuperó el launcher original de Google y se verificó como inicio.') from exc
