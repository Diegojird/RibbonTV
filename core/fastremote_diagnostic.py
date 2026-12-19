"""Read-only prerequisites for Android TV Remote v2. Never load the client."""
from hashlib import sha256
from importlib.util import find_spec

from core.capabilities import CapabilityStatus
from core.native_remote import credential_locations, native_host


def diagnose_fastremote(serial, evidence):
    host = native_host(serial)
    version = f' {evidence.native_version}' if evidence.native_version else ''
    if evidence.native_disabled:
        tv = 'Servicio deshabilitado para el usuario 0.'
    elif evidence.native_enabled:
        state = 'activo' if evidence.native_running else 'habilitado, actividad sin confirmar'
        tv = f'Servicio de TV{version} {state}.'
    else:
        tv = 'Servicio de TV sin confirmar.'
    try:
        installed = find_spec('androidtvremote2') is not None
    except (ImportError, ValueError, OSError):
        installed = None
    library = {True: 'Biblioteca androidtvremote2 detectada.',
               False: 'Falta androidtvremote2 en este entorno.',
               None: 'Biblioteca local sin comprobar.'}[installed]
    credentials = 'Se requiere una dirección IPv4 local.'
    if host:
        try:
            cert, key = credential_locations(host)
            count = int(cert.is_file()) + int(key.is_file())
            credentials = ('Sin archivos de vinculación.', 'Credenciales incompletas.',
                           'Certificado y clave presentes para esta IP.')[count]
        except OSError:
            credentials = 'Credenciales sin comprobar.'

    status = CapabilityStatus.UNKNOWN
    if not host or installed is False or evidence.native_disabled:
        status = CapabilityStatus.UNAVAILABLE
    elif installed and evidence.native_enabled and evidence.native_running:
        status = CapabilityStatus.PASSIVE_COMPATIBLE
    return status, ' '.join((tv, library, credentials))

def authentication_reference(serial, evidence):
    """Match a previous test without loading the private key or opening a session."""
    host = native_host(serial)
    if not host or not evidence.identity:
        return None
    cert, key = credential_locations(host)
    try:
        if not cert.is_file() or not key.is_file():
            return None
        metadata = key.stat()
        if not metadata.st_size or not 0 < cert.stat().st_size <= 65536:
            return None
        fingerprint = sha256(cert.read_bytes()).hexdigest()
    except OSError:
        return None
    context = (f'fastremote-auth-v1:{evidence.identity}:{fingerprint}:'
               f'{metadata.st_size}:{metadata.st_mtime_ns}')
    return sha256(context.encode()).hexdigest()


def authentication_summary(previous, state, verified_keys=False):
    if state == 'ready':
        result = 'Sesión autenticada y conectada.'
    elif state == 'unpaired':
        result = 'Se requiere vinculación.'
    elif previous:
        result = 'Autenticación verificada en una prueba anterior.'
    else:
        result = 'Autenticación sin verificar.'
    keys = 'Pulsaciones sin verificar.'
    if previous and verified_keys and state != 'unpaired':
        keys = 'Prueba anterior con respuesta en 25 de 26 teclas. Entradas usa ADB.'
    return f'FastRemote · {result} {keys}'
