"""In-memory, bounded history of genuine Android metric snapshots."""
from collections import deque
from dataclasses import dataclass
import math
import time

RETENTION = 300.0
MAX_GAP = 7.5
SERIES = ("cpu", "ram", "disk")


@dataclass(frozen=True)
class Sample:
    at: float
    cpu: float | None
    ram: float | None
    disk: float | None


def percentage(value):
    if value is None:
        return None
    value = float(value)
    return value if math.isfinite(value) and 0 <= value <= 100 else None


class MetricHistory:
    """Store one sample per successful poll; explicit missing samples break lines."""

    def __init__(self, clock=time.monotonic, retention=RETENTION, max_samples=512, max_gap=MAX_GAP):
        self.clock = clock
        self.retention = retention
        self.max_gap = max_gap
        self.samples = deque(maxlen=max_samples)

    @property
    def last_at(self):
        return self.samples[-1].at if self.samples else None

    def clear(self):
        self.samples.clear()

    def append(self, cpu, ram, disk, at=None):
        at = self.clock() if at is None else float(at)
        if not math.isfinite(at) or (self.samples and at < self.samples[-1].at):
            raise ValueError("La marca de tiempo de la muestra no es válida.")
        sample = Sample(at, percentage(cpu), percentage(ram), percentage(disk))
        self.samples.append(sample)
        while self.samples and self.samples[0].at < at - self.retention:
            self.samples.popleft()
        return sample

    def gap(self, at=None):
        if self.samples and any(getattr(self.samples[-1], key) is not None for key in SERIES):
            self.append(None, None, None, at)

    def segments(self, key, duration, now=None):
        """Separate real samples by elapsed-time gaps, missing values or the window edge."""
        if key not in SERIES or not 0 < duration <= self.retention:
            raise ValueError("Serie o intervalo de historial inválido.")
        now = self.clock() if now is None else now
        start = now - duration
        parts, current = [], []
        last = None
        for sample in self.samples:
            if sample.at < start:
                continue
            if sample.at > now:
                break
            value = getattr(sample, key)
            if value is None or (last is not None and sample.at - last > self.max_gap):
                if current:
                    parts.append(current)
                    current = []
            if value is not None:
                current.append((sample.at, value))
                last = sample.at
            else:
                last = None
        if current:
            parts.append(current)
        return parts
