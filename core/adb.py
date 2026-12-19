"""Common ADB argument validation and blocking worker transport.

Blocking calls belong only in worker threads, never in the Qt GUI thread.
"""
import re
import subprocess
from dataclasses import dataclass
from core.devices import endpoint

_ERROR = re.compile(r'^\s*(?:Error:|Exception occurred|SecurityException|Failure\b|adb: error:)', re.I | re.M)


def validate_args(args):
    args = list(args)
    if not args or any(not isinstance(x, str) or not x or '\0' in x for x in args):
        raise ValueError('Argumentos ADB inválidos.')
    if args in (['devices', '-l'], ['mdns', 'services']):
        return args
    if len(args) == 2 and args[0] in ('connect', 'disconnect'):
        if endpoint(args[1]) != args[1]:
            raise ValueError('Dirección ADB local no canónica.')
        return args
    if (len(args) >= 4 and args[0] == '-s' and args[2] in ('shell', 'exec-out')
            and not args[1].startswith('-') and not any(c.isspace() for c in args[1])):
        return args
    raise ValueError('La operación ADB debe tener un dispositivo explícito.')


@dataclass(frozen=True)
class AdbResult:
    stdout: bytes = b''
    stderr: bytes = b''
    error: str = ''

    @property
    def text(self):
        return self.stdout.decode('utf-8', errors='replace')

    @property
    def error_text(self):
        return self.stderr.decode('utf-8', errors='replace')

    @property
    def ok(self):
        return not self.error


def result_from_output(stdout, stderr, exit_code, normal_exit=True):
    result = AdbResult(stdout, stderr)
    if exit_code != 0 or not normal_exit or _ERROR.search(result.text + '\n' + result.error_text):
        return AdbResult(stdout, stderr, (result.error_text.strip() or result.text.strip() or 'Error de ADB.'))
    return result


def run_shell(adb, serial, command):
    args = validate_args(['-s', serial, 'shell', command])
    timeout = 30 if command.startswith(("am start -W ", "echo @@AUTH_DEVICE@@", "echo @@RIBBON_")) else 12
    try:
        result = subprocess.run([adb, *args], capture_output=True, timeout=timeout,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f'ADB no respondió en {timeout} segundos; verifica la conexión.') from exc
    parsed = result_from_output(result.stdout, result.stderr, result.returncode)
    if not parsed.ok:
        raise RuntimeError(parsed.error)
    return parsed.text
