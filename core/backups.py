"""Portable configuration snapshots. Only animation settings are restorable."""
import json
import re
from datetime import datetime, timezone
from core.optimizer import (KEYS, READ, parse_state, write_command, matches,
                            load_backup, save_backup, clear_backup)
from core.launchers import (INVENTORY_READ, parse_inventory, canonical, COMPONENT)

MAX_FILE = 512 * 1024
FORMAT = 'RibbonTV.configuration'
PACKAGE = re.compile(r'[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)*')


def validate(data):
    expected = {'format', 'version', 'created_utc', 'identity', 'animations', 'inventory'}
    if not isinstance(data, dict) or set(data) != expected or data['format'] != FORMAT or type(data['version']) is not int or data['version'] != 1:
        raise ValueError('Formato o versión de respaldo no compatible.')
    if not isinstance(data['identity'], str) or not re.fullmatch(r'[0-9a-f]{64}', data['identity']):
        raise ValueError('Identidad del respaldo inválida.')
    if not isinstance(data['created_utc'], str) or len(data['created_utc']) > 40:
        raise ValueError('Fecha inválida.')
    date = datetime.fromisoformat(data['created_utc'])
    if date.utcoffset() is None:
        raise ValueError('Fecha sin zona horaria.')
    if not isinstance(data['animations'], dict):
        raise ValueError('Configuración de animaciones inválida.')
    write_command(data['animations'])
    inv = data['inventory']
    if not isinstance(inv, dict) or set(inv) != {'home', 'installed', 'disabled'}:
        raise ValueError('Inventario inválido.')
    for key in ('installed', 'disabled'):
        items = inv[key]
        if not isinstance(items, list) or len(items) > 5000 or not all(isinstance(x, str) and len(x) <= 255 and PACKAGE.fullmatch(x) for x in items):
            raise ValueError('Lista de paquetes inválida.')
        if len(set(items)) != len(items):
            raise ValueError('Paquetes duplicados.')
    if not set(inv['disabled']) <= set(inv['installed']):
        raise ValueError('Inventario inconsistente.')
    if inv['home'] is not None and (not isinstance(inv['home'], str) or len(inv['home']) > 512 or not COMPONENT.fullmatch(inv['home'])):
        raise ValueError('Actividad HOME inválida.')
    return data


def decode(raw):
    if len(raw) > MAX_FILE:
        raise ValueError('El archivo supera 512 KiB.')
    def unique(pairs):
        result = {}
        for k, v in pairs:
            if k in result:
                raise ValueError('Campo duplicado en el respaldo.')
            result[k] = v
        return result
    return validate(json.loads(raw.decode('utf-8'), object_pairs_hook=unique))


def encode(data):
    raw = json.dumps(validate(data), ensure_ascii=False, indent=2).encode('utf-8')
    if len(raw) > MAX_FILE:
        raise ValueError('El respaldo supera 512 KiB.')
    return raw


def snapshot(text):
    inv = parse_inventory(text)
    if inv.user != '0' or not inv.identity:
        raise ValueError('Se requiere Android ID válido y usuario Android 0.')
    # The inventory already contains a validated, tagged optimizer READ section.
    section = re.split(r'^@@RIBBON_(\d+|END)@@[ \t]*$', text.replace('\r', ''), flags=re.M)[4]
    identity, animations, _, method, _ = parse_state(section)
    if method != 'android_id' or identity != inv.identity:
        raise ValueError('No se pudo verificar la identidad.')
    return validate({'format': FORMAT, 'version': 1,
                     'created_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
                     'identity': identity, 'animations': animations,
                     'inventory': {'home': inv.current, 'installed': sorted(inv.installed),
                                   'disabled': sorted(inv.disabled)}})


def restore_animations(run, saved):
    validate(saved)
    identity = saved['identity']
    def read():
        if run('am get-current-user').strip() != '0':
            raise RuntimeError('Usuario Android distinto de 0.')
        observed, values, _, method, _ = parse_state(run(READ))
        if method != 'android_id' or observed != identity:
            raise RuntimeError('El respaldo no corresponde al dispositivo conectado.')
        return values
    previous = read()
    desired = saved['animations']
    if matches(previous, desired):
        return 'Las animaciones ya coinciden. No se modificó nada.'
    if load_backup(identity) is not None:
        raise RuntimeError('Existe una recuperación pendiente en Optimizador. Restáurala allí antes de importar otro respaldo.')
    save_backup(identity, previous)
    try:
        if not matches(read(), previous):
            raise RuntimeError('Las animaciones cambiaron durante la preparación.')
    except Exception:
        # No command was issued; retain the recovery point conservatively.
        raise
    try:
        run(write_command(desired))
        if not matches(read(), desired):
            raise RuntimeError('Los valores no coinciden después de restaurar.')
    except Exception as exc:
        try:
            read()  # Never write to a different device during recovery.
            run(write_command(previous))
            if not matches(read(), previous):
                raise RuntimeError('No se verificó la recuperación.')
            clear_backup(identity)
        except Exception as recovery:
            raise RuntimeError(f'{exc}\nRecuperación no verificada: {recovery}. El respaldo previo sigue en Optimizador.') from exc
        raise RuntimeError(f'{exc}\nSe recuperaron y verificaron los valores anteriores.') from exc
    return 'Animaciones restauradas y verificadas. Puedes deshacer el cambio desde Optimizador → Restaurar valores previos.'
