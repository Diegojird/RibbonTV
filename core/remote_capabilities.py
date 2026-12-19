"""Passive ADB remote diagnostics. Never dispatch an event or start an activity."""
from dataclasses import dataclass
import hashlib
import re

from core.capabilities import CapabilityStatus


# Filter on the device to avoid transferring window names or input history.
# Android's input utility with no arguments only prints usage.
REMOTE_READ = (
    "echo @@UID@@; id -u; "
    "echo @@SERVICE@@; service check input; "
    "echo @@COMMAND@@; command -v input; "
    "echo @@USAGE@@; input 2>&1 | grep -E '^[[:space:]]*(keyevent|text)[[:space:]]'; "
    "echo @@DISPATCH@@; dumpsys input | grep -E '^[[:space:]]*Dispatch(Enabled|Frozen):'; "
    "echo @@SHELL@@; dumpsys package com.android.shell | "
    "grep -E '^[[:space:]]*(userId=|android.permission.INJECT_EVENTS: granted=)'; "
    "echo @@NATIVE@@; pm list packages -e --user 0 com.google.android.tv.remote.service; "
    "pm list packages -d --user 0 com.google.android.tv.remote.service | sed 's/^package:/disabled:/'; "
    "dumpsys package com.google.android.tv.remote.service | sed '/^Hidden system packages:/,$d' | grep -E '^[[:space:]]*versionName='; "
    "dumpsys activity services com.google.android.tv.remote.service | "
    "grep -E 'ServiceRecord.* u0 com[.]google[.]android[.]tv[.]remote[.]service/[.]RemoteService[}]' "
    "| grep -o 'RemoteService'; "
    "echo @@IDENTITY@@; am get-current-user; getprop ro.build.fingerprint; "
    "settings --user 0 get secure android_id; echo @@END@@"
)


@dataclass(frozen=True)
class RemoteEvidence:
    status: CapabilityStatus = CapabilityStatus.UNKNOWN
    reason: str = 'Faltan datos para comprobar los requisitos del mando ADB.'
    text_advertised: bool = False
    native_enabled: bool = False
    native_disabled: bool = False
    native_running: bool = False
    native_version: str = ''
    identity: str | None = None


def navigation_identity(lines):
    """Scope historical evidence to the tested Android user and firmware."""
    if len(lines) != 3:
        return None
    user, build, android_id = lines
    if (user != '0' or not build or build == 'null'
            or not re.fullmatch(r'[0-9a-fA-F]{12,16}', android_id) or not int(android_id, 16)):
        return None
    canonical = android_id.lower().zfill(16)
    return hashlib.sha256((build + '\n' + canonical).encode()).hexdigest()


# Historical observations only. Each version covers an explicit set of keys.
NAVIGATION_RECORD = 'adb-projectivy-right-left-v1'


ADB_26_RECORD = 'adb-tcl-26-v2'
ADB_KEY_CONTEXT = {
    **{key: 'navegación en Projectivy' for key in ('left', 'right', 'up', 'down')},
    'ok': 'apertura de Configuración desde Projectivy',
    'enter': 'apertura de Configuración desde Projectivy',
    'back': 'regreso a Projectivy desde Configuración',
    'home': 'regreso a Projectivy desde Configuración',
    'input': 'apertura del selector de entradas, sin cambiar de fuente',
    'vol_down': 'reducción del volumen del televisor',
    'vol_up': 'aumento del volumen del televisor',
    'mute': 'activación y desactivación del silencio',
    'play_pause': 'pausa y reanudación en YouTube',
    'rewind': 'retroceso en la vista previa de YouTube',
    'forward': 'avance en la vista previa de YouTube',
    'delete': 'borrado en el buscador de YouTube',
    **{f'digit_{i}': 'entrada en el buscador de YouTube' for i in range(10)},
}


# FastRemote has independent observations. Never inherit new ADB keys.
NATIVE_KEY_CONTEXT = {
    **{key: ADB_KEY_CONTEXT[key] for key in (
        'left', 'right', 'up', 'down', 'vol_up', 'vol_down', 'mute',
        'play_pause', 'rewind', 'forward', 'delete', *(f'digit_{i}' for i in range(10)))},
    'ok': 'apertura de YouTube desde Projectivy',
    'enter': 'apertura de YouTube desde Projectivy',
    'back': 'cierre del teclado de YouTube',
    'home': 'regreso a Projectivy desde YouTube',
}


def verified_adb_keys(evidence, record):
    if evidence.status is not CapabilityStatus.PASSIVE_COMPATIBLE or not evidence.identity:
        return frozenset()
    if record == ADB_26_RECORD:
        return frozenset(ADB_KEY_CONTEXT)
    if record == NAVIGATION_RECORD:
        return frozenset(('left', 'right'))
    return frozenset()


def parse_remote_evidence(output: str) -> RemoteEvidence:
    markers = ('UID', 'SERVICE', 'COMMAND', 'USAGE', 'DISPATCH', 'SHELL', 'NATIVE', 'IDENTITY', 'END')
    sections = {}
    current = None
    for line in output.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith('@@'):
            if len(sections) >= len(markers):
                return RemoteEvidence()
            current = markers[len(sections)]
            if line != f'@@{current}@@':
                return RemoteEvidence()
            sections[current] = [] if current == "IDENTITY" else set()
        elif current == 'IDENTITY':
            sections[current].append(line)
        elif current is None or current == 'END':
            return RemoteEvidence()
        else:
            sections[current].add(line)
    if current != 'END':
        return RemoteEvidence()

    native = sections['NATIVE']
    package = 'com.google.android.tv.remote.service'
    versions = [line.partition('=')[2] for line in native if re.fullmatch(r'versionName=[0-9.]{1,40}', line)]
    flags = dict(
        native_enabled='package:' + package in native and 'disabled:' + package not in native,
        native_disabled='disabled:' + package in native and 'package:' + package not in native,
        native_running='RemoteService' in native,
        native_version=versions[0] if len(versions) == 1 else '',
    )
    if sections['SERVICE'] == {'Service input: not found'}:
        return RemoteEvidence(CapabilityStatus.UNAVAILABLE, 'Android no encontró el servicio de entrada.', **flags)
    if sections['UID'] != {'2000'} or 'userId=2000' not in sections['SHELL']:
        return RemoteEvidence(**flags)
    permission = 'android.permission.INJECT_EVENTS: granted='
    if permission + 'false' in sections['SHELL']:
        return RemoteEvidence(CapabilityStatus.UNAVAILABLE, 'Android denegó el permiso de entrada a ADB.', **flags)
    if sections['DISPATCH'] & {'DispatchEnabled: false', 'DispatchFrozen: true'}:
        return RemoteEvidence(CapabilityStatus.UNAVAILABLE, 'El envío de eventos está suspendido en Android.', **flags)

    usage = {line.split()[0] for line in sections['USAGE']}
    if (sections['SERVICE'] != {'Service input: found'}
            or sections['COMMAND'] != {'/system/bin/input'}
            or 'keyevent' not in usage
            or sections['DISPATCH'] != {'DispatchEnabled: true', 'DispatchFrozen: false'}
            or sections['SHELL'] != {'userId=2000', permission + 'true'}):
        return RemoteEvidence(**flags)
    return RemoteEvidence(
        CapabilityStatus.PASSIVE_COMPATIBLE,
        'Mando ADB compatible según el diagnóstico pasivo.',
        identity=navigation_identity(sections['IDENTITY']),
        text_advertised='text' in usage,
        **flags,
    )
