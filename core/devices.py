"""Helpers for direct ADB connections to IPv4 addresses on a local network."""
from ipaddress import IPv4Address, IPv4Network

_LOCAL_NETWORKS = tuple(IPv4Network(n) for n in (
    '10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', '169.254.0.0/16',
))


def endpoint(text: str) -> str:
    host, sep, port = text.strip().partition(':')
    address = IPv4Address(host)
    if not any(address in network for network in _LOCAL_NETWORKS):
        raise ValueError('Introduce una dirección IPv4 de tu red local.')
    if sep and (not port.isascii() or not port.isdigit()):
        raise ValueError('Puerto no válido.')
    number = int(port) if sep else 5555
    if not 1 <= number <= 65535:
        raise ValueError('El puerto debe estar entre 1 y 65535.')
    return f'{address}:{number}'


def authorized_devices(output: str) -> list[str]:
    return [parts[0] for line in output.splitlines()
            if len(parts := line.split()) >= 2 and parts[1] == 'device']



def advertised_adb_endpoints(output: str) -> list[str]:
    """Parse locally advertised connect services, excluding pairing-only ports."""
    found = []
    for line in output.splitlines():
        parts = line.split()
        if len(parts) != 3 or parts[1].rstrip('.') not in ('_adb._tcp', '_adb-tls-connect._tcp'):
            continue
        try:
            target = endpoint(parts[2])
        except ValueError:
            continue
        if target not in found:
            found.append(target)
    return found
