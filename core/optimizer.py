"""Reversible animation profiles; no root, package changes or RAM cleaners."""
import hashlib
import json
import os
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path

KEYS = ('window_animation_scale', 'transition_animation_scale', 'animator_duration_scale')
PROFILES = {'Normal (1x)': '1.0', 'Ágil (0.5x)': '0.5', 'Sin animaciones (0x)': '0.0'}
# Tagged fields preserve empty vendor properties and keep diagnostics independent of identity.
READ = ('echo "fingerprint=$(getprop ro.build.fingerprint)"; '
        'echo "android_id=$(settings --user 0 get secure android_id)"; '
        'echo "serial=$(getprop ro.serialno)"; '
        'echo "boot_serial=$(getprop ro.boot.serialno)"; '
        + '; '.join('echo "' + key + '=$(settings get global ' + key + ')"' for key in KEYS)
        + '; echo @@MEM@@; cat /proc/meminfo')


def plausible_serial(value):
    # Not proof of uniqueness; the user must match it to the TV's own serial.
    return bool(re.fullmatch(r'[A-Za-z0-9._-]{8,64}', value)
                and len(set(value.lower())) >= 5
                and any(c.isdigit() for c in value)
                and value.lower() not in {'1234567890', '0123456789', '0123456789abcdef', '123456789', '12345678', '1234567890123456'})


def valid_value(value):
    if value == 'null':
        return True
    if not isinstance(value, str) or not re.fullmatch(r'\d{1,4}(?:\.\d{1,8})?', value):
        return False
    try:
        return Decimal(value).is_finite() and Decimal(value) >= 0
    except InvalidOperation:
        return False


def parse_state(text):
    head, mem = text.split('@@MEM@@', 1)
    fields = {}
    expected = {'fingerprint', 'android_id', 'serial', 'boot_serial', *KEYS}
    for line in head.splitlines():
        key, sep, value = line.partition('=')
        if sep and key in expected:
            if key in fields:
                raise ValueError('Respuesta de ADB duplicada.')
            fields[key] = value.strip()
    if not expected <= fields.keys():
        raise ValueError('Diagnóstico de ADB incompleto.')
    fingerprint, android_id = fields['fingerprint'], fields['android_id']
    values = {key: fields[key] for key in KEYS}
    if not all(valid_value(v) for v in values.values()):
        raise ValueError('Valores de animación no reconocidos.')
    metrics = dict((k, int(v)) for k, v in re.findall(r'^(MemTotal|MemAvailable|SwapTotal|SwapFree):\s+(\d+)\s+kB', mem, re.M))
    if not {'MemTotal', 'MemAvailable', 'SwapTotal', 'SwapFree'} <= metrics.keys():
        raise ValueError('Diagnóstico de memoria incompleto.')
    identity, method, serial = None, 'none', None
    if fingerprint:
        candidates = {fields[k].upper() for k in ('serial', 'boot_serial') if plausible_serial(fields[k])}
        legacy_serial = next(iter(candidates)) if len(candidates) == 1 else None
        legacy_identity = (hashlib.sha256((fingerprint + '\nserial:' + legacy_serial).encode()).hexdigest()
                           if legacy_serial else None)
        # Android can omit leading zeroes when rendering a 64-bit number in hex.
        # Reject unusually short IDs as a conservative safeguard, plus zero and placeholders.
        valid_id = (bool(re.fullmatch(r'[0-9a-fA-F]{12,16}', android_id))
                    and int(android_id, 16) != 0)
        if valid_id:
            canonical = android_id.lower().zfill(16)
            identity = hashlib.sha256((fingerprint + '\n' + canonical).encode()).hexdigest()
            method = 'android_id'
            # Do not silently abandon a recovery point saved by the older serial method.
            if len(android_id) < 16 and legacy_identity and backup_path(legacy_identity).exists():
                identity, method, serial = legacy_identity, 'serial', legacy_serial
        elif legacy_identity:
            identity, method, serial = legacy_identity, 'serial', legacy_serial
    return identity, values, metrics, method, serial


def matches(actual, expected):
    return all(actual[k] == expected[k] or (actual[k] != 'null' and expected[k] != 'null'
               and Decimal(actual[k]) == Decimal(expected[k])) for k in KEYS)


def write_command(values):
    if set(values) != set(KEYS) or not all(valid_value(v) for v in values.values()):
        raise ValueError('Valores de restauración inválidos.')
    return ' && '.join(('settings delete global ' + k) if values[k] == 'null' else
                       ('settings put global ' + k + ' ' + values[k]) for k in KEYS)


def backup_path(identity):
    if not re.fullmatch(r'[a-f0-9]{64}', identity):
        raise ValueError('Identidad inválida.')
    root = Path(os.environ.get('LOCALAPPDATA') or Path.home() / '.local' / 'share')
    return root / 'RibbonTV' / 'optimizer' / (identity + '.json')


def load_backup(identity):
    path = backup_path(identity)
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding='utf-8'))
    if data.get('identity') != identity:
        raise ValueError('Respaldo de otro dispositivo.')
    values = data['values']
    write_command(values)
    return values


def save_backup(identity, values):
    write_command(values)
    path = backup_path(identity)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Never overwrite the original recovery point until explicitly restored.
    if path.exists():
        load_backup(identity)
        return
    with path.open('x', encoding='utf-8') as f:
        json.dump({'identity': identity, 'values': values}, f, indent=2)
        f.flush()
        os.fsync(f.fileno())


def clear_backup(identity):
    backup_path(identity).unlink()
