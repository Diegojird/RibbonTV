"""Bridge Qt and asyncio on the UI thread, with non-blocking 8 ms loop ticks.

No worker subprocess per key, no ADB queue; the persistent native TLS connection is
shared across remote panels. All library calls run while asyncio is active.
"""
import asyncio
import time
from PySide6.QtCore import QObject, QTimer, Qt, Signal
from core.native_remote import NativeSession, native_host


class DirectRemote(QObject):
    changed = Signal()
    feedback = Signal(str, bool)

    def __init__(self, parent=None, backend=None, credentials=None):
        super().__init__(parent)
        # Selector loop is sufficient for TLS sockets and avoids repeated Proactor
        # self-pipe setup/teardown during short Windows event-loop ticks.
        self.loop = asyncio.SelectorEventLoop()
        self.closed = False
        self.closing = False
        self.scheduled = 0
        self.drain_ticks = 0
        self.retry_index = 0
        self.pair_requested = False
        self.adb_gap = None
        self.serial = None
        self.host = None
        self.mode = "adb"
        self.state = "none"
        self.message = "Conecta una TV para utilizar el mando."
        self.epoch = 0
        self.pending = 0
        options = {}
        if backend is not None:
            options["backend"] = backend
        if credentials is not None:
            options["credentials"] = credentials
        self.session = NativeSession(self.on_state, self.feedback.emit, **options)
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setInterval(8)
        self.timer.timeout.connect(self.pump)
        # No permanent 8 ms wakeups while there is no connection or work.
        self.retry_timer = QTimer(self)
        self.retry_timer.setSingleShot(True)
        self.retry_timer.timeout.connect(self.retry_native)

    RETRY_DELAYS = (2000, 5000, 10000, 20000, 30000, 60000)

    def update_pump_rate(self):
        if self.closed or self.closing:
            self.timer.stop()
            return
        # Retain the low-latency path during native use. A dormant session in
        # ADB mode or a cancelling asyncio task needs fewer UI-thread ticks.
        live = self.session.remote is not None or self.session.task is not None
        queued = bool(self.scheduled or self.pending)
        if live or queued:
            self.drain_ticks = 3
            interval = 8 if self.mode == "native" and self.state in ("ready", "connecting", "pairing") else 40
        elif asyncio.all_tasks(self.loop):
            self.drain_ticks = 3
            interval = 40
        elif self.drain_ticks:
            # Let transport-close callbacks drain after the last task exits.
            interval = 40
        else:
            self.timer.stop()
            return
        if self.timer.interval() != interval or not self.timer.isActive():
            self.timer.start(interval)

    def stop_retry(self, reset=False):
        self.retry_timer.stop()
        if reset:
            self.retry_index = 0

    def queue_retry(self):
        if (self.closed or self.closing or not self.host or self.mode != "native"
                or self.state != "error" or self.pair_requested or self.retry_timer.isActive()):
            return
        delay = self.RETRY_DELAYS[min(self.retry_index, len(self.RETRY_DELAYS)-1)]
        self.retry_index = min(self.retry_index+1, len(self.RETRY_DELAYS)-1)
        self.retry_timer.start(delay)
        self.message += f" · Reintentando en {delay//1000} s."

    def retry_native(self):
        if (not self.closed and not self.closing and self.host and self.mode == "native"
                and self.state == "error" and not self.pair_requested):
            # Retire the failed session before opening another authenticated
            # connection to the same host. Never request pairing or resend.
            self.epoch += 1
            self.schedule(self.session.start)

    def pump(self):
        if self.closed or self.loop.is_running():
            return
        # A scheduled stop makes run_forever poll without waiting for I/O.
        self.loop.call_soon(self.loop.stop)
        self.loop.run_forever()
        if self.drain_ticks:
            self.drain_ticks -= 1
        self.update_pump_rate()

    def schedule(self, fn, *args):
        if not self.closed and not self.closing:
            self.scheduled += 1
            def execute():
                self.scheduled -= 1
                if not self.closed and not self.closing:
                    fn(*args)
            self.loop.call_soon(execute)
            self.update_pump_rate()
            self.pump()

    def on_state(self, state, message):
        if self.closing or self.closed:
            return
        if self.state == "ready" and state != "ready":
            # A queued press/text from before the interruption is invalid,
            # including when availability recovers before it is dispatched.
            self.epoch += 1
        self.state, self.message = state, message
        if state in ("ready", "unpaired", "missing", "none"):
            self.stop_retry(reset=True)
            self.pair_requested = False
        elif state == "error":
            if self.pair_requested:
                # Pairing is an explicit action, never an automatic retry.
                self.pair_requested = False
                self.stop_retry(reset=True)
            else:
                self.queue_retry()
        elif state in ("connecting", "pairing"):
            self.stop_retry()
        self.changed.emit()

    def select(self, serial):
        if self.closed or self.closing or serial == self.serial:
            return
        self.epoch += 1
        self.adb_gap = None
        self.serial = serial
        host = native_host(serial)
        if host and host == self.host:
            self.changed.emit()
            return
        self.stop_retry(reset=True)
        self.pair_requested = False
        self.host = host
        self.mode = "native" if self.host else "adb"
        self.state = "connecting" if self.host else "none"
        self.message = "FastRemote · conectando…" if self.host else "ADB · modo de respaldo" if serial else "Conecta una TV para utilizar el mando."
        self.changed.emit()
        self.schedule(self.session.select, self.host)

    def toggle(self):
        if self.closed or self.closing or not self.host:
            return
        self.epoch += 1
        self.adb_gap = None
        if self.mode == "native":
            self.mode = "adb"
            self.stop_retry(reset=True)
            self.pair_requested = False
            # Stop the native monitor as well as our retry timer. Never leave
            # a stale TLS connection running behind the explicit ADB fallback.
            def pause_native():
                self.session.cancel()
                self.session.publish("paused", "FastRemote pausado · ADB activo")
            self.schedule(pause_native)
        else:
            self.mode = "native"
            # A mode change back to FastRemote is an explicit new handshake,
            # even if the old transport previously claimed it was connected.
            self.reconnect()
        self.update_pump_rate()
        self.changed.emit()

    def adb_health(self, serial, ok):
        """Use genuine dashboard read failures/recovery as a second signal.

        ADB failure alone is not proof that the independent native transport
        failed. If ADB returns while the old native session has apparently
        stayed ready the entire time, renew that session once.
        """
        if self.closed or self.closing or self.mode != "native" or not self.host or serial != self.serial:
            return
        if not ok:
            if self.adb_gap is None and self.state == "ready":
                self.adb_gap = (serial, self.epoch)
            return
        previous, self.adb_gap = self.adb_gap, None
        if previous == (serial, self.epoch) and self.state == "ready":
            self.reconnect()

    def reconnect(self, pair=False):
        if self.host and self.mode == "native" and not self.closed and not self.closing:
            self.epoch += 1
            self.stop_retry(reset=True)
            self.pair_requested = bool(pair)
            self.schedule(self.session.start, pair)

    def submit_pin(self, code):
        self.schedule(self.session.submit_pin, code)

    def send(self, action, label):
        if self.closed or self.closing or self.mode != "native" or self.state != "ready" or self.pending >= 8:
            return False
        self.pending += 1
        epoch, sent_at = self.epoch, time.monotonic()

        def dispatch():
            self.pending -= 1
            if (not self.closed and not self.closing and self.epoch == epoch
                    and self.mode == "native" and self.state == "ready"
                    and time.monotonic() - sent_at < 0.25):
                self.session.send(action, label)
        self.schedule(dispatch)
        return True

    def send_text(self, text, callback):
        if self.closed or self.closing or self.mode != "native" or self.state != "ready" or self.pending >= 8:
            return False
        self.pending += 1
        epoch, sent_at = self.epoch, time.monotonic()

        def dispatch():
            self.pending -= 1
            if (self.closed or self.closing or self.epoch != epoch or self.mode != "native"
                    or self.state != "ready" or time.monotonic() - sent_at >= 0.25):
                callback(False, "Cambió la conexión o caducó el envío. No se reintentó.")
                return
            ok, message = self.session.send_text(text)
            callback(ok, message)
        self.schedule(dispatch)
        return True

    def close(self):
        if self.closed:
            return
        self.closing = True
        self.epoch += 1
        self.stop_retry(reset=True)
        self.timer.stop()
        self.loop.call_soon(self.session.close)
        self.pump()
        for task in asyncio.all_tasks(self.loop):
            task.cancel()
        # Drain task cancellation without waiting on network I/O.
        for _ in range(5):
            if not asyncio.all_tasks(self.loop):
                break
            self.pump()
        self.closed = True
        self.loop.close()
