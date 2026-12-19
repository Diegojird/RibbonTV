"""Read-only parsing of Android diagnostics."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Metrics:
    model: str
    android: str
    manufacturer: str
    cpu: tuple[int, int]
    ram_total: int
    ram_available: int
    disk_total: int
    disk_available: int


def parse_snapshot(text: str) -> Metrics:
    sections: dict[str, list[str]] = {}
    current = None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith('@@') and line.endswith('@@'):
            current = line[2:-2]
            if current in sections:
                raise ValueError('Sección duplicada.')
            sections[current] = []
        elif current is not None and line:
            sections[current].append(line)

    def prop(name: str) -> str:
        return next(iter(sections.get(name, [])), 'Desconocido')

    cpu_line = next(line for line in sections['CPU'] if line.split()[0] == 'cpu')
    fields = [int(x) for x in cpu_line.split()[1:9]]
    if len(fields) < 4 or min(fields) < 0 or not sum(fields):
        raise ValueError('Datos de CPU incompletos')
    idle = fields[3] + (fields[4] if len(fields) > 4 else 0)
    mem = {}
    for line in sections['RAM']:
        key, _, value = line.partition(':')
        if key in ('MemTotal', 'MemAvailable'):
            mem[key] = int(value.split()[0])
    disk = sections['DISK'][-1].split()
    result = Metrics(prop('MODEL'), prop('ANDROID'), prop('BRAND'),
                     (sum(fields), idle), mem['MemTotal'], mem['MemAvailable'],
                     int(disk[1]), int(disk[3]))
    if result.ram_total <= 0 or result.disk_total <= 0:
        raise ValueError('Capacidad no válida')
    if not (0 <= result.ram_available <= result.ram_total and
            0 <= result.disk_available <= result.disk_total):
        raise ValueError('Disponibilidad fuera de rango.')
    return result


def cpu_percent(previous: tuple[int, int] | None, current: tuple[int, int]) -> float | None:
    if previous is None:
        return None
    total = current[0] - previous[0]
    idle = current[1] - previous[1]
    if total <= 0 or idle < 0 or idle > total:
        return None
    return 100 * (total - idle) / total
