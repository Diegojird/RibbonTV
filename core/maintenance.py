"""Safe, bounded maintenance. Android chooses eligible cache files."""
import re
from core.optimizer import READ, parse_state

DISK = 'df -k /data'
STORAGE = 'am start -W --user 0 -a android.settings.INTERNAL_STORAGE_SETTINGS'

def disk(output):
    for line in reversed(output.splitlines()):
        fields = line.split()
        if len(fields) >= 6 and fields[-1] == '/data':
            try:
                total, available = int(fields[-5]), int(fields[-3])
                if 0 <= available <= total and total > 0:
                    return total, available
            except ValueError:
                pass
    raise ValueError('No fue posible medir el espacio de /data.')

def maintain(run, identity, action):
    def guard():
        if not identity or parse_state(run(READ))[0] != identity:
            raise RuntimeError('La identidad cambió. Operación bloqueada.')
    guard()
    total, before = disk(run(DISK))
    if action == 'storage':
        out = run(STORAGE)
        if not re.search(r'(?im)^Status:\s*ok\s*$', out):
            raise RuntimeError('El firmware no confirmó la apertura de Ajustes de almacenamiento.')
        return f'Espacio libre: {before/1048576:.2f} de {total/1048576:.2f} GiB. Revisa el tamaño de las apps en los ajustes de la TV.'
    if action != 'cache':
        raise ValueError('Operación desconocida.')
    # Ask for at most 512 MiB more free space, never an impossible target.
    target = min(total, before + 512*1024)
    if target <= before:
        return 'No hay espacio adicional que solicitar.'
    guard()
    run(f'pm trim-caches {target*1024} internal')
    guard()
    _, after = disk(run(DISK))
    delta = (after-before)/1024
    return (f'Espacio libre antes: {before/1024:.0f} MiB · después: {after/1024:.0f} MiB. '
            + (f'Aumento medido: {delta:.0f} MiB.' if delta > 0 else 'No se comprobó una ganancia de espacio.'))
