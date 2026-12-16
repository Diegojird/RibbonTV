"""Small, bounded FIFO for remote key presses. No arbitrary shell input."""
from collections import deque
from dataclasses import dataclass
import re
import time
from core.remote import KEYS


@dataclass(frozen=True)
class Press:
    action: str
    label: str
    at: float


class PressQueue:
    def __init__(self, limit=4, max_age=0.8, clock=time.monotonic):
        self.limit, self.max_age, self.clock = limit, max_age, clock
        self.items = deque()

    def put(self, action, label):
        if action not in KEYS or len(self.items) >= self.limit:
            return False
        self.items.append(Press(action, label, self.clock()))
        return True

    def pop(self):
        skipped = 0
        while self.items:
            item = self.items.popleft()
            if self.clock() - item.at <= self.max_age:
                return item, skipped
            skipped += 1
        return None, skipped

    def clear(self):
        self.items.clear()


def shell_args(serial):
    if not isinstance(serial, str) or not serial or serial.startswith('-') or any(c.isspace() or ord(c) < 32 for c in serial):
        raise ValueError('Dispositivo no válido.')
    return ['-s', serial, 'shell', '-T']


def key_line(action, token):
    if action not in KEYS or not re.fullmatch(r'[a-f0-9]{32}', token):
        raise ValueError('Tecla o marcador inválido.')
    # The persistent shell has no TTY. The marker includes the actual input exit code.
    return (f"input keyevent {KEYS[action]}; printf '\\n__RIBBON_{token}__%s\\n' \"$?\"\n").encode('ascii')


def read_ack(data, token):
    if not re.fullmatch(r'[a-f0-9]{32}', token):
        raise ValueError('Marcador inválido.')
    match = re.search(rb'(?:^|\n)__RIBBON_' + token.encode('ascii') + rb'__([0-9]+)\r?\n', data)
    return None if match is None else int(match.group(1))
